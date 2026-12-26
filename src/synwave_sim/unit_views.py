# =============================================================================
# SYNWAVE - src/synwave_sim/unit_views.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The simulated unit seen through the routes of SYNWAVE-SERVER: the data of `GET /api/v1/outputs`, `/alarms`,
`/telemetry`, `/telemetry/fm` and `/telemetry/dab` (without the envelope). Nothing is served here; a contract test holds
these shapes to the schemas and to the answers of a running server. Everything is simulated.

Two differences from the server come from the model: each output has its own amplifier, supply and reference, so only the
quantities of a channel (`fm.*`, `dab.*`, `frequency.*` with an instance) are listed; and an alarm names its output in
`instance_id`.
"""
from __future__ import annotations

from typing import Any

from synwave_sim.unit import BANDS, Unit


def _names(band: str) -> list[str]:
    return [f"{band}-{number}" for number in range(1, BANDS[band] + 1)]


def _shown(unit: Unit, band: str) -> list[str]:
    """The channels the server reports: those switched on, or the first one when none is."""
    return [name for name in _names(band) if name not in unit.off] or [f"{band}-1"]


def outputs(unit: Unit) -> dict[str, Any]:
    fm, dab = [], []
    for band, found in (("fm", fm), ("dab", dab)):
        for name in _names(band):
            equipment, on = unit.outputs[name], name not in unit.off
            seen = equipment.snapshot(band) if on else None
            own = equipment.config[band]
            entry: dict[str, Any] = {"channel": equipment.channel, "enabled": on}
            air = {"on_air": seen["on_air"] if seen else None, "quality": seen["quality"] if seen else None}
            if band == "fm":
                entry.update(frequency_hz=round(own["frequency_mhz"] * 1e6), **air,
                             name=equipment.rds["ps"] if equipment.rds["enabled"] else None,
                             deviation_peak_hz=seen["mpx"]["deviation_peak_hz"] if seen else None)
            else:
                entry.update(block=own["block"], frequency_hz=seen["frequency_hz"] if seen else None, **air,
                             label=seen["ensemble"]["label"] if seen else None,
                             services=len(seen["services"]) if seen else None,
                             used_cu=seen["capacity"]["used_cu"] if seen else None, chain=None)
            found.append(entry)
    return {"origin": "SIMULATED", "fm": fm, "dab": dab}


def alarms(unit: Unit) -> dict[str, Any]:
    return {"alarms": [{**alarm, "instance_id": name}
                       for name, equipment in unit.outputs.items() for alarm in equipment.alarms.values()]}


def telemetry(unit: Unit) -> dict[str, Any]:
    readings = []
    for band, prefixes in (("fm", ("fm.", "frequency.")), ("dab", ("dab.",))):
        for name in _shown(unit, band):
            equipment = unit.outputs[name]
            readings += [document for document in equipment.telemetry()
                         if document["metric_id"].startswith(prefixes) and document.get("instance") == str(equipment.channel)]
    return {"readings": readings}


def telemetry_fm(unit: Unit) -> dict[str, Any]:
    return {"channels": [unit.outputs[name].snapshot("fm") for name in _shown(unit, "fm")]}


def telemetry_dab(unit: Unit) -> dict[str, Any]:
    found = (unit.outputs[name].snapshot("dab") for name in _shown(unit, "dab"))
    return {"channels": [snapshot for snapshot in found if snapshot is not None]}
