# =============================================================================
# SYNWAVE - src/synwave_sim/amplifier.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Telemetry of an amplifier module, repeatable from a seed."""
from __future__ import annotations

import random


def simulate(seed: int, steps: int, silent_from: int | None = None) -> list[dict]:
    """One reading per step. From `silent_from` on the module says nothing: the reading is unavailable, not zero."""
    generator = random.Random(seed)
    temperature = 30.0
    readings = []
    for step in range(steps):
        if silent_from is not None and step >= silent_from:
            readings.append({"step": step, "temperature_c": None, "quality": "UNAVAILABLE"})
            continue
        temperature += generator.uniform(-0.5, 1.0)
        readings.append({"step": step, "temperature_c": round(temperature, 2), "quality": "VALID"})
    return readings
