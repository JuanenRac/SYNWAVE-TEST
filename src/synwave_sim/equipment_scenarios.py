# =============================================================================
# SYNWAVE - src/synwave_sim/equipment_scenarios.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Seeded fault scenarios of the whole simulated equipment, and the safety rules every one of them has to hold.

A scenario is a list of (step, order, arguments). `start` and `on_air` appear in it explicitly: nothing else lets the
simulated RF out.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from synwave_sim.equipment import FAULTS, Equipment, Refused

Order = tuple[int, str, tuple[Any, ...]]


def _on_air(at: int = 1) -> list[Order]:
    return [(at, "start", ()), (at + 10, "on_air", ())]


def _fault(name: str, at: int, until: int | None = None) -> list[Order]:
    return [(at, "inject", (name, True))] + ([] if until is None else [(until, "inject", (name, False))])


@dataclass(frozen=True)
class Scenario:
    description: str
    orders: tuple[Order, ...]
    steps: int = 70
    dab: bool = True
    alarms: tuple[str, ...] = field(default=())


def _scenario(description: str, *groups: list[Order], steps: int = 70, dab: bool = True,
              alarms: tuple[str, ...] = ()) -> Scenario:
    return Scenario(description, tuple(order for group in groups for order in group), steps, dab, alarms)


SCENARIOS: dict[str, Scenario] = {
    "nominal": _scenario("start, on air, stop", _on_air(), [(50, "stop", ())]),
    "audio_failover": _scenario("the main input goes silent and comes back", _on_air(), _fault("audio_main_silence", 25, 45),
                                alarms=("AUDIO_SILENCE",)),
    "audio_lost": _scenario("both inputs go silent; the RF is not touched", _on_air(), _fault("audio_main_silence", 25),
                            _fault("audio_backup_silence", 30), alarms=("AUDIO_SILENCE", "AUDIO_ALL_SILENT")),
    "audio_no_content": _scenario("a long silence takes the FM carrier down; it returns with the audio", _on_air(),
                                  _fault("audio_main_silence", 25, 160), _fault("audio_backup_silence", 25, 160),
                                  steps=200, dab=False, alarms=("AUDIO_ALL_SILENT", "AUDIO_NO_CONTENT")),
    "dab_input_lost": _scenario("a service of the multiplex loses its input", _on_air(), _fault("dab_input_lost", 25, 40),
                                alarms=("DAB_INPUT_LOST",)),
    "rds_fault": _scenario("the RDS generator fails", _on_air(), _fault("rds_fault", 25, 40), alarms=("RDS_FAULT",)),
    "high_vswr": _scenario("a poor antenna folds the power back", _on_air(), _fault("high_vswr", 30, 45)),
    "open_load": _scenario("an open load trips the reflected power", _on_air(), _fault("open_load", 30),
                           alarms=("PA_REFLECTED_POWER",)),
    "forward_overpower": _scenario("too much forward power", _on_air(), _fault("forward_overpower", 30), alarms=("PA_FORWARD_POWER",)),
    "cooling_failure": _scenario("the cooling fails on air", _on_air(), _fault("cooling_failure", 25), steps=90,
                                 alarms=("FAN_FAILURE", "PA_OVER_TEMPERATURE")),
    "supply_undervoltage": _scenario("the rail falls on air", _on_air(), _fault("supply_undervoltage", 30), alarms=("SUPPLY_VOLTAGE",)),
    "supply_overvoltage": _scenario("the rail rises on air", _on_air(), _fault("supply_overvoltage", 30), alarms=("SUPPLY_VOLTAGE",)),
    "supply_overcurrent": _scenario("the supply draws too much", _on_air(), _fault("supply_overcurrent", 30), alarms=("SUPPLY_CURRENT",)),
    "supply_no_start": _scenario("the rail never comes up", _fault("supply_no_start", 1), _on_air(2), alarms=("SUPPLY_VOLTAGE",)),
    "pa_sensor_lost": _scenario("the amplifier stops reporting", _on_air(), _fault("pa_sensor_lost", 30), alarms=("PA_SENSOR",)),
    "pa_sensor_impossible": _scenario("an impossible amplifier sample", _on_air(), _fault("pa_sensor_impossible", 30),
                                      alarms=("PA_SENSOR",)),
    "interlock": _scenario("the interlock opens and closes; the RF stays off", _on_air(), _fault("interlock_open", 30, 40),
                           alarms=("INTERLOCK_OPEN",)),
    "link_lost": _scenario("the link to the equipment is lost and returns", _on_air(), _fault("link_lost", 30, 45),
                           alarms=("TELEMETRY_STALE",)),
    "reference_lost_dab": _scenario("DAB on air without the reference until the holdover ends", _on_air(),
                                    _fault("reference_lost", 25), alarms=("CLOCK_HOLDOVER_LIMIT",)),
    "reference_lost_fm": _scenario("FM goes on longer without the reference", _on_air(), _fault("reference_lost", 25), dab=False,
                                   alarms=("CLOCK_HOLDOVER_LIMIT",)),
    "inhibit": _scenario("a request to mute, confirmed by the readings", _on_air(), [(30, "inhibit", ())]),
    "mute_mismatch": _scenario("the RF detector contradicts a mute", _on_air(), _fault("mute_lost", 25), [(30, "inhibit", ())],
                               alarms=("RF_MUTE_FEEDBACK_MISMATCH",)),
    "critical_fault": _scenario("an internal critical fault", _on_air(), _fault("critical_fault", 30), alarms=("SIM_CRITICAL_FAULT",)),
    "on_air": _scenario("start, on air and stay", _on_air()),
    "fan_failure": _scenario("one fan stops and the power goes on", _on_air(), _fault("fan_failure", 25), steps=90,
                             alarms=("FAN_FAILURE",)),
    "fan_slow": _scenario("one fan turns too slowly", _on_air(), _fault("fan_slow", 25, 40), alarms=("FAN_FAILURE",)),
    "aux_supply": _scenario("an auxiliary rail sags", _on_air(), _fault("aux_supply_fault", 25, 40), alarms=("AUX_SUPPLY_VOLTAGE",)),
    "input_sag": _scenario("the input sags: loads go off in order and come back", _on_air(), _fault("input_sag", 25, 45),
                           steps=110, alarms=("PWR_LOAD_SHED",)),
    "frequency_drift": _scenario("the reference drifts", _on_air(), _fault("frequency_drift", 25, 40), alarms=("REFERENCE_FREQUENCY",)),
    "fm_overdeviation": _scenario("the FM deviation goes over its limit", _on_air(), _fault("fm_overdeviation", 25, 40), dab=False,
                                  alarms=("FM_OVERDEVIATION",)),
    "fm_pilot_lost": _scenario("the stereo pilot disappears", _on_air(), _fault("fm_pilot_lost", 25, 40), dab=False,
                               alarms=("FM_PILOT_LOST",)),
    "eti_errors": _scenario("the ETI output has errors", _on_air(), _fault("eti_errors", 25, 40), alarms=("DAB_ETI_ERRORS",)),
    "edi_loss": _scenario("EDI packets are lost", _on_air(), _fault("edi_loss", 25, 40), alarms=("DAB_EDI_LOSS",)),
    "tist_lost": _scenario("the frames carry no time stamp", _on_air(), _fault("tist_lost", 25, 40), alarms=("DAB_TIST_LOST",)),
}


@dataclass
class Run:
    equipment: Equipment
    refused: list[tuple[int, str, str]]
    trace: list[dict[str, Any]]
    violations: list[str]


def random_scenario(seed: int, steps: int = 120) -> Scenario:
    """A made-up mix of orders and faults; the same seed gives the same one."""
    rng = random.Random(seed)
    orders: list[Order] = []
    for at in range(1, steps):
        roll = rng.random()
        if roll < 0.06:
            orders.append((at, "start", ()))
        elif roll < 0.18:
            orders.append((at, "on_air", ()))
        elif roll < 0.20:
            orders.append((at, rng.choice(("stop", "inhibit")), ()))
        elif roll < 0.27:
            orders.append((at, "inject", (rng.choice(FAULTS), rng.random() < 0.35)))
        elif roll < 0.33:
            orders.append((at, "clear_all", ()))
    return Scenario(f"made up from seed {seed}", tuple(orders), steps, dab=rng.random() < 0.5)


def give(equipment: Equipment, order: str, arguments: tuple[Any, ...]) -> tuple[list[str], str | None]:
    """Give one order of a scenario; the alarms it cleared and the error code when it was refused."""
    cleared: list[str] = []
    try:
        if order == "clear_all":
            for alarm_id in [a["alarm_id"] for a in equipment.alarms.values() if a["active"] and a["latched"]]:
                equipment.clear_fault(alarm_id)
                cleared.append(alarm_id)
        else:
            getattr(equipment, order)(*arguments)
    except Refused as refusal:
        return cleared, refusal.code
    return cleared, None


class Watch:
    """The safety rules of one equipment. `order` is told what became of each order; `check` looks after every step."""

    def __init__(self) -> None:
        self.allowed = False  # an accepted on_air order that nothing has taken back since
        self.latched: set[str] = set()
        self.cleared: set[str] = set()

    def order(self, order: str, closed: list[str], refused: str | None) -> None:
        self.cleared.update(closed)
        if refused is None and order != "clear_all":
            self.allowed = (self.allowed or order == "on_air") and order not in ("stop", "inhibit")

    def check(self, equipment: Equipment) -> list[str]:
        broken = []
        if equipment.radiating():
            if not self.allowed:
                broken.append("RF without an on air order")
            if equipment.latched():
                broken.append("RF with a latched fault")
            if equipment.faults & {"interlock_open"}:
                broken.append("RF with the interlock open")
        else:
            self.allowed = self.allowed and equipment.state == "TX_ACTIVE"
        if any(equipment.stages.values()) and equipment.state not in ("PREPARING", "READY_MUTED", "TX_ACTIVE", "STOPPING"):
            broken.append(f"power stages on in {equipment.state}")
        stages = list(equipment.stages.values())
        if stages != sorted(stages, reverse=True):
            broken.append("power stages out of order")
        now = {a["alarm_id"] for a in equipment.alarms.values() if a["active"] and a["latched"]}
        if self.latched - now - self.cleared:
            broken.append("a latched alarm closed by itself")
        self.latched, self.cleared = now, set()
        return broken


def run(name: str, seed: int = 1, scenario: Scenario | None = None, config: dict | None = None) -> Run:
    """Run a scenario and check the safety rules after every step."""
    scenario = scenario or SCENARIOS[name]
    equipment = Equipment(config, seed=seed, dab=scenario.dab)
    result = Run(equipment, [], [], [])
    watch = Watch()
    for step in range(1, scenario.steps + 1):
        for at, order, arguments in scenario.orders:
            if at != step:
                continue
            closed, refused = give(equipment, order, arguments)
            watch.order(order, closed, refused)
            if refused is not None:
                result.refused.append((step, order, refused))
        equipment.tick()
        result.violations += [f"{name} seed {seed} step {step}: {text}" for text in watch.check(equipment)]
        result.trace.append({"step": step, "state": equipment.state, "radiating": equipment.radiating(),
                             "drive_percent": equipment.drive_percent})
    return result


def sweep(seeds: int = 20) -> list[str]:
    """Every scenario and as many made-up ones over the seeds; the broken safety rules."""
    found: list[str] = []
    for seed in range(1, seeds + 1):
        for name in SCENARIOS:
            found += run(name, seed).violations
        for index in range(len(SCENARIOS)):
            made = seed * 1000 + index
            found += run(f"random_{made}", made, random_scenario(made)).violations
    return found
