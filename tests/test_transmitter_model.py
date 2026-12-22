# =============================================================================
# SYNWAVE - tests/test_transmitter_model.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
import unittest
from dataclasses import replace

from synwave_sim.config import ModelConfig
from synwave_sim.contract import ContractError, validate_observation
from synwave_sim.transmitter import Fault, TransmitterModel

ON = {"cmd": "stage", "on": True}


def stage(name, on=True):
    return {"cmd": "stage", "stage": name, "on": on}


def run(model, ticks):
    last = None
    for _ in range(ticks):
        last = model.tick()
    return last


def radiating(config=None, faults=()):
    model = TransmitterModel(config or ModelConfig(), faults)
    for name in ("psu", "exciter", "pa"):
        model.apply(stage(name))
        while not model.stage_on(name):
            model.tick()
    model.apply({"cmd": "unmute"})
    model.tick()
    return model


class StageTimingTest(unittest.TestCase):
    def test_a_stage_comes_on_after_the_command_and_the_switching_latency(self):
        config = replace(ModelConfig(), command_latency_ticks=3, stage_latency_ticks=4)
        model = TransmitterModel(config)
        model.apply(stage("psu"))
        run(model, 10)
        self.assertEqual(model.first_tick_of("stage psu on"), 3 + 4 - 1)

    def test_a_stage_in_transition_is_busy_and_not_yet_on(self):
        model = TransmitterModel(replace(ModelConfig(), stage_latency_ticks=3))
        model.apply(stage("psu"))
        observation = model.tick()
        self.assertTrue(observation["stages"]["psu"]["busy"])
        self.assertFalse(observation["stages"]["psu"]["on"])

    def test_the_model_starts_muted_with_every_stage_off(self):
        model = TransmitterModel(ModelConfig())
        observation = model.observe()
        self.assertTrue(observation["muted"])
        self.assertFalse(any(s["on"] for s in observation["stages"].values()))
        self.assertFalse(model.rf_active())

    def test_a_stage_out_of_order_is_counted_not_hidden(self):
        model = TransmitterModel(ModelConfig())
        model.apply(stage("pa"))
        run(model, 6)
        self.assertEqual(model.ordering_violations, 1)
        self.assertGreaterEqual(model.first_tick_of("order violation at pa"), 0)

    def test_switching_a_lower_stage_off_under_a_higher_one_is_counted(self):
        model = radiating()
        model.apply(stage("psu", False))
        run(model, 6)
        self.assertEqual(model.ordering_violations, 1)

    def test_a_stage_that_fails_to_start_reports_failed_and_can_be_retried(self):
        model = TransmitterModel(ModelConfig(), [Fault("stage_fail_start", at=1, stage="psu", count=1)])
        model.apply(stage("psu"))
        run(model, 6)
        self.assertTrue(model.observe()["stages"]["psu"]["failed"])
        self.assertFalse(model.stage_on("psu"))
        model.apply(stage("psu"))
        run(model, 6)
        self.assertTrue(model.stage_on("psu"))
        self.assertFalse(model.observe()["stages"]["psu"]["failed"])
        self.assertEqual(model.count_of("stage psu failed"), 1)


class LinkTest(unittest.TestCase):
    def test_the_rf_needs_every_stage_and_an_unmute(self):
        model = radiating()
        self.assertTrue(model.rf_active())
        model.apply({"cmd": "mute"})
        model.tick()
        self.assertFalse(model.rf_active())

    def test_lost_telemetry_mutes_by_itself_and_the_heartbeat_stops(self):
        model = radiating(faults=[Fault("telemetry_loss", at=40, duration=5)])
        before = model.observe()["heartbeat"]
        run(model, 40 - model.tick_number)
        self.assertFalse(model.rf_active())
        frozen = model.observe()["heartbeat"]
        run(model, 2)
        self.assertEqual(model.observe()["heartbeat"], frozen)
        self.assertGreater(frozen, before)

    def test_an_unmute_is_refused_while_the_telemetry_is_lost_and_the_mute_stays_after_it_returns(self):
        model = radiating(faults=[Fault("telemetry_loss", at=30, duration=4)])
        run(model, 31 - model.tick_number)
        model.apply({"cmd": "unmute"})
        run(model, 2)
        self.assertGreaterEqual(model.first_tick_of("unmute refused"), 0)
        run(model, 6)
        self.assertTrue(model.observe()["muted"])
        model.apply({"cmd": "unmute"})
        model.tick()
        self.assertTrue(model.rf_active())

    def test_an_open_interlock_mutes_at_once(self):
        model = radiating(faults=[Fault("interlock_open", at=30, duration=3)])
        run(model, 30 - model.tick_number)
        observation = model.observe()
        self.assertFalse(observation["interlock_closed"])
        self.assertTrue(observation["muted"])
        self.assertFalse(model.rf_active())

    def test_commands_dropped_in_a_window_are_lost(self):
        model = radiating(faults=[Fault("command_drop", at=40, duration=3)])
        run(model, 39 - model.tick_number)
        model.apply({"cmd": "mute"})
        run(model, 2)
        self.assertTrue(model.rf_active())
        self.assertGreaterEqual(model.first_tick_of("command dropped"), 0)


class ThermalTest(unittest.TestCase):
    def test_radiating_heats_toward_a_steady_state_and_stops_there(self):
        model = radiating()
        run(model, 300)
        expected = ModelConfig().ambient_c + ModelConfig().rise_radiating_c
        self.assertAlmostEqual(model.true_temperature_c, expected, delta=0.5)

    def test_the_temperature_rises_without_overshooting(self):
        model = radiating()
        previous = model.true_temperature_c
        for _ in range(100):
            model.tick()
            self.assertGreaterEqual(model.true_temperature_c, previous)
            self.assertLess(model.true_temperature_c, 75.0)
            previous = model.true_temperature_c

    def test_the_pa_cools_to_the_ambient_when_everything_is_off(self):
        model = radiating()
        run(model, 60)
        for name in ("pa", "exciter", "psu"):
            model.apply(stage(name, False))
            run(model, 6)
        run(model, 200)
        self.assertAlmostEqual(model.true_temperature_c, ModelConfig().ambient_c, delta=0.5)

    def test_a_cooling_failure_runs_away_only_while_the_pa_is_on(self):
        model = radiating(faults=[Fault("cooling_failure", at=40)])
        run(model, 300)
        self.assertGreater(model.true_temperature_c, 85.0)

    def test_the_sensor_reports_the_temperature_of_a_few_ticks_ago(self):
        config = replace(ModelConfig(), sensor_noise_c=0.0, sensor_delay_ticks=3)
        model = radiating(config)
        truth = []
        for _ in range(20):
            observation = model.tick()
            truth.append(model.true_temperature_c)
            if len(truth) > 3:
                self.assertEqual(observation["temperature_c"], round(truth[-4], 2))


class SensorFaultTest(unittest.TestCase):
    def test_a_dropout_is_none_never_zero_and_ends_with_its_window(self):
        model = radiating(faults=[Fault("sensor_dropout", at=30, duration=3)])
        run(model, 29 - model.tick_number)
        seen = []
        for _ in range(8):
            seen.append(model.tick()["temperature_c"])
        window = [value for value in seen if value is None]
        self.assertEqual(len(window), 3)
        self.assertNotIn(0.0, seen)
        self.assertIsNotNone(seen[-1])

    def test_a_stuck_sensor_repeats_its_last_value_while_the_pa_keeps_heating(self):
        model = radiating(faults=[Fault("sensor_stuck", at=30)])
        run(model, 30 - model.tick_number)
        first = model.observe()["temperature_c"]
        run(model, 15)
        self.assertEqual(model.observe()["temperature_c"], first)
        self.assertGreater(model.true_temperature_c, first)

    def test_an_out_of_range_sensor_reads_an_impossible_value(self):
        model = radiating(faults=[Fault("sensor_out_of_range", at=30)])
        run(model, 31 - model.tick_number)
        self.assertEqual(model.observe()["temperature_c"], -999.0)


class RepeatabilityTest(unittest.TestCase):
    @staticmethod
    def trace(seed):
        model = radiating(replace(ModelConfig(), seed=seed), [Fault("sensor_dropout", at=50, duration=2)])
        return [model.tick() for _ in range(80)], list(model.events)

    def test_the_same_seed_gives_the_same_run(self):
        self.assertEqual(self.trace(7), self.trace(7))

    def test_another_seed_changes_the_noise_only(self):
        first, events_first = self.trace(7)
        second, events_second = self.trace(8)
        self.assertNotEqual([o["temperature_c"] for o in first], [o["temperature_c"] for o in second])
        self.assertEqual(events_first, events_second)

    def test_every_observation_follows_the_contract(self):
        for observation in self.trace(3)[0]:
            validate_observation(observation)


class FaultAndCommandCheckTest(unittest.TestCase):
    def test_a_bad_fault_is_refused(self):
        for make in (lambda: Fault("meteor", at=1), lambda: Fault("sensor_stuck", at=-1),
                     lambda: Fault("sensor_stuck", at=1, duration=0), lambda: Fault("stage_fail_start", at=1, stage="x")):
            with self.assertRaises(ValueError):
                make()

    def test_a_bad_command_is_refused_loudly(self):
        model = TransmitterModel(ModelConfig())
        for command in ({"cmd": "explode"}, {"cmd": "stage", "stage": "pa"}, {"cmd": "mute", "extra": 1}, "mute"):
            with self.assertRaises(ContractError):
                model.apply(command)


if __name__ == "__main__":
    unittest.main()
