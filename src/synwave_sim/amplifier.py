# =============================================================================
# SYNWAVE - src/synwave_sim/amplifier.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Telemetry of an amplifier module, repeatable from a seed, taken from the transmitter model."""
from __future__ import annotations

from synwave_sim.config import load_config
from synwave_sim.contract import STAGES
from synwave_sim.transmitter import Fault, TransmitterModel


def simulate(seed: int, steps: int, silent_from: int | None = None) -> list[dict]:
    """One reading per step of a simulated transmitter that radiates, so the module heats along the model's
    first-order curve. From `silent_from` on the module says nothing: the reading is unavailable, not zero."""
    config, _ = load_config(model={"seed": seed})
    model = TransmitterModel(config)
    for name in STAGES:
        model.apply({"cmd": "stage", "stage": name, "on": True})
        while not model.stage_on(name):
            model.tick()
    model.apply({"cmd": "unmute"})
    model.tick()
    start = model.tick_number
    if silent_from is not None:
        model.faults = (Fault("sensor_dropout", at=start + silent_from + 1),)
    readings = []
    for step in range(steps):
        value = model.tick()["temperature_c"]
        readings.append({"step": step, "temperature_c": value, "quality": "VALID" if value is not None else "UNAVAILABLE"})
    return readings
