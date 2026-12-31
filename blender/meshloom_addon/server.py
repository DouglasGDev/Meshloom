import json
import os
import queue
import secrets
import select
import socketserver
import struct
import sys
import threading
import time
import traceback

import bpy

from . import capture, scene, tools
from . import history, parts  # depois de tools, que carrega os módulos na ordem certa

MAGIC = b"MSHR"
PROTOCOL = 1
FRAME_HEADER = struct.Struct("<4sHHII")
QUEUE_LIMIT = 32
DRAIN_INTERVAL = 0.008


def _mirror_fps():
    try:
        value = float(os.environ.get("MESHLOOM_MIRROR_FPS", "24"))
    except ValueError:
        return 24.0
    return max(1.0, min(60.0, value))


MIRROR_INTERVAL = 1.0 / _mirror_fps()
# Textura e shader carregam sem avisar: depois da última mudança o espelho redesenha nestas
# esperas (em segundos) e para. Cena parada não gasta a placa.
SETTLE = (0.4, 0.8, 1.6, 4.0, 8.0)
# Parte do tempo em que a placa pode ficar no espelho; o resto é do resto da máquina.
MIRROR_DUTY = 0.45
SLOW_FRAME_MS = 45.0
PLAYBACK_INTERVAL = 1.0 / 15.0
PLAYBACK_IDLE_INTERVAL = 0.25
DEFAULT_TIMEOUT_MS = 30000
MAX_LINE = 4 * 1024 * 1024

STATE_DIR = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(
    os.path.expanduser("~"), ".meshloom"
)
PROJECTS_DIR = os.path.join(STATE_DIR, "projetos")
AUTOSAVE_AFTER = 5.0
LOG_PATH = os.path.join(STATE_DIR, "addon.log")
DISCOVERY_PATH = os.path.join(STATE_DIR, "discovery.json")


def log(message):
    line = time.strftime("%H:%M:%S") + " " + message
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 2 * 1024 * 1024:
            os.replace(LOG_PATH, LOG_PATH + ".old")
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    print("[meshloom] " + message)


def write_json_atomic(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


class PendingCall:
    def __init__(self, call_id, tool, args, timeout_ms):
        self.id = call_id
        self.tool = tool
        self.args = args
        self.timeout_ms = timeout_ms
        self.created = time.monotonic()
        self.done = threading.Event()
        self.result = None
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


class ClientLink:
    def __init__(self, sock, kind):
        self.sock = sock
        self.kind = kind
        self.lock = threading.Lock()
        self.alive = True

    def send_json(self, payload):
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        with self.lock:
            if not self.alive:
                return False
            try:
                self.sock.sendall(data)
                return True
            except OSError:
                self.alive = False
                return False

    def close(self):
        with self.lock:
            self.alive = False
            try:
                self.sock.close()
            except OSError:
                pass


class MirrorLink:
    """Visual channel with latest-wins frames drained by its own thread.

    The main thread only queues a frame; a partial TCP write can never wedge
    the stream, and stale frames are replaced instead of piling up.
    """

    def __init__(self, sock):
        self.sock = sock
        self.lock = threading.Lock()
        self.wake = threading.Condition(self.lock)
        self.paused = False
        self.frame = None
        self.alive = True
        self.sent = 0
        self.dropped = 0
        self.thread = threading.Thread(target=self._flush, daemon=True)
        self.thread.start()

    def push_frame(self, data):
        with self.lock:
            if not self.alive:
                return False
            if self.frame is not None:
                self.dropped += 1
            self.frame = data
            self.wake.notify()
            return True

    def _flush(self):
        while True:
            with self.lock:
                while self.alive and self.frame is None:
                    self.wake.wait(0.5)
                if not self.alive:
                    return
                data = self.frame
                self.frame = None
            view = memoryview(data)
            while len(view):
                try:
                    written = self.sock.send(view)
                except BlockingIOError:
                    with self.lock:
                        if not self.alive:
                            return
                    time.sleep(0.004)
                    continue
                except OSError:
                    self.close()
                    return
                if written <= 0:
                    time.sleep(0.004)
                    continue
                view = view[written:]
            with self.lock:
                self.sent += 1

    def close(self):
        with self.lock:
            self.alive = False
            self.frame = None
            self.wake.notify()
        try:
            self.sock.close()
        except OSError:
            pass


class MeshloomServer:
    def __init__(self):
        self.token = secrets.token_hex(20)
        self.card = ""  # a placa que desenha a vista
        self.started_at = time.time()
        self.queue = queue.Queue(maxsize=QUEUE_LIMIT)
        self.events = queue.Queue()
        self.controllers = set()
        self.controllers_lock = threading.Lock()
        self.mirror = None
        self.mirror_lock = threading.Lock()
        self.plan = {"items": []}
        self.stats = {"frames": 0, "fps": 0.0, "last_tick": time.time(), "frame_ms": 0.0}
        self.playback = None
        self.seq = 0
        self.main_thread = None
        self.control_server = None
        self.visual_server = None
        self.stop_event = threading.Event()
        self.discovery_written = False
        # A cena do projeto aberto; sem app (Blender aberto à mão), a de sempre.
        self.scene_path = os.environ.get("MESHLOOM_SCENE") or os.path.join(STATE_DIR, "session.blend")
        self.saved_rev = scene.rev()
        self.changed_at = 0.0
        self.touched = False
        self.unsaved = False
        self.seen_rev = self.saved_rev
        self.save_seconds = 0.0
        self.wake = threading.Event()
        self.view_dirty = True
        self.view_key = None
        self.settled = 0
        self.drawn_at = 0.0
        self.slow_frames = 0

    # -- lifecycle ---------------------------------------------------------

    def start(self):
        self.main_thread = threading.get_ident()
        outer = self

        class ControlHandler(socketserver.StreamRequestHandler):
            def handle(self):
                outer._handle_control(self)

        class VisualHandler(socketserver.StreamRequestHandler):
            def handle(self):
                outer._handle_visual(self)

        self.control_server = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), ControlHandler
        )
        self.visual_server = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), VisualHandler
        )
        for srv in (self.control_server, self.visual_server):
            srv.daemon_threads = True
            srv.allow_reuse_address = True
        t1 = threading.Thread(target=self.control_server.serve_forever, daemon=True)
        t2 = threading.Thread(target=self.visual_server.serve_forever, daemon=True)
        t3 = threading.Thread(target=self._broadcaster, daemon=True)
        t1.start()
        t2.start()
        t3.start()
        bpy.app.handlers.depsgraph_update_post.append(self._on_view_change)
        if not bpy.app.background:
            bpy.app.handlers.depsgraph_update_post.append(self._on_depsgraph)
            for fn, first in self._ticks():
                bpy.app.timers.register(fn, first_interval=first, persistent=True)
        self._write_discovery()
        log(
            f"servidor ativo control={self._port(self.control_server)} "
            f"visual={self._port(self.visual_server)} blender={bpy.app.version_string}"
        )

    def _ticks(self):
        ticks = [
            (self._drain, 0.01),
            (self._mirror_tick, MIRROR_INTERVAL),
            (self._stats_tick, 2.0),
            (self._playback_tick, 0.5),
        ]
        if os.environ.get("MESHLOOM_SESSION") == "1":
            ticks.append((self._autosave_tick, 1.0))
        return ticks

    def _autosave_tick(self):
        if self.stop_event.is_set():
            return None
        now = time.time()
        if scene.rev() != self.seen_rev:
            self.seen_rev, self.changed_at = scene.rev(), now
        if self.touched:
            self.touched, self.unsaved, self.changed_at = False, True, now
        unsaved = self.unsaved or self.saved_rev != self.seen_rev
        # Cena pesada demora a gravar e trava o motor enquanto grava: espera mais entre uma e outra.
        if unsaved and now - self.changed_at >= max(AUTOSAVE_AFTER, 10.0 * self.save_seconds):
            self.save_session()
        return 1.0

    def _on_view_change(self, *_):
        self.view_dirty = True

    def _on_depsgraph(self, *_):
        # Edição feita à mão na janela não passa pelas tools nem mexe na rev.
        if not scene.is_playing():
            self.touched = True

    def save_session(self):
        """Cena em disco para o app reabrir de onde parou, com ou sem janela."""
        temporary = self.scene_path + ".tmp.blend"
        started = time.perf_counter()
        try:
            os.makedirs(os.path.dirname(self.scene_path), exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=temporary, copy=True, check_existing=False)
            os.replace(temporary, self.scene_path)
            self.saved_rev = self.seen_rev = scene.rev()
            self.unsaved = self.touched = False
            self.save_seconds = time.perf_counter() - started
            return True
        except Exception:
            log("sessão não salva:\n" + traceback.format_exc())
            return False

    def open_project(self, args):
        """Salva a cena aberta e troca pela de outro projeto, sem religar o Blender."""
        path = os.path.normpath(str(args.get("path") or ""))
        inside = os.path.normcase(path).startswith(os.path.normcase(os.path.normpath(PROJECTS_DIR)) + os.sep)
        if not inside or not path.endswith(".blend"):
            raise tools.ToolError("INVALID_PARAM", "O projeto precisa ficar na pasta de projetos.")
        if not bpy.app.background:
            raise tools.ToolError("WINDOWED", "Feche a janela do Blender antes de trocar de projeto.")
        scene.set_headless_playback(False)
        changed = self.unsaved or self.touched or scene.rev() != self.saved_rev
        if changed and not self.save_session():
            raise tools.ToolError("SAVE_FAILED", "Não consegui salvar o projeto aberto, então não troquei.", "Confira o espaço em disco.")
        previous = self.scene_path
        try:
            self._load(path)
        except Exception as exc:
            log("projeto não abriu:\n" + traceback.format_exc())
            self._load(previous)
            raise tools.ToolError("OPEN_FAILED", f"O arquivo deste projeto não abre: {exc}")
        return {
            "summary": "Projeto aberto.",
            "data": {"path": path, "objects": len(scene.meshloom_objects())},
            "changed": scene.empty_changes(),
        }

    def _load(self, path):
        exists = os.path.isfile(path)
        if exists:
            bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
        else:
            bpy.ops.wm.read_homefile(use_factory_startup=True, use_empty=True, load_ui=False)
        # Trocar de arquivo solta tudo o que apontava para a cena anterior.
        parts.forget()
        tools._drag_reset()
        history.reset()
        updates = bpy.app.handlers.depsgraph_update_post
        if self._on_view_change not in updates:
            updates.append(self._on_view_change)
        scene.ensure_collection()
        if exists:
            scene._state["follow"] = True
            scene.frame_session()
        else:
            scene.clear_scene()
        self.scene_path = path
        self.plan = {"items": []}
        # A rev só cresce: o app compara números para saber o que é mais novo.
        self.saved_rev = self.seen_rev = scene.bump()
        self.unsaved = self.touched = False
        self.save_seconds = 0.0
        self.view_dirty, self.view_key = True, None

    def _watch_lifeline(self):
        # O app segura a ponta de escrita do stdin. Se ele fechar ou cair, chega EOF e o
        # motor sai sozinho: Blender invisível órfão gastaria memória sem ninguém ver.
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except Exception:
            pass
        log("o app fechou; encerrando o motor sem janela")
        self.stop_event.set()

    def run_headless(self):
        """O laço que a janela daria de graça: sem ela, bpy.app.timers não dispara."""
        if os.environ.get("MESHLOOM_LIFELINE") == "1":
            threading.Thread(target=self._watch_lifeline, daemon=True).start()
        due = [[fn, time.perf_counter() + first] for fn, first in self._ticks()]
        try:
            while not self.stop_event.is_set():
                now = time.perf_counter()
                for item in due:
                    if item[0] is not None and now >= item[1]:
                        interval = item[0]()
                        if interval is None:
                            item[0] = None
                        else:
                            item[1] = time.perf_counter() + interval
                scene.step_headless_playback()
                if scene.is_playing():
                    time.sleep(0.002)
                    continue
                # Parado, dorme até o próximo compromisso; pedido novo acorda na hora.
                nap = min(item[1] for item in due if item[0] is not None and item[0] != self._drain)
                if self.wake.wait(max(0.001, min(0.25, nap - time.perf_counter()))):
                    self.wake.clear()
                    due[0][1] = 0.0
        except KeyboardInterrupt:
            pass
        if os.environ.get("MESHLOOM_SESSION") == "1" and scene.rev() != self.saved_rev:
            self.save_session()
        self.stop()

    def stop(self):
        self.stop_event.set()
        log("encerrando servidor")
        self.events.put(None)
        updates = bpy.app.handlers.depsgraph_update_post
        for handler in (self._on_depsgraph, self._on_view_change):
            if handler in updates:
                updates.remove(handler)
        for fn, _ in self._ticks():
            try:
                if bpy.app.timers.is_registered(fn):
                    bpy.app.timers.unregister(fn)
            except Exception:
                pass
        for srv in (self.control_server, self.visual_server):
            if srv is not None:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
        with self.controllers_lock:
            for link in list(self.controllers):
                link.close()
            self.controllers.clear()
        with self.mirror_lock:
            if self.mirror is not None:
                self.mirror.close()
                self.mirror = None
        try:
            if os.path.exists(DISCOVERY_PATH):
                with open(DISCOVERY_PATH, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if data.get("pid") == os.getpid():
                    os.remove(DISCOVERY_PATH)
        except Exception:
            pass
        try:
            capture.shutdown()
        except Exception:
            pass

    def _port(self, server):
        return server.server_address[1] if server else 0

    def _write_discovery(self):
        payload = {
            "schema": PROTOCOL,
            "addon": "meshloom",
            "pid": os.getpid(),
            "started_at": self.started_at,
            "blender": bpy.app.version_string,
            "headless": bool(bpy.app.background),
            "protocol": PROTOCOL,
            "control_port": self._port(self.control_server),
            "visual_port": self._port(self.visual_server),
            "token": self.token,
            "scene": bpy.context.scene.name if bpy.context.scene else "",
            "rev": scene.rev(),
        }
        write_json_atomic(DISCOVERY_PATH, payload)
        self.discovery_written = True

    # -- handshake ---------------------------------------------------------

    def _read_line(self, handler, timeout=10.0):
        handler.request.settimeout(timeout)
        raw = handler.rfile.readline(MAX_LINE)
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def _authorize(self, handler, hello, kind):
        if not isinstance(hello, dict) or hello.get("type") != "hello":
            self._reject(handler, "HELLO_REQUIRED", "Primeira mensagem deve ser hello.")
            return None
        token = hello.get("token", "")
        if not isinstance(token, str) or not secrets.compare_digest(token, self.token):
            self._reject(handler, "UNAUTHORIZED", "Token inválido.")
            return None
        client_kind = hello.get("client", "controller")
        if client_kind != kind:
            self._reject(handler, "WRONG_CLIENT", f"Esperado cliente {kind}.")
            return None
        return hello

    def _reject(self, handler, code, message):
        try:
            handler.request.sendall(
                (json.dumps({"type": "error", "code": code, "message": message}) + "\n").encode(
                    "utf-8"
                )
            )
        except OSError:
            pass
        log(f"handshake rejeitado: {code} {message}")

    # -- control channel ---------------------------------------------------

    def _handle_control(self, handler):
        sock = handler.request
        hello = self._read_line(handler)
        if not self._authorize(handler, hello, "controller"):
            return
        link = ClientLink(sock, "controller")
        with self.controllers_lock:
            self.controllers.add(link)
        link.send_json(
            {
                "type": "welcome",
                "protocol": PROTOCOL,
                "scene": bpy.context.scene.name if bpy.context.scene else "",
                "rev": scene.rev(),
                "blender": bpy.app.version_string,
                "card": self.card,
                "units": "METERS",
                "pid": os.getpid(),
                "tools": tools.tool_names(),
            }
        )
        pending_for_link = set()
        try:
            sock.settimeout(None)
            while not self.stop_event.is_set():
                raw = handler.rfile.readline(MAX_LINE)
                if not raw:
                    break
                try:
                    message = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    link.send_json({"type": "error", "code": "BAD_JSON", "message": "JSON inválido."})
                    continue
                mtype = message.get("type")
                if mtype == "ping":
                    link.send_json({"type": "pong", "t": time.time()})
                    continue
                if mtype == "cancel":
                    call_id = message.get("id")
                    with self.queue.mutex:
                        for item in self.queue.queue:
                            if item.id == call_id:
                                item.cancel()
                    link.send_json({"type": "cancelled", "id": call_id})
                    continue
                if mtype != "call":
                    link.send_json(
                        {"type": "error", "code": "INVALID_PARAM", "message": f"Tipo desconhecido: {mtype}"}
                    )
                    continue
                call = self._new_call(message)
                if call is None:
                    link.send_json(
                        {
                            "type": "result",
                            "id": message.get("id"),
                            "ok": False,
                            "sceneRev": scene.rev(),
                            "error": {
                                "code": "INVALID_PARAM",
                                "message": "id e tool são obrigatórios.",
                                "hint": "Envie {type:call,id,tool,args}.",
                            },
                        }
                    )
                    continue
                try:
                    self.queue.put(call, timeout=0.5)
                    self.wake.set()
                except queue.Full:
                    link.send_json(
                        {
                            "type": "result",
                            "id": call.id,
                            "ok": False,
                            "sceneRev": scene.rev(),
                            "error": {
                                "code": "BLENDER_BUSY",
                                "message": "Fila de tools cheia.",
                                "hint": "Aguarde a chamada atual terminar.",
                            },
                        }
                    )
                    continue
                pending_for_link.add(call)
                finished = call.done.wait(timeout=call.timeout_ms / 1000.0)
                pending_for_link.discard(call)
                if not finished:
                    call.cancel()
                    link.send_json(
                        {
                            "type": "result",
                            "id": call.id,
                            "ok": False,
                            "sceneRev": scene.rev(),
                            "error": {
                                "code": "TIMEOUT",
                                "message": f"Tool {call.tool} excedeu {call.timeout_ms} ms.",
                                "hint": "Reduza o escopo ou divida a chamada.",
                            },
                        }
                    )
                    continue
                link.send_json(call.result)
        except (ConnectionError, OSError):
            pass
        finally:
            for call in pending_for_link:
                call.cancel()
            with self.controllers_lock:
                self.controllers.discard(link)
            link.close()

    def _new_call(self, message):
        call_id = message.get("id")
        tool = message.get("tool")
        if not isinstance(call_id, str) or not isinstance(tool, str):
            return None
        args = message.get("args", {})
        if not isinstance(args, dict):
            return None
        timeout_ms = message.get("timeoutMs", DEFAULT_TIMEOUT_MS)
        if not isinstance(timeout_ms, (int, float)) or isinstance(timeout_ms, bool):
            timeout_ms = DEFAULT_TIMEOUT_MS
        timeout_ms = max(100, min(120000, int(timeout_ms)))
        return PendingCall(call_id, tool, args, timeout_ms)

    def _broadcast(self, payload):
        try:
            self.events.put_nowait(payload)
        except queue.Full:
            pass

    def _broadcaster(self):
        while not self.stop_event.is_set():
            try:
                payload = self.events.get(timeout=0.5)
            except queue.Empty:
                continue
            if payload is None:
                break
            with self.controllers_lock:
                links = list(self.controllers)
            for link in links:
                link.send_json(payload)

    # -- main thread queue -------------------------------------------------

    def _drain(self):
        if self.stop_event.is_set():
            return None
        try:
            if threading.get_ident() != self.main_thread:
                log("AVISO: timer fora da main thread; abortando drain")
                return DRAIN_INTERVAL
            deadline = time.perf_counter() + 0.012
            while time.perf_counter() < deadline:
                try:
                    call = self.queue.get_nowait()
                except queue.Empty:
                    break
                if call.cancelled:
                    continue
                call.result = self._execute(call)
                call.done.set()
        except Exception:
            log("erro no drain:\n" + traceback.format_exc())
        return DRAIN_INTERVAL

    def _execute(self, call):
        started = time.perf_counter()
        result = {
            "type": "result",
            "id": call.id,
            "tool": call.tool,
            "sceneRev": scene.rev(),
        }
        try:
            handler = self.open_project if call.tool == "open_project" else tools.HANDLERS.get(call.tool)
            if handler is None:
                raise tools.ToolError(
                    "UNSUPPORTED",
                    f"Tool desconhecida: {call.tool}.",
                    "Use apenas: "
                    + ", ".join(sorted(tools.HANDLERS))
                    + ". Para massa, chame add_rigid_body no MESMO objeto com type ACTIVE e mass.",
                )
            history.begin()
            payload = handler(call.args)
            if call.tool in tools.MUTATING:
                history.record(payload.get("summary") or call.tool)
                scene.follow_work()
            result.update(
                {
                    "ok": True,
                    "sceneRev": scene.rev(),
                    "ms": round((time.perf_counter() - started) * 1000.0, 1),
                    "summary": payload.get("summary", ""),
                    "changed": payload.get("changed", {}),
                    "warnings": payload.get("warnings", []),
                    "data": payload.get("data", {}),
                }
            )
            if call.tool == "update_plan":
                items = payload.get("data", {}).get("items", [])
                self.plan = {"items": items}
                self._broadcast(
                    {"type": "event", "event": "plan.updated", "data": {"items": items}}
                )
            if call.tool in {"capture_viewport", "render_camera"}:
                self._broadcast(
                    {
                        "type": "event",
                        "event": "artifact.created",
                        "toolCallId": call.id,
                        "data": payload.get("data", {}),
                    }
                )
            if result["changed"].get("added") or result["changed"].get("modified") or result["changed"].get("removed"):
                self._broadcast(
                    {
                        "type": "event",
                        "event": "scene.diff",
                        "toolCallId": call.id,
                        "sceneRev": result["sceneRev"],
                        "data": result["changed"],
                    }
                )
            log(
                f"{call.tool} ok {result['ms']}ms rev={result['sceneRev']} "
                f"{result['summary'][:120]}"
            )
        except tools.ToolError as exc:
            result.update(
                {
                    "ok": False,
                    "ms": round((time.perf_counter() - started) * 1000.0, 1),
                    "error": {"code": exc.code, "message": exc.message, "hint": exc.hint},
                    "sceneRev": scene.rev(),
                }
            )
            log(f"{call.tool} erro {exc.code}: {exc.message}")
        except Exception as exc:
            result.update(
                {
                    "ok": False,
                    "ms": round((time.perf_counter() - started) * 1000.0, 1),
                    "error": {
                        "code": "UNSUPPORTED",
                        "message": f"{type(exc).__name__}: {exc}",
                        "hint": "Veja o log do addon em ~/.meshloom/addon.log.",
                    },
                    "sceneRev": scene.rev(),
                }
            )
            log("erro inesperado:\n" + traceback.format_exc())
        return result

    # -- visual channel ----------------------------------------------------

    def _handle_visual(self, handler):
        hello = self._read_line(handler)
        if not self._authorize(handler, hello, "mirror"):
            return
        sock = handler.request
        ready = (
            json.dumps(
                {
                    "type": "mirror.ready",
                    "width": capture.MIRROR_WIDTH,
                    "height": capture.MIRROR_HEIGHT,
                    "fps": round(1.0 / MIRROR_INTERVAL, 1),
                    "format": "rgba",
                }
            )
            + "\n"
        ).encode("utf-8")
        try:
            sock.sendall(ready)
        except OSError:
            return
        sock.setblocking(False)
        link = MirrorLink(sock)
        with self.mirror_lock:
            if self.mirror is not None:
                self.mirror.close()
            self.mirror = link
        try:
            while not self.stop_event.is_set() and link.alive:
                readable, _, _ = select.select([sock], [], [], 0.5)
                if not readable:
                    continue
                try:
                    data = sock.recv(4096)
                except BlockingIOError:
                    continue
                if not data:
                    break
                # Janela do app minimizada: P pausa o espelho, R retoma.
                link.paused = data[-1:] == b"P"
        except OSError:
            pass
        finally:
            with self.mirror_lock:
                if self.mirror is link:
                    self.mirror = None
            link.close()

    def _mirror_tick(self):
        """Desenha quando algo muda; parada, a cena não custa nada à placa."""
        if self.stop_event.is_set():
            return None
        with self.mirror_lock:
            link = self.mirror
        if link is None or not link.alive or link.paused:
            self.view_key = None
            return MIRROR_INTERVAL
        now = time.perf_counter()
        try:
            key = (id(link), capture.view_state())
        except Exception:
            log("vista ilegível:\n" + traceback.format_exc())
            return 1.0
        moving = self.view_dirty or key != self.view_key
        if moving:
            self.settled = 0
        elif self.settled >= len(SETTLE) or now - self.drawn_at < SETTLE[self.settled]:
            return MIRROR_INTERVAL
        else:
            self.settled += 1
        try:
            frame, ms = capture.capture(moving=moving)
        except Exception:
            log("captura falhou:\n" + traceback.format_exc())
            return 1.0
        if ms > 1000.0:
            log(f"quadro demorado do espelho: {ms / 1000.0:.1f} s")
        self.view_key = key
        self.view_dirty = False
        self.drawn_at = time.perf_counter()
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        header = FRAME_HEADER.pack(
            MAGIC, capture.MIRROR_WIDTH, capture.MIRROR_HEIGHT, self.seq, len(frame)
        )
        link.push_frame(header + frame)
        self.stats["frames"] += 1
        self.stats["frame_ms"] = ms
        # O primeiro quadro de cada coisa compila shader; só lentidão seguida conta.
        self.slow_frames = self.slow_frames + 1 if moving and ms > SLOW_FRAME_MS else 0
        if self.slow_frames >= 8 and capture.go_light():
            log(f"espelho a {ms:.0f} ms por quadro: sombra e contorno desligados na vista")
            self.slow_frames = 0
        return max(MIRROR_INTERVAL - ms / 1000.0, ms / 1000.0 * (1.0 / MIRROR_DUTY - 1.0))

    def _stats_tick(self):
        if self.stop_event.is_set():
            return None
        now = time.time()
        elapsed = max(1e-6, now - self.stats["last_tick"])
        fps = self.stats["frames"] / elapsed
        self.stats["fps"] = round(fps, 1)
        self.stats["frames"] = 0
        self.stats["last_tick"] = now
        with self.mirror_lock:
            has_mirror = self.mirror is not None
        self._broadcast(
            {
                "type": "event",
                "event": "stats",
                "data": {
                    "mirror_fps": self.stats["fps"],
                    "capture_ms": self.stats["frame_ms"],
                    "mirror": has_mirror,
                    "rev": scene.rev(),
                    "objects": len(scene.meshloom_objects()),
                    "history": history.state(),
                },
            }
        )
        return 2.0

    def _playback_tick(self):
        """Publish the playhead so the app can drive and follow playback.

        Polling covers playback started inside Blender; nothing broadcasts while
        the scene sits still.
        """
        if self.stop_event.is_set():
            return None
        try:
            state = scene.playback_state()
        except Exception:
            log("estado de playback falhou:\n" + traceback.format_exc())
            return PLAYBACK_IDLE_INTERVAL
        if state != self.playback:
            self.playback = state
            self._broadcast({"type": "event", "event": "playback", "data": state})
        return PLAYBACK_INTERVAL if state["playing"] else PLAYBACK_IDLE_INTERVAL
