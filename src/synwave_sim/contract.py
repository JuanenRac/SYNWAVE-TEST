# =============================================================================
# SYNWAVE - src/synwave_sim/contract.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The contract between a simulated transmitter and whatever supervises it.

Only plain data crosses it (dictionaries that are valid JSON), so a controller written in any language can sit on the
other side, for instance behind a pipe, and nothing in this package imports it. See docs/CONTRACT.md.
"""
from __future__ import annotations

import math
from typing import Any, Protocol

CONTRACT_VERSION = 1
STAGES = ("psu", "exciter", "pa")
REQUESTS = ("start", "on_air", "stop", "clear_fault")
STATES = ("off", "starting", "ready", "on_air", "shutting_down", "faulted")
FAULTS = ("none", "interlock", "telemetry_lost", "sensor_fault", "over_temperature", "stage_failure", "holdover_limit")
COMMANDS = ("stage", "mute", "unmute")


class ContractError(ValueError):
    """A message does not follow the contract."""


class Controller(Protocol):
    """What the other side offers. `step` gets the latest observation and returns the commands to send."""

    def step(self, observation: dict[str, Any]) -> list[dict[str, Any]]: ...

    def request(self, name: str) -> bool: ...

    def status(self) -> dict[str, Any]: ...


def validate_observation(observation: Any) -> None:
    """One reading of the transmitter. `temperature_c` is None when the sensor says nothing; it is never a zero then."""
    if not isinstance(observation, dict):
        raise ContractError("an observation is an object")
    expected = {"tick", "heartbeat", "interlock_closed", "muted", "temperature_c", "stages"}
    # `reference` is only sent while the external time reference is lost.
    if set(observation) - {"reference"} != expected:
        raise ContractError(f"an observation holds exactly {sorted(expected)}")
    for key in ("tick", "heartbeat"):
        if not isinstance(observation[key], int) or isinstance(observation[key], bool) or observation[key] < 0:
            raise ContractError(f"{key} must be a non-negative integer")
    if observation.get("reference", False) is not False:
        raise ContractError("reference is only sent as false")
    for key in ("interlock_closed", "muted"):
        if not isinstance(observation[key], bool):
            raise ContractError(f"{key} must be a boolean")
    value = observation["temperature_c"]
    if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)):
        raise ContractError("temperature_c must be a finite number or null")
    stages = observation["stages"]
    if not isinstance(stages, dict) or set(stages) != set(STAGES):
        raise ContractError(f"stages must hold exactly {list(STAGES)}")
    for name, stage in stages.items():
        if not isinstance(stage, dict) or set(stage) != {"on", "busy", "failed"} or not all(isinstance(v, bool) for v in stage.values()):
            raise ContractError(f"stage {name} holds the booleans on, busy and failed")


def validate_command(command: Any) -> None:
    """One order to the transmitter: switch a stage, mute the RF or ask to unmute it."""
    if not isinstance(command, dict) or command.get("cmd") not in COMMANDS:
        raise ContractError(f"a command has a cmd of {list(COMMANDS)}")
    if command["cmd"] == "stage":
        if set(command) != {"cmd", "stage", "on"} or command["stage"] not in STAGES or not isinstance(command["on"], bool):
            raise ContractError("a stage command holds stage (psu, exciter or pa) and on (boolean)")
    elif set(command) != {"cmd"}:
        raise ContractError(f"{command['cmd']} takes no other field")
