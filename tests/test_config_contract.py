# =============================================================================
# SYNWAVE - tests/test_config_contract.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
import copy
import json
import tempfile
import unittest
from pathlib import Path

from synwave_sim.config import DEFAULT_PATH, ConfigError, ControllerConfig, ModelConfig, load_config
from synwave_sim.contract import ContractError, validate_command, validate_observation
from synwave_sim.transmitter import TransmitterModel


class ConfigTest(unittest.TestCase):
    def test_the_shipped_file_matches_the_built_in_defaults(self):
        model, controller = load_config()
        self.assertEqual(model, ModelConfig())
        self.assertEqual(controller, ControllerConfig())

    def write(self, data):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "config.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def shipped(self):
        return json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))

    def test_overrides_apply_on_top_of_the_file(self):
        model, controller = load_config(model={"seed": 5, "ambient_c": 20}, controller={"max_start_retries": 0})
        self.assertEqual(model.seed, 5)
        self.assertEqual(model.ambient_c, 20.0)
        self.assertEqual(controller.max_start_retries, 0)

    def test_a_bad_file_is_refused(self):
        def edit(section, key, value):
            data = copy.deepcopy(self.shipped())
            data[section][key] = value
            return data

        bad = [
            "not json", [1], {"surprise": {}}, edit("model", "bogus", 1), edit("controller", "bogus", 1),
            edit("model", "stage_latency_ticks", -1), edit("model", "stage_latency_ticks", 1.5),
            edit("model", "seed", True), edit("model", "ambient_c", "hot"), edit("model", "thermal_alpha", 0),
            edit("model", "sensor_noise_c", -1), edit("controller", "heartbeat_timeout_ticks", 0),
            edit("controller", "temp_release_c", 80), edit("controller", "temp_trip_c", 60),
            edit("controller", "sensor_max_c", 50), edit("controller", "startup_order", ["psu", "pa"]),
            edit("controller", "shutdown_order", ["pa", "pa", "psu"]), edit("controller", "shutdown_order", "pa,exciter,psu"),
        ]
        for data in bad:
            with self.subTest(data=str(data)[:60]):
                with self.assertRaises(ConfigError):
                    load_config(self.write(data))

    def test_a_missing_file_is_refused(self):
        with self.assertRaises(ConfigError):
            load_config("no/such/file.json")


class ContractTest(unittest.TestCase):
    def good(self):
        return TransmitterModel(ModelConfig()).observe()

    def test_a_good_observation_and_good_commands_pass(self):
        validate_observation(self.good())
        for command in ({"cmd": "mute"}, {"cmd": "unmute"}, {"cmd": "stage", "stage": "psu", "on": False}):
            validate_command(command)

    def test_a_bad_observation_is_refused(self):
        def changed(**values):
            data = copy.deepcopy(self.good())
            data.update(values)
            return data

        bad = [None, {}, changed(tick=-1), changed(tick=True), changed(heartbeat="1"), changed(muted=1),
               changed(interlock_closed=None), changed(temperature_c="hot"), changed(temperature_c=True),
               changed(stages={"psu": {"on": True, "busy": False, "failed": False}}),
               changed(stages={name: {"on": 1, "busy": False, "failed": False} for name in ("psu", "exciter", "pa")})]
        extra = self.good()
        extra["extra"] = 1
        bad.append(extra)
        for data in bad:
            with self.subTest(data=str(data)[:60]):
                with self.assertRaises(ContractError):
                    validate_observation(data)

    def test_an_unavailable_temperature_is_none(self):
        data = self.good()
        data["temperature_c"] = None
        validate_observation(data)

    def test_a_bad_command_is_refused(self):
        for command in (None, {}, {"cmd": "stage"}, {"cmd": "stage", "stage": "x", "on": True},
                        {"cmd": "stage", "stage": "pa", "on": 1}, {"cmd": "mute", "on": True}, {"cmd": "fire"}):
            with self.subTest(command=str(command)):
                with self.assertRaises(ContractError):
                    validate_command(command)

    def test_the_contract_files_are_json_clean(self):
        json.dumps(self.good())


if __name__ == "__main__":
    unittest.main()
