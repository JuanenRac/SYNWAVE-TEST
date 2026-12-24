# =============================================================================
# SYNWAVE - src/synwave_sim/equipment_config.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The figures of the simulated equipment, read strictly: every key is required, none is unknown, and limits that
contradict each other are refused. The shipped values are invented examples, not figures of a real transmitter."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

from synwave_sim.config import ConfigError

DEFAULT_PATH = Path(__file__).with_name("equipment.json")
INTEGERS = {
    "seed", "period_ms", "freshness_ms", "mute_confirm_ms", "silence_ticks", "return_ticks", "capacity_units",
    "default_service_units", "foldback_min_percent", "foldback_step_percent", "reading_stale_ticks", "ramp_ticks",
    "rail_timeout_ticks", "count",
    "no_content_off_ticks", "content_return_ticks", "ramp_percent", "start_ticks", "next_ticks", "restore_ticks",
}
TEXTS = {"ensemble_id", "ensemble_label", "block"}
Config = dict[str, dict[str, float]]


def _read(path: Path | str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError(f"cannot read the configuration: {error}") from error


def _check(c: Config) -> None:
    chain, pa, supply = c["chain"], c["pa"], c["supply"]
    rules = {
        "chain.freshness_ms must not be shorter than chain.period_ms": 0 < chain["period_ms"] <= chain["freshness_ms"],
        "chain.mute_confirm_ms must not be shorter than chain.period_ms": chain["mute_confirm_ms"] >= chain["period_ms"],
        "audio ticks must be at least 1": c["audio"]["silence_ticks"] >= 1 and c["audio"]["return_ticks"] >= 1,
        "audio: the time without content must be longer than the silence, and the return at least 1 tick":
            c["audio"]["no_content_off_ticks"] > 0 and c["audio"]["content_return_ticks"] >= 1,
        "audio.ramp_percent must be from 1 to 100": 1 <= c["audio"]["ramp_percent"] <= 100,
        "mux: a service must fit in the capacity": 0 < c["mux"]["default_service_units"] <= c["mux"]["capacity_units"],
        "pa: nominal < forward trip": 0 < pa["nominal_power_w"] < pa["forward_trip_w"],
        "pa: reflected release < foldback < trip": 0 < pa["reflected_release_w"] < pa["reflected_foldback_w"] < pa["reflected_trip_w"],
        "pa: temperature release < foldback < trip":
            pa["temperature_ambient_c"] < pa["temperature_release_c"] < pa["temperature_foldback_c"] < pa["temperature_trip_c"],
        "pa.temperature_alpha must be in (0, 1]": 0 < pa["temperature_alpha"] <= 1,
        "pa: foldback percentages must be from 1 to 100":
            1 <= pa["foldback_min_percent"] <= 100 and 1 <= pa["foldback_step_percent"] <= 100,
        "pa.reading_stale_ticks must be at least 1": pa["reading_stale_ticks"] >= 1,
        "supply: the voltage must be inside its window": 0 < supply["voltage_min_v"] < supply["voltage_v"] < supply["voltage_max_v"],
        "supply: the rail must have time to come up": 1 <= supply["ramp_ticks"] < supply["rail_timeout_ticks"],
        "reference: the periods must not be negative": min(c["reference"].values()) >= 0,
        "fans: between 1 and 16, turning when commanded":
            1 <= c["fans"]["count"] <= 16 and c["fans"]["max_rpm"] > 0 and 0 < c["fans"]["minimum_percent"] <= 100,
        "fans.slow_factor must be between 0 and 0.8": 0 < c["fans"]["slow_factor"] < 0.8,
        "shed: sag < below < above, the sag under the threshold and the return over it":
            0 < c["shed"]["sag_voltage_v"] < c["shed"]["below_v"] < c["shed"]["above_v"] < c["mains"]["carrier_voltage_v"],
        "shed: every wait is at least 1 tick": min(c["shed"][name] for name in ("start_ticks", "next_ticks", "restore_ticks")) >= 1,
        "mains: voltages and efficiencies must be positive":
            c["mains"]["voltage_v"] > c["mains"]["noise_v"] >= 0 and c["mains"]["carrier_voltage_v"] > 0
            and 0 < c["mains"]["efficiency"] <= 1 and 0 < c["mains"]["carrier_efficiency"] <= 1,
        "rails.fault_factor must be below 1": 0 < c["rails"]["fault_factor"] < 1,
        "mux: DAB mode I has 864 capacity units": c["mux"]["capacity_units"] <= 864,
        "fm: the deviations must be positive and fit in the limit":
            0 < c["fm"]["pilot_deviation_khz"] + c["fm"]["rds_deviation_khz"] + c["fm"]["audio_deviation_khz"] <= c["fm"]["deviation_limit_khz"],
    }
    for message, held in rules.items():
        if not held:
            raise ConfigError(message)


def load_equipment_config(path: Path | str | None = None, overrides: dict[str, dict[str, Any]] | None = None) -> Config:
    """The configuration of a file (the shipped one by default) with optional overrides of single values on top."""
    shape = _read(DEFAULT_PATH)
    raw = copy.deepcopy(_read(path)) if path is not None else copy.deepcopy(shape)
    if not isinstance(raw, dict) or set(raw) != set(shape):
        raise ConfigError(f"the file holds exactly the sections {', '.join(shape)}")
    for section, values in (overrides or {}).items():
        if section not in raw:
            raise ConfigError(f"unknown section {section}")
        raw[section] = {**raw[section], **values}
    for section, keys in shape.items():
        if not isinstance(raw[section], dict) or set(raw[section]) != set(keys):
            raise ConfigError(f"{section} holds exactly {', '.join(keys)}")
        for name, value in raw[section].items():
            if name in TEXTS:
                if not isinstance(value, str) or not value:
                    raise ConfigError(f"{section}.{name} must be a text")
                continue
            number = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            if not number or (name in INTEGERS and not isinstance(value, int)):
                raise ConfigError(f"{section}.{name} must be {'a whole' if name in INTEGERS else 'a finite'} number")
    _check(raw)
    return raw
