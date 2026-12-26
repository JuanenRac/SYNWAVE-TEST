# =============================================================================
# SYNWAVE - src/synwave_sim/unit_soak.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A long run of the simulated unit, without waiting for the time it stands for.

Every output draws its own series of fault episodes from the seed of the unit and its name. A simulated person puts it
back on air when its faults are gone (clear the latched alarms, `start`, `on_air`). The safety rules are checked after
every step, and at the end, after a quiet stretch without faults, every output has to be on air again. The same seed and
length give the same result, and an output run alone gives the same as inside the whole unit. Everything is simulated:
the figures say what this model does, nothing about a real unit.
"""
from __future__ import annotations

import hashlib
import random
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from synwave_sim.equipment_scenarios import Watch, give
from synwave_sim.unit import OUTPUTS, Unit, band_faults, output_seed

QUIET = 600  # steps at the end without a new fault; the recovery has to fit in them
FIRST = (30, 200)  # step of the first episode of an output
HELD = (5, 120)  # how long a fault lasts
APART = (60, 600)  # from the end of one episode to the next one
SETTLE = 30  # steps after a fault is gone before the simulated person acts
AGAIN = 10  # steps between two tries
MUTE_FAULTS = ("mute_lost", "mute_command_lost", "rf_permit_stuck")  # they only show when a mute is asked for


@dataclass
class Episode:
    at: int
    until: int
    fault: str


@dataclass
class Record:
    """What one output did."""

    episodes: list[Episode] = field(default_factory=list)
    alarms: Counter = field(default_factory=Counter)
    refused: Counter = field(default_factory=Counter)
    on_air_steps: int = 0
    longest_outage: int = 0
    returns: int = 0  # times it came back on air after an outage
    state: str = "STOPPED"
    radiating: bool = False
    digest: str = ""


@dataclass
class Soak:
    seed: int
    steps: int
    period_ms: int
    records: dict[str, Record]
    violations: list[str]


def plan(seed: int, output: str, steps: int) -> list[Episode]:
    """The episodes of one output. None starts or lasts into the last `QUIET` steps."""
    rng = random.Random(output_seed(seed, output) ^ 0x50AC)
    faults, end = band_faults(output.split("-")[0]), steps - QUIET
    at, found = rng.randint(*FIRST), []
    while at < end - HELD[0]:
        until = min(at + rng.randint(*HELD), end)
        found.append(Episode(at, until, rng.choice(faults)))
        at = until + rng.randint(*APART)
    return found


def soak(seed: int | None = None, steps: int = 36_000, *, only: Iterable[str] | None = None,
         after_step: Callable[[int, Unit], None] | None = None) -> Soak:
    if steps < 2 * QUIET:
        raise ValueError(f"a long run takes at least {2 * QUIET} steps")
    unit = Unit(seed)
    names = [name for name in OUTPUTS if only is None or name in set(only)]
    records = {name: Record(episodes=plan(unit.seed, name, steps)) for name in names}
    violations: list[str] = []
    watches = {name: Watch() for name in names}
    digests = {name: hashlib.sha256() for name in names}
    outage = dict.fromkeys(names, 0)
    ready = dict.fromkeys(names, 0)  # step from which the person may act
    pending = {name: list(records[name].episodes) for name in names}
    running: dict[str, Episode | None] = dict.fromkeys(names)
    step = 0

    def said(name: str, event: dict[str, Any]) -> None:
        code = (event.get("payload") or {}).get("code", "")
        if event["event_type"] == "FAULT_RAISED":
            records[name].alarms[code] += 1
        digests[name].update(f"{step} {event['event_type']} {code}\n".encode())

    for name in names:
        unit.outputs[name].listeners.append(lambda event, output=name: said(output, event))

    def order(name: str, what: str, *arguments: Any) -> None:
        closed, refused = give(unit.outputs[name], what, arguments)
        watches[name].order(what, closed, refused)
        if refused is not None:
            records[name].refused[f"{what}:{refused}"] += 1

    for step in range(1, steps + 1):
        for name in names:
            equipment, record = unit.outputs[name], records[name]
            episode = running[name]
            if episode is not None and step >= episode.until:
                order(name, "inject", episode.fault, False)
                running[name], episode, ready[name] = None, None, step + SETTLE
            if episode is None and pending[name] and step >= pending[name][0].at:
                episode = running[name] = pending[name].pop(0)
                order(name, "inject", episode.fault, True)
            if episode is not None and episode.fault in MUTE_FAULTS and step == episode.at + 2:
                order(name, "inhibit")
            if episode is None and not equipment.radiating() and step >= ready[name]:
                ready[name] = step + AGAIN
                if equipment.latched():
                    order(name, "clear_all")
                if equipment.state in ("STOPPED", "RECOVERY_REQUIRED"):
                    order(name, "start")
                elif equipment.state == "READY_MUTED":
                    order(name, "on_air")
            equipment.tick()
            violations += [f"seed {unit.seed} {name} step {step}: {text}" for text in watches[name].check(equipment)]
            radiating = equipment.radiating()
            if radiating:
                record.on_air_steps += 1
                if outage[name] and record.on_air_steps > 1:
                    record.returns += 1
                outage[name] = 0
            else:
                outage[name] += 1
                record.longest_outage = max(record.longest_outage, outage[name])
            digests[name].update(f"{equipment.state[0]}{int(radiating)}{equipment.drive_percent} ".encode())
        if after_step is not None:
            after_step(step, unit)

    for name in names:
        equipment, record = unit.outputs[name], records[name]
        record.state, record.radiating = equipment.state, equipment.radiating()
        record.digest = digests[name].hexdigest()[:16]
        if not record.radiating:
            violations.append(f"seed {unit.seed} {name}: did not come back on air after the last fault ({record.state})")
    return Soak(unit.seed, steps, unit.outputs[OUTPUTS[0]].period_ms, records, violations)
