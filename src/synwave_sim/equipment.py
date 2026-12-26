# =============================================================================
# SYNWAVE - src/synwave_sim/equipment.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A whole simulated equipment for tests: audio inputs, DAB multiplex, RDS, transmitter chain, power amplifier and
supply with their protections, reference clock, alarms, events and telemetry.

Nothing here radiates, arms or reaches hardware. The simulated RF is on only after two explicit orders (`start`, then
`on_air`), and nothing turns it on again by itself: not the end of a fault, of an inhibit or of a lost link. The one
exception is an FM carrier taken down for lack of audio while the unit stays on air: it comes back when the audio does,
if every condition still holds. Time moves one step per `tick()`, and the same configuration, seed and orders give the same result.

Alarms, events, telemetry readings and the transmitter view have the shapes of the SYNWAVE contracts.
"""
from __future__ import annotations

import random
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from synwave_sim.equipment_config import Config, load_equipment_config
from synwave_sim.instruments import CATALOG_VERSION, Instruments

SOURCE_ID = "simulator"
EVENTS_KEPT = 1000
ALARMS_KEPT = 1000  # closed alarms beyond this are forgotten, oldest first; an active one never is
STAGES = ("psu", "exciter", "pa")

# Faults that carry the same name, and mean the same, as those of the simulator of SYNWAVE-SERVER.
SHARED_FAULTS = (
    "link_lost", "sensor_fault", "critical_fault", "mute_lost", "mute_command_lost", "rf_permit_stuck", "reference_lost",
    "local_only",
)
EQUIPMENT_FAULTS = (
    "audio_main_silence", "audio_backup_silence", "dab_input_lost", "rds_fault", "high_vswr", "open_load",
    "forward_overpower", "cooling_failure", "supply_undervoltage", "supply_overvoltage", "supply_overcurrent",
    "supply_no_start", "pa_sensor_lost", "pa_sensor_impossible", "interlock_open", "fan_failure", "fan_slow",
    "aux_supply_fault", "input_sag", "frequency_drift", "fm_overdeviation", "fm_pilot_lost", "eti_errors", "edi_loss", "tist_lost",
)
FAULTS = SHARED_FAULTS + EQUIPMENT_FAULTS

# code: (severity, latched). CRITICAL alarms mute and hold the transmitter in FAULT_MUTED.
ALARMS = {
    "SIM_SENSOR_FAULT": ("WARNING", False),
    "TELEMETRY_STALE": ("ERROR", False),
    "SIM_CRITICAL_FAULT": ("CRITICAL", True),
    "RF_MUTE_UNCONFIRMED": ("CRITICAL", True),
    "RF_MUTE_FEEDBACK_MISMATCH": ("CRITICAL", True),
    "PA_REFLECTED_POWER": ("CRITICAL", True),
    "PA_FORWARD_POWER": ("CRITICAL", True),
    "PA_OVER_TEMPERATURE": ("CRITICAL", True),
    "PA_SENSOR": ("CRITICAL", True),
    "SUPPLY_VOLTAGE": ("CRITICAL", True),
    "SUPPLY_CURRENT": ("CRITICAL", True),
    "CLOCK_HOLDOVER_LIMIT": ("CRITICAL", True),
    "INTERLOCK_OPEN": ("ERROR", False),
    "AUDIO_SILENCE": ("WARNING", False),
    "AUDIO_ALL_SILENT": ("ERROR", False),
    "AUDIO_NO_CONTENT": ("ERROR", False),
    "DAB_INPUT_LOST": ("ERROR", False),
    "RDS_FAULT": ("WARNING", False),
    "FAN_FAILURE": ("WARNING", False),
    "PWR_LOAD_SHED": ("WARNING", False),
    "AUX_SUPPLY_VOLTAGE": ("ERROR", False),
    "REFERENCE_FREQUENCY": ("WARNING", False),
    "FM_OVERDEVIATION": ("WARNING", False),
    "FM_PILOT_LOST": ("ERROR", False),
    "DAB_ETI_ERRORS": ("ERROR", False),
    "DAB_EDI_LOSS": ("WARNING", False),
    "DAB_TIST_LOST": ("ERROR", False),
}

TRANSITIONS = {
    "STOPPED": ("VALIDATING", "FAULT_MUTED"),
    "VALIDATING": ("PREPARING", "STOPPED", "FAULT_MUTED"),
    "PREPARING": ("READY_MUTED", "STOPPED", "FAULT_MUTED"),
    "READY_MUTED": ("TX_ACTIVE", "STOPPING", "STOPPED", "FAULT_MUTED"),
    "TX_ACTIVE": ("STOPPING", "FAULT_MUTED"),
    "STOPPING": ("STOPPED", "FAULT_MUTED"),
    "FAULT_MUTED": ("RECOVERY_REQUIRED",),
    "RECOVERY_REQUIRED": ("VALIDATING", "STOPPED", "FAULT_MUTED"),
}
TX_CONDITIONS = (
    "TX_REQUEST", "SYSTEM_READY", "CONFIG_VALID", "SIGNAL_READY", "FPGA_READY", "DAC_READY", "CLOCKS_VALID", "REFERENCE_OK", "PA_READY",
    "COOLING_OK", "RF_PATH_VALID", "WATCHDOG_OK", "INTERLOCK_OK", "NO_LATCHED_FAULT",
)


def canonical_state(state: str, fresh: bool) -> str:
    """The state to show, as SYNWAVE-CORE names it. A unit that is prepared to go on air is never shown as disarmed, and
    without a fresh reading one at rest is only being looked for."""
    fixed = {"FAULT_MUTED": "FAULT_LATCHED", "RECOVERY_REQUIRED": "RECOVERY_CHECK", "TX_ACTIVE": "TX_ACTIVE",
             "STOPPING": "TX_ACTIVE", "VALIDATING": "CONFIG_VALIDATING", "PREPARING": "CONFIG_PREPARING"}
    if state in fixed:
        return fixed[state]
    if not fresh:
        return "DISCOVERY"
    return "ARMED_MUTED" if state == "READY_MUTED" else "DISARMED_READY"


class Refused(Exception):
    """An order the equipment does not accept. `code` is one of the error codes of the API."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


def rf_condition(state: str, mute: bool | None) -> str:
    """As SYNWAVE-CORE rules it: a missing or contradicting reading is unknown."""
    if mute is None:
        return "UNKNOWN"
    if not mute:
        return "ACTIVE" if state == "TX_ACTIVE" else "UNKNOWN"
    if state == "TX_ACTIVE":
        return "UNKNOWN"
    return "FAULT-MUTED" if state == "FAULT_MUTED" else "MUTED"


def mute_confirmation(command_mute: bool | None, rf_permit: bool | None, rf_silent: bool | None) -> bool | None:
    """True only when the three readings agree on silence; False when one contradicts it; None when one is missing."""
    readings = (command_mute, None if rf_permit is None else not rf_permit, rf_silent)
    if any(reading is False for reading in readings):
        return False
    return True if all(reading is True for reading in readings) else None


class Equipment:
    """`wall` gives the date and time of the timestamps; by default an invented start that advances with the steps."""

    def __init__(self, config: Config | None = None, *, seed: int | None = None, dab: bool = True,
                 wall: Callable[[], datetime] | None = None, channel: int = 1) -> None:
        self.channel = channel  # the number its FM or DAB readings carry when it is one output of a unit
        self.config = config or load_equipment_config()
        chain = self.config["chain"]
        self.seed = int(chain["seed"] if seed is None else seed)
        self._random = random.Random(self.seed)
        self.period_ms = int(chain["period_ms"])
        self.freshness_ms = int(chain["freshness_ms"])
        self._wall = wall or (lambda: datetime(2000, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.step * self.period_ms))
        self.boot_id = str(uuid.UUID(int=random.Random(self.seed).getrandbits(128), version=4))
        self.step = 0
        self.state = "STOPPED"
        self.faults: set[str] = set()
        self.alarms: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.listeners: list[Callable[[dict[str, Any]], None]] = []
        self._sequence = 1  # as the server: sequence 0 asks for every event of the boot
        self.stages = {name: False for name in STAGES}
        self.drive_percent = 0
        self.on_air_requested = False
        self.shed_level = 0  # loads switched off: 1 the service USB, 2 also the front LEDs
        self._shed_ticks = 0  # how long the input has asked for the next step
        self.mute_request: dict[str, Any] | None = None
        pa, supply = self.config["pa"], self.config["supply"]
        self.plant = {"forward_w": 0.0, "reflected_w": 0.0, "temperature_c": pa["temperature_ambient_c"], "voltage_v": 0.0, "current_a": 0.0}
        self._rail_target = supply["voltage_v"]
        self._prepare_steps = 0
        self._sensor_missing = 0
        self.reference_lost_at: str | None = None
        self.reference_lost_step: int | None = None
        self._holdover_ticks: int | None = None  # time without the reference that is still being counted
        self._reference_good_ticks = 0
        self._holdover_noticed = False
        self._no_content_ticks = 0
        self._content_back_ticks = 0
        self.content_lost = False
        self.carrier_held = False  # the FM carrier is down for lack of audio and the unit stays on air
        self.audio = {"active": "main", "levels": {"main": None, "backup": None}}
        self._silent = {"main": 0, "backup": 0}
        self._loud_main = 0
        self.services: dict[str, int] = {}
        if dab:
            self.add_service("service-1")
            self.add_service("service-2")
        self.rds = {"enabled": True, "pi": "F001", "ps": "SIMRADIO", "rt": "Simulated programme text"}
        self._sample: dict[str, Any] = {}
        self._sampled_step = 0
        self._telemetry_sequence = 0
        self.instruments = Instruments(self)
        self._update_plant()
        self._update_audio()
        self._take_sample()

    # --- orders ---------------------------------------------------------------------------------------------------

    def start(self) -> None:
        """Prepare the chain, muted. The power stages come up in order, after the supply rail."""
        if self.state not in ("STOPPED", "RECOVERY_REQUIRED"):
            raise Refused("INVALID_STATE", f"A transmitter in {self.state} cannot start.")
        if self.latched():
            raise Refused("INTERLOCK_OPEN", "A fault is latched.")
        if "interlock_open" in self.faults or "link_lost" in self.faults:
            raise Refused("INTERLOCK_OPEN", "The interlock is open or the link is lost.")
        self._prepare_steps = 0
        self._move("VALIDATING")

    def on_air(self) -> None:
        """The explicit order that lets the simulated RF out. Refused while any condition does not hold."""
        blockers = self.blockers(requesting=True)
        if self.state != "READY_MUTED" or blockers:
            raise Refused("INTERLOCK_OPEN", "Not ready to go on air.", {"state": self.state, "blockers": blockers})
        self.on_air_requested = True
        self.mute_request = None
        self.drive_percent = int(self.config["pa"]["foldback_min_percent"])
        self._move("TX_ACTIVE")

    def stop(self) -> None:
        self._silence()
        if self.state in ("VALIDATING", "PREPARING", "RECOVERY_REQUIRED"):
            self._power_off()
            self._move("STOPPED")
        elif self.state in ("READY_MUTED", "TX_ACTIVE"):
            self._move("STOPPING")

    def inhibit(self) -> None:
        """A request to mute: the RF goes off at once, and it is only claimed when later readings confirm it."""
        self._emit("STOP_REQUESTED", "INFO")
        self.stop()
        request = self.mute_request
        repeat = request is not None and (request["status"] != "CONFIRMED" or self._active("RF_MUTE_UNCONFIRMED")
                                          or self._active("RF_MUTE_FEEDBACK_MISMATCH"))
        if not repeat:
            now = self._wall()
            confirm = int(self.config["chain"]["mute_confirm_ms"])
            self.mute_request = {
                "status": "REQUESTED", "requested_at": self._stamp(now), "deadline": self._stamp(now + timedelta(milliseconds=confirm)),
                "expires": self.step + confirm // self.period_ms, "after": self.step, "mismatch": False,
            }

    def acknowledge(self, alarm_id: str, actor: str) -> dict[str, Any]:
        """Records who saw it; the alarm stays as it is."""
        alarm = self._alarm(alarm_id)
        alarm.update(acknowledged_by=actor, updated_at=self._stamp())
        self._emit("ALARM_ACKNOWLEDGED", "INFO", {"alarm_id": alarm_id, "actor": actor})
        return dict(alarm)

    def clear_fault(self, alarm_id: str) -> dict[str, Any]:
        """A person closes a latched alarm, only when its cause can be read as gone. Nothing restarts."""
        alarm = self._alarm(alarm_id)
        if not alarm["active"]:
            raise Refused("INVALID_STATE", "The alarm is already closed.")
        if self.health() == "UNKNOWN":
            raise Refused("BUSY", "Without fresh telemetry the cause cannot be verified.")
        if not alarm["latched"] or not self._gone(alarm["code"]):
            raise Refused("INTERLOCK_OPEN", "The cause of the fault is still there.")
        if alarm["code"] == "CLOCK_HOLDOVER_LIMIT" and self.reference_lost_step is not None:
            self._holdover_ticks, self._holdover_noticed = 0, False  # FM only: a person starts a new period
        self._close(alarm["code"])
        if self.state == "FAULT_MUTED" and not any(a["active"] and a["severity"] == "CRITICAL" for a in self.alarms.values()):
            self._move("RECOVERY_REQUIRED")
            self._move("STOPPED")
        return dict(self.alarms[alarm_id])

    def inject(self, fault: str, active: bool = True) -> None:
        if fault not in FAULTS:
            raise Refused("INVALID_SCHEMA", "Unknown fault.")
        if active:
            self.faults.add(fault)
        else:
            self.faults.discard(fault)

    def add_service(self, name: str, units: int | None = None) -> None:
        """A service of the DAB multiplex; refused when the capacity would be exceeded."""
        units = int(self.config["mux"]["default_service_units"] if units is None else units)
        if not name or name in self.services or units < 1:
            raise Refused("INVALID_SCHEMA", "A service needs a new name and at least one capacity unit.")
        if sum(self.services.values()) + units > self.config["mux"]["capacity_units"]:
            raise Refused("RESOURCE_EXHAUSTED", "The multiplex has no capacity left.")
        self.services[name] = units

    def remove_service(self, name: str) -> None:
        if name not in self.services:
            raise Refused("NOT_FOUND", "There is no such service.")
        if len(self.services) == 1 and self.state == "TX_ACTIVE":
            raise Refused("INVALID_STATE", "The last service cannot be removed on air.")
        del self.services[name]

    def set_rds(self, *, pi: str | None = None, ps: str | None = None, rt: str | None = None, enabled: bool | None = None) -> None:
        if pi is not None and not (len(pi) == 4 and all(c in "0123456789ABCDEF" for c in pi)):
            raise Refused("INVALID_SCHEMA", "PI is four hexadecimal digits in capitals.")
        if (ps is not None and len(ps) > 8) or (rt is not None and len(rt) > 64):
            raise Refused("INVALID_SCHEMA", "PS takes 8 characters and RT 64.")
        self.rds.update({key: value for key, value in (("pi", pi), ("ps", ps), ("rt", rt), ("enabled", enabled)) if value is not None})

    # --- one step -------------------------------------------------------------------------------------------------

    def tick(self) -> None:
        self.step += 1
        self._update_reference()
        self._update_loads()
        if self.state == "VALIDATING":
            self._move("PREPARING")
        elif self.state == "STOPPING":
            self._power_off()
            self._move("STOPPED")
        self._update_plant()
        self._update_audio()
        self.instruments.advance()
        if "link_lost" not in self.faults:
            self._take_sample()
        self._protect()
        self._watch_content()
        if self.state == "PREPARING":
            self._prepare()
        self._watch_mute()
        self._watch_conditions()

    def run(self, steps: int) -> None:
        for _ in range(steps):
            self.tick()

    # --- readings -------------------------------------------------------------------------------------------------

    def age_ms(self) -> int:
        return (self.step - self._sampled_step) * self.period_ms

    def health(self) -> str:
        if self.age_ms() > self.freshness_ms:
            return "UNKNOWN"
        return "CRITICAL" if "critical_fault" in self.faults else "DEGRADED" if "sensor_fault" in self.faults else "ONLINE"

    def radiating(self) -> bool:
        """What only a test can see: whether the simulated RF is out."""
        return self.state == "TX_ACTIVE" and all(self.stages.values()) and self.drive_percent > 0

    def latched(self) -> bool:
        return any(a["active"] and a["latched"] for a in self.alarms.values())

    def mute_readings(self) -> dict[str, bool | None]:
        fresh = self.age_ms() <= self.freshness_ms
        radiating = self.radiating()
        return {
            "command_mute": (not radiating and "mute_command_lost" not in self.faults) if fresh else None,
            "rf_permit": (radiating or "rf_permit_stuck" in self.faults) if fresh else None,
            "rf_silent": (not radiating and "mute_lost" not in self.faults) if fresh else None,
        }

    def signal_ready(self) -> bool:
        """Every active channel has its signal: the audio input in use is not silent and a multiplex in use gets its input."""
        silent = self._silent[self.audio["active"]] >= self.config["audio"]["silence_ticks"]
        return not silent and not ("dab_input_lost" in self.faults and bool(self.services))

    def blockers(self, *, requesting: bool = False) -> list[str]:
        """The transmit conditions not met. `SIGNAL_READY` is asked for to start and not while emitting."""
        ready = self.state in ("READY_MUTED", "TX_ACTIVE")
        fresh = self.age_ms() <= self.freshness_ms
        held = {
            "TX_REQUEST": requesting or self.on_air_requested,
            "SYSTEM_READY": ready,
            "CONFIG_VALID": bool(self.services) or self.rds["enabled"],
            # It does not stop an emission already on.
            "SIGNAL_READY": self.state == "TX_ACTIVE" or self.signal_ready(),
            "FPGA_READY": self.stages["exciter"],
            "DAC_READY": self.stages["exciter"],
            "CLOCKS_VALID": "critical_fault" not in self.faults,
            "REFERENCE_OK": self._reference_ok(),
            "PA_READY": self.stages["pa"],
            "COOLING_OK": self.plant["temperature_c"] <= self.config["pa"]["temperature_release_c"] or self.state == "TX_ACTIVE",
            "RF_PATH_VALID": not self._active("PA_REFLECTED_POWER"),
            "WATCHDOG_OK": fresh,
            "INTERLOCK_OK": "interlock_open" not in self.faults,
            "NO_LATCHED_FAULT": not self.latched(),
        }
        return [name for name in TX_CONDITIONS if not held[name]]

    def holdover_remaining_s(self, *, dab: bool) -> float | None:
        if self._holdover_ticks is None:
            return None
        period = self.config["reference"]["holdover_dab_s" if dab else "holdover_fm_s"]
        return max(0.0, period - self._holdover_ticks * self.period_ms / 1000)

    def transmitter_view(self) -> dict[str, Any]:
        """The TransmitterView of the API. `transmit` stays `inhibited`: there is no path to real transmission."""
        readings = self.mute_readings()
        mute = mute_confirmation(**readings)
        fresh = self.age_ms() <= self.freshness_ms
        view: dict[str, Any] = {}
        if self.mute_request is not None:
            status = self.mute_request["status"]
            view["mute_request"] = {
                "status": "UNCONFIRMED" if status == "CONFIRMED" and mute is not True else status,
                "requested_at": self.mute_request["requested_at"], "deadline": self.mute_request["deadline"],
            }
        view.update({
            "mute_feedback": readings,
            "reference": {
                "source": ("NONE" if "reference_lost" in self.faults else "GNSS") if fresh else None,
                "lost_at": self.reference_lost_at,
                "remaining_s": {"fm": self.holdover_remaining_s(dab=False), "dab": self.holdover_remaining_s(dab=True)},
            },
            "local_only": {"locked": "local_only" in self.faults or not fresh, "readable": fresh},
            "state": self.state,
            "canonical_state": canonical_state(self.state, fresh),
            # The simulator takes no configuration, so a unit at rest has never had one.
            "reason": "NO_CONFIG" if canonical_state(self.state, fresh) == "DISARMED_READY" else None,
            "rf_condition": rf_condition(self.state, mute),
            "transmit": "inhibited",
            "blockers": self.blockers(),
        })
        return view

    def telemetry(self) -> list[dict[str, Any]]:
        """One document for each quantity of the catalog of SYNWAVE-CORE, as the server gives them. All simulated."""
        age = self.age_ms()
        return self.instruments.telemetry(self._sample["readings"], timestamp=self._sample["timestamp"],
                                          sequence=self._telemetry_sequence, age_ms=age, stale=age > self.freshness_ms,
                                          source_id=SOURCE_ID)

    def snapshot(self, band: str) -> dict[str, Any] | None:
        """The FM or DAB snapshot (`fm`, `dab`); no DAB one without services."""
        build = self.instruments.fm_snapshot if band == "fm" else self.instruments.dab_snapshot
        return build(self._sample["readings"], timestamp=self._sample["timestamp"], sequence=self._telemetry_sequence,
                     stale=self.age_ms() > self.freshness_ms, source_id=SOURCE_ID)

    def readings(self) -> dict[str, Any]:
        """The quantities of the catalog and the FM and DAB snapshots, as last read."""
        return {"simulated": True, "origin": "SIMULATED", "catalog_version": CATALOG_VERSION, "age_ms": self.age_ms(),
                "telemetry": self.telemetry(), "fm": self.snapshot("fm"), "dab": self.snapshot("dab")}

    def status(self) -> dict[str, Any]:
        """What only the simulator tells: audio, multiplex, RDS, stages and drive. It is not part of the API contract."""
        return {
            "simulated": True,
            "audio": {"active": self.audio["active"], "levels_dbfs": dict(self.audio["levels"])},
            "multiplex": {
                "capacity_units": self.config["mux"]["capacity_units"], "used_units": sum(self.services.values()),
                "services": [{"name": name, "units": units, "input": "LOST" if self.service_lost(name) else "PRESENT"}
                             for name, units in self.services.items()],
            },
            "rds": {**self.rds, "injecting": self.rds["enabled"] and "rds_fault" not in self.faults},
            "stages": dict(self.stages),
            "drive_percent": self.drive_percent,
            "faults": sorted(self.faults),
        }

    def events_after(self, boot_id: str | None, sequence: int | None) -> dict[str, Any]:
        oldest = self.events[0]["sequence"] if self.events else self._sequence
        complete = boot_id == self.boot_id and sequence is not None and sequence + 1 >= oldest
        return {"snapshot_required": not complete, "events": [e for e in self.events if e["sequence"] > sequence] if complete else []}

    # --- inside ---------------------------------------------------------------------------------------------------

    def _stamp(self, when: datetime | None = None) -> str:
        return (when or self._wall()).astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _uuid(self) -> str:
        return str(uuid.UUID(int=self._random.getrandbits(128), version=4))

    def _emit(self, kind: str, severity: str, payload: dict[str, Any] | None = None) -> None:
        event = {
            "event_id": self._uuid(), "event_type": kind, "severity": severity, "source": SOURCE_ID,
            "timestamp_utc": self._stamp(), "boot_id": self.boot_id, "config_generation": 0, "sequence": self._sequence,
        }
        if payload is not None:
            event["payload"] = payload
        self._sequence += 1
        self.events.append(event)
        del self.events[:-EVENTS_KEPT]
        for listener in self.listeners:
            listener(event)

    def _alarm(self, alarm_id: str) -> dict[str, Any]:
        if alarm_id not in self.alarms:
            raise Refused("NOT_FOUND", "There is no such resource.")
        return self.alarms[alarm_id]

    def _active(self, code: str) -> bool:
        return any(a["code"] == code and a["active"] for a in self.alarms.values())

    def _raise(self, code: str) -> None:
        if self._active(code):
            return
        severity, latched = ALARMS[code]
        now = self._stamp()
        alarm = {"alarm_id": self._uuid(), "code": code, "severity": severity, "source": SOURCE_ID, "started_at": now,
                 "updated_at": now, "active": True, "latched": latched}
        self.alarms[alarm["alarm_id"]] = alarm
        if len(self.alarms) > ALARMS_KEPT:
            closed = [key for key, kept in self.alarms.items() if not kept["active"]]
            for key in closed[:len(self.alarms) - ALARMS_KEPT]:
                del self.alarms[key]
        if severity == "CRITICAL":
            self._silence()
            self._power_off()
            self._move("FAULT_MUTED")
        self._emit("FAULT_RAISED", severity, {"alarm_id": alarm["alarm_id"], "code": code})

    def _close(self, code: str) -> None:
        for alarm in self.alarms.values():
            if alarm["code"] == code and alarm["active"]:
                alarm.update(active=False, updated_at=self._stamp())
                self._emit("FAULT_CLEARED", alarm["severity"], {"alarm_id": alarm["alarm_id"], "code": code})

    def _move(self, state: str) -> None:
        if state not in TRANSITIONS[self.state]:
            return
        self.state = state
        self._emit(state, "CRITICAL" if state == "FAULT_MUTED" else "INFO")

    def _silence(self) -> None:
        self.on_air_requested = False
        self.drive_percent = 0
        self.carrier_held = False

    def _power_off(self) -> None:
        self.stages = {name: False for name in STAGES}

    def _noise(self, amount: float) -> float:
        return (self._random.random() * 2 - 1) * amount

    def _update_plant(self) -> None:
        pa, supply, plant = self.config["pa"], self.config["supply"], self.plant
        powered = self.state in ("PREPARING", "READY_MUTED", "TX_ACTIVE") and "supply_no_start" not in self.faults
        rail = 0.0
        if powered:
            rail = min(self._rail_target, plant["voltage_v"] + self._rail_target / supply["ramp_ticks"])
            if "supply_undervoltage" in self.faults:
                rail = min(rail, supply["voltage_min_v"] * 0.8)
            if "supply_overvoltage" in self.faults:
                rail = supply["voltage_max_v"] * 1.1
        plant["voltage_v"] = rail
        level = self.drive_percent / 100 if self.radiating() else 0.0
        forward = max(0.0, pa["nominal_power_w"] * level + (self._noise(pa["power_noise_w"]) if level else 0.0))
        if level and "forward_overpower" in self.faults:
            forward = pa["forward_trip_w"] * 1.1
        ratio = 0.02
        if "high_vswr" in self.faults:
            ratio = (pa["reflected_foldback_w"] + pa["reflected_trip_w"]) / 2 / pa["nominal_power_w"]
        if "open_load" in self.faults:
            ratio = 2 * pa["reflected_trip_w"] / (pa["nominal_power_w"] * pa["foldback_min_percent"] / 100)
        plant["forward_w"], plant["reflected_w"] = forward, forward * ratio
        target = pa["temperature_ambient_c"] + pa["temperature_rise_c"] * level
        if "cooling_failure" in self.faults and self.stages["pa"]:
            target = pa["temperature_trip_c"] + 20
        elif "fan_failure" in self.faults:  # full power goes on while the temperature allows it
            target += self.config["fans"]["failure_rise_c"] * level
        plant["temperature_c"] += (target - plant["temperature_c"]) * pa["temperature_alpha"]
        plant["current_a"] = (0.2 + supply["current_max_a"] * 0.6 * level) if rail else 0.0
        if rail and "supply_overcurrent" in self.faults:
            plant["current_a"] = supply["current_max_a"] * 1.5

    def input_voltage_v(self) -> float:
        """The input that feeds the electronics, before its noise."""
        sag = "input_sag" in self.faults
        return self.config["shed"]["sag_voltage_v"] if sag else self.config["mains"]["carrier_voltage_v"]

    def _update_loads(self) -> None:
        """Loads that are not needed to stay on air go off in order while the input is low, and come back one at a time in
        the reverse order. The reference outputs are not among them and the RF is not touched."""
        shed, voltage = self.config["shed"], self.input_voltage_v()
        if voltage < shed["below_v"] and self.shed_level < 2:
            wait, step = shed["start_ticks"] if self.shed_level == 0 else shed["next_ticks"], 1
        elif voltage > shed["above_v"] and self.shed_level > 0:
            wait, step = shed["restore_ticks"], -1
        else:
            self._shed_ticks = 0
            return
        self._shed_ticks += 1
        if self._shed_ticks >= wait:
            self.shed_level += step
            self._shed_ticks = 0

    def _update_audio(self) -> None:
        audio = self.config["audio"]
        for name in ("main", "backup"):
            level = -90.0 if f"audio_{name}_silence" in self.faults else audio["level_dbfs"] + self._noise(audio["noise_db"])
            self.audio["levels"][name] = round(level, 2)
            self._silent[name] = self._silent[name] + 1 if level < audio["silence_dbfs"] else 0
        self._loud_main = self._loud_main + 1 if not self._silent["main"] else 0
        quiet = {name: count >= audio["silence_ticks"] for name, count in self._silent.items()}
        self._no_content_ticks = self._no_content_ticks + 1 if all(quiet.values()) else 0
        self._content_back_ticks = self._content_back_ticks + 1 if 0 in self._silent.values() else 0
        if self.audio["active"] == "main" and quiet["main"] and not quiet["backup"]:
            self.audio["active"] = "backup"
            self._emit("AUDIO_SWITCHED", "WARNING", {"input": "backup"})
        elif self.audio["active"] == "backup" and self._loud_main >= audio["return_ticks"]:
            self.audio["active"] = "main"
            self._emit("AUDIO_SWITCHED", "INFO", {"input": "main"})

    def _take_sample(self) -> None:
        self._sampled_step = self.step
        self._telemetry_sequence += 1
        self._sample = {"timestamp": self._stamp(), "readings": self.instruments.read()}

    def _prepare(self) -> None:
        supply = self.config["supply"]
        self._prepare_steps += 1
        if not supply["voltage_min_v"] <= self.plant["voltage_v"] <= supply["voltage_max_v"]:
            if self._prepare_steps >= supply["rail_timeout_ticks"]:
                self._raise("SUPPLY_VOLTAGE")
            return
        for name in STAGES:  # one stage per step, in order, only once the rail reads inside its window
            if not self.stages[name]:
                self.stages[name] = True
                self._emit("STAGE_ON", "INFO", {"stage": name})
                break
        if all(self.stages.values()):
            self._move("READY_MUTED")

    def _protect(self) -> None:
        """The software protections of the amplifier and the supply; they do not replace a hardware cut."""
        pa, supply, plant = self.config["pa"], self.config["supply"], self.plant
        on = any(self.stages.values())
        if "interlock_open" in self.faults or self.age_ms() > self.freshness_ms:
            if self.state in ("VALIDATING", "PREPARING", "READY_MUTED", "TX_ACTIVE"):
                self.stop()
        if not on and self.state != "PREPARING" and not self._sensor_missing:
            return
        if "pa_sensor_impossible" in self.faults:
            self._raise("PA_SENSOR")
            return
        if "pa_sensor_lost" in self.faults:
            self._sensor_missing += 1
            if self.state == "TX_ACTIVE":
                self.stop()  # one missing sample mutes; a new order is needed
            if self._sensor_missing >= pa["reading_stale_ticks"]:
                self._raise("PA_SENSOR")
            return
        self._sensor_missing = 0
        if plant["temperature_c"] >= pa["temperature_trip_c"]:
            self._raise("PA_OVER_TEMPERATURE")
        if plant["current_a"] > supply["current_max_a"]:
            self._raise("SUPPLY_CURRENT")
        if plant["voltage_v"] > supply["voltage_max_v"] or (all(self.stages.values()) and plant["voltage_v"] < supply["voltage_min_v"]):
            self._raise("SUPPLY_VOLTAGE")
        if plant["forward_w"] >= pa["forward_trip_w"]:
            self._raise("PA_FORWARD_POWER")
        if plant["reflected_w"] >= pa["reflected_trip_w"]:
            self._raise("PA_REFLECTED_POWER")
        if self.state == "TX_ACTIVE" and not self.carrier_held:
            self._foldback()

    def _watch_content(self) -> None:
        """After a long time with no valid audio at all the FM carrier goes down with a ramp and comes back only if the
        unit is still on air and nothing is wrong; a DAB ensemble is stopped and needs new orders."""
        audio = self.config["audio"]
        back = self._content_back_ticks >= audio["content_return_ticks"]
        if self.state != "TX_ACTIVE":
            self.content_lost = self.content_lost and not back
            return
        if not self.carrier_held:
            self.content_lost = self.content_lost and not back
            if self._no_content_ticks < audio["no_content_off_ticks"]:
                return
            self.content_lost = True
            if self.services:
                self.stop()
                return
            self.carrier_held = True
            self._emit("CARRIER_DOWN", "WARNING", {"reason": "no_content"})
        if back and not self.blockers():
            self.carrier_held = self.content_lost = False
            self.drive_percent = int(self.config["pa"]["foldback_min_percent"])  # and the fold-back ramps it up
            self._emit("CARRIER_RESTORED", "INFO")
        else:
            self.drive_percent = max(0, self.drive_percent - int(audio["ramp_percent"]))

    def _foldback(self) -> None:
        pa, plant = self.config["pa"], self.plant
        step, lowest = int(pa["foldback_step_percent"]), int(pa["foldback_min_percent"])
        if plant["reflected_w"] >= pa["reflected_foldback_w"] or plant["temperature_c"] >= pa["temperature_foldback_c"]:
            self.drive_percent = max(lowest, self.drive_percent - step)
        elif plant["reflected_w"] <= pa["reflected_release_w"] and plant["temperature_c"] <= pa["temperature_release_c"]:
            self.drive_percent = min(100, self.drive_percent + step)

    def _update_reference(self) -> None:
        """The time without the reference adds up, also across short returns, until the reference has been good for a while.
        A notice is given once when little of the period is left."""
        reference = self.config["reference"]
        if "reference_lost" not in self.faults:
            if self.reference_lost_step is not None:
                self.reference_lost_step = self.reference_lost_at = None
                self._emit("REFERENCE_RECOVERED", "INFO")
            if self._holdover_ticks is not None:
                self._reference_good_ticks += 1
                if self._reference_good_ticks * self.period_ms >= reference["recover_s"] * 1000:
                    self._holdover_ticks, self._holdover_noticed = None, False
            return
        self._reference_good_ticks = 0
        if self.reference_lost_step is None:
            self.reference_lost_step = self.step
            self.reference_lost_at = self._stamp()
            self._emit("REFERENCE_LOST", "WARNING")
            if self._holdover_ticks is None:
                self._holdover_ticks = 0
        else:
            self._holdover_ticks += 1
        remaining = self.holdover_remaining_s(dab=bool(self.services))
        if not self._holdover_noticed and 0 < remaining <= reference["notice_s"]:
            self._holdover_noticed = True
            self._emit("HOLDOVER_NOTICE", "WARNING", {"remaining_s": round(remaining, 1)})
        if self.state == "TX_ACTIVE" and remaining == 0:
            self._raise("CLOCK_HOLDOVER_LIMIT")

    def _reference_ok(self) -> bool:
        """DAB needs a reference now; FM alone goes on while its period without one lasts."""
        if "reference_lost" not in self.faults:
            return True
        if self.state == "TX_ACTIVE":
            return self.holdover_remaining_s(dab=bool(self.services)) != 0
        return not self.services and self.holdover_remaining_s(dab=False) != 0

    def service_lost(self, name: str) -> bool:
        return "dab_input_lost" in self.faults and name == next(iter(self.services), None)

    def _watch_mute(self) -> None:
        request = self.mute_request
        if request is None:
            return
        muted = mute_confirmation(**self.mute_readings())
        read = muted is True and self.step > request["after"]
        status = request["status"]
        if status == "REQUESTED":
            status = "UNCONFIRMED" if self.step >= request["expires"] else "CONFIRMED" if read else status
        elif status == "UNCONFIRMED":
            status = "CONFIRMED" if read else status
        elif muted is not True:
            status = "UNCONFIRMED"
        if status == "UNCONFIRMED" and muted is False:
            request["mismatch"] = True
        elif status == "CONFIRMED":
            request["mismatch"] = False
        if status != request["status"]:
            request["status"] = status
            self._emit(f"MUTE_{status}", "INFO" if status == "CONFIRMED" else "ERROR")

    def _gone(self, code: str) -> bool:
        """Whether the cause of a latched alarm can be read as gone. A cause that only shows with power reads as gone
        while off, and trips again at the next attempt."""
        pa, request = self.config["pa"], self.mute_request
        unconfirmed = request is not None and request["status"] == "UNCONFIRMED"
        checks: dict[str, Callable[[], bool]] = {
            "SIM_CRITICAL_FAULT": lambda: "critical_fault" not in self.faults,
            "RF_MUTE_UNCONFIRMED": lambda: not (unconfirmed and not request["mismatch"]),
            "RF_MUTE_FEEDBACK_MISMATCH": lambda: not (unconfirmed and request["mismatch"]),
            "PA_OVER_TEMPERATURE": lambda: self.plant["temperature_c"] <= pa["temperature_release_c"],
            "PA_SENSOR": lambda: not self.faults & {"pa_sensor_lost", "pa_sensor_impossible"},
            "SUPPLY_VOLTAGE": lambda: not self.faults & {"supply_undervoltage", "supply_overvoltage", "supply_no_start"},
            "CLOCK_HOLDOVER_LIMIT": lambda: self.reference_lost_step is None or not self.services,
        }
        return checks.get(code, lambda: True)()

    def _watch_conditions(self) -> None:
        request = self.mute_request
        unconfirmed = request is not None and request["status"] == "UNCONFIRMED"
        quiet = {name: self._silent[name] >= self.config["audio"]["silence_ticks"] for name in self._silent}
        conditions = {
            "SIM_SENSOR_FAULT": "sensor_fault" in self.faults,
            "TELEMETRY_STALE": self.health() == "UNKNOWN",
            "SIM_CRITICAL_FAULT": "critical_fault" in self.faults,
            "RF_MUTE_UNCONFIRMED": unconfirmed and not request["mismatch"],
            "RF_MUTE_FEEDBACK_MISMATCH": unconfirmed and request["mismatch"],
            "INTERLOCK_OPEN": "interlock_open" in self.faults,
            "AUDIO_SILENCE": any(quiet.values()) and not all(quiet.values()),
            "AUDIO_ALL_SILENT": all(quiet.values()),
            "AUDIO_NO_CONTENT": self.content_lost,
            "DAB_INPUT_LOST": "dab_input_lost" in self.faults and bool(self.services),
            "RDS_FAULT": "rds_fault" in self.faults and self.rds["enabled"],
            "FAN_FAILURE": bool(self.faults & {"fan_failure", "fan_slow", "cooling_failure"})
            and any(f["state"] in ("stopped", "slow") for f in self.instruments.fans()),
            "AUX_SUPPLY_VOLTAGE": "aux_supply_fault" in self.faults,
            "PWR_LOAD_SHED": self.shed_level > 0,
            "REFERENCE_FREQUENCY": "frequency_drift" in self.faults,
            "FM_OVERDEVIATION": "fm_overdeviation" in self.faults and self.stages["exciter"],
            "FM_PILOT_LOST": "fm_pilot_lost" in self.faults and self.stages["exciter"],
            "DAB_ETI_ERRORS": "eti_errors" in self.faults and bool(self.services),
            "DAB_EDI_LOSS": "edi_loss" in self.faults and bool(self.services),
            "DAB_TIST_LOST": "tist_lost" in self.faults and bool(self.services),
        }
        for code, holds in conditions.items():
            if holds:
                self._raise(code)
            elif not ALARMS[code][1]:
                self._close(code)
