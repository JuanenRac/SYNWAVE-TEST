# =============================================================================
# SYNWAVE - tests/test_integration_control.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Scenarios of a controller against the simulated transmitter, through the contract only. The controller is the
reference one of this repository (in process and as a program on a pipe); the supervisor of another repository can take
its place by speaking the same contract. Nothing here imports that repository."""
import os
import sys
import unittest
from pathlib import Path

import synwave_sim
from synwave_sim.contract import ContractError
from synwave_sim.harness import Bench, ControllerError, ProcessController
from synwave_sim.reference_controller import ReferenceController

SOURCE = Path(synwave_sim.__file__).resolve().parent.parent


class StartAndStopTest(unittest.TestCase):
    def test_start_brings_the_stages_up_in_order_with_the_rf_muted(self):
        bench = Bench()
        self.assertEqual(bench.state, "off")
        self.assertTrue(bench.controller.request("start"))
        self.assertFalse(bench.controller.request("start"))
        self.assertGreaterEqual(bench.until_state("ready"), 0)
        ticks = [bench.model.first_tick_of(f"stage {name} on") for name in ("psu", "exciter", "pa")]
        self.assertTrue(0 < ticks[0] < ticks[1] < ticks[2], ticks)
        self.assertTrue(bench.every_stage_on())
        self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.model.first_tick_of("rf unmuted"), -1)
        self.assertEqual(bench.model.ordering_violations, 0)

    def test_on_air_is_refused_until_ready_then_the_pa_heats(self):
        bench = Bench()
        self.assertFalse(bench.controller.request("on_air"))
        self.assertTrue(bench.go_on_air())
        self.assertEqual(bench.state, "on_air")
        bench.run(10)
        self.assertGreater(bench.model.true_temperature_c, bench.model_config.ambient_c + 5.0)
        self.assertEqual(bench.fault, "none")

    def test_a_requested_stop_mutes_first_and_follows_the_configured_order(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(3)
        self.assertTrue(bench.controller.request("stop"))
        self.assertGreaterEqual(bench.until_state("off"), 0)
        self.assertEqual(bench.fault, "none")
        self.assertTrue(bench.every_stage_off())
        self.assertTrue(bench.stopped_in_order())
        self.assertTrue(bench.muted_before_power_loss())
        self.assertEqual(bench.model.ordering_violations, 0)

    def test_the_stop_order_comes_from_the_configuration(self):
        bench = Bench(controller_overrides={"shutdown_order": ["psu", "exciter", "pa"]})
        self.assertTrue(bench.go_on_air())
        bench.controller.request("stop")
        self.assertGreaterEqual(bench.until_state("off"), 0)
        self.assertGreaterEqual(bench.model.ordering_violations, 1)

    def test_slow_commands_still_start_and_stop_in_order(self):
        bench = Bench(model={"command_latency_ticks": 3})
        self.assertTrue(bench.go_on_air())
        bench.controller.request("stop")
        self.assertGreaterEqual(bench.until_state("off"), 0)
        self.assertTrue(bench.stopped_in_order())
        self.assertTrue(bench.muted_before_power_loss())
        self.assertEqual(bench.model.ordering_violations, 0)

    def test_a_dropped_mute_is_repeated_before_any_stage_goes_off(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.inject("command_drop", delay=0, duration=6)
        bench.controller.request("stop")
        self.assertGreaterEqual(bench.until_state("off"), 0)
        self.assertGreaterEqual(bench.model.count_of("command dropped"), 1)
        self.assertTrue(bench.muted_before_power_loss())
        self.assertTrue(bench.stopped_in_order())

    def test_a_start_is_refused_while_the_interlock_is_open_or_the_telemetry_silent(self):
        bench = Bench()
        bench.inject("interlock_open", duration=3)
        bench.run(2)
        self.assertFalse(bench.controller.request("start"))
        bench.run(5)
        bench.inject("telemetry_loss", duration=4)
        bench.run(4)
        self.assertFalse(bench.controller.request("start"))
        bench.run(6)
        self.assertTrue(bench.controller.request("start"))


class RfInhibitTest(unittest.TestCase):
    def test_high_temperature_mutes_and_the_rf_stays_off_until_asked_again(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        self.assertGreaterEqual(bench.run_until(lambda: bench.controller.status()["inhibited"], 200), 0)
        self.assertEqual(bench.state, "ready")
        # Still above the release limit: asking is refused (hysteresis).
        limit = bench.controller_config.temp_inhibit_c - 1.0
        self.assertGreaterEqual(bench.run_until(lambda: (bench.observation["temperature_c"] or limit) < limit, 100), 0)
        self.assertFalse(bench.controller.request("on_air"))
        # Cold again, and for as long as nobody asks, the RF stays off.
        for _ in range(400):
            bench.run(1)
            self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.controller.status()["inhibit_count"], 1)
        self.assertEqual(bench.fault, "none")
        self.assertTrue(bench.controller.request("on_air"))
        self.assertFalse(bench.controller.status()["inhibited"])
        self.assertGreaterEqual(bench.run_until(bench.model.rf_active, 20), 0)
        self.assertGreaterEqual(bench.run_until(lambda: bench.controller.status()["inhibit_count"] == 2, 200), 0)
        self.assertLess(bench.model.true_temperature_c, bench.controller_config.temp_trip_c)

    def test_a_stop_and_a_new_start_do_not_forget_a_thermal_mute(self):
        # A low release limit: the PA is still above it after the restart.
        bench = Bench(controller_overrides={"temp_release_c": 35.0})
        self.assertTrue(bench.go_on_air())
        self.assertGreaterEqual(bench.run_until(lambda: bench.controller.status()["inhibited"], 200), 0)
        self.assertTrue(bench.controller.request("stop"))
        self.assertGreaterEqual(bench.until_state("off"), 0)
        self.assertTrue(bench.bring_up())
        temperature = bench.observation["temperature_c"]
        self.assertGreater(temperature, bench.controller_config.temp_release_c)
        self.assertLess(temperature, bench.controller_config.temp_inhibit_c)
        self.assertFalse(bench.controller.request("on_air"))
        self.assertFalse(bench.model.rf_active())

    def test_an_unmute_lost_in_transit_leaves_the_rf_off_until_asked_again(self):
        bench = Bench()
        self.assertTrue(bench.bring_up())
        bench.inject("command_drop", duration=2)
        self.assertTrue(bench.controller.request("on_air"))
        self.assertEqual(bench.run_until(bench.model.rf_active, 40), -1)
        self.assertEqual(bench.state, "ready")
        self.assertEqual(bench.fault, "none")
        self.assertGreaterEqual(bench.model.count_of("command dropped"), 1)
        self.assertTrue(bench.controller.request("on_air"))
        self.assertGreaterEqual(bench.run_until(bench.model.rf_active, 20), 0)

    def test_a_mute_lost_in_transit_is_repeated(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("sensor_dropout", duration=2)
        bench.inject("command_drop", duration=2)
        bench.run(20)
        self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.state, "ready")
        self.assertGreaterEqual(bench.model.count_of("command dropped"), 1)


class InterlockTest(unittest.TestCase):
    def test_an_open_interlock_mutes_at_once_stops_in_order_and_latches(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(5)
        bench.inject("interlock_open", duration=25)
        bench.run(1)
        self.assertFalse(bench.model.rf_active())
        self.assertGreaterEqual(bench.until_state("faulted"), 0)
        self.assertEqual(bench.fault, "interlock")
        self.assertTrue(bench.every_stage_off())
        self.assertTrue(bench.stopped_in_order())
        self.assertTrue(bench.muted_before_power_loss())
        self.assertEqual(bench.model.ordering_violations, 0)
        self.assertFalse(bench.controller.request("clear_fault"))
        self.assertGreaterEqual(bench.run_until(lambda: bench.observation["interlock_closed"], 60), 0)
        bench.run(1)
        self.assertTrue(bench.controller.request("clear_fault"))
        self.assertEqual(bench.state, "off")
        self.assertTrue(bench.go_on_air())

    def test_an_interlock_opening_while_starting_stops_without_the_pa(self):
        bench = Bench()
        self.assertTrue(bench.controller.request("start"))
        bench.run(3)
        bench.inject("interlock_open", duration=40)
        self.assertGreaterEqual(bench.until_state("faulted"), 0)
        self.assertEqual(bench.fault, "interlock")
        self.assertTrue(bench.every_stage_off())
        self.assertEqual(bench.model.first_tick_of("stage pa on"), -1)
        self.assertEqual(bench.model.ordering_violations, 0)


class TelemetryTest(unittest.TestCase):
    def test_lost_telemetry_mutes_at_once_and_latches_until_it_returns(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(5)
        bench.inject("telemetry_loss", duration=10)
        bench.run(1)
        self.assertFalse(bench.model.rf_active())
        waited = bench.until_state("faulted", 20)
        self.assertGreaterEqual(waited, 0)
        self.assertLessEqual(waited, bench.controller_config.heartbeat_timeout_ticks + 1)
        self.assertEqual(bench.fault, "telemetry_lost")
        self.assertTrue(bench.every_stage_on())
        self.assertFalse(bench.controller.request("clear_fault"))
        bench.run(12)
        self.assertTrue(bench.controller.request("clear_fault"))
        self.assertEqual(bench.state, "ready")
        self.assertFalse(bench.model.rf_active())
        self.assertTrue(bench.controller.request("on_air"))
        self.assertGreaterEqual(bench.run_until(bench.model.rf_active, 20), 0)

    def test_a_short_heartbeat_gap_mutes_but_is_not_a_fault(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(5)
        bench.inject("telemetry_loss", duration=2)
        bench.run(2)
        self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.run_until(bench.model.rf_active, 20), -1)
        self.assertEqual(bench.state, "ready")
        self.assertTrue(bench.controller.request("on_air"))
        self.assertGreaterEqual(bench.run_until(bench.model.rf_active, 20), 0)
        self.assertEqual(bench.fault, "none")

    def test_telemetry_lost_while_starting_stops_everything(self):
        bench = Bench()
        self.assertTrue(bench.controller.request("start"))
        bench.run(2)
        bench.inject("telemetry_loss", duration=60)
        self.assertGreaterEqual(bench.until_state("faulted", 80), 0)
        self.assertEqual(bench.fault, "telemetry_lost")
        self.assertTrue(bench.every_stage_off())
        self.assertEqual(bench.model.ordering_violations, 0)


class SensorTest(unittest.TestCase):
    def test_a_short_dropout_inhibits_without_a_fault(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("sensor_dropout", duration=2)
        bench.run(2)
        self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.fault, "none")
        self.assertEqual(bench.run_until(bench.model.rf_active, 20), -1)
        self.assertEqual(bench.state, "ready")
        self.assertTrue(bench.controller.request("on_air"))
        self.assertGreaterEqual(bench.run_until(bench.model.rf_active, 20), 0)

    def test_a_long_dropout_is_a_fault_and_stops_in_order(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("sensor_dropout", duration=40)
        self.assertGreaterEqual(bench.until_state("faulted"), 0)
        self.assertEqual(bench.fault, "sensor_fault")
        self.assertTrue(bench.every_stage_off())
        self.assertTrue(bench.stopped_in_order())
        self.assertTrue(bench.muted_before_power_loss())
        self.assertFalse(bench.controller.request("clear_fault"))
        self.assertGreaterEqual(bench.run_until(lambda: bench.observation["temperature_c"] is not None, 60), 0)
        bench.run(1)
        self.assertTrue(bench.controller.request("clear_fault"))
        self.assertEqual(bench.state, "off")

    def test_a_stuck_sensor_is_caught_while_the_pa_keeps_heating(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("sensor_stuck")
        taken = bench.until_state("faulted", 80)
        self.assertGreaterEqual(taken, bench.controller_config.sensor_stuck_ticks)
        self.assertEqual(bench.fault, "sensor_fault")
        self.assertTrue(bench.every_stage_off())
        self.assertFalse(bench.controller.request("clear_fault"))

    def test_an_out_of_range_sensor_is_never_trusted(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("sensor_out_of_range")
        bench.run(2)
        self.assertFalse(bench.model.rf_active())
        self.assertGreaterEqual(bench.until_state("faulted"), 0)
        self.assertEqual(bench.fault, "sensor_fault")
        self.assertTrue(bench.every_stage_off())

    def test_a_cooling_failure_inhibits_then_trips_and_stops_in_order(self):
        bench = Bench()
        self.assertTrue(bench.go_on_air())
        bench.run(10)
        bench.inject("cooling_failure")
        self.assertGreaterEqual(bench.run_until(lambda: bench.controller.status()["inhibited"], 100), 0)
        self.assertFalse(bench.model.rf_active())
        self.assertEqual(bench.fault, "none")
        self.assertGreaterEqual(bench.until_state("faulted", 100), 0)
        self.assertEqual(bench.fault, "over_temperature")
        self.assertTrue(bench.every_stage_off())
        self.assertTrue(bench.stopped_in_order())
        self.assertTrue(bench.muted_before_power_loss())
        self.assertEqual(bench.model.ordering_violations, 0)
        # The fault stays latched until the module has cooled below the release limit.
        self.assertGreaterEqual(bench.run_until(lambda: bench.controller.request("clear_fault"), 200), 0)
        self.assertLessEqual(bench.observation["temperature_c"], bench.controller_config.temp_release_c)


class RetryTest(unittest.TestCase):
    def test_a_stage_that_fails_to_start_is_retried(self):
        bench = Bench()
        bench.inject("stage_fail_start", stage="pa", count=2)
        self.assertTrue(bench.bring_up())
        self.assertEqual(bench.controller.status()["retries"], 2)
        self.assertEqual(bench.model.count_of("stage pa failed"), 2)
        self.assertEqual(bench.model.ordering_violations, 0)

    def test_a_stage_that_keeps_failing_ends_in_a_fault_with_nothing_left_on(self):
        bench = Bench()
        bench.inject("stage_fail_start", stage="pa", count=3)
        self.assertTrue(bench.controller.request("start"))
        self.assertGreaterEqual(bench.until_state("faulted"), 0)
        self.assertEqual(bench.fault, "stage_failure")
        self.assertEqual(bench.controller.status()["retries"], bench.controller_config.max_start_retries)
        self.assertTrue(bench.every_stage_off())
        self.assertLess(bench.model.first_tick_of("stage exciter off"), bench.model.first_tick_of("stage psu off"))
        self.assertEqual(bench.model.ordering_violations, 0)
        self.assertTrue(bench.controller.request("clear_fault"))
        self.assertTrue(bench.bring_up())

    def test_a_stage_slower_than_the_timeout_is_a_fault_after_the_retries(self):
        bench = Bench(model={"stage_latency_ticks": 20},
                      controller_overrides={"stage_timeout_ticks": 4, "max_start_retries": 1})
        self.assertTrue(bench.controller.request("start"))
        self.assertGreaterEqual(bench.until_state("faulted", 300), 0)
        self.assertEqual(bench.fault, "stage_failure")
        self.assertEqual(bench.controller.status()["retries"], 1)
        self.assertTrue(bench.every_stage_off())
        self.assertEqual(bench.model.ordering_violations, 0)


class RepeatabilityTest(unittest.TestCase):
    @staticmethod
    def run_once(seed):
        bench = Bench(model={"seed": seed})
        bench.go_on_air()
        bench.run(40)
        bench.inject("cooling_failure")
        bench.run(120)
        return list(bench.model.events), bench.observation

    def test_the_same_seed_and_faults_give_the_same_run(self):
        self.assertEqual(self.run_once(11), self.run_once(11))

    def test_another_seed_gives_other_readings_and_the_same_decisions(self):
        events_a, observation_a = self.run_once(11)
        events_b, observation_b = self.run_once(12)
        # The noise may move a threshold crossing by a tick, but never changes what the controller decides.
        self.assertEqual([what for _, what in events_a], [what for _, what in events_b])
        self.assertNotEqual(observation_a["temperature_c"], observation_b["temperature_c"])


class ContractTest(unittest.TestCase):
    def test_a_controller_that_breaks_the_contract_fails_the_scenario(self):
        class Rogue:
            def step(self, observation):
                return [{"cmd": "explode"}]

            def request(self, name):
                return False

            def status(self):
                return {"state": "off", "fault": "none"}

        with self.assertRaises(ContractError):
            Bench(controller=Rogue())

    def test_an_unknown_request_is_refused(self):
        with self.assertRaises(ValueError):
            Bench().controller.request("fire")


class PipeTest(unittest.TestCase):
    """The same controller as a program on a pipe: what an external supervisor would be."""

    @staticmethod
    def scenario(bench):
        assert bench.go_on_air()
        bench.run(20)
        bench.inject("interlock_open", duration=20)
        assert bench.until_state("faulted") >= 0
        bench.run(40)
        assert bench.controller.request("clear_fault")
        return list(bench.model.events), bench.state, bench.fault

    def test_a_controller_on_a_pipe_behaves_as_the_one_in_process(self):
        direct = self.scenario(Bench(controller=ReferenceController(Bench().controller_config)))
        env = {**os.environ, "PYTHONPATH": str(SOURCE)}
        piped = ProcessController([sys.executable, "-m", "synwave_sim.reference_controller"], env=env)
        try:
            self.assertEqual(self.scenario(Bench(controller=piped)), direct)
        finally:
            piped.close()

    def test_a_controller_that_dies_is_reported(self):
        process = ProcessController([sys.executable, "-c", "pass"])
        try:
            with self.assertRaises(ControllerError):
                process.status()
                process.status()
        finally:
            process.close()


if __name__ == "__main__":
    unittest.main()
