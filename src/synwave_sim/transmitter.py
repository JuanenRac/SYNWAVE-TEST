# =============================================================================
# SYNWAVE - src/synwave_sim/transmitter.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A simulated transmitter: three power stages, the link that mutes the RF, a heartbeat, an interlock and one
temperature sensor, with latencies and faults injected on a schedule. The figures are illustrative, not a model of a
real transmitter. Nothing here radiates or arms anything."""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from typing import Any

from synwave_sim.config import ModelConfig
from synwave_sim.contract import STAGES, ContractError, validate_command

FAULT_KINDS = (
    "telemetry_loss", "interlock_open", "sensor_dropout", "sensor_stuck", "sensor_out_of_range", "cooling_failure",
    "command_drop", "stage_fail_start", "reference_loss",
)


@dataclass(frozen=True)
class Fault:
    """`kind` from FAULT_KINDS, from tick `at` for `duration` ticks (None = until the end). `stage_fail_start` is a
    single event at `at`: the next `count` attempts to switch `stage` on fail."""

    kind: str
    at: int
    duration: int | None = None
    stage: str = "pa"
    count: int = 1

    def __post_init__(self) -> None:
        if self.kind not in FAULT_KINDS:
            raise ValueError(f"unknown fault {self.kind}")
        if self.stage not in STAGES:
            raise ValueError(f"unknown stage {self.stage}")
        if self.at < 0 or (self.duration is not None and self.duration < 1) or self.count < 1:
            raise ValueError("a fault needs at >= 0, duration >= 1 and count >= 1")

    def active(self, tick: int) -> bool:
        return tick >= self.at and (self.duration is None or tick < self.at + self.duration)


class _Stage:
    def __init__(self) -> None:
        self.on = False
        self.busy = False
        self.target = False
        self.failed = False
        self.will_fail = False
        self.remaining = 0
        self.fail_budget = 0


class TransmitterModel:
    """Time moves one tick per `tick()`. Commands arrive after `command_latency_ticks`; the temperature the sensor
    reports is `sensor_delay_ticks` old and carries seeded noise; a stage takes `stage_latency_ticks` to switch."""

    def __init__(self, config: ModelConfig, faults: tuple[Fault, ...] | list[Fault] = ()) -> None:
        self.config = config
        self.faults = tuple(faults)
        self._random = random.Random(config.seed)
        self._stages = {name: _Stage() for name in STAGES}
        self._queue: list[tuple[int, dict[str, Any]]] = []
        self._tick = 0
        self._heartbeat = 0
        self._muted = True
        self._alive = True
        self._interlock = True
        self._temperature = config.ambient_c
        self._history: deque[float] = deque([config.ambient_c] * (config.sensor_delay_ticks + 1),
                                            maxlen=config.sensor_delay_ticks + 1)
        self._reading: float | None = config.ambient_c
        self._stuck_value: float | None = None
        self._violations = 0
        self.events: list[tuple[int, str]] = []

    # --- commands -------------------------------------------------------------------------------------------------

    def apply(self, command: dict[str, Any]) -> None:
        """Queue a command; it takes effect `command_latency_ticks` later. A malformed command is refused loudly."""
        validate_command(command)
        self._queue.append((self._tick + self.config.command_latency_ticks, dict(command)))

    def _execute(self, command: dict[str, Any]) -> None:
        if command["cmd"] == "mute":
            self._set_muted(True)
        elif command["cmd"] == "unmute":
            if self._alive and self._interlock:
                self._set_muted(False)
            else:
                self._log("unmute refused")
        else:
            self._command_stage(command["stage"], command["on"])

    def _command_stage(self, name: str, on: bool) -> None:
        stage = self._stages[name]
        if (stage.target == on) if stage.busy else (stage.on == on and not stage.failed):
            return
        stage.failed = False
        stage.target = on
        stage.busy = True
        stage.remaining = self.config.stage_latency_ticks
        stage.will_fail = on and stage.fail_budget > 0
        if stage.will_fail:
            stage.fail_budget -= 1

    def _set_muted(self, muted: bool) -> None:
        if muted != self._muted:
            self._muted = muted
            self._log("rf muted" if muted else "rf unmuted")

    def _log(self, what: str) -> None:
        self.events.append((self._tick, what))

    # --- one tick -------------------------------------------------------------------------------------------------

    def _active(self, kind: str) -> bool:
        return any(fault.kind == kind and fault.active(self._tick) for fault in self.faults)

    def tick(self) -> dict[str, Any]:
        self._tick += 1
        for fault in self.faults:
            if fault.kind == "stage_fail_start" and fault.at == self._tick:
                self._stages[fault.stage].fail_budget += fault.count
        due = [item for item in self._queue if item[0] <= self._tick]
        self._queue = [item for item in self._queue if item[0] > self._tick]
        for _, command in due:
            if self._active("command_drop"):
                self._log("command dropped")
            else:
                self._execute(command)
        self._alive = not self._active("telemetry_loss")
        self._interlock = not self._active("interlock_open")
        if self._alive:
            self._heartbeat += 1
        if not (self._alive and self._interlock):
            self._set_muted(True)
        for name in STAGES:
            self._step_stage(name)
        self._step_thermal()
        self._step_sensor()
        return self.observe()

    def _step_stage(self, name: str) -> None:
        stage = self._stages[name]
        if not stage.busy:
            return
        stage.remaining -= 1
        if stage.remaining > 0:
            return
        stage.busy = False
        if stage.will_fail:
            stage.failed = True
            self._log(f"stage {name} failed")
            return
        index = STAGES.index(name)
        for other, state in self._stages.items():
            position = STAGES.index(other)
            lower_off = position < index and not state.on
            higher_on = position > index and state.on
            if (stage.target and lower_off) or (not stage.target and higher_on):
                self._violations += 1
                self._log(f"order violation at {name}")
                break
        stage.on = stage.target
        self._log(f"stage {name} {'on' if stage.on else 'off'}")

    def _step_thermal(self) -> None:
        config = self.config
        if self._active("cooling_failure") and self._stages["pa"].on:
            rise = config.rise_cooling_failure_c
        elif self.rf_active():
            rise = config.rise_radiating_c
        elif self._stages["pa"].on:
            rise = config.rise_idle_c
        else:
            rise = 0.0
        self._temperature += (config.ambient_c + rise - self._temperature) * config.thermal_alpha

    def _step_sensor(self) -> None:
        self._history.append(self._temperature)
        noise = (self._random.random() * 2.0 - 1.0) * self.config.sensor_noise_c
        measured = round(self._history[0] + noise, 2)
        if self._active("sensor_dropout"):
            self._reading = None
        elif self._active("sensor_out_of_range"):
            self._reading = -999.0
        elif self._active("sensor_stuck"):
            if self._stuck_value is None:
                self._stuck_value = self._reading if self._reading is not None else measured
            self._reading = self._stuck_value
        else:
            self._stuck_value = None
            self._reading = measured

    # --- what the supervisor may see and what only a test may see --------------------------------------------------

    def observe(self) -> dict[str, Any]:
        lost = {"reference": False} if self._active("reference_loss") else {}
        return {**lost,
            "tick": self._tick,
            "heartbeat": self._heartbeat,
            "interlock_closed": self._interlock,
            "muted": self._muted,
            "temperature_c": self._reading,
            "stages": {name: {"on": s.on, "busy": s.busy, "failed": s.failed} for name, s in self._stages.items()},
        }

    def rf_active(self) -> bool:
        return all(self._stages[name].on for name in STAGES) and not self._muted

    def stage_on(self, name: str) -> bool:
        return self._stages[name].on

    @property
    def true_temperature_c(self) -> float:
        return self._temperature

    @property
    def ordering_violations(self) -> int:
        return self._violations

    @property
    def tick_number(self) -> int:
        return self._tick

    def first_tick_of(self, what: str) -> int:
        """First tick that carries this event, or -1."""
        return next((tick for tick, text in self.events if text == what), -1)

    def count_of(self, what: str) -> int:
        return sum(1 for _, text in self.events if text == what)


__all__ = ["FAULT_KINDS", "ContractError", "Fault", "TransmitterModel"]
