# =============================================================================
# SYNWAVE - tests/test_server_equipment.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""End to end against a built SYNWAVE-SERVER: the simulated equipment keeps the contracts that server carries (copied
from SYNWAVE-CORE), and both answer the same fault sequences alike over HTTP and MQTT.

The server has no link to any equipment, so nothing is sent from the simulator to it: the same orders go to both and
their answers are compared. SYNWAVE_SERVER_DIR names a built server; without it these tests are skipped. CI sets it to the
current main of the server. Its subsystem is simulated: nothing transmits.
"""
import json
import re
import tempfile
import threading
import time
import unittest
import uuid
from datetime import datetime
from pathlib import Path

from test_server_acceptance import SERVER_DIR, SKIP, Server

from synwave_sim.equipment import (ALARMS, SHARED_FAULTS, TRANSITIONS, TX_CONDITIONS, Equipment, mute_confirmation,
                                   rf_condition)
from synwave_sim.equipment_scenarios import SCENARIOS, run
from synwave_sim.facade import TOPICS, Facade, MqttFeed, http_server, load_tokens
from synwave_sim.mqttlite import Broker


def is_kind(value, kind):
    if kind == "null":
        return value is None
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, {"object": dict, "array": list, "string": str, "boolean": bool}[kind])


def errors(value, schema, where="$"):
    """The keywords the schemas of the contracts use; any other one fails, so no rule is skipped in silence."""
    unknown = set(schema) - {"$schema", "title", "description", "type", "required", "properties", "additionalProperties",
                             "enum", "const", "minLength", "minimum", "format", "if", "then"}
    if unknown:
        raise AssertionError(f"unsupported keywords: {unknown}")
    kinds = schema.get("type")
    if kinds is not None and not any(is_kind(value, k) for k in ([kinds] if isinstance(kinds, str) else kinds)):
        return [f"{where}: wrong type"]
    found = []
    if "const" in schema and value != schema["const"]:
        found.append(f"{where}: not the constant")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where}: {value!r} not allowed")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            found.append(f"{where}: too short")
        if schema.get("format") == "date-time" and datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None:
            found.append(f"{where}: no time zone")
    if "minimum" in schema and is_kind(value, "number") and value < schema["minimum"]:
        found.append(f"{where}: below the minimum")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        found += [f"{where}: {key} is missing" for key in schema.get("required", []) if key not in value]
        for key, item in value.items():
            if key in properties:
                found += errors(item, properties[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{where}: unknown field {key}")
    if "if" in schema and not errors(value, schema["if"], where):
        found += errors(value, schema.get("then", {}), where)
    return found


def schema(name):
    return json.loads((Path(SERVER_DIR) / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def wait(condition, seconds=15.0):
    deadline = time.monotonic() + seconds
    while True:
        value = condition()
        if value or time.monotonic() > deadline:
            return value
        time.sleep(0.1)


@unittest.skipUnless(SERVER_DIR, SKIP)
class ContractTest(unittest.TestCase):
    def check(self, value, name):
        self.assertEqual(errors(value, schema(name)), [], f"{name}: {value}")

    def test_the_names_and_rules_are_those_of_core(self):
        model = json.loads((Path(SERVER_DIR) / "schemas" / "conformance" / "model.json").read_text(encoding="utf-8"))
        self.assertEqual({k: set(v) for k, v in model["transitions"]["TransmitterState"].items()},
                         {k: set(v) for k, v in TRANSITIONS.items()})
        self.assertEqual(tuple(model["enums"]["TxCondition"]), TX_CONDITIONS)
        self.assertLessEqual({severity for severity, _ in ALARMS.values()}, set(model["enums"]["Severity"]))
        for case in model["mute_confirmation"]:
            self.assertIs(mute_confirmation(case["command_mute"], case["rf_permit"], case["rf_silent"]), case["confirmed"], case)
        for state in TRANSITIONS:
            for mute in (True, False, None):
                self.assertIn(rf_condition(state, mute), model["enums"]["RfCondition"])

    def test_everything_every_scenario_produces_matches_the_schemas(self):
        for name in SCENARIOS:
            equipment = run(name).equipment
            with self.subTest(scenario=name):
                for event in equipment.events:
                    self.check(event, "event")
                for alarm in equipment.alarms.values():
                    self.check(alarm, "alarm")
                for reading in equipment.telemetry():
                    self.check(reading, "telemetry")

    def test_the_routes_of_the_stand_in_are_routes_of_the_contract(self):
        text = (Path(SERVER_DIR) / "schemas" / "synwave-server.yaml").read_text(encoding="utf-8")
        paths = set(re.findall(r"^  (/\S+):", text, re.MULTILINE))
        for path in ("/api/health", "/api/info", "/api/v1/me", "/api/v1/system", "/api/v1/capabilities", "/api/v1/transmitter",
                     "/api/v1/telemetry", "/api/v1/alarms", "/api/v1/events", "/api/v1/alarms/{id}/acknowledge",
                     "/api/v1/maintenance/clear-fault", "/api/v1/rf/inhibit", "/api/v1/sim/faults"):
            self.assertIn(path, paths)
        topics = set(re.findall(r"address: (synwave/\S+)", (Path(SERVER_DIR) / "schemas" / "synwave-server-async.yaml")
                                .read_text(encoding="utf-8")))
        self.assertEqual(topics, set(TOPICS.values()))


@unittest.skipUnless(SERVER_DIR, SKIP)
class SideBySideTest(unittest.TestCase):
    """The server and the stand-in, started together, with the same users."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.broker = Broker()
        self.addCleanup(self.broker.close)
        self.server = Server(Path(folder.name), {
            "SYNWAVE_SIMULATOR_CONTROL": "1", "SYNWAVE_FRESHNESS_MS": "500",
            "SYNWAVE_MQTT_URL": f"mqtt://127.0.0.1:{self.broker.port}",
        })
        self.addCleanup(self.server.stop)
        self.server.start()

        self.facade = Facade(Equipment(), load_tokens(self.server.security))
        http = http_server(self.facade)
        threading.Thread(target=http.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        stop = threading.Event()

        def clock():
            while not stop.wait(0.1):
                self.facade.tick()

        ticking = threading.Thread(target=clock, daemon=True)
        ticking.start()
        self.addCleanup(ticking.join)
        self.addCleanup(stop.set)
        self.sides = {"server": self.server.url, "stand-in": f"http://127.0.0.1:{http.server_address[1]}"}

    def on(self, side, method, path, body=None, token=""):
        real = self.server.url
        self.server.url = self.sides[side]
        try:
            return self.server.call(method, path, body, token=token)
        finally:
            self.server.url = real

    def command(self, side, path, actor, action, target, parameters=None, token=""):
        body = {"command_id": str(uuid.uuid4()), "actor": actor, "action": action, "target": target,
                "timestamp_utc": datetime.now().astimezone().isoformat()}
        if parameters is not None:
            body["parameters"] = parameters
        return self.on(side, "POST", path, body, token)

    def fault(self, side, name, active=True):
        status, answer = self.command(side, "/api/v1/sim/faults", "bench", "sim.fault", "simulator",
                                      {"fault": name, "active": active}, self.server.engineer)
        self.assertEqual(status, 200, answer)

    def seen(self, side):
        view = self.on(side, "GET", "/api/v1/transmitter")[1]["data"]
        alarms = self.on(side, "GET", "/api/v1/alarms")[1]["data"]["alarms"]
        return {
            "state": view["state"], "rf_condition": view["rf_condition"], "transmit": view["transmit"],
            "health": self.on(side, "GET", "/api/v1/system")[1]["data"]["health"],
            "alarms": sorted((a["code"], a["severity"], a["latched"]) for a in alarms if a["active"]),
        }

    def alike(self, label, until=lambda picture: True):
        """Both sides reach the same picture, one that is already `until`."""
        def same():
            first, second = self.seen("server"), self.seen("stand-in")
            return first == second and until(first) and first

        picture = wait(same)
        self.assertTrue(picture, f"{label}: server {self.seen('server')} stand-in {self.seen('stand-in')}")
        return picture

    def test_the_same_shapes(self):
        for path in ("/api/v1/transmitter", "/api/v1/system", "/api/v1/me", "/api/v1/capabilities"):
            server, stand_in = (self.on(side, "GET", path)[1] for side in self.sides)
            self.assertEqual(set(server), set(stand_in), path)
            missing = set(server["data"]) - set(stand_in["data"])
            self.assertEqual(missing, set(), path)
        server, stand_in = (self.on(side, "GET", "/api/v1/transmitter")[1]["data"] for side in self.sides)
        for key in ("canonical_state", "reason"):
            self.assertEqual(server.get(key), stand_in[key], key)
        server, stand_in = (self.on(side, "GET", "/api/v1/capabilities")[1]["data"] for side in self.sides)
        for key in ("arm", "modes", "dac_module", "max_carriers", "pa", "analyzer", "pair", "input_modules"):
            self.assertEqual(server.get(key), stand_in.get(key), key)
        server, stand_in = (self.on(side, "GET", "/api/v1/telemetry")[1]["data"]["readings"] for side in self.sides)
        self.assertLessEqual({r["metric_id"] for r in server}, {r["metric_id"] for r in stand_in})
        for reading in server + stand_in:
            self.assertEqual(errors(reading, schema("telemetry")), [])

    def test_the_faults_both_have_give_the_same_alarms(self):
        self.assertEqual(self.alike("at rest")["alarms"], [])
        faults = (("sensor_fault", "SIM_SENSOR_FAULT"), ("link_lost", "TELEMETRY_STALE"), ("critical_fault", "SIM_CRITICAL_FAULT"))
        for name, code in faults:
            def raised(picture, code=code):
                return any(alarm[0] == code for alarm in picture["alarms"])

            for side in self.sides:
                self.fault(side, name)
            self.alike(name, raised)
            for side in self.sides:
                self.fault(side, name, False)
            # a latched alarm stays after its cause is gone
            latched = ALARMS[code][1]
            self.alike(f"{name} gone", lambda picture: picture["health"] == "ONLINE" and raised(picture) is latched)
        # The latched one stays until a person clears it, on both sides.
        for side in self.sides:
            alarm = next(a for a in self.on(side, "GET", "/api/v1/alarms")[1]["data"]["alarms"]
                         if a["code"] == "SIM_CRITICAL_FAULT" and a["active"])
            status, answer = self.command(side, "/api/v1/maintenance/clear-fault", "root", "fault.clear", alarm["alarm_id"],
                                          {"alarm_id": alarm["alarm_id"]})
            self.assertEqual(status, 200, answer)
        self.assertEqual(self.alike("cleared")["state"], "STOPPED")

    def test_the_mute_alarms_are_the_same(self):
        self.assertIn("mute_lost", SHARED_FAULTS)
        for side in self.sides:
            self.fault(side, "mute_lost")
            status, answer = self.command(side, "/api/v1/rf/inhibit", "root", "rf.inhibit", "rf")
            self.assertEqual(status, 202, answer)
        picture = self.alike("mismatch", lambda p: ("RF_MUTE_FEEDBACK_MISMATCH", "CRITICAL", True) in p["alarms"])
        self.assertEqual(picture["state"], "FAULT_MUTED")

    def test_the_loss_of_the_reference_is_told_the_same_way(self):
        for side in self.sides:
            self.fault(side, "reference_lost")
            view = self.on(side, "GET", "/api/v1/transmitter")[1]["data"]
            self.assertEqual(view["reference"]["source"], "NONE", side)
            self.assertIsNotNone(view["reference"]["lost_at"], side)
        self.assertEqual(self.alike("reference")["alarms"], [])

    def test_the_messages_of_both_have_the_same_shape(self):
        stand_in = Broker()
        self.addCleanup(stand_in.close)
        feed = MqttFeed(self.facade, "127.0.0.1", stand_in.port)
        self.addCleanup(feed.close)
        for side in self.sides:
            self.fault(side, "critical_fault")
        self.assertTrue(wait(lambda: all(self.broker.on(topic) for topic in TOPICS.values())), "the server did not publish")
        feed.publish()
        self.assertTrue(wait(lambda: all(stand_in.on(topic) for topic in TOPICS.values())), "the stand-in did not publish")
        for name, topic in TOPICS.items():
            server, ours = self.broker.on(topic)[-1], stand_in.on(topic)[-1]
            self.assertEqual((server.qos, server.retain), (ours.qos, ours.retain), name)
            first, second = json.loads(server.payload), json.loads(ours.payload)
            if name == "events":
                for message in (first, second):
                    self.assertEqual(errors(message, schema("event")), [])
                continue
            self.assertEqual(set(first), set(second), name)
            for message in (first, second):
                for alarm in message.get("alarms", []):
                    self.assertEqual(errors(alarm, schema("alarm")), [])
                for reading in message.get("readings", []):
                    self.assertEqual(errors(reading, schema("telemetry")), [])


if __name__ == "__main__":
    unittest.main()
