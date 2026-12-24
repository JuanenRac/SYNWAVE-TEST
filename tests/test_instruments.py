# =============================================================================
# SYNWAVE - tests/test_instruments.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
import contextlib
import hashlib
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from synwave_sim.__main__ import main
from synwave_sim.config import ConfigError
from synwave_sim.equipment import Equipment
from synwave_sim.equipment_config import load_equipment_config
from synwave_sim.equipment_scenarios import SCENARIOS, give, run
from synwave_sim.facade import Facade, serve
from synwave_sim.instruments import vswr

CONTRACTS = Path(__file__).with_name("contracts")
DIGESTS = {
    "quantities.json": "18896acf12ea1b21f1b812da916ad54b468044268d9161021f19f28b8128839a",
    "fm-telemetry.schema.json": "59d3859a3227ec6a79e2e455799506ce8616517eecf166fdbd1ede9a5cbc667f",
    "dab-telemetry.schema.json": "8b51972b9b988916ca697401d802f2e293a88ba0cb8db59f7b8c4e059da5e596",
    "telemetry.schema.json": "6d20165bd07bc9a7bf50297f56f8bf1daa311b407069757a8b7cab67861f8c04",
}


def on_air(dab: bool = True, seed: int = 1) -> Equipment:
    equipment = Equipment(seed=seed, dab=dab)
    equipment.start()
    equipment.run(10)
    equipment.on_air()
    equipment.run(15)
    return equipment


def values(equipment: Equipment) -> dict[str, float | None]:
    """The quantities of the catalog by identifier, with the instance when there are several."""
    return {key(r): r["value"] for r in equipment.readings()["telemetry"]}


def key(reading: dict) -> str:
    return f"{reading['metric_id']}/{reading['instance']}" if "instance" in reading else reading["metric_id"]


def contract(name: str):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


def errors(value, schema, where="$"):
    """The keywords those schemas use; any other one fails, so no rule is skipped in silence."""
    unknown = set(schema) - {"$schema", "title", "description", "type", "required", "properties", "additionalProperties",
                             "enum", "const", "minLength", "minimum", "maximum", "items", "format", "if", "then"}
    if unknown:
        raise AssertionError(f"unsupported keywords: {unknown}")
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    kinds = schema.get("type")
    if kinds is not None:
        types = {"null": value is None, "integer": number and isinstance(value, int), "number": number,
                 "object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
                 "boolean": isinstance(value, bool)}
        if not any(types[kind] for kind in ([kinds] if isinstance(kinds, str) else kinds)):
            return [f"{where}: wrong type"]
    found = []
    if "const" in schema and value != schema["const"]:
        found.append(f"{where}: not the constant")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where}: {value!r} not allowed")
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        found.append(f"{where}: too short")
    if number and not schema.get("minimum", value) <= value <= schema.get("maximum", value):
        found.append(f"{where}: out of range")
    if isinstance(value, list) and "items" in schema:
        found += [e for index, item in enumerate(value) for e in errors(item, schema["items"], f"{where}[{index}]")]
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        found += [f"{where}: {k} is missing" for k in schema.get("required", []) if k not in value]
        for k, item in value.items():
            if k in properties:
                found += errors(item, properties[k], f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{where}: unknown field {k}")
    if "if" in schema and not errors(value, schema["if"], where):
        found += errors(value, schema.get("then", {}), where)
    return found


class ContractTest(unittest.TestCase):
    """The copies in tests/contracts are those of SYNWAVE-CORE, as they are."""

    def test_the_copies_were_not_edited(self):
        for name, digest in DIGESTS.items():
            data = (CONTRACTS / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)

    def check(self, equipment: Equipment, label: str) -> None:
        catalog = {q["id"]: q for q in contract("quantities.json")["quantities"]}
        readings = equipment.readings()
        seen = set()
        for reading in readings["telemetry"]:
            self.assertEqual(errors(reading, contract("telemetry.schema.json")), [], f"{label} {reading}")
            quantity = catalog[reading["metric_id"]]
            self.assertEqual(reading["unit"], quantity["unit"], reading["metric_id"])
            self.assertEqual(reading["origin"], "SIMULATED")
            dimension = quantity["instance"]
            self.assertEqual("instance" in reading, dimension is not None, reading["metric_id"])
            if dimension and "names" in dimension:
                self.assertIn(reading["instance"], dimension["names"])
            if reading["value"] is None:
                self.assertNotEqual(reading["quality"], "VALID")
            else:
                low, high = quantity["range"]["min"], quantity["range"]["max"]
                self.assertTrue(low <= reading["value"] <= high, f"{label} {reading}")
            seen.add(key(reading))
        self.assertEqual(len(seen), len(readings["telemetry"]), "a quantity is told twice")
        self.assertEqual({r["metric_id"] for r in readings["telemetry"]}, set(catalog), label)
        self.assertEqual(errors(readings["fm"], contract("fm-telemetry.schema.json")), [], label)
        dab = readings["dab"]
        if dab is not None:
            self.assertEqual(errors(dab, contract("dab-telemetry.schema.json")), [], label)
            # The rules a schema cannot say, as SYNWAVE-CORE checks them.
            self.assertEqual(sum(s["size_cu"] for s in dab["subchannels"]), dab["capacity"]["used_cu"])
            end = 0
            for part in dab["subchannels"]:
                self.assertGreaterEqual(part["start_cu"], end)
                end = part["start_cu"] + part["size_cu"]
        json.dumps(readings, allow_nan=False)

    def test_every_step_of_every_scenario_holds_the_contracts(self):
        for name, scenario in SCENARIOS.items():
            equipment = Equipment(seed=2, dab=scenario.dab)
            self.check(equipment, name)
            for step in range(1, scenario.steps + 1):
                for at, order, arguments in scenario.orders:
                    if at == step:
                        give(equipment, order, arguments)
                equipment.tick()
                if step % 5 == 0 or step == scenario.steps:
                    self.check(equipment, f"{name} step {step}")


class ReadingsTest(unittest.TestCase):
    def test_everything_is_marked_as_simulated(self):
        readings = on_air().readings()
        self.assertEqual((readings["simulated"], readings["origin"]), (True, "SIMULATED"))
        self.assertEqual((readings["fm"]["origin"], readings["dab"]["origin"]), ("SIMULATED", "SIMULATED"))
        self.assertEqual({r["origin"] for r in readings["telemetry"]}, {"SIMULATED"})

    def test_the_seed_repeats_every_reading(self):
        self.assertEqual(on_air(seed=5).readings(), on_air(seed=5).readings())
        self.assertNotEqual(on_air(seed=5).readings(), on_air(seed=6).readings())

    def test_reading_twice_gives_the_same_and_changes_nothing(self):
        equipment = on_air()
        first = equipment.readings()
        first["telemetry"].clear()
        self.assertEqual(equipment.readings(), equipment.readings())
        self.assertTrue(equipment.readings()["telemetry"])

    def test_the_figures_that_cannot_be_read_are_unavailable(self):
        readings = Equipment().readings()
        self.assertEqual(readings["fm"]["quality"], "UNAVAILABLE")
        self.assertIsNone(readings["fm"]["mpx"]["spectrum"])
        found = {key(r): r for r in readings["telemetry"]}
        for name in ("pa.vswr/1", "frequency.carrier_error/1", "fm.deviation_peak/1", "psu.dc_ok/1"):
            self.assertEqual((found[name]["value"], found[name]["quality"]), (None, "UNAVAILABLE"), name)
        equipment = on_air()
        equipment.inject("pa_sensor_lost")
        equipment.tick()
        self.assertIsNone(values(equipment)["pa.forward_power/1"])

    def test_power_consumption_and_energy(self):
        idle, busy = Equipment(), on_air()
        self.assertGreater(values(busy)["supply.total_power"], values(idle)["supply.total_power"])
        before = values(busy)["supply.energy"]
        busy.run(10)
        self.assertGreater(values(busy)["supply.energy"], before)
        self.assertEqual(values(busy)["psu.dc_ok/1"], 1.0)
        self.assertAlmostEqual(vswr(100, 4), 1.5)
        self.assertIsNone(vswr(0, 0))
        self.assertIsNone(vswr(1, 2))

    def test_fans_follow_the_temperature_and_one_failure_keeps_full_power(self):
        equipment = on_air()
        self.assertTrue(all(values(equipment)[f"fans.speed/{n}"] > 800 for n in (1, 2, 3)))
        equipment.inject("fan_failure")
        equipment.run(60)
        self.assertEqual(values(equipment)["fans.speed/1"], 0.0)
        self.assertGreater(values(equipment)["fans.speed/2"], 800)
        self.assertEqual((equipment.state, equipment.drive_percent), ("TX_ACTIVE", 100))

    def test_the_holdover_moves_the_frequency_slowly(self):
        equipment = on_air(dab=False)
        locked = values(equipment)
        self.assertEqual((locked["frequency.reference_source"], locked["frequency.reference_locked"],
                          locked["frequency.carrier/1"]), (1.0, 1.0, 98_500_000.0))
        equipment.inject("reference_lost")
        equipment.run(20)
        held = values(equipment)
        self.assertEqual((held["frequency.reference_source"], held["frequency.reference_locked"],
                          held["frequency.gnss_satellites"]), (0.0, 0.0, 0.0))
        self.assertGreater(held["frequency.holdover_age"], 1)
        self.assertGreater(held["frequency.reference_error"], locked["frequency.reference_error"])

    def test_the_fm_multiplex(self):
        fm = on_air(dab=False).readings()["fm"]
        self.assertEqual((fm["on_air"], fm["processing"]["stereo"], fm["rds"]["pi"]), (True, True, "F001"))
        self.assertLessEqual(fm["mpx"]["deviation_peak_hz"], 75_000)
        level = fm["mpx"]["spectrum"]["level_db"]
        self.assertEqual(len(level), 61)
        self.assertGreater(level[19], level[18] + 30)

    def test_the_fm_faults(self):
        for fault, check in (
                ("fm_pilot_lost", lambda fm: not fm["processing"]["stereo"] and fm["mpx"]["pilot_deviation_hz"] == 0),
                ("fm_overdeviation", lambda fm: fm["mpx"]["deviation_peak_hz"] > 75_000),
                ("rds_fault", lambda fm: fm["mpx"]["rds_deviation_hz"] == 0 and fm["rds"]["groups_per_second"] == 0)):
            equipment = on_air(dab=False)
            equipment.inject(fault)
            equipment.tick()
            self.assertTrue(check(equipment.readings()["fm"]), fault)

    def test_the_dab_ensemble_and_its_outputs(self):
        equipment = on_air()
        dab = equipment.readings()["dab"]
        self.assertEqual([(s["start_cu"], s["size_cu"], s["bitrate_kbps"]) for s in dab["subchannels"]],
                         [(0, 48, 64), (48, 48, 64)])
        self.assertEqual((dab["capacity"], dab["eti"]["crc_errors"], dab["edi"]["lost_packets"]),
                         ({"total_cu": 864, "used_cu": 96}, 0, 0))
        # 25 steps of 100 ms hold 104 frames of 24 ms.
        self.assertEqual(dab["eti"]["frames"], 104)
        for fault in ("eti_errors", "edi_loss", "tist_lost", "dab_input_lost"):
            equipment.inject(fault)
        equipment.run(5)
        dab = equipment.readings()["dab"]
        self.assertGreater(dab["eti"]["crc_errors"], 0)
        self.assertGreater(dab["fic"]["crc_errors"], 0)
        self.assertGreater(dab["edi"]["lost_packets"], 0)
        self.assertEqual(dab["tist"], {"present": False, "ticks": None, "offset_ms": None})
        self.assertEqual([s["audio"]["level_left_dbfs"] is not None for s in dab["services"]], [False, True])
        self.assertEqual(dab["errors"]["input_losses"], 1)

    def test_a_sensor_fault_is_told_as_the_server_tells_it(self):
        equipment = on_air()
        equipment.inject("sensor_fault")
        equipment.tick()
        found = {key(r): r for r in equipment.telemetry()}["pa.module_temperature/1"]
        self.assertEqual((found["quality"], found["value"]), ("SENSOR_FAULT", None))

    def test_a_lost_link_leaves_no_value_that_looks_current(self):
        equipment = on_air()
        equipment.inject("link_lost")
        equipment.run(20)
        readings = equipment.readings()
        self.assertEqual((readings["fm"]["quality"], readings["dab"]["quality"]), ("STALE", "STALE"))
        self.assertLessEqual({r["quality"] for r in readings["telemetry"]}, {"STALE", "UNAVAILABLE"})
        self.assertLessEqual({r["value"] for r in readings["telemetry"] if r["quality"] != "STALE"}, {None})

    def test_the_route_of_the_simulator(self):
        facade = Facade(on_air(), [("v", "viewer", hashlib.sha256(b"t").digest())])
        code, body = facade.handle("GET", "/api/v1/sim/readings", "Bearer t")
        self.assertEqual((code, body["data"]["simulated"]), (200, True))
        json.dumps(body, allow_nan=False)
        self.assertEqual(facade.handle("GET", "/api/v1/sim/readings")[0], 401)
        for band in ("fm", "dab"):
            code, body = facade.handle("GET", f"/api/v1/telemetry/{band}", "Bearer t")
            self.assertEqual((code, [c["origin"] for c in body["data"]["channels"]]), (200, ["SIMULATED"]), band)
        without = Facade(Equipment(dab=False), facade.users)
        self.assertEqual(without.handle("GET", "/api/v1/telemetry/dab", "Bearer t")[1]["data"], {"channels": []})

    def test_bad_figures_are_refused(self):
        for overrides in ({"fans": {"count": 0}}, {"mains": {"efficiency": 0}}, {"rails": {"fault_factor": 1.5}},
                          {"mux": {"capacity_units": 900}}, {"fm": {"audio_deviation_khz": 80.0}},
                          {"dab": {"ensemble_label": ""}}, {"dab": {"ensemble_id": 5}}):
            with self.assertRaises(ConfigError, msg=overrides):
                load_equipment_config(overrides=overrides)


class FeedTest(unittest.TestCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return main(list(argv)), out.getvalue(), err.getvalue()

    def test_one_marked_line_per_step(self):
        code, out, _ = self.call("feed", "open_load", "3", "--steps", "40")
        lines = [json.loads(line) for line in out.splitlines()]
        self.assertEqual((code, len(lines)), (0, 40))
        self.assertTrue(all(line["simulated"] and line["readings"]["simulated"] for line in lines))
        self.assertEqual(lines[-1]["state"], "FAULT_MUTED")
        self.assertEqual([e["sequence"] for line in lines for e in line["events"]],
                         [e["sequence"] for e in run("open_load", 3).equipment.events][:sum(len(l["events"]) for l in lines)])
        self.assertEqual(out, self.call("feed", "open_load", "3", "--steps", "40")[1])

    def test_the_default_is_the_equipment_on_air(self):
        code, out, _ = self.call("feed", "--steps", "20")
        self.assertEqual((code, json.loads(out.splitlines()[-1])["state"]), (0, "TX_ACTIVE"))

    def test_real_time_waits_one_period_per_step(self):
        with mock.patch("synwave_sim.__main__.time.sleep") as sleep:
            self.assertEqual(self.call("feed", "--steps", "3", "--realtime")[0], 0)
        self.assertEqual([c.args for c in sleep.call_args_list], [(0.1,)] * 3)

    def test_wrong_arguments(self):
        for argv in (("feed", "none"), ("feed", "on_air", "x"), ("feed", "--steps", "0"), ("feed", "--steps"),
                     ("serve", "f", "--scenario", "none"), ("serve", "f", "--seed", "0")):
            self.assertEqual(self.call(*argv)[0], 2, argv)

    def test_serve_plays_a_scenario_only_when_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            security = Path(folder) / "security.json"
            security.write_text(json.dumps({"tokens": [{"actor": "a", "role": "viewer", "token_sha256": "0" * 64}]}))
            for scenario, state in ((None, "STOPPED"), ("on_air", "TX_ACTIVE")):
                stop, made = threading.Event(), []
                real = Facade.tick

                def tick(facade):
                    real(facade)
                    made.append(facade.equipment)
                    if facade.equipment.step >= 20:
                        stop.set()

                with mock.patch.object(Facade, "tick", tick), contextlib.redirect_stdout(io.StringIO()):
                    serve(str(security), 0, None, stop, scenario=scenario, seed=2)
                self.assertEqual(made[-1].state, state)


if __name__ == "__main__":
    unittest.main()
