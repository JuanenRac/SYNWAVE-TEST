# =============================================================================
# SYNWAVE - tests/test_facade.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The simulated equipment over HTTP and MQTT, on this computer: roles, commands, refusals and publications."""
import hashlib
import json
import tempfile
import threading
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from synwave_sim.equipment import Equipment
from synwave_sim.facade import TOPICS, Facade, MqttFeed, http_server, load_tokens, serve
from synwave_sim.mqttlite import Broker, Publisher

TOKENS = {role: f"example-token-of-{role}" for role in ("viewer", "operator", "engineer", "administrator", "auditor")}


def security_file(folder):
    path = Path(folder) / "security.json"
    path.write_text(json.dumps({"tokens": [{"actor": role, "role": role, "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
                                           for role, token in TOKENS.items()]}), encoding="utf-8")
    return path


def command(role, action, target, parameters=None, **changes):
    body = {"command_id": str(uuid.uuid4()), "actor": role, "action": action, "target": target,
            "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    if parameters is not None:
        body["parameters"] = parameters
    return {**body, **changes}


class FacadeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.security = security_file(folder.name)
        self.facade = Facade(Equipment(), load_tokens(self.security))

    def call(self, method, path, body=None, role="administrator"):
        token = None if role is None else "Bearer " + TOKENS[role]
        return self.facade.handle(method, path, token, body)

    def fault(self, name, active=True):
        return self.call("POST", "/api/v1/sim/faults",
                         command("engineer", "sim.fault", "simulator", {"fault": name, "active": active}), "engineer")

    def test_public_routes_and_the_token(self):
        self.assertEqual(self.call("GET", "/api/health", role=None)[1]["transmit"], "inhibited")
        self.assertEqual(self.call("GET", "/api/info", role=None)[0], 200)
        self.assertEqual(self.call("GET", "/api/v1/system", role=None)[0], 401)
        self.assertEqual(self.facade.handle("GET", "/api/v1/system", "Bearer wrong")[0], 401)

    def test_every_reading_route(self):
        for name in ("me", "system", "capabilities", "transmitter", "telemetry", "alarms", "events", "sim/equipment"):
            status, body = self.call("GET", f"/api/v1/{name}", role="viewer")
            self.assertEqual((status, body["status"]), (200, "ok"), name)
        self.assertEqual(self.call("GET", "/api/v1/none")[0], 404)
        boot = self.facade.equipment.boot_id
        self.fault("rds_fault")
        self.fault("interlock_open")
        events = self.call("GET", f"/api/v1/events?boot_id={boot}&sequence=0")[1]["data"]
        self.assertEqual((events["snapshot_required"], events["events"][-1]["event_type"]), (False, "FAULT_RAISED"))

    def test_no_route_arms_or_transmits(self):
        for path in ("/api/v1/rf/enable", "/api/v1/transmitter/start", "/api/v1/transmitter/on-air"):
            self.assertEqual(self.call("POST", path, command("administrator", "x", "rf"))[0], 404)
        for fault in ("on_air", "start"):
            self.assertEqual(self.fault(fault)[0], 400)
        self.assertEqual(self.facade.equipment.state, "STOPPED")

    def test_roles_and_commands_are_checked(self):
        status, body = self.call("POST", "/api/v1/sim/faults", command("viewer", "sim.fault", "simulator"), "viewer")
        self.assertEqual((status, body["error"]["code"]), (403, "PERMISSION_DENIED"))
        inhibit = "/api/v1/rf/inhibit"
        for body, code in (
            (None, "INVALID_SCHEMA"), (command("administrator", "rf.inhibit", "rf", surprise=1), "INVALID_SCHEMA"),
            (command("engineer", "rf.inhibit", "rf"), "PERMISSION_DENIED"), (command("administrator", "rf.other", "rf"), "INVALID_SCHEMA"),
        ):
            self.assertEqual(self.call("POST", inhibit, body)[1]["error"]["code"], code)
        for stamp, code in (("2000-01-01T00:00:00Z", "STALE_COMMAND"), ("yesterday", "INVALID_SCHEMA")):
            body = command("engineer", "sim.fault", "simulator", {"fault": "rds_fault", "active": True}, timestamp_utc=stamp)
            self.assertEqual(self.call("POST", "/api/v1/sim/faults", body, "engineer")[1]["error"]["code"], code)

    def test_the_auditor_is_told_who_it_is_and_reads_no_status(self):
        status, body = self.call("GET", "/api/v1/me", role="auditor")
        self.assertEqual((status, body["data"]["permissions"]), (200, ["audit"]))
        for name in ("system", "transmitter", "telemetry", "alarms"):
            self.assertEqual(self.call("GET", f"/api/v1/{name}", role="auditor")[0], 403, name)
        self.assertEqual(self.call("GET", "/api/v1/audit/verify", role="engineer")[0], 403)
        self.assertEqual(self.call("GET", "/api/v1/audit/verify", role="auditor")[0], 404)

    def test_a_mute_is_requested_and_a_repeat_changes_nothing(self):
        body = command("operator", "rf.inhibit", "rf")
        first = self.call("POST", "/api/v1/rf/inhibit", body, "operator")
        self.assertEqual((first[0], first[1]["data"]["resource"]["mute_request"]["status"]), (202, "REQUESTED"))
        self.assertEqual(self.call("POST", "/api/v1/rf/inhibit", body, "operator"), first)
        other = {**body, "reason": "another content"}
        self.assertEqual(self.call("POST", "/api/v1/rf/inhibit", other, "operator")[1]["error"]["code"], "ID_CONFLICT")

    def test_acknowledge_and_clear(self):
        self.fault("critical_fault")
        alarm = self.call("GET", "/api/v1/alarms")[1]["data"]["alarms"][0]["alarm_id"]
        path = f"/api/v1/alarms/{alarm}/acknowledge"
        answer = self.call("POST", path, command("operator", "alarm.acknowledge", alarm), "operator")
        self.assertEqual((answer[0], answer[1]["data"]["resource"]["acknowledged_by"]), (200, "operator"))
        clear = "/api/v1/maintenance/clear-fault"
        body = command("administrator", "fault.clear", alarm, {"alarm_id": alarm})
        self.assertEqual(self.call("POST", clear, body)[0], 423)
        self.fault("critical_fault", False)
        body = command("administrator", "fault.clear", alarm, {"alarm_id": alarm})
        self.assertEqual(self.call("POST", clear, body)[0], 200)
        self.assertEqual(self.facade.equipment.state, "STOPPED")

    def test_a_security_file_that_is_not_understood(self):
        path = self.security
        for text in ("{", "{}", '{"tokens": []}', '{"tokens": [{"actor": "a", "role": "root", "token_sha256": "00"}]}'):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_tokens(path)


class NetworkTest(unittest.TestCase):
    def test_over_http(self):
        with tempfile.TemporaryDirectory() as folder:
            facade = Facade(Equipment(), load_tokens(security_file(folder)))
        server = http_server(facade)
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_address[1]}"
        headers = {"Authorization": "Bearer " + TOKENS["operator"]}
        body = json.dumps(command("operator", "rf.inhibit", "rf")).encode()
        with urlopen(Request(url + "/api/v1/rf/inhibit", data=body, headers=headers), timeout=10) as answer:
            self.assertEqual(answer.status, 202)
        for data, expected in ((b"{", 400), (b"x" * 20000, 413)):
            with self.assertRaises((HTTPError, OSError)) as refused:
                urlopen(Request(url + "/api/v1/rf/inhibit", data=data, headers=headers), timeout=10)
            if isinstance(refused.exception, HTTPError):
                self.assertEqual(refused.exception.code, expected)
                refused.exception.close()

    def test_the_feed_publishes_on_the_four_topics(self):
        broker = Broker()
        self.addCleanup(broker.close)
        with tempfile.TemporaryDirectory() as folder:
            facade = Facade(Equipment(), load_tokens(security_file(folder)))
        feed = MqttFeed(facade, "127.0.0.1", broker.port)
        facade.equipment.inject("interlock_open")
        facade.tick()
        feed.publish()
        feed.close()
        self.assertEqual([m.retain for m in broker.on(TOPICS["status"])], [True, True])
        self.assertEqual(json.loads(broker.on(TOPICS["status"])[-1].payload)["status"], "offline")
        # Every status says which version of the MQTT contract it follows, as the server does.
        self.assertEqual([json.loads(m.payload)["contract"] for m in broker.on(TOPICS["status"])], ["1.0", "1.0"])
        self.assertEqual(json.loads(broker.on(TOPICS["events"])[0].payload)["event_type"], "FAULT_RAISED")
        self.assertEqual(broker.on(TOPICS["telemetry"])[0].qos, 0)
        self.assertEqual(json.loads(broker.on(TOPICS["alarms"])[0].payload)["alarms"][0]["code"], "INTERLOCK_OPEN")

    def test_a_long_publication_and_a_retained_one(self):
        broker = Broker()
        self.addCleanup(broker.close)
        client = Publisher("127.0.0.1", broker.port, "test")
        client.publish("a/b", b"x" * 70000, qos=1, retain=True)
        client.close()
        self.assertEqual((len(broker.on("a/b")[0].payload), broker.on("a/b")[0].retain), (70000, True))

    def test_serve_runs_until_told_to_stop(self):
        broker = Broker()
        self.addCleanup(broker.close)
        stop = threading.Event()
        with tempfile.TemporaryDirectory() as folder:
            thread = threading.Thread(target=serve, args=(str(security_file(folder)), 0, ("127.0.0.1", broker.port), stop))
            thread.start()
            deadline = time.monotonic() + 10
            while len(broker.on(TOPICS["telemetry"])) < 3 and time.monotonic() < deadline:
                time.sleep(0.05)
            stop.set()
            thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertGreaterEqual(len(broker.on(TOPICS["telemetry"])), 3)


if __name__ == "__main__":
    unittest.main()
