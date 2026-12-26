# =============================================================================
# SYNWAVE - src/synwave_sim/unit.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A whole simulated unit: 8 FM and 4 DAB outputs at once, `fm-1` to `fm-8` and `dab-1` to `dab-4`.

Every output is a simulated equipment of its own (audio, multiplex or RDS, amplifier, supply, fans, reference, alarms),
with its own seed taken from the seed of the unit and its name, so a fault of one output changes nothing in another and
the same seed gives the same run. A few causes can also be given to the whole unit at once. This is a model for tests: it
says nothing about what the outputs of a real unit share. Nothing transmits and every figure is invented.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from synwave_sim.config import ConfigError
from synwave_sim.equipment import FAULTS, Equipment, Refused
from synwave_sim.equipment_config import load_equipment_config
from synwave_sim.equipment_scenarios import Order, Watch, give

DEFAULT_PATH = Path(__file__).with_name("unit.json")
BANDS = {"fm": 8, "dab": 4}  # how many outputs of each a unit runs at once
OUTPUTS = tuple(f"{band}-{number}" for band, count in BANDS.items() for number in range(1, count + 1))
FM_FAULTS = ("rds_fault", "fm_overdeviation", "fm_pilot_lost")
DAB_FAULTS = ("dab_input_lost", "eti_errors", "edi_loss", "tist_lost")
UNIT_FAULTS = ("reference_lost", "interlock_open", "input_sag", "link_lost", "local_only")
STEPS = 120

SCENARIOS = {
    "nominal": "the twelve outputs go on air and stay",
    "one_fault_each": "each output has a different fault of its own",
    "seeded": "each output draws its own fault and times from the seed",
    "reference_lost": "the whole unit loses the reference",
    "interlock": "the interlock of the whole unit opens and closes; the RF stays off",
    "input_sag": "the input of the electronics of the whole unit sags and comes back",
}
_EACH = {
    "fm-1": "audio_main_silence", "fm-2": "high_vswr", "fm-3": "open_load", "fm-4": "rds_fault", "fm-5": "fm_pilot_lost",
    "fm-6": "supply_undervoltage", "fm-7": "fan_failure", "fm-8": "pa_sensor_lost", "dab-1": "dab_input_lost",
    "dab-2": "eti_errors", "dab-3": "cooling_failure", "dab-4": "tist_lost",
}
_UNIT_WIDE = {"reference_lost": ("reference_lost", 30, None), "interlock": ("interlock_open", 30, 45),
              "input_sag": ("input_sag", 30, 60)}


def band_faults(band: str) -> tuple[str, ...]:
    """The faults that mean something on an output of `band`."""
    other = DAB_FAULTS if band == "fm" else FM_FAULTS
    return tuple(name for name in FAULTS if name not in other)


def output_seed(seed: int, output: str) -> int:
    return int.from_bytes(hashlib.blake2b(f"{seed}:{output}".encode(), digest_size=8).digest(), "big")


def load_unit_config(path: Path | str | None = None) -> dict[str, list[dict[str, Any]]]:
    """The frequencies and ensembles of the outputs, read strictly: one entry per output, none repeated."""
    def read(source: Path | str) -> Any:
        try:
            return json.loads(Path(source).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ConfigError(f"cannot read the configuration: {error}") from error

    shape, raw = read(DEFAULT_PATH), read(path or DEFAULT_PATH)
    if not isinstance(raw, dict) or set(raw) != set(BANDS):
        raise ConfigError("the file holds exactly the sections fm and dab")
    for band, count in BANDS.items():
        keys = set(shape[band][0])
        if not isinstance(raw[band], list) or len(raw[band]) != count:
            raise ConfigError(f"{band} holds {count} outputs")
        for entry in raw[band]:
            if not isinstance(entry, dict) or set(entry) != keys:
                raise ConfigError(f"each output of {band} holds exactly {', '.join(sorted(keys))}")
            for name, value in entry.items():
                if name == "frequency_mhz":
                    good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0
                else:
                    good = isinstance(value, str) and bool(value)
                if not good:
                    raise ConfigError(f"{band}.{name} is not valid")
        if len({entry["frequency_mhz"] for entry in raw[band]}) != count:
            raise ConfigError(f"two outputs of {band} share a frequency")
    return raw


class Unit:
    """`seed` is that of the unit (the one of the equipment configuration by default)."""

    def __init__(self, seed: int | None = None, *, config: dict | None = None, unit_config: dict | None = None) -> None:
        base = config or load_equipment_config()
        plan = unit_config or load_unit_config()
        self.seed = int(base["chain"]["seed"] if seed is None else seed)
        self.outputs: dict[str, Equipment] = {}
        self.off: set[str] = set()  # outputs switched off, as their setting fm.N.enabled or dab.N.enabled would
        for output in OUTPUTS:
            band, number = output.split("-")
            own = {**base, band: {**base[band], **plan[band][int(number) - 1]}}
            equipment = Equipment(own, seed=output_seed(self.seed, output), dab=band == "dab", channel=int(number))
            if band == "dab":
                equipment.set_rds(enabled=False)  # RDS belongs to the FM outputs
            self.outputs[output] = equipment

    def output(self, name: str) -> Equipment:
        if name not in self.outputs:
            raise Refused("NOT_FOUND", "There is no such output.")
        return self.outputs[name]

    def switch(self, output: str, on: bool) -> None:
        """Switches one output off or on. Off stops it; on starts nothing, the orders of going on air are still needed."""
        equipment = self.output(output)
        if on:
            self.off.discard(output)
        else:
            equipment.stop()
            self.off.add(output)

    def inject(self, fault: str, active: bool = True, output: str | None = None) -> None:
        """A fault of one output, or, without `output`, a cause that reaches the whole unit."""
        if output is None:
            if fault not in UNIT_FAULTS:
                raise Refused("INVALID_SCHEMA", "This fault belongs to one output.")
            for equipment in self.outputs.values():
                equipment.inject(fault, active)
            return
        equipment = self.output(output)
        if fault not in band_faults(output.split("-")[0]):
            raise Refused("INVALID_SCHEMA", "This output has no such fault.")
        equipment.inject(fault, active)

    def tick(self) -> None:
        for equipment in self.outputs.values():
            equipment.tick()

    def radiating(self) -> list[str]:
        return [name for name, equipment in self.outputs.items() if equipment.radiating()]

    def summary(self) -> list[dict[str, Any]]:
        """The twelve outputs, on or off, as a panel would list them."""
        found = []
        for name, equipment in self.outputs.items():
            band = name.split("-")[0]
            found.append({
                "output": name, "band": band, "channel": equipment.channel,
                "frequency_hz": round(equipment.config[band]["frequency_mhz"] * 1e6),
                "state": equipment.state, "radiating": equipment.radiating(),
                "alarms": sorted(a["code"] for a in equipment.alarms.values() if a["active"]),
                "faults": sorted(equipment.faults),
            })
        return found

    def readings(self, name: str) -> dict[str, Any]:
        """The readings of one output: the snapshot of its band and the quantities of its amplifier, carrier and band."""
        equipment = self.output(name)
        band = name.split("-")[0]
        kept = ("pa.", "frequency.", f"{band}.")
        return {"simulated": True, "origin": "SIMULATED", "output": name, "snapshot": equipment.snapshot(band),
                "telemetry": [d for d in equipment.telemetry() if d["metric_id"].startswith(kept)]}


def orders(scenario: str, seed: int) -> dict[str, list[Order]]:
    """The orders of every output. All go on air; what happens then depends on the scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}")
    found: dict[str, list[Order]] = {}
    for output in OUTPUTS:
        own: list[Order] = [(1, "start", ()), (11, "on_air", ())]
        fault = None
        if scenario == "one_fault_each":
            fault = (_EACH[output], 30, None)
        elif scenario == "seeded":
            rng = random.Random(output_seed(seed, output))
            name, at = rng.choice(band_faults(output.split("-")[0])), rng.randint(20, 60)
            fault = (name, at, at + rng.randint(5, 30) if rng.random() < 0.5 else None)
        elif scenario in _UNIT_WIDE:
            fault = _UNIT_WIDE[scenario]
        if fault is not None:
            name, at, until = fault
            own.append((at, "inject", (name, True)))
            if until is not None:
                own.append((until, "inject", (name, False)))
        found[output] = own
    return found


@dataclass
class Run:
    unit: Unit
    refused: list[tuple[int, str, str, str]]
    traces: dict[str, list[tuple[str, bool, int]]]
    violations: list[str]


def run(scenario: str, seed: int | None = None, *, steps: int = STEPS, plan: dict[str, list[Order]] | None = None,
        after_step: Callable[[int, Unit, list[dict[str, Any]]], None] | None = None) -> Run:
    """Run a scenario (`plan` replaces its orders) and check the safety rules of every output after every step."""
    unit = Unit(seed)
    plan = orders(scenario, unit.seed) if plan is None else plan
    result = Run(unit, [], {name: [] for name in OUTPUTS}, [])
    watches = {name: Watch() for name in OUTPUTS}
    events: list[dict[str, Any]] = []
    for name, equipment in unit.outputs.items():
        equipment.listeners.append(lambda event, output=name: events.append({"output": output, **event}))
    for step in range(1, steps + 1):
        for name, equipment in unit.outputs.items():
            for at, order, arguments in plan.get(name, []):
                if at != step:
                    continue
                closed, refused = give(equipment, order, arguments)
                watches[name].order(order, closed, refused)
                if refused is not None:
                    result.refused.append((step, name, order, refused))
        unit.tick()
        for name, equipment in unit.outputs.items():
            result.violations += [f"{scenario} seed {unit.seed} {name} step {step}: {text}"
                                  for text in watches[name].check(equipment)]
            result.traces[name].append((equipment.state, equipment.radiating(), equipment.drive_percent))
        if after_step is not None:
            after_step(step, unit, events)
        events.clear()
    return result


def sweep(seeds: int = 5) -> list[str]:
    """Every scenario over the seeds; the broken safety rules."""
    return [text for seed in range(1, seeds + 1) for name in SCENARIOS for text in run(name, seed).violations]
