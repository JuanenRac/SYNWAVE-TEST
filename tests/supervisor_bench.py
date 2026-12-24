# =============================================================================
# SYNWAVE - tests/supervisor_bench.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Drives the simulated supervisor of SYNWAVE-CONTROL from outside, through its console and its local socket.

SYNWAVE_SUPERVISOR_SIM names the built program (`synwave-supervisor-sim`, Linux only); without it the journeys that need
it are skipped. The program is a simulation: no pin and no device is touched. The limits written here are invented for
the tests and are not those of any unit.
"""
from __future__ import annotations

import json
import os
import queue
import re
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

SUPERVISOR_SIM = os.environ.get("SYNWAVE_SUPERVISOR_SIM", "")
SKIP = "SYNWAVE_SUPERVISOR_SIM is not set; the journeys with the simulated supervisor are skipped"
LIMITS = {"slow_age_ms": 2000, "fast_age_ms": 1000, "arm_timeout_ms": 5000, "arm_validity_ms": 30000,
          "recovery_clear_ms": 500, "recovery_timeout_ms": 2500}


class Supervisor:
    """One supervisor process over its own folder; `restart()` kills it, as a power cut would, and starts it again."""

    def __init__(self, folder: Path, *, socket_orders: bool = False, **limits: int):
        self.folder = folder
        self.state_dir = folder / "state"
        self.state_dir.mkdir(exist_ok=True)
        self.limits = folder / "limits.cfg"
        self.limits.write_text("".join(f"{key} = {value}\n" for key, value in {**LIMITS, **limits}.items()), encoding="utf-8")
        # A socket path has to be short, whatever the temporary folder is called.
        self._sockets = tempfile.TemporaryDirectory(prefix="syn-")
        self.socket_path = str(Path(self._sockets.name) / "s.sock")
        self.socket_orders = socket_orders
        self.process: subprocess.Popen | None = None
        self._lines: queue.Queue[str] = queue.Queue()

    def start(self) -> None:
        argv = [str(Path(SUPERVISOR_SIM).resolve()), str(self.limits), self.socket_path, str(self.state_dir)]
        if self.socket_orders:
            argv.append("--socket-arm")
        self._lines = queue.Queue()
        self.process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        output, lines = self.process.stdout, self._lines

        def read() -> None:
            for line in output:
                lines.put(line.strip())

        threading.Thread(target=read, daemon=True).start()
        self.console("state")
        # Nothing is armed without a ceiling of the output level, so the bench stores one. The figure is invented.
        # It is taken only while disarmed; after a restart with a latched fault the stored one stays.
        self.console("ceiling 0 raise")

    def kill(self) -> None:
        if self.process is not None:
            self.process.kill()
            self.process.wait(timeout=10)
            self.process.stdin.close()
            self.process = None

    def restart(self) -> None:
        self.kill()
        self.start()

    def close(self) -> None:
        self.kill()
        self._sockets.cleanup()

    def console(self, line: str) -> str:
        """One order typed at the console and the line it answers."""
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return self._lines.get(timeout=10)

    def state(self) -> str:
        return re.search(r"state=(\w+)", self.console("state")).group(1)

    def fault(self) -> str:
        found = re.search(r"fault=(\w+)", self.console("state"))
        return found.group(1) if found else ""

    def wait_state(self, wanted: str, seconds: float = 15.0) -> bool:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.state() == wanted:
                return True
            time.sleep(0.05)
        return False

    def on_air(self) -> None:
        for order, state in (("arm", "ARMED_MUTED"), ("activate", "TX_ACTIVE")):
            answer = self.console(order)
            if f"state={state}" not in answer:
                raise AssertionError(f"{order}: {answer}")

    def ask(self, request: dict) -> dict:
        """One request on the socket, one answer; a full queue of connections is tried again."""
        deadline = time.monotonic() + 20
        while True:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(10)
                    client.connect(self.socket_path)
                    client.sendall((json.dumps(request, separators=(",", ":")) + "\n").encode())
                    reply = b""
                    while not reply.endswith(b"\n"):
                        chunk = client.recv(1024)
                        if not chunk:
                            break
                        reply += chunk
                return json.loads(reply)
            except (BlockingIOError, ConnectionRefusedError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.05)

    def reading(self) -> dict:
        return self.ask({"v": 1, "type": "state.get"})
