import os
import socket
import sys
import threading
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import server

failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


class GatedSocket:
    """send() recusa enquanto o portão estiver fechado, como um socket cheio."""

    def __init__(self):
        self.open = threading.Event()
        self.written = bytearray()
        self.lock = threading.Lock()

    def send(self, view):
        if not self.open.is_set():
            raise BlockingIOError("cheio")
        with self.lock:
            self.written += bytes(view)
        return len(view)

    def close(self):
        pass


print("branch:", bpy.app.version_string)

gate = GatedSocket()
link = server.MirrorLink(gate)
link.push_frame(b"antigo")
time.sleep(0.3)
check("quadro antigo preso sem travar a main thread", gate.written == b"", f"len={len(gate.written)}")
link.push_frame(b"descartado")
link.push_frame(b"novo")
time.sleep(0.1)
gate.open.set()
deadline = time.time() + 5
while time.time() < deadline and not bytes(gate.written).endswith(b"novo"):
    time.sleep(0.02)
check("o quadro enfileirado mais novo vence", bytes(gate.written).endswith(b"novo"), repr(gate.written[-16:]))
check("o enfileirado intermediário foi descartado", b"descartado" not in gate.written)
check("flusher conta os envios concluídos", link.sent >= 2, f"sent={link.sent}")

gate.written = bytearray()
link.push_frame(b"depois")
deadline = time.time() + 5
while time.time() < deadline and bytes(gate.written) != b"depois":
    time.sleep(0.02)
check("o canal continua vivo depois de um bloqueio", bytes(gate.written) == b"depois", repr(gate.written[:16]))
link.close()
link.thread.join(2)
check("flusher encerra no close", not link.thread.is_alive())
check("link fica morto", link.alive is False)

sock_a, sock_b = socket.socketpair()
real = server.MirrorLink(sock_a)
frame = b"R" * (1024 * 1024)
real.push_frame(frame)
sock_b.settimeout(10)
got = bytearray()
while len(got) < len(frame):
    got += sock_b.recv(65536)
check("socketpair entrega o quadro completo", bytes(got) == frame, f"n={len(got)}")
real.close()
sock_b.close()


# --- espelho sob demanda: cena parada não pode gastar a placa ---
class FakeLink:
    alive, paused = True, False

    def __init__(self):
        self.frames = 0

    def push_frame(self, data):
        self.frames += 1


bridge = server.Server() if hasattr(server, "Server") else server.MeshloomServer()
state = {"key": 0, "moving": []}
real_state, real_capture, real_clock = server.capture.view_state, server.capture.capture, server.time.perf_counter
clock = {"now": 100.0}


def fake_capture(moving=False):
    state["moving"].append(moving)
    return b"x", 5.0


server.capture.view_state = lambda: state["key"]
server.capture.capture = fake_capture
server.time.perf_counter = lambda: clock["now"]


def run(seconds):
    before = bridge.mirror.frames
    end = clock["now"] + seconds
    while clock["now"] < end:
        clock["now"] += max(0.001, bridge._mirror_tick())
    return bridge.mirror.frames - before


try:
    bridge.mirror = FakeLink()
    run(30)
    check("cena parada para de desenhar", run(60) == 0)
    state["key"] = 1
    first = run(1.0)
    check("mexer na vista desenha na hora", 1 <= first <= 3, first)
    bridge._on_view_change()
    check("mudança na cena desenha de novo", run(0.1) == 1 and state["moving"][-1] is True)
    check("depois assenta com poucos quadros", 1 <= run(60) <= 5 and state["moving"][-1] is False)
    bridge.mirror.paused = True
    bridge._on_view_change()
    check("janela minimizada não desenha", run(10) == 0)
    bridge.mirror.paused = False
    check("ao voltar, desenha", run(0.1) == 1)

    def moving_view(ms, seconds):
        server.capture.capture = lambda moving=False: (b"x", ms)
        before, end = bridge.mirror.frames, clock["now"] + seconds
        while clock["now"] < end:
            state["key"] += 1
            clock["now"] += ms / 1000.0 + bridge._mirror_tick()
        return (bridge.mirror.frames - before) / seconds

    fast, slow = moving_view(4.0, 5), moving_view(100.0, 10)
    check("placa boa chega perto de 24 fps", 20 <= fast <= 25, round(fast, 1))
    check("placa fraca fica no máximo metade do tempo desenhando", slow * 0.1 <= 0.5, round(slow, 1))
finally:
    server.capture.view_state, server.capture.capture, server.time.perf_counter = real_state, real_capture, real_clock

print("RESULT", "PASS" if not failures else "FAIL", failures)
