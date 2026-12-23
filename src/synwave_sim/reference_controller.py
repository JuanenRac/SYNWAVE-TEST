# =============================================================================
# SYNWAVE - src/synwave_sim/reference_controller.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A reference controller that follows the contract: it starts and stops the stages in a configured order, keeps the
RF muted when something it relies on is in doubt and never asks for the RF again without a new ``on_air`` request. It stands in for the real supervisor so the scenarios of this
repository need no other repository.

`python -m synwave_sim.reference_controller [config.json]` serves the contract over standard input and output, one JSON
object per line, which is also how an external controller is driven (see harness.ProcessController).
"""
from __future__ import annotations

import json
import sys
from typing import Any

from synwave_sim.config import ControllerConfig, load_config
from synwave_sim.contract import REQUESTS


class ReferenceController:
    def __init__(self, config: ControllerConfig) -> None:
        self.config = config
        self.state = "off"
        self.fault = "none"
        self.inhibited = False
        self._overheated = False  # only an accepted on_air request clears it
        self.retries = 0
        self.inhibit_count = 0
        self._outbox: list[dict[str, Any]] = []
        self._commands: list[dict[str, Any]] = []
        self._last_heartbeat: int | None = None
        self._silent = 0
        self._temperature: float | None = None
        self._usable = False
        self._bad = 0
        self._same = 0
        self._last_value: float | None = None
        self._observation: dict[str, Any] | None = None
        self._index = 0
        self._phase = "command"
        self._attempts = 0
        self._waited = 0
        self._backoff = 0
        self._shutdown_index = 0
        self._grace = 0
        self._without_reference = 0  # ticks since it was lost; a stop or a new start does not reset it

    # --- what the operator asks ------------------------------------------------------------------------------------

    def request(self, name: str) -> bool:
        if name not in REQUESTS:
            raise ValueError(f"unknown request {name}")
        seen = self._observation
        if name == "start":
            if self.state != "off" or seen is None or not seen["interlock_closed"] or self._silent > 0:
                return False
            self.state, self._index, self._attempts, self.retries, self._phase = "starting", 0, 0, 0, "command"
            return True
        if name == "on_air":
            # After an automatic inhibit the reading also has to be back at the release limit (hysteresis). After a mute or a
            # trip for temperature that limit holds even across a stop, a new start or a cleared fault.
            if (self.state != "ready" or self._silent > 0 or not self._usable or self._temperature >= self.config.temp_inhibit_c
                    or ((self.inhibited or self._overheated) and self._temperature > self.config.temp_release_c)
                    or (self.config.needs_reference and self._without_reference > 0)):
                return False
            self.inhibited = self._overheated = False
            self._outbox.append({"cmd": "unmute"})
            self._grace = self.config.command_wait_ticks + 1
            self.state = "on_air"
            return True
        if name == "stop":
            if self.state in ("starting", "ready", "on_air"):
                self._outbox.append({"cmd": "mute"})
                self.inhibited = False
                self._begin_shutdown()
                return True
            return False
        # clear_fault
        if self.state != "faulted" or seen is None:
            return False
        if (not seen["interlock_closed"] or self._silent > 0 or not self._usable
                or self._same >= self.config.sensor_stuck_ticks or self._temperature > self.config.temp_release_c
                or (self.config.needs_reference and self._without_reference > 0)):
            return False
        if self.fault == "holdover_limit":
            self._without_reference = 0  # an order of a person starts a new period
        everything_on = all(seen["stages"][stage]["on"] for stage in seen["stages"])
        self.fault = "none"
        self.state = "ready" if everything_on else "off"
        return True

    def status(self) -> dict[str, Any]:
        return {"state": self.state, "fault": self.fault, "inhibited": self.inhibited, "retries": self.retries,
                "inhibit_count": self.inhibit_count}

    # --- one step --------------------------------------------------------------------------------------------------

    def step(self, observation: dict[str, Any]) -> list[dict[str, Any]]:
        self._observation = observation
        commands, self._outbox = self._outbox, []
        self._commands = commands
        self._observe(observation)
        if self.state in ("starting", "ready", "on_air"):
            if not self._supervise(observation):
                if self.state == "starting":
                    self._advance_start(observation)
                elif self.state == "on_air":
                    self._manage_inhibit(observation)
                elif not observation["muted"]:
                    # Ready means silent: a mute lost in transit is repeated.
                    self._commands.append({"cmd": "mute"})
        elif self.state == "shutting_down":
            self._advance_shutdown(observation)
        return commands

    def _observe(self, observation: dict[str, Any]) -> None:
        heartbeat = observation["heartbeat"]
        if self._last_heartbeat is None or heartbeat != self._last_heartbeat:
            self._silent = 0
        else:
            self._silent += 1
        self._last_heartbeat = heartbeat
        self._without_reference = self._without_reference + 1 if observation.get("reference") is False else 0
        value = observation["temperature_c"]
        self._temperature = value
        self._usable = value is not None and self.config.sensor_min_c <= value <= self.config.sensor_max_c
        self._bad = 0 if self._usable else self._bad + 1
        self._same = self._same + 1 if value is not None and value == self._last_value else 0
        self._last_value = value

    def _supervise(self, observation: dict[str, Any]) -> bool:
        config = self.config
        pa_on = observation["stages"]["pa"]["on"]
        if not observation["interlock_closed"]:
            self._raise("interlock", True)
        elif self._silent >= config.heartbeat_timeout_ticks:
            self._raise("telemetry_lost", self.state == "starting")
        elif pa_on and (self._bad >= config.sensor_stale_ticks or self._same >= config.sensor_stuck_ticks):
            self._raise("sensor_fault", True)
        elif pa_on and self._usable and self._temperature >= config.temp_trip_c:
            self._overheated = True
            self._raise("over_temperature", True)
        elif self._without_reference > config.holdover_ticks:
            self._raise("holdover_limit", self.state == "starting")
        else:
            return False
        return True

    def _raise(self, fault: str, shutdown: bool) -> None:
        self.fault = fault
        self.inhibited = False
        self._commands.append({"cmd": "mute"})
        if shutdown:
            self._begin_shutdown()
        else:
            self.state = "faulted"

    def _begin_shutdown(self) -> None:
        self.state = "shutting_down"
        self._shutdown_index = 0

    def _advance_shutdown(self, observation: dict[str, Any]) -> None:
        if not observation["muted"]:
            # Nothing is switched off before the RF is seen to be silent; the mute is repeated until it is.
            self._commands.append({"cmd": "mute"})
            return
        order = self.config.shutdown_order
        while self._shutdown_index < len(order):
            name = order[self._shutdown_index]
            stage = observation["stages"][name]
            if stage["busy"]:
                return
            if stage["on"]:
                self._commands.append({"cmd": "stage", "stage": name, "on": False})
                return
            self._shutdown_index += 1
        self.state = "off" if self.fault == "none" else "faulted"

    def _advance_start(self, observation: dict[str, Any]) -> None:
        config = self.config
        if self._index >= len(config.startup_order):
            self.state = "ready"
            return
        name = config.startup_order[self._index]
        stage = observation["stages"][name]
        if self._phase == "command":
            self._commands.append({"cmd": "stage", "stage": name, "on": True})
            self._waited = 0
            self._phase = "wait"
        elif self._phase == "wait":
            self._waited += 1
            if stage["on"]:
                self._index += 1
                self._attempts = 0
                self._phase = "command"
                if self._index >= len(config.startup_order):
                    self.state = "ready"
            elif (stage["failed"] and self._waited > config.command_wait_ticks) or self._waited >= config.stage_timeout_ticks:
                if self._attempts < config.max_start_retries:
                    self._attempts += 1
                    self.retries += 1
                    self._backoff = config.retry_backoff_ticks
                    self._phase = "backoff"
                else:
                    self._raise("stage_failure", True)
        else:
            self._backoff -= 1
            if self._backoff <= 0:
                self._phase = "command"

    def _manage_inhibit(self, observation: dict[str, Any]) -> None:
        hot = self._usable and self._temperature >= self.config.temp_inhibit_c
        # While the unmute of the operator's request is still on its way, a muted reading is expected.
        muted_by_others = observation["muted"] and self._grace <= 0
        self._grace = max(0, self._grace - 1)
        if not self._usable or hot or muted_by_others:
            self.inhibited = True
            self._overheated = self._overheated or hot
            self.inhibit_count += 1
            self._commands.append({"cmd": "mute"})
            self.state = "ready"


def serve(controller: ReferenceController, source, sink) -> None:
    """The contract over lines of JSON: step, request and status, each answered by one line."""
    for line in source:
        if not line.strip():
            continue
        message = json.loads(line)
        if message["op"] == "step":
            reply: dict[str, Any] = {"commands": controller.step(message["observation"])}
        elif message["op"] == "request":
            reply = {"ok": controller.request(message["name"])}
        elif message["op"] == "status":
            reply = {"status": controller.status()}
        else:
            reply = {"error": f"unknown op {message['op']}"}
        sink.write(json.dumps(reply) + "\n")
        sink.flush()


def main(argv: list[str]) -> int:
    _, controller_config = load_config(argv[1] if len(argv) > 1 else None)
    serve(ReferenceController(controller_config), sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
