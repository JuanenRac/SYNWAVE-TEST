# =============================================================================
# SYNWAVE - src/synwave_sim/config.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Every tuned number of the simulated transmitter and of the reference controller, read from a JSON file.

The file is strict: an unknown key, a value of the wrong type or limits that contradict each other are refused.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from synwave_sim.contract import STAGES

DEFAULT_PATH = Path(__file__).with_name("transmitter.json")


class ConfigError(ValueError):
    """The configuration is not acceptable."""


@dataclass(frozen=True)
class ModelConfig:
    seed: int = 1234567
    ambient_c: float = 30.0
    stage_latency_ticks: int = 2
    command_latency_ticks: int = 1
    sensor_delay_ticks: int = 1
    sensor_noise_c: float = 0.05
    thermal_alpha: float = 0.08
    rise_radiating_c: float = 45.0
    rise_idle_c: float = 3.0
    rise_cooling_failure_c: float = 60.0


@dataclass(frozen=True)
class ControllerConfig:
    command_wait_ticks: int = 2
    stage_timeout_ticks: int = 8
    max_start_retries: int = 2
    retry_backoff_ticks: int = 3
    heartbeat_timeout_ticks: int = 3
    sensor_stale_ticks: int = 3
    sensor_stuck_ticks: int = 8
    temp_inhibit_c: float = 70.0
    temp_release_c: float = 65.0
    temp_trip_c: float = 85.0
    sensor_min_c: float = -20.0
    sensor_max_c: float = 150.0
    # Whether going on air needs the external time reference (DAB, single frequency networks), and the ticks emission may
    # go on after it is lost (0: none). The figure is an example.
    needs_reference: bool = False
    holdover_ticks: int = 30
    startup_order: tuple[str, ...] = field(default=STAGES)
    shutdown_order: tuple[str, ...] = field(default=tuple(reversed(STAGES)))


_MINIMUM = {
    "stage_latency_ticks": 0, "command_latency_ticks": 0, "sensor_delay_ticks": 0, "command_wait_ticks": 0,
    "stage_timeout_ticks": 1, "max_start_retries": 0, "retry_backoff_ticks": 1, "heartbeat_timeout_ticks": 1,
    "sensor_stale_ticks": 1, "sensor_stuck_ticks": 2, "holdover_ticks": 0,
}


def _build(cls: type, values: dict[str, Any], section: str):
    known = {item.name: item for item in fields(cls)}
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise ConfigError(f"{section}: unknown key {', '.join(unknown)}")
    cleaned: dict[str, Any] = {}
    for name, value in values.items():
        default = getattr(cls(), name)
        if isinstance(default, tuple):
            if not isinstance(value, (list, tuple)) or sorted(value) != sorted(STAGES):
                raise ConfigError(f"{section}.{name} must list each of {', '.join(STAGES)} once")
            cleaned[name] = tuple(value)
        elif isinstance(default, bool) and isinstance(value, bool):
            cleaned[name] = value
        elif isinstance(default, bool) or isinstance(value, bool):
            raise ConfigError(f"{section}.{name} must be {'true or false' if isinstance(default, bool) else 'a number'}")
        elif isinstance(default, int):
            if not isinstance(value, int) or value < _MINIMUM.get(name, -(2**31)):
                raise ConfigError(f"{section}.{name} must be an integer of at least {_MINIMUM.get(name, 0)}")
            cleaned[name] = value
        else:
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ConfigError(f"{section}.{name} must be a finite number")
            cleaned[name] = float(value)
    return replace(cls(), **cleaned)


def _check(model: ModelConfig, controller: ControllerConfig) -> None:
    if not controller.temp_release_c < controller.temp_inhibit_c < controller.temp_trip_c:
        raise ConfigError("temperatures must satisfy release < inhibit < trip")
    if not (controller.sensor_min_c < model.ambient_c and controller.temp_trip_c < controller.sensor_max_c):
        raise ConfigError("the sensor range must contain the ambient and the trip temperature")
    if not 0.0 < model.thermal_alpha <= 1.0:
        raise ConfigError("model.thermal_alpha must be in (0, 1]")
    if model.sensor_noise_c < 0.0:
        raise ConfigError("model.sensor_noise_c must not be negative")


def load_config(path: Path | str | None = None, model: dict[str, Any] | None = None,
                controller: dict[str, Any] | None = None) -> tuple[ModelConfig, ControllerConfig]:
    """The configuration of the file (the shipped one by default), with optional overrides on top."""
    try:
        raw = json.loads(Path(path or DEFAULT_PATH).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"cannot read the configuration: {error}") from error
    if not isinstance(raw, dict) or set(raw) - {"model", "controller"}:
        raise ConfigError("the file holds only the sections model and controller")
    for section in ("model", "controller"):
        if section in raw and not isinstance(raw[section], dict):
            raise ConfigError(f"{section} must be an object")
    model_values = {**raw.get("model", {}), **(model or {})}
    controller_values = {**raw.get("controller", {}), **(controller or {})}
    built = (_build(ModelConfig, model_values, "model"), _build(ControllerConfig, controller_values, "controller"))
    _check(*built)
    return built
