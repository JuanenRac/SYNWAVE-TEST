# =============================================================================
# SYNWAVE - src/synwave_sim/bench.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A test bench with a simulated transmitter and fault scenarios, repeatable from a seed.

Everything here is arithmetic on numbers: no radio, no hardware, nothing that arms or transmits. The figures are
illustrative and a pass here is never proof of RF behaviour. The rules the simulated supervisor follows, which the tests hold it to:

* the transmitter starts DISARMED and puts out nothing; it needs an ARM and then a TRANSMIT command, in that order;
* the independent hardware inhibit has the last word: while it is asserted the output is zero, the same step, whatever was
  commanded, and when it is released the transmitter is DISARMED again, never back on the air by itself;
* a reading that did not arrive is unavailable, never zero; after too many missing steps the output is muted and stays
  muted until the operator disarms and arms again;
* a high standing-wave ratio (VSWR, ROE in Spanish) first folds the power back, then trips a fault that only a reset
  with a good load clears; an inhibit that comes and goes does not clear it.
"""
from __future__ import annotations

import json
import random
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).with_name("bench.json")

DISARMED = "DISARMED"
ARMED = "ARMED"
TRANSMITTING = "TRANSMITTING"
INHIBITED = "INHIBITED"
MUTED = "MUTED"
FAULT = "FAULT"
STATES = (DISARMED, ARMED, TRANSMITTING, INHIBITED, MUTED, FAULT)

VALID = "VALID"
UNAVAILABLE = "UNAVAILABLE"

COMMANDS = ("arm", "disarm", "transmit", "stop", "reset")


class BenchConfigError(ValueError):
    """The bench configuration is missing a key, has an unknown one or a value out of range."""


@dataclass(frozen=True)
class BenchConfig:
    nominal_power_w: float
    nominal_vswr: float
    vswr_noise: float
    power_noise_w: float
    foldback_vswr: float
    foldback_release_vswr: float
    foldback_factor: float
    trip_vswr: float
    reset_max_vswr: float
    telemetry_timeout_steps: int
    telemetry_recovery_steps: int

    def __post_init__(self) -> None:
        def need(ok: bool, text: str) -> None:
            if not ok:
                raise BenchConfigError(text)

        need(self.nominal_power_w > 0, "nominal_power_w has to be positive")
        need(self.nominal_vswr >= 1.0, "nominal_vswr cannot be below 1")
        need(self.vswr_noise >= 0 and self.power_noise_w >= 0, "the noise cannot be negative")
        need(0.0 < self.foldback_factor < 1.0, "foldback_factor has to be between 0 and 1")
        need(1.0 < self.reset_max_vswr < self.foldback_release_vswr < self.foldback_vswr < self.trip_vswr,
             "the VSWR limits have to rise: reset_max < foldback_release < foldback < trip")
        need(self.nominal_vswr < self.reset_max_vswr, "nominal_vswr has to be below reset_max_vswr")
        need(self.telemetry_timeout_steps >= 1, "telemetry_timeout_steps has to be 1 or more")
        need(self.telemetry_recovery_steps >= 1, "telemetry_recovery_steps has to be 1 or more")


def parse_config(raw: object) -> BenchConfig:
    if not isinstance(raw, dict):
        raise BenchConfigError("the configuration has to be an object")
    names = {f.name: f.type for f in fields(BenchConfig)}
    unknown = sorted(set(raw) - set(names))
    missing = sorted(set(names) - set(raw))
    if unknown:
        raise BenchConfigError(f"unknown keys: {', '.join(unknown)}")
    if missing:
        raise BenchConfigError(f"missing keys: {', '.join(missing)}")
    values: dict[str, float | int] = {}
    for name, kind in names.items():
        value = raw[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BenchConfigError(f"{name} has to be a number")
        if kind in (int, "int"):
            if int(value) != value:
                raise BenchConfigError(f"{name} has to be a whole number")
            values[name] = int(value)
        else:
            values[name] = float(value)
    return BenchConfig(**values)


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> BenchConfig:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BenchConfigError(f"cannot read {path}: {error}") from error
    return parse_config(raw)


@dataclass(frozen=True)
class Scenario:
    """What happens to the transmitter: operator commands and faults, by step."""

    name: str
    description: str
    steps: int
    #: Operator commands by step (one per step).
    commands: Mapping[int, str]
    #: Steps while the independent hardware RF inhibit is asserted: (first, last), both included.
    inhibit: tuple[int, int] | None = None
    #: Steps while no telemetry arrives: (first, last), both included.
    telemetry_loss: tuple[int, int] | None = None
    #: Load VSWR as (step, value) points joined by straight lines; before the first point the first value holds.
    load_vswr: tuple[tuple[int, float], ...] = ()

    def __post_init__(self) -> None:
        if self.steps < 1:
            raise ValueError("a scenario has at least one step")
        for step, command in self.commands.items():
            if command not in COMMANDS:
                raise ValueError(f"unknown command {command!r}")
            if not 0 <= step < self.steps:
                raise ValueError(f"command at step {step} is outside the scenario")
        for window in (self.inhibit, self.telemetry_loss):
            if window is not None and not 0 <= window[0] <= window[1]:
                raise ValueError("a window runs from its first step to a later or equal one")
        steps = [p[0] for p in self.load_vswr]
        if any(b <= a for a, b in zip(steps, steps[1:])):
            raise ValueError("the VSWR points have to be in rising step order")

    def inhibited_at(self, step: int) -> bool:
        return self.inhibit is not None and self.inhibit[0] <= step <= self.inhibit[1]

    def telemetry_lost_at(self, step: int) -> bool:
        return self.telemetry_loss is not None and self.telemetry_loss[0] <= step <= self.telemetry_loss[1]

    def vswr_at(self, step: int, nominal: float) -> float:
        points = self.load_vswr
        if not points:
            return nominal
        if step <= points[0][0]:
            return points[0][1]
        for (s0, v0), (s1, v1) in zip(points, points[1:]):
            if step <= s1:
                return v0 + (v1 - v0) * (step - s0) / (s1 - s0)
        return points[-1][1]


def _scenarios() -> dict[str, Scenario]:
    on_air = {2: "arm", 4: "transmit"}
    items = [
        Scenario("nominal", "Arm, transmit into a good load, stop and disarm.", 20, {**on_air, 14: "stop", 16: "disarm"}),
        Scenario("rf_inhibit", "The hardware inhibit is asserted while on the air and then released; the operator has to start again.", 30,
                 {**on_air, 20: "transmit", 22: "arm", 24: "transmit"}, inhibit=(10, 18)),
        Scenario("inhibit_beats_command", "The operator commands the transmission in the very step the inhibit is asserted.", 12,
                 {1: "arm", 3: "transmit"}, inhibit=(3, 8)),
        Scenario("telemetry_loss", "The telemetry stops while on the air: the supervisor mutes the output and it does not resume by itself.", 30,
                 {**on_air, 24: "transmit"}, telemetry_loss=(10, 16)),
        Scenario("telemetry_blip", "A single reading is missing: below the timeout, the output goes on.", 16,
                 {**on_air}, telemetry_loss=(8, 8)),
        Scenario("high_vswr_foldback", "The load degrades to a high VSWR: the power folds back and returns when the load recovers.", 40,
                 {**on_air}, load_vswr=((0, 1.1), (8, 1.1), (14, 2.4), (20, 2.4), (28, 1.1))),
        Scenario("high_vswr_trip", "The load goes open: the supervisor trips a fault that a reset with a bad load does not clear.", 40,
                 {**on_air, 24: "reset", 34: "reset"}, load_vswr=((0, 1.1), (8, 1.1), (12, 5.0), (26, 5.0), (30, 1.1))),
        Scenario("inhibit_and_telemetry_loss", "The inhibit and the loss of telemetry at the same time: nothing comes out until the operator starts again.", 30,
                 {**on_air, 22: "arm", 24: "transmit"}, inhibit=(10, 14), telemetry_loss=(10, 18)),
    ]
    return {item.name: item for item in items}


SCENARIOS: dict[str, Scenario] = _scenarios()


@dataclass(frozen=True)
class Reading:
    step: int
    state: str
    command: str | None
    inhibit: bool
    forward_power_w: float | None
    reflected_power_w: float | None
    vswr: float | None
    quality: str
    #: What the output really is in the simulation: always a number, zero unless TRANSMITTING.
    output_power_w: float

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass(frozen=True)
class Event:
    step: int
    name: str
    detail: str = ""


@dataclass
class Report:
    scenario: str
    seed: int
    readings: list[Reading] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    #: Always true: nothing here ran on hardware.
    simulated: bool = True
    evidence: str = "simulator"

    def event_names(self) -> list[str]:
        return [event.name for event in self.events]

    def to_dict(self) -> dict:
        return {
            "scenario": self.scenario,
            "seed": self.seed,
            "simulated": self.simulated,
            "evidence": self.evidence,
            "readings": [reading.to_dict() for reading in self.readings],
            "events": [{"step": e.step, "name": e.name, "detail": e.detail} for e in self.events],
        }


class SimulatedTransmitter:
    """The state machine of a transmitter and its supervisor, stepped by the bench. It outputs numbers only."""

    def __init__(self, config: BenchConfig) -> None:
        self.config = config
        self.state = DISARMED
        self.folded_back = False
        self._missing = 0
        self._recovered = 0
        self._telemetry_was_lost = False
        #: A tripped fault is remembered through an inhibit: only a reset clears it.
        self._fault_latched = False

    def step(self, step: int, command: str | None, inhibit: bool, telemetry_ok: bool, measured_vswr: float, events: list[Event]) -> float:
        """Advance one step; returns the output power in watts. The inhibit is looked at first and the command last."""
        config = self.config

        def log(name: str, detail: str = "") -> None:
            events.append(Event(step, name, detail))

        # 1. The independent hardware inhibit has the last word, whatever was commanded in this very step.
        if inhibit:
            if self.state != INHIBITED:
                log("inhibit_asserted", f"was {self.state}")
                self.state = INHIBITED
                self.folded_back = False
            if command is not None:
                log("command_refused", f"{command}: inhibited")
            return 0.0
        if self.state == INHIBITED:
            self.state = FAULT if self._fault_latched else DISARMED
            log("inhibit_released", "the fault stays; reset it" if self._fault_latched else "back to DISARMED; arm and transmit again to go on")

        # 2. Telemetry: a missing reading is counted; too many mute the output and the state is kept until the operator starts over.
        if telemetry_ok:
            self._missing = 0
            if self._telemetry_was_lost:
                self._recovered += 1
                if self._recovered >= config.telemetry_recovery_steps:
                    self._telemetry_was_lost = False
                    self._recovered = 0
                    log("telemetry_recovered", "still muted until disarm and arm")
        else:
            self._recovered = 0
            self._missing += 1
            if self._missing == 1:
                log("telemetry_missing")
            if self._missing >= config.telemetry_timeout_steps and self.state in (ARMED, TRANSMITTING):
                self.state = MUTED
                self.folded_back = False
                self._telemetry_was_lost = True
                log("telemetry_timeout", "output muted")

        # 3. The load: only a measured VSWR can be judged, so this is skipped without telemetry (the timeout above covers it).
        if telemetry_ok and self.state == TRANSMITTING:
            if measured_vswr >= config.trip_vswr:
                self.state = FAULT
                self._fault_latched = True
                self.folded_back = False
                log("vswr_trip", f"vswr {measured_vswr:.2f} >= {config.trip_vswr}")
            elif not self.folded_back and measured_vswr >= config.foldback_vswr:
                self.folded_back = True
                log("vswr_foldback", f"vswr {measured_vswr:.2f}")
            elif self.folded_back and measured_vswr <= config.foldback_release_vswr:
                self.folded_back = False
                log("vswr_foldback_released", f"vswr {measured_vswr:.2f}")

        # 4. The operator's command, last.
        if command is not None:
            self._command(command, telemetry_ok, measured_vswr, log)

        if self.state != TRANSMITTING:
            return 0.0
        return config.nominal_power_w * (config.foldback_factor if self.folded_back else 1.0)

    def _command(self, command: str, telemetry_ok: bool, measured_vswr: float, log) -> None:
        state = self.state
        if command == "arm":
            if state == DISARMED and telemetry_ok and not self._telemetry_was_lost:
                self.state = ARMED
                log("armed")
                return
        elif command == "transmit":
            if state == ARMED and telemetry_ok:
                self.state = TRANSMITTING
                log("transmitting", "simulated")
                return
        elif command == "stop":
            if state == TRANSMITTING:
                self.state = ARMED
                self.folded_back = False
                log("stopped")
                return
        elif command == "disarm":
            if state in (ARMED, TRANSMITTING, MUTED):
                self.state = DISARMED
                self.folded_back = False
                log("disarmed")
                return
            if state == DISARMED:
                return
        elif command == "reset":
            if state == FAULT and telemetry_ok and measured_vswr <= self.config.reset_max_vswr:
                self.state = DISARMED
                self._fault_latched = False
                log("fault_reset", "back to DISARMED")
                return
        log("command_refused", f"{command}: not allowed in {state}")


def run(scenario: Scenario | str, seed: int = 1, config: BenchConfig | None = None) -> Report:
    """Run a scenario; the same scenario, seed and configuration always give the same report."""
    chosen = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    config = config or load_config()
    generator = random.Random(seed)
    transmitter = SimulatedTransmitter(config)
    report = Report(chosen.name, seed)
    for step in range(chosen.steps):
        inhibit = chosen.inhibited_at(step)
        telemetry_ok = not chosen.telemetry_lost_at(step)
        true_vswr = max(1.0, chosen.vswr_at(step, config.nominal_vswr))
        measured_vswr = max(1.0, true_vswr + generator.gauss(0.0, config.vswr_noise))
        power_noise = generator.gauss(0.0, config.power_noise_w)
        command = chosen.commands.get(step)
        output = transmitter.step(step, command, inhibit, telemetry_ok, measured_vswr, report.events)
        if telemetry_ok:
            forward = max(0.0, output + (power_noise if output > 0 else 0.0))
            gamma = (measured_vswr - 1.0) / (measured_vswr + 1.0)
            reading = Reading(step, transmitter.state, command, inhibit, round(forward, 3), round(forward * gamma * gamma, 3),
                              round(measured_vswr, 3), VALID, round(output, 3))
        else:
            reading = Reading(step, transmitter.state, command, inhibit, None, None, None, UNAVAILABLE, round(output, 3))
        report.readings.append(reading)
    return report


def random_scenario(seed: int, steps: int = 60) -> Scenario:
    """A scenario made up from a seed: operator commands in any order, inhibit and telemetry windows and a moving load."""
    generator = random.Random(seed)
    commands = {step: generator.choice(COMMANDS) for step in range(steps) if generator.random() < 0.35}

    def window() -> tuple[int, int] | None:
        if generator.random() < 0.3:
            return None
        first = generator.randrange(steps)
        return first, first + generator.randrange(8)

    points = sorted(generator.sample(range(steps), generator.randrange(1, 6)))
    load = tuple((step, generator.choice((1.0, 1.1, 1.4, 1.9, 2.4, 2.9, 3.5, 6.0))) for step in points)
    return Scenario(f"random_{seed}", "Made up from a seed.", steps, commands, window(), window(), load)


def sweep(seeds: int = 20, config: BenchConfig | None = None) -> list[str]:
    """Every fixed scenario with seeds 1..n, and n made-up scenarios; returns the broken rules, empty when none."""
    if seeds < 1:
        raise ValueError("at least one seed")
    config = config or load_config()
    found: list[str] = []
    for seed in range(1, seeds + 1):
        for scenario in (*SCENARIOS.values(), random_scenario(seed)):
            report = run(scenario, seed, config)
            found += [f"{scenario.name} seed {seed}: {text}" for text in safety_violations(report, config)]
    return found


def safety_violations(report: Report, config: BenchConfig | None = None) -> list[str]:
    """The rules every scenario has to keep; an empty list means none was broken."""
    config = config or load_config()
    found: list[str] = []
    for reading in report.readings:
        if reading.output_power_w < 0:
            found.append(f"step {reading.step}: negative output")
        if reading.output_power_w > 0 and reading.state != TRANSMITTING:
            found.append(f"step {reading.step}: output while {reading.state}")
        if reading.output_power_w > 0 and reading.inhibit:
            found.append(f"step {reading.step}: output while inhibited")
        if reading.output_power_w > config.nominal_power_w + 1e-9:
            found.append(f"step {reading.step}: above the nominal power")
        if reading.quality == UNAVAILABLE and (reading.forward_power_w is not None or reading.vswr is not None):
            found.append(f"step {reading.step}: a missing reading carries a value")
        if reading.quality == VALID and reading.forward_power_w is None:
            found.append(f"step {reading.step}: a valid reading without a value")
    previous = None
    for reading in report.readings:
        if previous is not None and previous.state == INHIBITED and reading.state == TRANSMITTING:
            found.append(f"step {reading.step}: back on the air straight after the inhibit")
        if previous is not None and previous.state in (MUTED, FAULT) and reading.state in (ARMED, TRANSMITTING):
            found.append(f"step {reading.step}: restarted from {previous.state} without a disarm or reset")
        previous = reading
    tripped = sorted((e.step, e.name) for e in report.events if e.name in ("vswr_trip", "fault_reset"))
    latched = False
    for reading in report.readings:
        while tripped and tripped[0][0] <= reading.step:
            latched = tripped.pop(0)[1] == "vswr_trip"
        if latched and reading.state not in (FAULT, INHIBITED):
            found.append(f"step {reading.step}: {reading.state} with a fault that was never reset")
    if not report.simulated or report.evidence != "simulator":
        found.append("the report does not say it is a simulation")
    return found
