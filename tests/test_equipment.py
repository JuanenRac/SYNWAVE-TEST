# =============================================================================
# SYNWAVE - tests/test_equipment.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The simulated equipment: orders, protections, audio, multiplex, RDS, reference, scenarios and safety rules."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from synwave_sim.__main__ import main
from synwave_sim.config import ConfigError
from synwave_sim.equipment import ALARMS, FAULTS, Equipment, Refused, mute_confirmation, rf_condition
from synwave_sim.equipment_config import DEFAULT_PATH, load_equipment_config
from synwave_sim.equipment_scenarios import SCENARIOS, random_scenario, run, sweep


def codes(equipment, *, active=True):
    return {a["code"] for a in equipment.alarms.values() if a["active"] or not active}


def alarm_id(equipment, code):
    return next(a["alarm_id"] for a in equipment.alarms.values() if a["code"] == code and a["active"])


def on_air(**kwargs):
    equipment = Equipment(**kwargs)
    equipment.start()
    equipment.run(10)
    equipment.on_air()
    equipment.run(10)
    return equipment


class OrderTest(unittest.TestCase):
    def test_nothing_transmits_without_the_two_explicit_orders(self):
        equipment = Equipment()
        equipment.run(100)
        self.assertEqual((equipment.state, equipment.radiating(), equipment.stages["pa"]), ("STOPPED", False, False))
        with self.assertRaises(Refused):
            equipment.on_air()
        equipment.start()
        equipment.run(100)
        self.assertEqual((equipment.state, equipment.radiating()), ("READY_MUTED", False))
        self.assertEqual(equipment.blockers(), ["TX_REQUEST"])
        self.assertEqual(equipment.transmitter_view()["rf_condition"], "MUTED")

    def test_a_missing_signal_holds_the_start_and_not_an_emission(self):
        for faults in (("audio_main_silence", "audio_backup_silence"), ("dab_input_lost",)):
            equipment = Equipment()
            equipment.start()
            equipment.run(100)
            for fault in faults:
                equipment.inject(fault)
            equipment.run(20)
            self.assertIn("SIGNAL_READY", equipment.blockers(requesting=True), faults)
            with self.assertRaises(Refused):
                equipment.on_air()
        equipment = on_air()
        equipment.inject("dab_input_lost")
        equipment.run(20)
        self.assertNotIn("SIGNAL_READY", equipment.blockers())
        self.assertTrue(equipment.radiating())

    def test_the_state_to_show_never_calls_a_prepared_unit_disarmed(self):
        def shown(equipment):
            view = equipment.transmitter_view()
            return view["canonical_state"], view["reason"]

        equipment = Equipment()
        equipment.run(5)
        self.assertEqual(shown(equipment), ("DISARMED_READY", "NO_CONFIG"))
        equipment.start()
        equipment.run(100)
        self.assertEqual(shown(equipment), ("ARMED_MUTED", None))
        equipment.on_air()
        self.assertEqual(shown(equipment), ("TX_ACTIVE", None))
        equipment = Equipment()
        equipment.inject("link_lost")
        equipment.run(20)
        self.assertEqual(shown(equipment), ("DISCOVERY", None))

    def test_on_air_radiates_and_stop_takes_it_off(self):
        equipment = on_air()
        self.assertTrue(equipment.radiating())
        self.assertEqual((equipment.drive_percent, equipment.transmitter_view()["rf_condition"]), (100, "ACTIVE"))
        self.assertEqual(equipment.transmitter_view()["transmit"], "inhibited")
        equipment.stop()
        self.assertFalse(equipment.radiating())
        equipment.run(2)
        self.assertEqual((equipment.state, any(equipment.stages.values())), ("STOPPED", False))

    def test_orders_in_the_wrong_state_are_refused(self):
        equipment = on_air()
        with self.assertRaises(Refused):
            equipment.start()
        with self.assertRaises(Refused):
            equipment.inject("nonsense")
        with self.assertRaises(Refused):
            equipment.acknowledge("none", "someone")
        for fault in ("interlock_open", "link_lost"):
            stopped = Equipment()
            stopped.inject(fault)
            with self.assertRaises(Refused):
                stopped.start()

    def test_an_interrupted_emission_does_not_come_back_by_itself(self):
        for fault in ("interlock_open", "link_lost", "pa_sensor_lost"):
            equipment = on_air()
            equipment.inject(fault)
            equipment.run(6 if fault == "link_lost" else 1)
            self.assertFalse(equipment.radiating(), fault)
            equipment.inject(fault, False)
            equipment.run(30)
            self.assertFalse(equipment.radiating(), fault)


class ProtectionTest(unittest.TestCase):
    CASES = {
        "open_load": "PA_REFLECTED_POWER", "forward_overpower": "PA_FORWARD_POWER", "cooling_failure": "PA_OVER_TEMPERATURE",
        "supply_undervoltage": "SUPPLY_VOLTAGE", "supply_overvoltage": "SUPPLY_VOLTAGE", "supply_overcurrent": "SUPPLY_CURRENT",
        "pa_sensor_impossible": "PA_SENSOR", "critical_fault": "SIM_CRITICAL_FAULT",
    }

    def test_each_protection_trips_latches_and_needs_a_person(self):
        for fault, code in self.CASES.items():
            with self.subTest(fault=fault):
                equipment = on_air()
                equipment.inject(fault)
                equipment.run(40)
                self.assertIn(code, codes(equipment))
                self.assertEqual((equipment.state, equipment.radiating()), ("FAULT_MUTED", False))
                self.assertFalse(any(equipment.stages.values()))
                equipment.inject(fault, False)
                equipment.run(40)
                self.assertIn(code, codes(equipment), "a latched alarm stays")
                with self.assertRaises(Refused):
                    equipment.start()
                equipment.clear_fault(alarm_id(equipment, code))
                equipment.run(5)
                self.assertEqual((equipment.state, equipment.radiating()), ("STOPPED", False))

    def test_a_fault_is_not_cleared_while_its_cause_is_there(self):
        equipment = on_air()
        equipment.inject("supply_overvoltage")
        equipment.run(5)
        with self.assertRaises(Refused):
            equipment.clear_fault(alarm_id(equipment, "SUPPLY_VOLTAGE"))

    def test_poor_antenna_folds_back_and_recovers(self):
        equipment = on_air()
        equipment.inject("high_vswr")
        equipment.run(10)
        self.assertEqual(equipment.drive_percent, equipment.config["pa"]["foldback_min_percent"] + 20)
        self.assertLess(equipment.drive_percent, 100)
        equipment.inject("high_vswr", False)
        equipment.run(10)
        self.assertEqual((equipment.drive_percent, codes(equipment)), (100, set()))

    def test_the_rail_that_does_not_come_up_starts_no_stage(self):
        equipment = Equipment()
        equipment.inject("supply_no_start")
        equipment.start()
        equipment.run(20)
        self.assertFalse(any(equipment.stages.values()))
        self.assertIn("SUPPLY_VOLTAGE", codes(equipment))


class ProgrammeTest(unittest.TestCase):
    def test_silence_switches_the_input_and_returns(self):
        equipment = on_air()
        equipment.inject("audio_main_silence")
        equipment.run(6)
        self.assertEqual((equipment.audio["active"], "AUDIO_SILENCE" in codes(equipment)), ("backup", True))
        equipment.inject("audio_main_silence", False)
        equipment.run(10)
        self.assertEqual((equipment.audio["active"], codes(equipment)), ("main", set()))

    def test_the_multiplex_keeps_its_capacity(self):
        equipment = Equipment()
        equipment.add_service("big", 768)
        with self.assertRaises(Refused):
            equipment.add_service("more", 1)
        for bad in ("", "big"):
            with self.assertRaises(Refused):
                equipment.add_service(bad, 1)
        equipment.remove_service("big")
        with self.assertRaises(Refused):
            equipment.remove_service("big")
        equipment.inject("dab_input_lost")
        equipment.tick()
        self.assertEqual([s["input"] for s in equipment.status()["multiplex"]["services"]], ["LOST", "PRESENT"])
        self.assertIn("DAB_INPUT_LOST", codes(equipment))

    def test_the_last_service_stays_on_air(self):
        equipment = on_air()
        equipment.remove_service("service-1")
        with self.assertRaises(Refused):
            equipment.remove_service("service-2")

    def test_rds_is_checked(self):
        equipment = Equipment()
        equipment.set_rds(pi="ABCD", ps="TEST", rt="x" * 64, enabled=True)
        for bad in ({"pi": "xyz1"}, {"ps": "123456789"}, {"rt": "x" * 65}):
            with self.assertRaises(Refused):
                equipment.set_rds(**bad)
        equipment.inject("rds_fault")
        equipment.tick()
        self.assertFalse(equipment.status()["rds"]["injecting"])
        self.assertIn("RDS_FAULT", codes(equipment))


class ReferenceTest(unittest.TestCase):
    def test_dab_needs_the_reference_and_fm_does_not(self):
        for dab, expected in ((True, False), (False, True)):
            equipment = Equipment(dab=dab)
            equipment.start()
            equipment.run(10)
            equipment.inject("reference_lost")
            equipment.tick()
            self.assertEqual("REFERENCE_OK" not in equipment.blockers(requesting=True), expected)

    def test_the_holdover_ends_and_only_fm_can_be_renewed(self):
        for dab in (True, False):
            equipment = on_air(dab=dab)
            equipment.inject("reference_lost")
            equipment.run(40)
            self.assertIn("CLOCK_HOLDOVER_LIMIT", codes(equipment))
            self.assertEqual(equipment.transmitter_view()["reference"]["remaining_s"]["dab"], 0)
            target = alarm_id(equipment, "CLOCK_HOLDOVER_LIMIT")
            if dab:
                with self.assertRaises(Refused):
                    equipment.clear_fault(target)
            else:
                equipment.clear_fault(target)
                equipment.tick()
                self.assertGreater(equipment.holdover_remaining_s(dab=False), 0)
                self.assertFalse(equipment.radiating())


class MuteTest(unittest.TestCase):
    def test_a_mute_is_confirmed_only_by_later_readings(self):
        equipment = on_air()
        equipment.inhibit()
        self.assertEqual(equipment.transmitter_view()["mute_request"]["status"], "REQUESTED")
        equipment.run(2)
        self.assertEqual(equipment.transmitter_view()["mute_request"]["status"], "CONFIRMED")

    def test_contradicting_and_missing_readings_raise_their_own_alarm(self):
        for fault, code in (("mute_lost", "RF_MUTE_FEEDBACK_MISMATCH"), ("rf_permit_stuck", "RF_MUTE_FEEDBACK_MISMATCH"),
                            ("link_lost", "RF_MUTE_UNCONFIRMED")):
            equipment = on_air()
            equipment.inject(fault)
            equipment.inhibit()
            equipment.run(15)
            self.assertIn(code, codes(equipment), fault)
            self.assertEqual(equipment.state, "FAULT_MUTED")

    def test_the_rules_of_the_readings(self):
        self.assertIsNone(mute_confirmation(True, None, True))
        self.assertFalse(mute_confirmation(True, True, True))
        self.assertEqual(rf_condition("STOPPED", None), "UNKNOWN")
        self.assertEqual(rf_condition("TX_ACTIVE", True), "UNKNOWN")
        self.assertEqual(rf_condition("FAULT_MUTED", True), "FAULT-MUTED")


class LoadSheddingTest(unittest.TestCase):
    def test_loads_go_off_in_order_and_come_back_without_touching_the_rf(self):
        equipment = Equipment()
        equipment.start()
        equipment.run(10)
        equipment.on_air()
        seen = []
        equipment.inject("input_sag")
        for step in range(100):
            if step == 30:
                equipment.inject("input_sag", False)
            equipment.tick()
            level = next(r["value"] for r in equipment.telemetry() if r["metric_id"] == "supply.load_shed")
            self.assertEqual(level, equipment.shed_level)
            self.assertEqual("PWR_LOAD_SHED" in codes(equipment), level > 0)
            self.assertTrue(equipment.radiating())
            if not seen or seen[-1] != level:
                seen.append(level)
        self.assertEqual(seen, [0, 1, 2, 1, 0])


class ScenarioTest(unittest.TestCase):
    def test_every_scenario_raises_what_it_says_and_holds_the_rules(self):
        for name, scenario in SCENARIOS.items():
            with self.subTest(scenario=name):
                result = run(name)
                self.assertEqual(result.violations, [])
                self.assertLessEqual(set(scenario.alarms), codes(result.equipment, active=False))
                if not scenario.alarms:
                    self.assertEqual(codes(result.equipment, active=False), set())
                self.assertTrue(any(line["radiating"] for line in result.trace) or name == "supply_no_start")

    def test_every_alarm_and_fault_is_reached_by_a_scenario(self):
        raised = {code for scenario in SCENARIOS.values() for code in scenario.alarms}
        self.assertEqual(set(ALARMS) - raised, {"SIM_SENSOR_FAULT", "RF_MUTE_UNCONFIRMED"})
        used = {args[0] for s in SCENARIOS.values() for _, order, args in s.orders if order == "inject"}
        self.assertEqual(set(FAULTS) - used, {"sensor_fault", "mute_command_lost", "rf_permit_stuck", "local_only"})

    def test_the_seed_repeats_a_run(self):
        first, second = run("cooling_failure", 7), run("cooling_failure", 7)
        self.assertEqual(first.equipment.events, second.equipment.events)
        self.assertEqual(first.equipment.telemetry(), second.equipment.telemetry())
        self.assertNotEqual(first.equipment.telemetry(), run("cooling_failure", 8).equipment.telemetry())
        self.assertEqual(random_scenario(3), random_scenario(3))

    def test_the_safety_rules_hold_over_many_seeds(self):
        self.assertEqual(sweep(8), [])
        made = [run(f"random_{seed}", seed, random_scenario(seed, 400)) for seed in range(1, 300)]
        self.assertEqual([text for result in made for text in result.violations], [])
        self.assertTrue(any(line["radiating"] for result in made for line in result.trace))


class ConfigTest(unittest.TestCase):
    def test_the_configuration_is_read_strictly(self):
        base = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
        bad = [
            {**base, "extra": {}}, {k: v for k, v in base.items() if k != "pa"}, {**base, "mux": {}},
            {**base, "chain": {**base["chain"], "period_ms": True}}, {**base, "chain": {**base["chain"], "seed": 1.5}},
            {**base, "pa": {**base["pa"], "forward_trip_w": float("nan")}},
            {**base, "supply": {**base["supply"], "voltage_min_v": 20}},
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "equipment.json"
            for raw in bad:
                path.write_text(json.dumps(raw), encoding="utf-8")
                with self.assertRaises(ConfigError):
                    load_equipment_config(path)
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_equipment_config(path)
        with self.assertRaises(ConfigError):
            load_equipment_config(overrides={"none": {}})
        self.assertEqual(load_equipment_config(overrides={"mux": {"capacity_units": 60}})["mux"]["capacity_units"], 60)


class CommandLineTest(unittest.TestCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return main(list(argv)), out.getvalue(), err.getvalue()

    def test_list_run_and_sweep(self):
        code, out, _ = self.call("equipment")
        self.assertEqual((code, len(out.splitlines())), (0, len(SCENARIOS)))
        code, out, _ = self.call("equipment", "open_load", "3")
        self.assertEqual((code, json.loads(out.splitlines()[-1])["state"]), (0, "FAULT_MUTED"))
        self.assertEqual(self.call("equipment", "sweep", "1")[0], 0)

    def test_wrong_arguments(self):
        for argv in (("equipment", "none"), ("equipment", "open_load", "x"), ("equipment", "a", "1", "2"), ("serve",),
                     ("serve", "f", "0"), ("serve", "f", "1", "nohost")):
            self.assertEqual(self.call(*argv)[0], 2, argv)
        self.assertEqual(self.call("serve", "no-such-file", "1")[0], 1)


if __name__ == "__main__":
    unittest.main()
