# =============================================================================
# SYNWAVE - tests/test_bench.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
import contextlib
import io
import json
import unittest
from dataclasses import replace

from synwave_sim import bench
from synwave_sim.__main__ import main
from synwave_sim.bench import (ARMED, DISARMED, FAULT, INHIBITED, MUTED, SCENARIOS, TRANSMITTING, UNAVAILABLE, VALID, BenchConfigError, Scenario,
                               load_config, parse_config, run, safety_violations)

CONFIG = load_config()


def states(report):
    return [r.state for r in report.readings]


class ConfigTest(unittest.TestCase):
    def raw(self):
        return json.loads(bench.DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))

    def test_the_shipped_file_loads(self):
        self.assertEqual(CONFIG.trip_vswr, 3.0)
        self.assertEqual(CONFIG.telemetry_timeout_steps, 3)

    def test_a_missing_or_unknown_key_is_refused(self):
        raw = self.raw()
        del raw["trip_vswr"]
        with self.assertRaisesRegex(BenchConfigError, "missing"):
            parse_config(raw)
        raw = self.raw()
        raw["gain"] = 1
        with self.assertRaisesRegex(BenchConfigError, "unknown"):
            parse_config(raw)

    def test_values_out_of_range_are_refused(self):
        cases = (("foldback_factor", 1.5), ("nominal_power_w", 0), ("telemetry_timeout_steps", 0), ("telemetry_timeout_steps", 2.5),
                 ("trip_vswr", 1.9), ("foldback_release_vswr", 2.1), ("reset_max_vswr", 1.0), ("nominal_vswr", 0.5), ("vswr_noise", -1))
        for key, value in cases:
            raw = self.raw()
            raw[key] = value
            with self.assertRaises(BenchConfigError, msg=key):
                parse_config(raw)

    def test_a_text_or_a_boolean_is_not_a_number(self):
        for value in ("50", True, None):
            raw = self.raw()
            raw["nominal_power_w"] = value
            with self.assertRaises(BenchConfigError):
                parse_config(raw)

    def test_an_unreadable_file_is_a_config_error(self):
        with self.assertRaises(BenchConfigError):
            load_config("no-such-file.json")


class ScenarioDefinitionTest(unittest.TestCase):
    def test_bad_definitions_are_refused(self):
        with self.assertRaises(ValueError):
            Scenario("a", "", 0, {})
        with self.assertRaises(ValueError):
            Scenario("a", "", 5, {1: "fire"})
        with self.assertRaises(ValueError):
            Scenario("a", "", 5, {9: "arm"})
        with self.assertRaises(ValueError):
            Scenario("a", "", 5, {}, inhibit=(4, 2))
        with self.assertRaises(ValueError):
            Scenario("a", "", 5, {}, load_vswr=((3, 1.1), (3, 2.0)))

    def test_the_load_follows_straight_lines_between_points(self):
        scenario = Scenario("a", "", 10, {}, load_vswr=((2, 1.0), (6, 3.0)))
        self.assertEqual(scenario.vswr_at(0, 1.1), 1.0)
        self.assertEqual(scenario.vswr_at(4, 1.1), 2.0)
        self.assertEqual(scenario.vswr_at(9, 1.1), 3.0)
        self.assertEqual(Scenario("b", "", 3, {}).vswr_at(1, 1.1), 1.1)


class BasicsTest(unittest.TestCase):
    def test_nothing_is_put_out_without_commands(self):
        report = run(Scenario("idle", "", 10, {}))
        self.assertEqual(set(states(report)), {DISARMED})
        self.assertTrue(all(r.output_power_w == 0.0 for r in report.readings))

    def test_transmit_needs_arm_first(self):
        report = run(Scenario("skip", "", 6, {1: "transmit", 2: "arm", 3: "transmit"}))
        self.assertEqual(states(report), [DISARMED, DISARMED, ARMED, TRANSMITTING, TRANSMITTING, TRANSMITTING])
        self.assertEqual(report.event_names()[0], "command_refused")
        self.assertEqual(report.readings[1].output_power_w, 0.0)

    def test_stop_and_disarm_bring_it_back_down(self):
        report = run(SCENARIOS["nominal"])
        self.assertEqual(report.readings[3].state, ARMED)
        self.assertEqual(report.readings[4].state, TRANSMITTING)
        self.assertAlmostEqual(report.readings[8].output_power_w, CONFIG.nominal_power_w)
        self.assertEqual(report.readings[14].state, ARMED)
        self.assertEqual(report.readings[16].state, DISARMED)
        self.assertEqual(report.event_names(), ["armed", "transmitting", "stopped", "disarmed"])

    def test_forward_power_reading_follows_the_output_and_reflection_is_small_in_a_good_load(self):
        report = run(SCENARIOS["nominal"])
        reading = report.readings[8]
        self.assertAlmostEqual(reading.forward_power_w, CONFIG.nominal_power_w, delta=1.5)
        self.assertLess(reading.reflected_power_w, 0.01 * reading.forward_power_w)
        self.assertEqual(reading.quality, VALID)


class InhibitTest(unittest.TestCase):
    def test_inhibit_cuts_the_output_in_the_same_step(self):
        report = run(SCENARIOS["rf_inhibit"])
        self.assertGreater(report.readings[9].output_power_w, 0.0)
        for step in range(10, 19):
            self.assertEqual(report.readings[step].output_power_w, 0.0)
            self.assertEqual(report.readings[step].state, INHIBITED)

    def test_after_the_inhibit_it_is_disarmed_and_does_not_go_back_on_the_air_by_itself(self):
        report = run(SCENARIOS["rf_inhibit"])
        self.assertEqual(report.readings[19].state, DISARMED)
        self.assertEqual(report.readings[20].state, DISARMED)  # a transmit without an arm is refused
        self.assertEqual(report.readings[22].state, ARMED)
        self.assertEqual(report.readings[24].state, TRANSMITTING)
        self.assertEqual([r.output_power_w for r in report.readings[19:24]], [0.0] * 5)
        self.assertIn("inhibit_released", report.event_names())

    def test_the_inhibit_beats_a_command_given_in_its_own_step(self):
        report = run(SCENARIOS["inhibit_beats_command"])
        self.assertEqual(report.readings[3].state, INHIBITED)
        self.assertEqual(report.readings[3].output_power_w, 0.0)
        self.assertEqual(report.event_names(), ["armed", "inhibit_asserted", "command_refused", "inhibit_released"])

    def test_commands_are_refused_while_inhibited(self):
        report = run(Scenario("x", "", 10, {1: "arm", 3: "transmit", 4: "arm", 5: "reset"}, inhibit=(2, 6)))
        self.assertEqual(report.event_names().count("command_refused"), 3)
        self.assertEqual(set(states(report)[2:7]), {INHIBITED})

    def test_inhibit_with_telemetry_loss_leaves_nothing_on_the_air(self):
        report = run(SCENARIOS["inhibit_and_telemetry_loss"])
        self.assertEqual(set(states(report)[10:15]), {INHIBITED})
        self.assertTrue(all(r.output_power_w == 0.0 for r in report.readings[10:24]))
        self.assertEqual(report.readings[24].state, TRANSMITTING)


class TelemetryLossTest(unittest.TestCase):
    def test_a_missing_reading_is_unavailable_never_zero(self):
        report = run(SCENARIOS["telemetry_loss"])
        for step in range(10, 17):
            reading = report.readings[step]
            self.assertEqual(reading.quality, UNAVAILABLE)
            self.assertIsNone(reading.forward_power_w)
            self.assertIsNone(reading.reflected_power_w)
            self.assertIsNone(reading.vswr)

    def test_the_output_is_muted_at_the_timeout_and_not_before(self):
        report = run(SCENARIOS["telemetry_loss"])
        self.assertEqual(report.readings[11].state, TRANSMITTING)
        self.assertEqual(report.readings[12].state, MUTED)
        self.assertEqual(report.readings[12].output_power_w, 0.0)
        timeout = [e for e in report.events if e.name == "telemetry_timeout"]
        self.assertEqual([e.step for e in timeout], [10 + CONFIG.telemetry_timeout_steps - 1])

    def test_the_timeout_follows_the_configuration(self):
        longer = replace(CONFIG, telemetry_timeout_steps=5)
        report = run(SCENARIOS["telemetry_loss"], config=longer)
        self.assertEqual(report.readings[13].state, TRANSMITTING)
        self.assertEqual(report.readings[14].state, MUTED)

    def test_a_single_missing_reading_does_not_stop_the_output(self):
        report = run(SCENARIOS["telemetry_blip"])
        self.assertEqual(report.readings[8].quality, UNAVAILABLE)
        self.assertEqual(report.readings[8].state, TRANSMITTING)
        self.assertGreater(report.readings[8].output_power_w, 0.0)
        self.assertNotIn("telemetry_timeout", report.event_names())

    def test_it_does_not_resume_when_the_telemetry_returns(self):
        report = run(SCENARIOS["telemetry_loss"])
        self.assertIn("telemetry_recovered", report.event_names())
        for step in range(12, 30):
            self.assertEqual(report.readings[step].state, MUTED, msg=str(step))
            self.assertEqual(report.readings[step].output_power_w, 0.0)

    def test_after_a_disarm_it_cannot_be_armed_until_the_telemetry_is_back_for_a_while(self):
        scenario = Scenario("rearm", "", 30, {2: "arm", 4: "transmit", 17: "disarm", 18: "arm", 20: "arm", 22: "transmit"},
                            telemetry_loss=(8, 17))
        report = run(scenario)
        self.assertEqual(report.readings[17].state, DISARMED)
        self.assertEqual(report.readings[18].state, DISARMED)  # only one good step since it came back: refused
        self.assertEqual(report.readings[20].state, ARMED)
        self.assertEqual(report.readings[22].state, TRANSMITTING)
        self.assertEqual(safety_violations(report), [])

    def test_no_arming_while_the_telemetry_is_missing(self):
        report = run(Scenario("blind", "", 8, {2: "arm"}, telemetry_loss=(0, 7)))
        self.assertEqual(set(states(report)), {DISARMED})
        self.assertIn("command_refused", report.event_names())


class HighVswrTest(unittest.TestCase):
    def test_the_power_folds_back_and_returns_when_the_load_recovers(self):
        report = run(SCENARIOS["high_vswr_foldback"])
        self.assertAlmostEqual(report.readings[7].output_power_w, CONFIG.nominal_power_w)
        self.assertAlmostEqual(report.readings[17].output_power_w, CONFIG.nominal_power_w * CONFIG.foldback_factor)
        self.assertAlmostEqual(report.readings[35].output_power_w, CONFIG.nominal_power_w)
        names = report.event_names()
        self.assertLess(names.index("vswr_foldback"), names.index("vswr_foldback_released"))
        self.assertNotIn("vswr_trip", names)
        self.assertEqual(set(states(report)[4:]), {TRANSMITTING})

    def test_reflected_power_is_reported_and_grows_with_the_vswr(self):
        report = run(SCENARIOS["high_vswr_foldback"])
        good, bad = report.readings[7], report.readings[17]
        self.assertGreater(bad.vswr, 2.0)
        self.assertGreater(bad.reflected_power_w / bad.forward_power_w, good.reflected_power_w / good.forward_power_w)

    def test_a_very_high_vswr_trips_a_fault_and_cuts_the_output(self):
        report = run(SCENARIOS["high_vswr_trip"])
        trip = next(e for e in report.events if e.name == "vswr_trip")
        self.assertEqual(report.readings[trip.step].state, FAULT)
        self.assertEqual(report.readings[trip.step].output_power_w, 0.0)
        self.assertTrue(all(r.output_power_w == 0.0 for r in report.readings[trip.step:]))

    def test_a_reset_with_a_bad_load_is_refused_and_with_a_good_load_goes_to_disarmed(self):
        report = run(SCENARIOS["high_vswr_trip"])
        self.assertEqual(report.readings[24].state, FAULT)
        self.assertEqual(report.readings[34].state, DISARMED)
        names = report.event_names()
        self.assertIn("command_refused", names)
        self.assertIn("fault_reset", names)
        self.assertEqual(report.readings[34].output_power_w, 0.0)

    def test_a_fault_is_not_cleared_by_the_load_getting_better_alone(self):
        report = run(SCENARIOS["high_vswr_trip"])
        self.assertEqual(report.readings[31].state, FAULT)
        self.assertEqual(report.readings[33].state, FAULT)

    def test_the_thresholds_come_from_the_file(self):
        strict = replace(CONFIG, foldback_vswr=1.5, foldback_release_vswr=1.4, reset_max_vswr=1.3)
        report = run(Scenario("mild", "", 30, {2: "arm", 4: "transmit"}, load_vswr=((0, 1.1), (10, 1.1), (14, 1.7), (30, 1.7))), config=strict)
        self.assertIn("vswr_foldback", report.event_names())
        default = run(Scenario("mild", "", 30, {2: "arm", 4: "transmit"}, load_vswr=((0, 1.1), (10, 1.1), (14, 1.7), (30, 1.7))))
        self.assertNotIn("vswr_foldback", default.event_names())


class WholeBenchTest(unittest.TestCase):
    def test_every_scenario_keeps_the_safety_rules_over_many_seeds(self):
        for name, scenario in SCENARIOS.items():
            for seed in range(1, 21):
                report = run(scenario, seed)
                self.assertEqual(safety_violations(report), [], msg=f"{name} {seed}")
                self.assertEqual(len(report.readings), scenario.steps)

    def test_the_same_seed_gives_the_same_report_and_another_gives_other_noise(self):
        self.assertEqual(run("nominal", 3).to_dict(), run("nominal", 3).to_dict())
        self.assertNotEqual([r.vswr for r in run("nominal", 3).readings], [r.vswr for r in run("nominal", 4).readings])

    def test_the_report_says_it_is_a_simulation_and_serialises(self):
        report = run("rf_inhibit", 2)
        self.assertTrue(report.simulated)
        self.assertEqual(report.evidence, "simulator")
        self.assertEqual(json.loads(json.dumps(report.to_dict()))["scenario"], "rf_inhibit")

    def test_the_checker_catches_a_broken_report(self):
        report = run("nominal", 1)
        report.readings[8] = replace(report.readings[8], inhibit=True)
        self.assertTrue(any("inhibited" in text for text in safety_violations(report)))
        report = run("nominal", 1)
        report.readings[2] = replace(report.readings[2], output_power_w=10.0)
        self.assertTrue(any("output while" in text for text in safety_violations(report)))
        report = run("telemetry_loss", 1)
        report.readings[11] = replace(report.readings[11], forward_power_w=0.0)
        self.assertTrue(any("missing reading" in text for text in safety_violations(report)))
        report = run("rf_inhibit", 1)
        report.readings[19] = replace(report.readings[19], state=TRANSMITTING)
        self.assertTrue(any("inhibit" in text for text in safety_violations(report)))
        report = run("nominal", 1)
        report.simulated = False
        self.assertTrue(safety_violations(report))


class CommandLineTest(unittest.TestCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_the_old_amplifier_output_is_unchanged(self):
        code, out, _ = self.call("1")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 10)
        self.assertEqual(json.loads(out.splitlines()[-1])["quality"], "UNAVAILABLE")

    def test_bench_lists_the_scenarios(self):
        code, out, _ = self.call("bench")
        self.assertEqual(code, 0)
        self.assertEqual({json.loads(line)["scenario"] for line in out.splitlines()}, set(SCENARIOS))

    def test_bench_runs_a_scenario(self):
        code, out, err = self.call("bench", "rf_inhibit", "2")
        self.assertEqual((code, err), (0, ""))
        lines = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(sum(1 for line in lines if "event" in line), len(run("rf_inhibit", 2).events))
        self.assertEqual(sum(1 for line in lines if "state" in line), SCENARIOS["rf_inhibit"].steps)

    def test_an_unknown_scenario_is_an_error(self):
        code, _, err = self.call("bench", "nope")
        self.assertEqual(code, 2)
        self.assertIn("unknown scenario", err)


if __name__ == "__main__":
    unittest.main()
