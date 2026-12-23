# =============================================================================
# SYNWAVE - tests/test_server_acceptance.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Black-box acceptance of the accounts, the audit, the backups, the updates and the mute state of SYNWAVE-SERVER, over
HTTP only: who may call what, what is off by default, what survives a restart and what is never written down.

SYNWAVE_SERVER_DIR names a built server (`npm ci && npm run build`); without it these tests are skipped with a message
that says so. CI sets it to the current main of the server. Its subsystem is simulated: nothing transmits.
"""
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SERVER_DIR = os.environ.get("SYNWAVE_SERVER_DIR", "")
SKIP = "SYNWAVE_SERVER_DIR is not set; the acceptance tests of the server are skipped"
OTHER_ROLES = ("viewer", "operator", "engineer", "service", "auditor")
ADMIN_ROUTES = (
    ("GET", "/api/admin/users", None),
    ("POST", "/api/admin/users", {"name": "x", "role": "administrator", "password": "0123456789abcdef"}),
    ("POST", "/api/admin/users/x", {"role": "administrator"}),
    ("POST", "/api/admin/users/x/delete", {"confirm": True}),
    ("POST", "/api/admin/backup", {"passphrase": "0123456789abcdef"}),
    ("POST", "/api/admin/backup/restore", {"passphrase": "0123456789abcdef", "backup": {}, "confirm": True}),
    ("GET", "/api/admin/update", None),
    ("POST", "/api/admin/update/github", {"component": "server"}),
    ("POST", "/api/admin/update/upload", {}),
    ("POST", "/api/admin/update/install", {"plan_id": "x", "confirm": True}),
    ("POST", "/api/admin/update/rollback", {"component": "server", "confirm": True}),
    ("POST", "/api/admin/update/cancel", {}),
)
# The technician reaches the updates, and nothing else of the machine.
SERVICE_ROUTES = "/api/admin/update"


class Server:
    """One server process over a data folder; `restart()` stops it and starts another on the same folder."""

    def __init__(self, folder: Path, settings: dict[str, str] | None = None):
        self.folder = folder
        self.settings = settings or {}
        self.admin = secrets.token_urlsafe(32)
        self.engineer = secrets.token_urlsafe(32)
        self.security = folder / "security.json"
        self.security.write_text(json.dumps({"tokens": [{"actor": "root", "role": "administrator",
                                                         "token_sha256": hashlib.sha256(self.admin.encode()).hexdigest()},
                                                        {"actor": "bench", "role": "engineer",
                                                         "token_sha256": hashlib.sha256(self.engineer.encode()).hexdigest()}]}),
                                 encoding="utf-8")
        self.process = None
        self.url = ""

    def start(self):
        server = Path(SERVER_DIR).resolve()
        if not (server / "dist" / "server.mjs").is_file():
            raise AssertionError("SYNWAVE_SERVER_DIR holds no built server (dist/server.mjs)")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = {key: value for key, value in os.environ.items() if not key.startswith("SYNWAVE_")}
        env.update(SYNWAVE_PORT=str(port), SYNWAVE_DATA_DIR=str(self.folder / "data"),
                   SYNWAVE_SECURITY_FILE=str(self.security), SYNWAVE_SAMPLE_PERIOD_MS="100", **self.settings)
        self.process = subprocess.Popen([shutil.which("node"), "dist/server.mjs"], cwd=server, env=env, stdout=subprocess.DEVNULL)
        self.url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 20
        while True:
            try:
                self.call("GET", "/api/health", token=None)
                return
            except (URLError, OSError):
                if time.monotonic() > deadline or self.process.poll() is not None:
                    raise AssertionError("the server did not start") from None
                time.sleep(0.1)

    def stop(self):
        if self.process is not None:
            self.process.terminate()
            self.process.wait(timeout=10)
            self.process = None

    def restart(self):
        self.stop()
        self.start()

    def call(self, method, path, body=None, token=""):
        """(status, JSON body). The token is the one of the administrator unless another, or None, is given."""
        headers = {"Content-Type": "application/json"}
        token = self.admin if token == "" else token
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = None if body is None else json.dumps(body).encode()
        try:
            with urlopen(Request(self.url + path, data=data, headers=headers, method=method), timeout=20) as response:
                return response.status, json.load(response)
        except HTTPError as refusal:
            with refusal:
                return refusal.code, json.load(refusal)


@unittest.skipUnless(SERVER_DIR, SKIP)
class AcceptanceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = Server(Path(folder.name))
        self.addCleanup(self.server.stop)
        self.server.start()

    def user(self, role):
        name, password = f"u-{role}", secrets.token_urlsafe(16)
        status, _ = self.server.call("POST", "/api/admin/users", {"name": name, "role": role, "password": password})
        self.assertEqual(status, 200)
        return name, password

    def login(self, name, password):
        return self.server.call("POST", "/api/auth/login", {"user": name, "password": password}, token=None)

    def test_who_reaches_the_routes_of_the_machine(self):
        for method, path, body in ADMIN_ROUTES:
            status, _ = self.server.call(method, path, body, token=None)
            self.assertEqual(status, 401, path)
        for role in OTHER_ROLES:
            token = self.login(*self.user(role))[1]["data"]["token"]
            for method, path, body in ADMIN_ROUTES:
                if role == "service" and path.startswith(SERVICE_ROUTES):
                    continue
                status, answer = self.server.call(method, path, body, token=token)
                self.assertEqual((status, answer["error"]["code"]), (403, "PERMISSION_DENIED"), f"{role} {path}")

    def test_updates_are_off_until_switched_on(self):
        status, answer = self.server.call("GET", "/api/admin/update")
        self.assertEqual(status, 200)
        self.assertFalse(answer["data"]["upload"] or answer["data"]["github"])
        status, answer = self.server.call("POST", "/api/admin/update/github", {"component": "server"})
        self.assertEqual(answer["error"]["details"]["reason"], "disabled")

    def test_guessing_a_password_is_held_back(self):
        name, password = self.user("viewer")
        for _ in range(10):
            self.assertEqual(self.login(name, password + "x")[0], 401)
        status, answer = self.login(name, password)
        self.assertEqual((status, answer["error"]["details"]["reason"]), (429, "too_many_attempts"))
        # Somebody who is already in is not held back by it.
        self.assertEqual(self.server.call("GET", "/api/admin/users")[0], 200)

    def test_users_and_the_audit_survive_a_restart_and_no_password_is_kept(self):
        name, password = self.user("operator")
        session = self.login(name, password)[1]["data"]["token"]
        self.server.restart()
        self.assertEqual(self.server.call("GET", "/api/auth/account", token=session)[0], 401)
        self.assertEqual(self.login(name, password)[0], 200)
        entries = self.server.call("GET", "/api/v1/audit/events")[1]["data"]["entries"]
        self.assertIn("user.create", [entry["action"] for entry in entries])
        check = self.server.call("GET", "/api/v1/audit/verify")[1]["data"]
        self.assertEqual((check["intact"], check["broken_at"]), (True, None), check)
        for path in (self.server.folder / "data").rglob("*"):
            if path.is_file():
                self.assertNotIn(password.encode(), path.read_bytes(), path.name)
        self.assertNotIn(password, json.dumps(entries))

    def test_a_mute_is_only_claimed_when_confirmed_and_a_restart_never_unmutes(self):
        command = {"command_id": str(uuid.uuid4()), "actor": "root", "target": "rf", "action": "rf.inhibit",
                   "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        status, answer = self.server.call("POST", "/api/v1/rf/inhibit", command)
        self.assertEqual(status, 202)
        self.assertEqual(answer["data"]["resource"]["mute_request"]["status"], "REQUESTED")
        deadline = time.monotonic() + 10
        while True:
            view = self.server.call("GET", "/api/v1/transmitter")[1]["data"]
            if view["mute_request"]["status"] == "CONFIRMED" or time.monotonic() > deadline:
                break
            time.sleep(0.2)
        self.assertEqual(view["mute_request"]["status"], "CONFIRMED")
        self.assertEqual(set(view["mute_feedback"]), {"command_mute", "rf_permit", "rf_silent"})
        self.server.restart()
        view = self.server.call("GET", "/api/v1/transmitter")[1]["data"]
        self.assertIn("mute_request", view)
        self.assertEqual(view["transmit"], "inhibited")


@unittest.skipUnless(SERVER_DIR, SKIP)
class ReferenceTest(unittest.TestCase):
    """Loss of the external time reference, with simulator control on and invented durations."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        timing = Path(folder.name) / "timing.json"
        timing.write_text(json.dumps({"holdover_fm_s": 600, "holdover_dab_s": 1}), encoding="utf-8")
        self.server = Server(Path(folder.name), {"SYNWAVE_SIMULATOR_CONTROL": "1", "SYNWAVE_TIMING_FILE": str(timing)})
        self.addCleanup(self.server.stop)
        self.server.start()
        if "reference" not in self.view():
            self.skipTest("this server does not report the time reference yet")

    def view(self):
        return self.server.call("GET", "/api/v1/transmitter")[1]["data"]

    def fault(self, name, active=True):
        command = {"command_id": str(uuid.uuid4()), "actor": "bench", "target": "simulator", "action": "sim.fault",
                   "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "parameters": {"fault": name, "active": active}}
        status, _ = self.server.call("POST", "/api/v1/sim/faults", command, token=self.server.engineer)
        self.assertEqual(status, 200)

    def test_the_time_without_a_reference_runs_out_and_ends_with_it(self):
        self.assertEqual(self.view()["reference"]["source"], "GNSS")
        self.assertIsNone(self.view()["reference"]["lost_at"])
        self.fault("reference_lost")
        first = self.view()["reference"]
        time.sleep(1.2)
        later = self.view()["reference"]
        self.assertEqual((later["source"], later["lost_at"]), ("NONE", first["lost_at"]))
        self.assertLess(later["remaining_s"]["fm"], first["remaining_s"]["fm"])
        self.assertEqual(later["remaining_s"]["dab"], 0)
        self.assertEqual(self.view()["transmit"], "inhibited")
        self.fault("reference_lost", False)
        self.assertEqual(self.view()["reference"]["remaining_s"], {"fm": None, "dab": None})


if __name__ == "__main__":
    unittest.main()
