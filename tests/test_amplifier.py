# =============================================================================
# SYNWAVE - tests/test_amplifier.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
import unittest

from synwave_sim.amplifier import simulate


class AmplifierTest(unittest.TestCase):
    def test_the_same_seed_gives_the_same_run(self):
        self.assertEqual(simulate(7, 20), simulate(7, 20))
        self.assertNotEqual(simulate(7, 20), simulate(8, 20))

    def test_a_silent_module_is_unavailable_not_zero(self):
        readings = simulate(1, 5, silent_from=3)
        self.assertEqual([r["quality"] for r in readings], ["VALID"] * 3 + ["UNAVAILABLE"] * 2)
        self.assertIsNone(readings[-1]["temperature_c"])


if __name__ == "__main__":
    unittest.main()
