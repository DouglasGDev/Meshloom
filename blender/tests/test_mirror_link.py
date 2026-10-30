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

print("RESULT", "PASS" if not failures else "FAIL", failures)
