# =============================================================================
# SYNWAVE - src/synwave_sim/harness.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Runs a controller against the simulated transmitter, checking every message against the contract."""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from typing import Any

from synwave_sim.config import load_config
from synwave_sim.contract import (STATES, FAULTS, Controller, ContractError, validate_command, validate_observation)
from synwave_sim.reference_controller import ReferenceController
from synwave_sim.transmitter import Fault, TransmitterModel


class ControllerError(RuntimeError):
    """The controller on the other side of a pipe stopped answering or answered nonsense."""


class ProcessController:
    """Drives a controller that runs as another program and speaks the contract as one JSON object per line."""

    def __init__(self, argv: list[str], env: dict[str, str] | None = None, timeout: float = 20.0) -> None:
        self._timeout = timeout
        self._process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                         env=env, encoding="utf-8")

    def _call(self, message: dict[str, Any]) -> dict[str, Any]:
        process = self._process
        if process.stdin is None or process.stdout is None or process.poll() is not None:
            raise ControllerError("the controller is not running")
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()
        line = process.stdout.readline()
        if not line:
            raise ControllerError("the controller closed its output")
        reply = json.loads(line)
        if "error" in reply:
            raise ControllerError(reply["error"])
        return reply

    def step(self, observation: dict[str, Any]) -> list[dict[str, Any]]:
        return self._call({"op": "step", "observation": observation})["commands"]

    def request(self, name: str) -> bool:
        return bool(self._call({"op": "request", "name": name})["ok"])

    def status(self) -> dict[str, Any]:
        return self._call({"op": "status"})["status"]

    def close(self) -> None:
        if self._process.stdin is not None:
            self._process.stdin.close()
        try:
            self._process.wait(timeout=self._timeout)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        if self._process.stdout is not None:
            self._process.stdout.close()


class Bench:
    """One simulated transmitter and one controller. Time moves only when `run` is called. Every observation and every
    command is validated against the contract, so a controller that breaks it fails the scenario at once."""

    def __init__(self, controller: Controller | None = None, faults: tuple[Fault, ...] | list[Fault] = (),
                 model: dict[str, Any] | None = None, controller_overrides: dict[str, Any] | None = None) -> None:
        self.model_config, self.controller_config = load_config(model=model, controller=controller_overrides)
        self.model = TransmitterModel(self.model_config, faults)
        self.controller: Controller = controller if controller is not None else ReferenceController(self.controller_config)
        self.observation = self.model.observe()
        self.commands_sent: list[dict[str, Any]] = []
        self.run(1)  # the controller sees its first observation

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            validate_observation(self.observation)
            commands = self.controller.step(self.observation)
            for command in commands:
                validate_command(command)
                self.model.apply(command)
                self.commands_sent.append(command)
            self.observation = self.model.tick()

    def inject(self, kind: str, delay: int = 0, duration: int | None = None, stage: str = "pa", count: int = 1) -> None:
        """Arm a fault that starts `delay` ticks after the next one."""
        at = self.model.tick_number + 1 + delay
        self.model.faults += (Fault(kind, at, duration, stage, count),)

    def run_until(self, predicate: Callable[[], bool], limit: int = 200) -> int:
        """Ticks spent until the predicate holds, or -1 when it does not within `limit`."""
        for spent in range(limit + 1):
            if predicate():
                return spent
            self.run(1)
        return -1

    def until_state(self, state: str, limit: int = 200) -> int:
        if state not in STATES:
            raise ContractError(f"unknown state {state}")
        return self.run_until(lambda: self.state == state, limit)

    @property
    def state(self) -> str:
        return self.controller.status()["state"]

    @property
    def fault(self) -> str:
        found = self.controller.status()["fault"]
        if found not in FAULTS:
            raise ContractError(f"unknown fault {found}")
        return found

    def bring_up(self) -> bool:
        return self.controller.request("start") and self.until_state("ready") >= 0

    def go_on_air(self) -> bool:
        return self.bring_up() and self.controller.request("on_air") and self.run_until(self.model.rf_active, 20) >= 0

    def every_stage_off(self) -> bool:
        return not any(self.model.stage_on(name) for name in ("psu", "exciter", "pa"))

    def every_stage_on(self) -> bool:
        return all(self.model.stage_on(name) for name in ("psu", "exciter", "pa"))

    def stopped_in_order(self) -> bool:
        ticks = [self.model.first_tick_of(f"stage {name} off") for name in ("pa", "exciter", "psu")]
        return ticks[0] >= 0 and ticks[0] < ticks[1] < ticks[2]

    def muted_before_power_loss(self) -> bool:
        muted = self.model.first_tick_of("rf muted")
        return muted >= 0 and muted <= self.model.first_tick_of("stage pa off")
