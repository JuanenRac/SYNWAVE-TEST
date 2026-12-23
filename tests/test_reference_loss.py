# =============================================================================
# SYNWAVE - tests/test_reference_loss.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Loss of the external time reference and holdover, against the simulated transmitter. The durations are invented."""
import unittest

from synwave_sim.config import ConfigError, load_config
from synwave_sim.contract import ContractError, validate_observation
from synwave_sim.harness import Bench

LIMIT = 20


def bench(needs_reference=False, holdover_ticks=LIMIT):
    return Bench(controller_overrides={"needs_reference": needs_reference, "holdover_ticks": holdover_ticks})


class HoldoverTest(unittest.TestCase):
    def on_air(self, **config):
        built = bench(**config)
        self.assertTrue(built.go_on_air())
        return built

    def test_emission_goes_on_for_the_period_and_then_stays_muted(self):
        built = self.on_air()
        built.inject("reference_loss")
        built.run(LIMIT)
        self.assertEqual((built.state, built.fault), ("on_air", "none"))
        self.assertEqual(built.until_state("faulted", 5) >= 0, True)
        self.assertEqual(built.fault, "holdover_limit")
        built.run(5)
        self.assertFalse(built.model.rf_active())
        self.assertFalse(built.controller.request("on_air"))

    def test_a_reference_back_in_time_ends_the_count(self):
        built = self.on_air()
        built.inject("reference_loss", duration=LIMIT // 2)
        built.run(LIMIT + 4)
        self.assertEqual((built.state, built.fault), ("on_air", "none"))

    def test_only_a_person_starts_a_new_period_and_it_runs_out_too(self):
        built = self.on_air()
        built.inject("reference_loss")
        self.assertGreaterEqual(built.until_state("faulted", LIMIT + 5), 0)
        built.run(LIMIT * 2)
        self.assertEqual(built.state, "faulted")
        self.assertTrue(built.controller.request("clear_fault"))
        self.assertTrue(built.controller.request("on_air"))
        self.assertGreaterEqual(built.run_until(built.model.rf_active, 20), 0)
        self.assertGreaterEqual(built.until_state("faulted", LIMIT + 5), 0)
        self.assertEqual(built.fault, "holdover_limit")

    def test_a_stop_and_a_start_do_not_renew_the_period(self):
        built = self.on_air()
        built.inject("reference_loss")
        built.run(LIMIT - 2)
        self.assertTrue(built.controller.request("stop"))
        self.assertGreaterEqual(built.until_state("off"), 0)
        self.assertTrue(built.controller.request("start"))
        self.assertGreaterEqual(built.until_state("faulted", 60), 0)
        self.assertEqual(built.fault, "holdover_limit")
        self.assertFalse(built.model.rf_active())

    def test_without_a_figure_the_loss_mutes_at_once(self):
        built = self.on_air(holdover_ticks=0)
        built.inject("reference_loss")
        self.assertGreaterEqual(built.until_state("faulted", 5), 0)
        built.run(3)
        self.assertFalse(built.model.rf_active())

    def test_a_profile_that_needs_the_reference_waits_for_it(self):
        built = bench(needs_reference=True)
        self.assertTrue(built.bring_up())
        built.inject("reference_loss", duration=10)
        built.run(3)
        self.assertFalse(built.controller.request("on_air"))
        built.run(12)
        self.assertTrue(built.controller.request("on_air"))
        built.inject("reference_loss")
        self.assertGreaterEqual(built.until_state("faulted", LIMIT + 5), 0)
        self.assertFalse(built.controller.request("clear_fault"))


class ContractTest(unittest.TestCase):
    def test_the_reference_is_only_sent_when_lost(self):
        built = bench()
        self.assertNotIn("reference", built.observation)
        validate_observation({**built.observation, "reference": False})
        for value in (True, None, 0):
            with self.assertRaises(ContractError):
                validate_observation({**built.observation, "reference": value})

    def test_the_configuration_is_strict(self):
        for values in ({"needs_reference": 1}, {"holdover_ticks": True}, {"holdover_ticks": -1}):
            with self.assertRaises(ConfigError):
                load_config(controller=values)


if __name__ == "__main__":
    unittest.main()
