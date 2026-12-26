# =============================================================================
# SYNWAVE - src/synwave_sim/instruments.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The readings of the simulated equipment in the shapes of SYNWAVE-CORE: one telemetry document per quantity of the
catalog (amplifier, its supply, the supply of the carrier, temperatures, fans, frequency and reference, FM, DAB,
system) and the FM and DAB snapshots with the multiplex and its ETI and EDI outputs.

Every figure is made up from the state of the simulator and the seed, and says `SIMULATED`: none is a measurement.
The same configuration, seed and orders give the same readings. A figure that cannot be read is `null`, never zero.
"""
from __future__ import annotations

import hashlib
import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from synwave_sim.equipment import Equipment

ORIGIN = "SIMULATED"
CATALOG_VERSION = "1.2"
SNAPSHOT_VERSION = "1.0"
FRAME_MS = 24  # transmission frame of DAB mode I, as counted by ETI
ETI_FRAME_BYTES = 6144
TIST_TICKS_PER_MS = 16384
RAILS = ("compute", "fpga", "general", "dac_module", "safety")
SPECTRUM_STEP_HZ = 1000
SPECTRUM_POINTS = 61


def vswr(forward_w: float, reflected_w: float) -> float | None:
    """The standing wave ratio of the two powers, or None without forward power."""
    if forward_w <= 0 or not 0 <= reflected_w < forward_w:
        return None
    ratio = math.sqrt(reflected_w / forward_w)
    return (1 + ratio) / (1 - ratio)


class Instruments:
    """What the equipment can read about itself. `advance` moves one step; `read` takes the readings of that step, and
    `telemetry`, `fm_snapshot` and `dab_snapshot` give them their public shapes."""

    def __init__(self, equipment: Equipment) -> None:
        self.equipment = equipment
        self.energy_wh = 0.0
        self.counters = {"eti_frames": 0, "eti_crc_errors": 0, "fic_errors": 0, "edi_packets": 0, "edi_lost": 0,
                         "input_losses": 0}
        self._elapsed_ms = 0
        self._input_was_lost = False
        self._fan_turning_ms: dict[int, int] = {}

    # --- one step -------------------------------------------------------------------------------------------------

    def advance(self) -> None:
        equipment = self.equipment
        fans = self.fans()
        self.energy_wh += self.total_power_w(fans) * equipment.period_ms / 3_600_000
        for index, fan in enumerate(fans, 1):
            if fan["speed_rpm"]:
                self._fan_turning_ms[index] = self._fan_turning_ms.get(index, 0) + equipment.period_ms
        before = self._elapsed_ms // FRAME_MS
        self._elapsed_ms += equipment.period_ms
        frames = self._elapsed_ms // FRAME_MS - before
        lost = "dab_input_lost" in equipment.faults and bool(equipment.services)
        if lost and not self._input_was_lost:
            self.counters["input_losses"] += 1
        self._input_was_lost = lost
        if not equipment.services:
            return
        counters, faults = self.counters, equipment.faults
        counters["eti_frames"] += frames
        counters["edi_packets"] += frames
        if "eti_errors" in faults:
            counters["eti_crc_errors"] += 1
            counters["fic_errors"] += frames
        if "edi_loss" in faults:
            counters["edi_lost"] += max(1, frames // 4)

    # --- what is read ---------------------------------------------------------------------------------------------

    def _noise(self, name: str, amount: float, step: int | None = None) -> float:
        """Small variation that depends only on the seed, the step and the name, so that reading twice gives the same."""
        key = f"{self.equipment.seed}:{self.equipment.step if step is None else step}:{name}".encode()
        return (int.from_bytes(hashlib.blake2b(key, digest_size=4).digest(), "big") / 0xFFFFFFFF * 2 - 1) * amount

    def fans(self) -> list[dict[str, Any]]:
        equipment = self.equipment
        fans, pa = equipment.config["fans"], equipment.config["pa"]
        temperature, ambient = equipment.plant["temperature_c"], pa["temperature_ambient_c"]
        command = 0.0
        if equipment.stages["pa"] or temperature > ambient + fans["start_above_ambient_c"]:
            command = min(100.0, max(fans["minimum_percent"],
                                     (temperature - ambient) / (pa["temperature_foldback_c"] - ambient) * 100))
        found = []
        for index in range(1, fans["count"] + 1):
            speed = command / 100 * fans["max_rpm"]
            if "cooling_failure" in equipment.faults or ("fan_failure" in equipment.faults and index == 1):
                speed = 0.0
            elif "fan_slow" in equipment.faults and index == 2:
                speed *= fans["slow_factor"]
            if speed:
                speed += self._noise(f"fan{index}", fans["speed_noise_rpm"])
            if not command:
                state = "off"
            elif not speed:
                state = "stopped"
            else:
                state = "slow" if speed < command / 100 * fans["max_rpm"] * 0.8 else "ok"
            found.append({"state": state, "command_percent": round(command, 1), "speed_rpm": round(speed, 0),
                          "current_a": round(speed / fans["max_rpm"] * fans["current_max_a"], 3)})
        return found

    def rails(self) -> dict[str, tuple[float, float]]:
        """(voltage, current) of each rail of the electronics."""
        equipment = self.equipment
        rails = equipment.config["rails"]
        busy = 1.2 if equipment.stages["exciter"] else 1.0
        found = {}
        for name in RAILS:
            nominal, load = rails[f"{name}_v"], rails[f"{name}_a"]
            failed = name == "general" and "aux_supply_fault" in equipment.faults
            voltage = nominal * (rails["fault_factor"] if failed else 1.0) + self._noise(name, rails["noise_v"])
            found[name] = (voltage, load * busy + self._noise(name + "a", rails["noise_a"]))
        return found

    def carrier_power_w(self, rails: dict[str, tuple[float, float]], fans: list[dict[str, Any]]) -> float:
        """What the supply of the carrier draws: the rails, the fans and its own losses."""
        mains, config = self.equipment.config["mains"], self.equipment.config["fans"]
        direct = sum(v * a for v, a in rails.values()) + sum(f["current_a"] for f in fans) * config["voltage_v"]
        return direct / mains["carrier_efficiency"]

    def total_power_w(self, fans: list[dict[str, Any]], carrier_w: float | None = None) -> float:
        """What the whole equipment takes from the mains."""
        plant, mains = self.equipment.plant, self.equipment.config["mains"]
        if carrier_w is None:
            carrier_w = self.carrier_power_w(self.rails(), fans)
        return (plant["voltage_v"] * plant["current_a"] + carrier_w) / mains["efficiency"] + mains["standby_w"]

    def clock(self) -> dict[str, Any]:
        equipment = self.equipment
        clock, faults = equipment.config["clock"], equipment.faults
        lost = "reference_lost" in faults
        age = 0.0
        if lost and equipment.reference_lost_step is not None:
            age = (equipment.step - equipment.reference_lost_step) * equipment.period_ms / 1000
        error = clock["locked_error_ppb"] + self._noise("ppb", clock["noise_ppb"]) + age * clock["holdover_drift_ppb_s"]
        if "frequency_drift" in faults:
            error += clock["drift_fault_ppb"]
        band = "dab" if equipment.services else "fm"
        return {"source": "NONE" if lost else "GNSS", "locked": not lost and "frequency_drift" not in faults,
                "holdover_age_s": round(age, 1), "error_ppb": round(error, 3),
                "carrier_hz": round(equipment.config[band]["frequency_mhz"] * 1e6),
                "satellites": 0 if lost else int(clock["satellites"])}

    def fm(self) -> dict[str, Any]:
        """The FM multiplex: the figures of the generator are missing while the exciter is off."""
        equipment = self.equipment
        fm, faults, rds = equipment.config["fm"], equipment.faults, equipment.rds
        level = equipment.audio["levels"][equipment.audio["active"]]
        left, right = (round(max(-90.0, level + self._noise(side, 0.6)), 2) for side in ("left", "right"))
        audible = max(left, right) > equipment.config["audio"]["silence_dbfs"]
        found: dict[str, Any] = {"source": equipment.audio["active"], "left_dbfs": left, "right_dbfs": right,
                                 "silence": not audible, "exciter": equipment.stages["exciter"], "rds": dict(rds),
                                 "rds_injecting": rds["enabled"] and "rds_fault" not in faults}
        if not equipment.stages["exciter"]:
            return found
        pilot = 0.0 if "fm_pilot_lost" in faults else fm["pilot_deviation_khz"] + self._noise("pilot", 0.05)
        subcarrier = fm["rds_deviation_khz"] + self._noise("rds", 0.02) if found["rds_injecting"] else 0.0
        if "fm_overdeviation" in faults:
            peak = fm["deviation_limit_khz"] * 1.1 + self._noise("peak", 0.5)
        else:
            programme = 0.0
            if audible:
                gain = 10 ** ((max(left, right) - equipment.config["audio"]["level_dbfs"]) / 20)
                programme = fm["audio_deviation_khz"] * gain
            peak = min(fm["deviation_limit_khz"], programme + pilot + subcarrier + self._noise("peak", 0.5))
        found.update({
            "peak_hz": round(max(0.0, peak) * 1000), "pilot_hz": round(pilot * 1000), "rds_hz": round(subcarrier * 1000),
            "mpx_power_dbr": round(fm["mpx_power_dbr"] + self._noise("mpx", 0.2) if audible else -20.0, 2),
            # What the spectrum is drawn from; it is only drawn when somebody asks for it.
            "spectrum_of": (equipment.step, audible, pilot > 0, found["rds_injecting"]),
        })
        return found

    def spectrum(self, step: int, audible: bool, pilot: bool, rds: bool) -> list[float]:
        """The level in dB relative to full deviation, one point per kHz from 0 to 60 kHz, as at `step`."""
        levels = []
        for khz in range(SPECTRUM_POINTS):
            level = -80.0
            if audible and khz <= 15:  # sum of both channels
                level = -18.0 - khz * 1.6
            elif audible and pilot and 23 <= khz <= 53:  # difference, around 38 kHz
                level = -28.0 - abs(khz - 38) * 1.4
            if khz == 19 and pilot:
                level = -21.0
            if rds and 55 <= khz <= 59:
                level = -31.0 - abs(khz - 57) * 5.0
            levels.append(round(level + self._noise(f"bin{khz}", 1.5, step), 1))
        return levels

    def dab(self) -> dict[str, Any] | None:
        """The services of the ensemble and the counters of its outputs, or None without services."""
        equipment = self.equipment
        if not equipment.services:
            return None
        entries, start = [], 0
        for name, units in equipment.services.items():
            entries.append((name, start, units, not equipment.service_lost(name)))
            start += units
        tist = None
        if "tist_lost" not in equipment.faults:
            tist = round(equipment.config["dab"]["tist_offset_ms"] + self._noise("tist", 0.05), 3)
        return {"entries": entries, "used_cu": start, "tist_offset_ms": tist, **self.counters}

    def read(self) -> dict[str, Any]:
        """Everything as it is now; the public shapes are built from this when they are asked for."""
        equipment, pa = self.equipment, self.equipment.config["pa"]
        fans, rails, plant = self.fans(), self.rails(), equipment.plant
        carrier = self.carrier_power_w(rails, fans)
        ambient = pa["temperature_ambient_c"]
        rise = plant["temperature_c"] - ambient
        load = equipment.drive_percent / 100 if equipment.radiating() else 0.0
        mains = equipment.config["mains"]

        def degrees(value: float, name: str) -> float:
            return round(value + self._noise(name, 0.1), 2)

        return {
            "plant": dict(plant), "radiating": equipment.radiating(), "pa_powered": equipment.stages["pa"],
            "input_v": equipment.input_voltage_v(), "load_shed": equipment.shed_level,
            "fan_hours": {index: self._fan_turning_ms.get(index, 0) // 3_600_000 for index in range(1, len(fans) + 1)},
            "drive": load, "fans": fans, "rails": rails, "carrier_power_w": carrier,
            "total_power_w": self.total_power_w(fans, carrier), "energy_wh": self.energy_wh, "clock": self.clock(),
            "fm": self.fm(), "dab": self.dab(), "uptime_s": round(equipment.step * equipment.period_ms / 1000, 1),
            "faults": frozenset(equipment.faults), "services": bool(equipment.services),
            "mains_v": round(mains["voltage_v"] + self._noise("mains", mains["noise_v"]), 2),
            "temperatures": {
                "board": degrees(ambient + 6.0, "board"), "compute": degrees(ambient + 14.0, "compute"),
                "fpga": degrees(ambient + 18.0, "fpga"), "dac": degrees(ambient + 9.0, "dac"),
                "clock": degrees(ambient + 7.0, "clock"), "inlet": degrees(ambient, "inlet"),
                "outlet": degrees(ambient + rise * 0.4, "outlet"), "heatsink": degrees(ambient + rise * 0.7, "sink"),
                "psu": degrees(ambient + 4.0 + 12.0 * load, "psu"),
                "heatsink_base": degrees(ambient + rise * 0.6, "base"), "exciter": round(41.5 + self._noise("exciter", 0.2), 2),
            },
        }

    # --- the public shapes ----------------------------------------------------------------------------------------

    def quantities(self, raw: dict[str, Any]) -> list[tuple[str, str | None, float | None, str, str | None]]:
        """(identifier of the catalog, instance, value, unit, quality when the value cannot be read)."""
        config, plant, faults = self.equipment.config, raw["plant"], raw["faults"]
        found: list[tuple[str, str | None, float | None, str, str | None]] = []

        def add(metric: str, value: float | None, unit: str, instance: str | None = None, bad: str | None = None) -> None:
            if value is None and bad is None:
                bad = "UNAVAILABLE"
            found.append((metric, instance, None if bad else value, unit, bad))

        def whole(value: float | None) -> float | None:
            return None if value is None else float(value)

        pa_bad = "UNAVAILABLE" if "pa_sensor_lost" in faults else None
        rf_bad = pa_bad or ("OUT_OF_RANGE" if "pa_sensor_impossible" in faults else None)
        dc_power = plant["voltage_v"] * plant["current_a"]
        ratio = vswr(plant["forward_w"], plant["reflected_w"])
        drive_db = 20 * math.log10(raw["drive"]) if raw["drive"] else None
        add("pa.forward_power", round(plant["forward_w"], 3), "W", "1", rf_bad)
        add("pa.reflected_power", round(plant["reflected_w"], 3), "W", "1", rf_bad)
        add("pa.vswr", None if ratio is None else round(ratio, 3), "ratio", "1", rf_bad)
        add("pa.drain_voltage", round(plant["voltage_v"], 2), "V", "1", pa_bad)
        add("pa.drain_current", round(plant["current_a"], 3), "A", "1", pa_bad)
        add("pa.dc_power", round(dc_power, 3), "W", "1", pa_bad)
        add("pa.efficiency", round(min(100.0, plant["forward_w"] / dc_power * 100), 2) if raw["radiating"] and dc_power else None,
            "%", "1", rf_bad)
        add("pa.input_level", None if drive_db is None else round(-10.0 + drive_db, 2), "dBm", "1", pa_bad)
        add("pa.module_temperature", round(plant["temperature_c"], 2), "degC", "1",
            pa_bad or ("SENSOR_FAULT" if "sensor_fault" in faults else None))
        add("pa.heatsink_temperature", raw["temperatures"]["heatsink"], "degC")

        supply = config["supply"]
        add("psu.input_voltage", raw["mains_v"], "V", "1")
        add("psu.output_voltage", round(plant["voltage_v"], 2), "V", "1")
        add("psu.output_current", round(plant["current_a"], 3), "A", "1")
        add("psu.output_power", round(dc_power, 3), "W", "1")
        add("psu.temperature", raw["temperatures"]["psu"], "degC", "1")
        # A supply that is off is not asked whether its output is good.
        add("psu.dc_ok", float(supply["voltage_min_v"] <= plant["voltage_v"] <= supply["voltage_max_v"])
            if raw["pa_powered"] else None, "bool", "1")

        input_v = raw["input_v"]
        add("supply.input_voltage", round(input_v + self._noise("input", config["rails"]["noise_v"]), 3), "V")
        add("supply.input_current", round(raw["carrier_power_w"] / input_v, 4), "A")
        add("supply.input_power", round(raw["carrier_power_w"], 3), "W")
        add("supply.total_power", round(raw["total_power_w"], 3), "W")
        add("supply.energy", round(raw["energy_wh"] / 1000, 9), "kWh")
        for name, (voltage, current) in raw["rails"].items():
            add("supply.rail_voltage", round(voltage, 3), "V", name)
            add("supply.rail_current", round(current, 3), "A", name)
            add("supply.rail_power", round(voltage * current, 3), "W", name)

        add("supply.load_shed", float(raw["load_shed"]), "enum")

        for name in ("board", "compute", "fpga", "dac", "clock", "inlet", "outlet", "heatsink_base"):
            add(f"thermal.{name}_temperature", raw["temperatures"][name], "degC")
        for index, fan in enumerate(raw["fans"], 1):
            add("fans.speed", fan["speed_rpm"], "rpm", str(index))
            add("fans.command", fan["command_percent"], "%", str(index))
            add("fans.current", fan["current_a"], "A", str(index))
            add("fans.running_hours", float(raw["fan_hours"][index]), "h", str(index))

        clock = raw["clock"]
        add("frequency.carrier", float(clock["carrier_hz"]), "Hz", str(self.equipment.channel))
        add("frequency.carrier_error", round(clock["carrier_hz"] * clock["error_ppb"] * 1e-9, 3) if raw["radiating"] else None,
            "Hz", str(self.equipment.channel))
        add("frequency.output_level", None if drive_db is None else round(-3.0 + drive_db, 2), "dBm", str(self.equipment.channel))
        add("frequency.level_ceiling", None, "dBm")  # the simulator stores no ceiling
        add("frequency.reference_source", 0.0 if clock["source"] == "NONE" else 1.0, "enum")
        add("frequency.reference_locked", float(clock["locked"]), "bool")
        add("frequency.reference_error", clock["error_ppb"], "ppb")
        add("frequency.holdover_age", clock["holdover_age_s"], "s")
        add("frequency.gnss_satellites", float(clock["satellites"]), "count")

        add("system.uptime", raw["uptime_s"], "s")
        add("system.cpu_load", 32.0 if raw["services"] else 12.0, "%")
        add("system.storage_free", 72.0, "%")

        fm, channel = raw["fm"], str(self.equipment.channel)
        add("fm.deviation_peak", whole(fm.get("peak_hz")), "Hz", channel)
        add("fm.pilot_deviation", whole(fm.get("pilot_hz")), "Hz", channel)
        add("fm.rds_deviation", whole(fm.get("rds_hz")), "Hz", channel)
        add("fm.mpx_power", fm.get("mpx_power_dbr"), "dBr", channel)
        add("fm.audio_level_left", fm["left_dbfs"], "dBFS", channel)
        add("fm.audio_level_right", fm["right_dbfs"], "dBFS", channel)

        dab = raw["dab"]
        add("dab.capacity_used", None if dab is None else float(dab["used_cu"]), "CU", channel)
        add("dab.lost_frames", None if dab is None else 0.0, "count", channel)
        add("dab.edi_lost_packets", None if dab is None else float(dab["edi_lost"]), "count", channel)
        add("dab.mer", round(36.0 + self._noise("mer", 0.5), 2) if dab and raw["radiating"] else None, "dB", channel)
        return found

    def telemetry(self, raw: dict[str, Any], *, timestamp: str, sequence: int, age_ms: int, stale: bool,
                  source_id: str) -> list[dict[str, Any]]:
        """One document per quantity, as the `telemetry` schema. A faulty or missing reading carries no value; an old one
        keeps the last value, marked as stale, as the server does."""
        documents = []
        for metric, instance, value, unit, bad in self.quantities(raw):
            quality = bad or ("STALE" if stale else "VALID")
            document = {"schema_version": "0.2", "metric_id": metric, "source_id": source_id, "origin": ORIGIN,
                        "value": value if quality in ("VALID", "STALE") else None, "unit": unit, "quality": quality,
                        "timestamp": timestamp, "sequence": sequence, "age_ms": age_ms,
                        "sample_period_ms": self.equipment.period_ms}
            if instance is not None:
                document["instance"] = instance
            documents.append(document)
        return documents

    def fm_snapshot(self, raw: dict[str, Any], *, timestamp: str, sequence: int, stale: bool,
                    source_id: str) -> dict[str, Any]:
        fm, on = raw["fm"], raw["fm"]["exciter"]
        rds, config = fm["rds"], self.equipment.config["fm"]
        spectrum = None
        if on:
            spectrum = {"start_hz": 0, "step_hz": SPECTRUM_STEP_HZ, "level_db": self.spectrum(*fm["spectrum_of"])}
        return {
            "schema_version": SNAPSHOT_VERSION, "origin": ORIGIN, "source_id": source_id, "timestamp": timestamp,
            "sequence": sequence, "quality": "STALE" if stale else "VALID" if on else "UNAVAILABLE", "channel": self.equipment.channel,
            "frequency_hz": round(config["frequency_mhz"] * 1e6), "on_air": raw["radiating"] and not raw["services"],
            "input": {"source": fm["source"], "level_left_dbfs": fm["left_dbfs"], "level_right_dbfs": fm["right_dbfs"],
                      "peak_left_dbfs": round(min(0.0, fm["left_dbfs"] + 6.0), 2),
                      "peak_right_dbfs": round(min(0.0, fm["right_dbfs"] + 6.0), 2), "silence": fm["silence"]},
            "processing": {"preemphasis_us": int(config["preemphasis_us"]),
                           "stereo": fm["pilot_hz"] > 0 if on else None, "limiter": False},
            "mpx": {"deviation_peak_hz": fm.get("peak_hz"), "power_dbr": fm.get("mpx_power_dbr"),
                    "pilot_deviation_hz": fm.get("pilot_hz"), "pilot_frequency_hz": 19000 if fm.get("pilot_hz") else None,
                    "rds_deviation_hz": fm.get("rds_hz"), "spectrum": spectrum},
            "rds": {"enabled": rds["enabled"], "pi": rds["pi"], "ps": rds["ps"], "rt": rds["rt"], "pty": 10, "tp": False,
                    "ta": False, "ms": True, "ct": None, "af_hz": [],
                    "groups_per_second": (11.4 if fm["rds_injecting"] else 0.0) if on else None, "block_error_rate": None},
        }

    def dab_snapshot(self, raw: dict[str, Any], *, timestamp: str, sequence: int, stale: bool,
                     source_id: str) -> dict[str, Any] | None:
        dab = raw["dab"]
        if dab is None:
            return None
        config = self.equipment.config["dab"]
        entries, frames, fm = dab["entries"], dab["eti_frames"], raw["fm"]
        offset = dab["tist_offset_ms"]
        return {
            "schema_version": SNAPSHOT_VERSION, "origin": ORIGIN, "source_id": source_id, "timestamp": timestamp,
            "sequence": sequence, "quality": "STALE" if stale else "VALID", "channel": self.equipment.channel, "block": config["block"],
            "frequency_hz": round(config["frequency_mhz"] * 1e6), "on_air": raw["radiating"],
            "ensemble": {"eid": config["ensemble_id"], "ecc": "E2", "label": config["ensemble_label"], "short_label": "SIM",
                         "mode": 1},
            "capacity": {"total_cu": 864, "used_cu": dab["used_cu"]},
            "subchannels": [{"id": index, "start_cu": start, "size_cu": units, "bitrate_kbps": max(8, units // 6 * 8),
                             "protection": {"profile": "EEP_A", "level": 3}}
                            for index, (_, start, units, _) in enumerate(entries)],
            "services": [{"sid": f"{0x1000 + index:04X}", "label": name, "short_label": None, "kind": "AUDIO",
                          "codec": "DAB_PLUS", "subchannel_ids": [index], "programme_type": 10, "language": None,
                          "audio": {"level_left_dbfs": fm["left_dbfs"] if present else None,
                                    "level_right_dbfs": fm["right_dbfs"] if present else None,
                                    "silence": fm["silence"] if present else None},
                          "dls": "Simulated programme text" if present else None, "slideshow": False}
                         for index, (name, _, _, present) in enumerate(entries)],
            "fic": {"fibs": frames * 3, "crc_errors": dab["fic_errors"]},
            "msc": {"frames": frames, "rs_corrected": 0, "rs_uncorrected": 0, "au_crc_errors": 0},
            "eti": {"active": True, "frames": frames, "frame_bytes": ETI_FRAME_BYTES, "fct": frames % 250, "fp": frames % 8,
                    "crc_errors": dab["eti_crc_errors"], "lost_frames": 0},
            "edi": {"active": True, "transport": "UDP", "destination": None, "pft": True, "fec": 1,
                    "packets": dab["edi_packets"], "lost_packets": dab["edi_lost"],
                    "bits_per_second": ETI_FRAME_BYTES * 8 * 1000 // FRAME_MS},
            "tist": {"present": offset is not None, "ticks": None if offset is None else int(offset * TIST_TICKS_PER_MS),
                     "offset_ms": offset},
            "errors": {"input_underruns": 0, "input_losses": dab["input_losses"], "late_frames": 0},
        }
