"""Idle reservation for a supervised replacement. Local socket only, no HTTP endpoint.

A deployment tool running inside the container asks "reserve". The answer is "idle"
only when nothing is admitted, queued or still running in the background. New work is
then refused for a short interval so the container can be replaced without
interrupting anyone. The reservation lapses by itself if the tool goes away.
"""
import os
import socket
import threading
import time
from contextlib import asynccontextmanager

PATH = "/scratch/.idle.sock"
HOLD_S = 90


class Gate:
    def __init__(self, queue, jobs, busy):
        self.lock = threading.Lock()
        self.queue, self.jobs, self.busy = queue, jobs, busy
        self.original = queue.slot
        self.users = 0
        self.until = 0.0

    @asynccontextmanager
    async def slot(self, user):
        with self.lock:
            if time.monotonic() < self.until:
                raise self.busy
            self.users += 1
        try:
            async with self.original(user):
                yield
        finally:
            with self.lock:
                self.users -= 1

    def request(self, command):
        with self.lock:
            if command == b"probe":
                return b"ready"
            if command != b"reserve" or time.monotonic() < self.until or self.users:
                return b"defer"
            try:
                # The queue belongs to the event loop. A concurrent change means activity.
                active = self.queue.running or self.queue.waiting or self.jobs.running()
            except RuntimeError:
                return b"defer"
            if active:
                return b"defer"
            self.until = time.monotonic() + HOLD_S
            return b"idle"


def install(queue, jobs, path=PATH):
    """Route admission through the gate. Without private scratch storage, do nothing."""
    import admission
    listener = socket.socket(socket.AF_UNIX)
    try:
        if os.path.exists(path):
            os.unlink(path)
        listener.bind(path)
        os.chmod(path, 0o600)
        listener.listen(2)
    except OSError:
        listener.close()
        return None
    gate = Gate(queue, jobs, admission.Busy)
    queue.slot = gate.slot

    def serve():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(2)
                    conn.sendall(gate.request(conn.recv(32)))
                except Exception:
                    pass

    threading.Thread(target=serve, name="idle-gate", daemon=True).start()
    gate.listener = listener
    return gate


def ask(command, path=PATH):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(4)
        client.connect(path)
        client.sendall(command.encode("ascii"))
        return client.recv(32).decode("ascii")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2 or sys.argv[1] not in ("probe", "reserve"):
        sys.exit("usage: idle_gate.py probe|reserve")
    print(ask(sys.argv[1]))
