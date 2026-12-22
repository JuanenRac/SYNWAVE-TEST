# =============================================================================
# SYNWAVE - tests/test_limits.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Limit and failure cases of the configuration reader and of the contract validators."""
import json
import tempfile
import unittest
from pathlib import Path

from synwave_sim.config import ConfigError, load_config
from synwave_sim.contract import ContractError, validate_command, validate_observation

STAGES = ("psu", "exciter", "pa")


def observation(**changes):
    value = {"tick": 0, "heartbeat": 0, "interlock_closed": True, "muted": False, "temperature_c": 25.0,
             "stages": {name: {"on": False, "busy": False, "failed": False} for name in STAGES}}
    value.update(changes)
    return value


class ConfigLimitsTest(unittest.TestCase):
    def write(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "config.json"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_boolean_is_not_a_number_or_an_integer(self):
        with self.assertRaises(ConfigError):
            load_config(model={"seed": True})
        with self.assertRaises(ConfigError):
            load_config(model={"ambient_c": False})

    def test_an_integer_field_refuses_a_float_and_a_string(self):
        for bad in (2.0, "2", None):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                load_config(model={"stage_latency_ticks": bad})

    def test_a_float_field_refuses_a_string_and_null(self):
        for bad in ("30", None, [30]):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                load_config(model={"ambient_c": bad})

    def test_integer_minimums_are_inclusive(self):
        config, controller = load_config(model={"stage_latency_ticks": 0}, controller={"stage_timeout_ticks": 1, "sensor_stuck_ticks": 2})
        self.assertEqual(config.stage_latency_ticks, 0)
        self.assertEqual(controller.sensor_stuck_ticks, 2)
        for name, below in (("stage_timeout_ticks", 0), ("sensor_stuck_ticks", 1), ("heartbeat_timeout_ticks", -1)):
            with self.subTest(name=name), self.assertRaises(ConfigError):
                load_config(controller={name: below})

    def test_the_temperature_order_must_be_strict(self):
        for values in ({"temp_release_c": 70.0}, {"temp_inhibit_c": 85.0}, {"temp_release_c": 80.0}):
            with self.subTest(values=values), self.assertRaises(ConfigError):
                load_config(controller=values)

    def test_the_sensor_range_must_contain_ambient_and_trip(self):
        with self.assertRaises(ConfigError):
            load_config(model={"ambient_c": -20.0})
        with self.assertRaises(ConfigError):
            load_config(controller={"sensor_max_c": 85.0})

    def test_the_thermal_alpha_range_is_open_below_and_closed_above(self):
        self.assertEqual(load_config(model={"thermal_alpha": 1.0})[0].thermal_alpha, 1.0)
        for bad in (0.0, -0.1, 1.0001):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                load_config(model={"thermal_alpha": bad})

    def test_negative_noise_is_refused_and_zero_is_allowed(self):
        self.assertEqual(load_config(model={"sensor_noise_c": 0})[0].sensor_noise_c, 0.0)
        with self.assertRaises(ConfigError):
            load_config(model={"sensor_noise_c": -0.01})

    def test_the_stage_orders_must_list_each_stage_once(self):
        for bad in (["psu", "exciter"], ["psu", "psu", "pa"], ["psu", "exciter", "pa", "x"], "psu", None):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                load_config(controller={"startup_order": bad})
        self.assertEqual(load_config(controller={"startup_order": ["pa", "psu", "exciter"]})[1].startup_order,
                         ("pa", "psu", "exciter"))

    def test_the_file_failures_are_config_errors(self):
        with self.assertRaises(ConfigError):
            load_config(Path(tempfile.gettempdir()) / "synwave-no-such-config.json")
        for text in ("", "{", "[]", "null", "3", '{"other": {}}'):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config(self.write(text))

    def test_a_trailing_newline_and_an_empty_file_object_are_fine(self):
        self.assertEqual(load_config(self.write("{}\n\n"))[0], load_config()[0].__class__())
        self.assertEqual(load_config(self.write(json.dumps({"model": {"seed": 5}}) + "\n"))[0].seed, 5)

    def test_a_float_that_is_not_finite_is_refused(self):
        nan, inf = float("nan"), float("inf")
        ninf = -inf
        for section, name in ("model", "sensor_noise_c"), ("model", "rise_idle_c"), ("model", "ambient_c"):
            for bad in (nan, inf, ninf):
                with self.subTest(name=name, bad=bad), self.assertRaises(ConfigError):
                    load_config(**{section: {name: bad}})
        with self.assertRaises(ConfigError):
            load_config(controller={"sensor_max_c": inf})
        with self.assertRaises(ConfigError):
            load_config(self.write('{"model": {"sensor_noise_c": NaN}}'))

    def test_a_section_that_is_not_an_object_is_a_config_error(self):
        for text in ('{"model": []}', '{"controller": null}', '{"model": 3}'):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config(self.write(text))

    def test_overrides_win_over_the_file(self):
        path = self.write(json.dumps({"model": {"seed": 5}}))
        self.assertEqual(load_config(path, model={"seed": 9})[0].seed, 9)


class ContractLimitsTest(unittest.TestCase):
    def test_a_valid_observation_and_a_null_temperature_pass(self):
        validate_observation(observation())
        validate_observation(observation(temperature_c=None))
        validate_observation(observation(temperature_c=-40))

    def test_a_temperature_that_is_not_finite_is_refused(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                validate_observation(observation(temperature_c=bad))

    def test_what_is_not_an_object_is_refused(self):
        for bad in (None, [], "x", 3, True):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                validate_observation(bad)
            with self.subTest(command=bad), self.assertRaises(ContractError):
                validate_command(bad)

    def test_a_boolean_is_not_a_tick_or_a_temperature(self):
        for key, bad in (("tick", True), ("heartbeat", False), ("tick", -1), ("heartbeat", 1.0), ("tick", "1")):
            with self.subTest(key=key, bad=bad), self.assertRaises(ContractError):
                validate_observation(observation(**{key: bad}))
        with self.assertRaises(ContractError):
            validate_observation(observation(temperature_c=True))
        with self.assertRaises(ContractError):
            validate_observation(observation(temperature_c="25"))

    def test_flags_must_be_booleans(self):
        for key in ("interlock_closed", "muted"):
            for bad in (1, 0, None, "true"):
                with self.subTest(key=key, bad=bad), self.assertRaises(ContractError):
                    validate_observation(observation(**{key: bad}))

    def test_extra_and_missing_fields_are_refused(self):
        with self.assertRaises(ContractError):
            validate_observation({**observation(), "extra": 1})
        partial = observation()
        del partial["muted"]
        with self.assertRaises(ContractError):
            validate_observation(partial)

    def test_the_stage_table_is_exact(self):
        stages = observation()["stages"]
        for bad in ({}, {**stages, "x": stages["psu"]}, {"psu": stages["psu"], "exciter": stages["exciter"]}, [], None):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                validate_observation(observation(stages=bad))
        for bad in ({"on": 1, "busy": False, "failed": False}, {"on": True, "busy": False}, None, []):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                validate_observation(observation(stages={**stages, "pa": bad}))

    def test_commands(self):
        validate_command({"cmd": "mute"})
        validate_command({"cmd": "unmute"})
        validate_command({"cmd": "stage", "stage": "pa", "on": False})
        for bad in ({}, {"cmd": "boom"}, {"cmd": "mute", "x": 1}, {"cmd": "stage"}, {"cmd": "stage", "stage": "pa", "on": 1},
                    {"cmd": "stage", "stage": "x", "on": True}, {"cmd": "stage", "stage": "pa", "on": True, "x": 0},
                    {"cmd": ["mute"]}):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                validate_command(bad)


if __name__ == "__main__":
    unittest.main()
