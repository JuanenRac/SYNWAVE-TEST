# =============================================================================
# SYNWAVE - tests/test_bench_sweep.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The safety rules over many seeds and made-up scenarios, and the fault that an inhibit must not clear."""
import contextlib
import io
import json
import unittest
from unittest import mock

from synwave_sim import bench
from synwave_sim.__main__ import main
from synwave_sim.bench import ARMED, DISARMED, FAULT, INHIBITED, TRANSMITTING, Event, Scenario, run, safety_violations

#: The load trips the fault, then the inhibit comes and goes and the operator tries to start again without a reset.
TRIP_THEN_INHIBIT = Scenario("trip_then_inhibit", "", 30, {2: "arm", 4: "transmit", 18: "arm", 20: "transmit", 24: "reset", 26: "arm"},
                             inhibit=(12, 15), load_vswr=((0, 1.1), (6, 1.1), (8, 5.0), (10, 5.0), (11, 1.1)))


class LatchedFaultTest(unittest.TestCase):
    def test_the_inhibit_does_not_clear_a_tripped_fault(self):
        report = run(TRIP_THEN_INHIBIT)
        states = [r.state for r in report.readings]
        self.assertEqual(states[12], INHIBITED)
        self.assertEqual(states[16], FAULT)
        self.assertEqual(states[20], FAULT)
        self.assertNotIn(TRANSMITTING, states[8:])
        self.assertEqual(states[24], DISARMED)
        self.assertEqual(states[26], ARMED)
        self.assertEqual(safety_violations(report), [])

    def test_the_rule_names_a_state_left_without_a_reset(self):
        report = run("nominal")
        report.events.append(Event(5, "vswr_trip"))
        self.assertTrue(any("never reset" in text for text in safety_violations(report)))


class SweepTest(unittest.TestCase):
    def test_no_scenario_breaks_a_rule(self):
        self.assertEqual(bench.sweep(300), [])

    def test_made_up_scenarios_repeat_from_their_seed_and_reach_every_state(self):
        self.assertEqual(bench.random_scenario(7), bench.random_scenario(7))
        self.assertNotEqual(bench.random_scenario(7), bench.random_scenario(8))
        seen = {r.state for seed in range(1, 301) for r in run(bench.random_scenario(seed), seed).readings}
        self.assertEqual(seen, set(bench.STATES))

    def test_no_seed_at_all_is_refused(self):
        with self.assertRaises(ValueError):
            bench.sweep(0)

    def command(self, *arguments):
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            return main(list(arguments)), out.getvalue(), errors.getvalue()

    def test_the_command_says_it_is_simulated(self):
        code, out, _ = self.command("sweep", "3")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"seeds": 3, "violations": 0, "simulated": True})

    def test_a_broken_rule_is_printed_and_fails(self):
        with mock.patch.object(bench, "sweep", return_value=["nominal seed 1: step 2: negative output"]):
            code, _, errors = self.command("sweep")
        self.assertEqual(code, 1)
        self.assertIn("negative output", errors)

    def test_a_wrong_number_of_seeds_is_a_usage_error(self):
        for arguments in (("sweep", "0"), ("sweep", "x"), ("sweep", "-1"), ("sweep", "10001"), ("sweep", "1", "2")):
            self.assertEqual(self.command(*arguments)[0], 2, arguments)


if __name__ == "__main__":
    unittest.main()
