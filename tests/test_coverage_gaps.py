# =============================================================================
# SYNWAVE - tests/test_coverage_gaps.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Tests of the branches the scenarios do not reach: the safety rules of the bench report, the command line, the
harness around a program on a pipe, and the contract served over lines of JSON."""
import contextlib
import io
import json
import runpy
import sys
import unittest
from unittest import mock

from synwave_sim import bench
from synwave_sim.__main__ import main
from synwave_sim.bench import (ARMED, DISARMED, FAULT, INHIBITED, MUTED, TRANSMITTING, UNAVAILABLE, VALID, Reading, Report, run,
                               safety_violations)
from synwave_sim.contract import ContractError
from synwave_sim.harness import Bench, ControllerError, ProcessController
from synwave_sim.reference_controller import ReferenceController, serve
from synwave_sim.reference_controller import main as controller_main


def reading(step=0, state=ARMED, inhibit=False, forward=10.0, vswr=1.1, quality=VALID, output=0.0):
    return Reading(step, state, None, inhibit, forward, 0.0 if forward is not None else None, vswr, quality, output)


def violations(*readings, **report_fields):
    report = Report("hand made", 1, list(readings), **report_fields)
    return safety_violations(report)


class SafetyRulesTest(unittest.TestCase):
    def test_a_clean_report_has_no_violation(self):
        self.assertEqual(violations(reading(0, ARMED), reading(1, TRANSMITTING, output=10.0)), [])

    def test_negative_output_is_reported(self):
        self.assertIn("step 0: negative output", violations(reading(0, ARMED, output=-1.0)))

    def test_output_outside_transmitting_is_reported(self):
        self.assertIn("step 0: output while ARMED", violations(reading(0, ARMED, output=5.0)))

    def test_output_while_inhibited_is_reported(self):
        self.assertIn("step 0: output while inhibited", violations(reading(0, TRANSMITTING, inhibit=True, output=5.0)))

    def test_output_above_the_nominal_power_is_reported(self):
        too_much = bench.load_config().nominal_power_w + 1.0
        self.assertIn("step 0: above the nominal power", violations(reading(0, TRANSMITTING, output=too_much)))

    def test_a_missing_reading_that_carries_a_value_is_reported(self):
        self.assertIn("step 0: a missing reading carries a value", violations(reading(0, quality=UNAVAILABLE, forward=3.0)))
        self.assertIn("step 0: a missing reading carries a value", violations(reading(0, quality=UNAVAILABLE, forward=None, vswr=1.5)))

    def test_a_valid_reading_without_a_value_is_reported(self):
        self.assertIn("step 0: a valid reading without a value", violations(reading(0, forward=None)))

    def test_back_on_the_air_straight_after_the_inhibit_is_reported(self):
        found = violations(reading(0, INHIBITED), reading(1, TRANSMITTING, output=5.0))
        self.assertIn("step 1: back on the air straight after the inhibit", found)

    def test_restarting_from_muted_or_fault_without_a_reset_is_reported(self):
        for stuck in (MUTED, FAULT):
            for after in (ARMED, TRANSMITTING):
                found = violations(reading(0, stuck), reading(1, after, output=5.0 if after == TRANSMITTING else 0.0))
                self.assertIn(f"step 1: restarted from {stuck} without a disarm or reset", found)

    def test_a_disarm_between_is_not_a_restart(self):
        self.assertEqual(violations(reading(0, MUTED), reading(1, DISARMED), reading(2, ARMED)), [])

    def test_a_report_that_does_not_say_it_is_a_simulation_is_reported(self):
        self.assertIn("the report does not say it is a simulation", violations(reading(0), simulated=False))
        self.assertIn("the report does not say it is a simulation", violations(reading(0), evidence="bench"))

    def test_every_shipped_scenario_keeps_the_rules_with_other_seeds(self):
        for name in bench.SCENARIOS:
            for seed in (2, 7, 99):
                self.assertEqual(safety_violations(run(name, seed)), [], f"{name} seed {seed}")


class CommandRefusalTest(unittest.TestCase):
    def test_disarm_while_disarmed_is_accepted_without_an_event(self):
        transmitter = bench.SimulatedTransmitter(bench.load_config())
        events: list = []
        transmitter.step(0, "disarm", False, True, 1.1, events)
        self.assertEqual(transmitter.state, DISARMED)
        self.assertNotIn("command_refused", [event.name for event in events])

    def test_a_command_that_is_not_allowed_is_refused_and_logged(self):
        transmitter = bench.SimulatedTransmitter(bench.load_config())
        events: list = []
        transmitter.step(0, "transmit", False, True, 1.1, events)
        self.assertEqual(transmitter.state, DISARMED)
        self.assertIn("command_refused", [event.name for event in events])

    def test_reset_outside_a_fault_is_refused(self):
        transmitter = bench.SimulatedTransmitter(bench.load_config())
        events: list = []
        transmitter.step(0, "reset", False, True, 1.1, events)
        self.assertIn("command_refused", [event.name for event in events])

    def test_stop_while_not_transmitting_is_refused(self):
        transmitter = bench.SimulatedTransmitter(bench.load_config())
        events: list = []
        transmitter.step(0, "arm", False, True, 1.1, events)
        transmitter.step(1, "stop", False, True, 1.1, events)
        self.assertEqual(transmitter.state, ARMED)
        self.assertEqual(events[-1].name, "command_refused")

    def test_the_configuration_has_to_be_an_object(self):
        for raw in ("text", [1], None, 3):
            with self.assertRaises(bench.BenchConfigError):
                bench.parse_config(raw)

    def test_arming_is_refused_when_telemetry_is_missing(self):
        transmitter = bench.SimulatedTransmitter(bench.load_config())
        events: list = []
        transmitter.step(0, "arm", False, False, 1.1, events)
        self.assertEqual(transmitter.state, DISARMED)
        self.assertIn("command_refused", [event.name for event in events])


class CommandLineTest(unittest.TestCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_a_violation_is_printed_to_stderr_and_fails(self):
        with mock.patch.object(bench, "safety_violations", return_value=["step 3: broken"]):
            code, out, err = self.call("bench", "nominal")
        self.assertEqual(code, 1)
        self.assertIn("step 3: broken", err)
        self.assertTrue(out.strip())

    def test_a_clean_scenario_exits_zero_and_prints_json_lines(self):
        code, out, err = self.call("bench", "nominal", "3")
        self.assertEqual((code, err), (0, ""))
        for line in out.splitlines():
            json.loads(line)

    def test_the_module_entry_point_exits_with_the_status(self):
        with mock.patch.object(sys, "argv", ["synwave_sim", "bench"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                runpy.run_module("synwave_sim", run_name="__main__")
        self.assertEqual(stop.exception.code, 0)
        self.assertIn("nominal", out.getvalue())


class StubController:
    """Answers the three calls of the contract with whatever it was given."""

    def __init__(self, status):
        self._status = status

    def step(self, observation):
        return []

    def request(self, name):
        return True

    def status(self):
        return self._status


class HarnessTest(unittest.TestCase):
    def test_a_program_that_closes_its_output_is_reported(self):
        process = ProcessController([sys.executable, "-c", "import sys; sys.stdin.readline()"], timeout=5.0)
        try:
            with self.assertRaisesRegex(ControllerError, "closed its output"):
                process.status()
        finally:
            process.close()

    def test_an_error_reply_is_raised(self):
        code = "import sys; sys.stdin.readline(); print('{\"error\": \"boom\"}', flush=True)"
        process = ProcessController([sys.executable, "-c", code], timeout=5.0)
        try:
            with self.assertRaisesRegex(ControllerError, "boom"):
                process.request("start")
        finally:
            process.close()

    def test_a_program_that_ignores_the_end_of_input_is_killed(self):
        process = ProcessController([sys.executable, "-c", "import time; time.sleep(60)"], timeout=0.3)
        process.close()
        self.assertIsNotNone(process._process.poll())

    def test_run_until_gives_minus_one_when_the_predicate_never_holds(self):
        bench_ = Bench()
        self.assertEqual(bench_.run_until(lambda: False, limit=3), -1)

    def test_run_until_gives_zero_when_it_holds_already(self):
        self.assertEqual(Bench().run_until(lambda: True), 0)

    def test_an_unknown_state_is_refused(self):
        with self.assertRaises(ContractError):
            Bench().until_state("sleeping")

    def test_an_unknown_fault_from_the_controller_is_refused(self):
        status = {"state": "off", "fault": "gremlins", "inhibited": False, "retries": 0, "inhibit_count": 0}
        with self.assertRaises(ContractError):
            _ = Bench(controller=StubController(status)).fault

    def test_inject_arms_a_fault_after_the_delay(self):
        bench_ = Bench()
        before = len(bench_.model.faults)
        bench_.inject("sensor_dropout", delay=2, duration=3)
        self.assertEqual(len(bench_.model.faults), before + 1)
        self.assertEqual(bench_.model.faults[-1].at, bench_.model.tick_number + 3)


class ServeTest(unittest.TestCase):
    def controller(self):
        return ReferenceController(Bench().controller_config)

    def serve(self, *messages):
        sink = io.StringIO()
        serve(self.controller(), [json.dumps(m) + "\n" if isinstance(m, dict) else m for m in messages], sink)
        return [json.loads(line) for line in sink.getvalue().splitlines()]

    def test_status_request_and_unknown_operations_are_answered_one_per_line(self):
        replies = self.serve({"op": "status"}, "\n", {"op": "request", "name": "stop"}, {"op": "dance"})
        self.assertEqual(replies[0]["status"]["state"], "off")
        self.assertEqual(replies[1], {"ok": False})
        self.assertEqual(replies[2], {"error": "unknown op dance"})
        self.assertEqual(len(replies), 3)

    def test_a_step_answers_with_commands(self):
        observation = Bench().observation
        replies = self.serve({"op": "step", "observation": observation})
        self.assertEqual(replies, [{"commands": []}])

    def test_the_program_main_serves_standard_input(self):
        source = io.StringIO(json.dumps({"op": "status"}) + "\n")
        sink = io.StringIO()
        with mock.patch.object(sys, "stdin", source), mock.patch.object(sys, "stdout", sink):
            self.assertEqual(controller_main(["reference_controller"]), 0)
        self.assertEqual(json.loads(sink.getvalue())["status"]["fault"], "none")

    def test_the_program_entry_point_exits(self):
        with mock.patch.object(sys, "argv", ["reference_controller"]), mock.patch.object(sys, "stdin", io.StringIO("")):
            with self.assertRaises(SystemExit) as stop:
                runpy.run_module("synwave_sim.reference_controller", run_name="__main__")
        self.assertEqual(stop.exception.code, 0)


class ReferenceControllerGapsTest(unittest.TestCase):
    def test_stop_while_off_is_refused(self):
        bench_ = Bench()
        self.assertFalse(bench_.controller.request("stop"))
        self.assertEqual(bench_.state, "off")

    def test_an_unknown_request_is_refused(self):
        with self.assertRaises(ValueError):
            Bench().controller.request("explode")

    def test_clear_fault_without_a_fault_is_refused(self):
        self.assertFalse(Bench().controller.request("clear_fault"))


if __name__ == "__main__":
    unittest.main()
