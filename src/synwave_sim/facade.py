# =============================================================================
# SYNWAVE - src/synwave_sim/facade.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The simulated equipment behind the HTTP routes and MQTT topics of the SYNWAVE-SERVER contracts, so that clients can
be tested against equipment faults the server cannot make by itself.

It is a stand-in for the server, not a part of it: it serves the routes to read the state, to ask for a mute, to
acknowledge and clear alarms and to inject faults. As in the contract, no route arms or transmits. The one extra route,
GET /api/v1/sim/equipment, tells what only the simulator knows, and
GET /api/v1/sim/readings gives the fans, supplies, consumption, temperatures, clock, FM and DAB readings. It listens on 127.0.0.1 only and speaks plain HTTP.

The tokens come from a file in the format of the security file of the server.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from synwave_sim.equipment import Equipment, Refused
from synwave_sim.equipment_scenarios import SCENARIOS, give
from synwave_sim.mqttlite import Message, Publisher

SERVICE = "SYNWAVE-TEST"
MQTT_CONTRACT = "1.0"
TOPICS = {name: f"synwave/server/{name}" for name in ("status", "events", "alarms", "telemetry")}
ROLES = ("viewer", "operator", "engineer", "administrator", "service", "auditor")
PERMISSIONS = {
    "read": ("viewer", "operator", "engineer", "administrator", "service"),
    "acknowledge": ("operator", "engineer", "service", "administrator"),
    "inhibit": ("operator", "engineer", "service", "administrator"),
    "clear_fault": ("service", "administrator"),
    "simulate": ("engineer", "service"),
    # No route of the audit is imitated; the permission is told so that a client offers what the server would.
    "audit": ("administrator", "auditor"),
    # Nor are the input modules: the simulated equipment has none to authorize.
    "administer": ("administrator",),
    # Nor the stored ceiling of the output level: the simulated equipment keeps none.
    "level_ceiling": ("administrator",),
}
ERRORS = {
    "INVALID_SCHEMA": (400, False), "PAYLOAD_TOO_LARGE": (413, False), "UNAUTHENTICATED": (401, False),
    "PERMISSION_DENIED": (403, False), "NOT_FOUND": (404, False), "STALE_COMMAND": (409, False), "ID_CONFLICT": (409, False),
    "INVALID_STATE": (409, False), "INTERLOCK_OPEN": (423, True), "RESOURCE_EXHAUSTED": (429, True), "BUSY": (503, True),
    "INTERNAL_FAULT": (500, False),
}
COMMAND_REQUIRED = ("command_id", "actor", "target", "action", "timestamp_utc")
COMMAND_OPTIONAL = ("revision", "reason", "parameters")
MAX_BODY = 16 * 1024
MAX_AGE_S = 60


def status(state: str = "ok") -> dict[str, str]:
    return {"service": SERVICE, "version": "0.0.2", "status": state, "transmit": "inhibited"}


def load_tokens(path: Path | str) -> list[tuple[str, str, bytes]]:
    """(actor, role, SHA-256 of the token) from a security file; a file not understood is refused whole."""
    try:
        entries = json.loads(Path(path).read_text(encoding="utf-8"))["tokens"]
        users = [(e["actor"], e["role"], bytes.fromhex(e["token_sha256"])) for e in entries]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError("the security file is not understood") from error
    if not users or any(not actor or role not in ROLES or len(digest) != 32 for actor, role, digest in users):
        raise ValueError("the security file is not understood")
    return users


def mqtt_status(state: str = "ok") -> dict[str, str]:
    """The status as it is published: with the version of the MQTT contract."""
    return {**status(state), "contract": MQTT_CONTRACT}


class Facade:
    """The routes, without the network: `handle` answers one request. The caller holds `lock` around `tick`."""

    def __init__(self, equipment: Equipment, users: list[tuple[str, str, bytes]]) -> None:
        self.equipment = equipment
        self.users = users
        self.services: list[str] = []  # the services of the unit that are present; only the MQTT feed is imitated
        self.lock = threading.RLock()
        self._done: dict[str, tuple[str, int, dict[str, Any]]] = {}

    def tick(self) -> None:
        with self.lock:
            self.equipment.tick()

    def _envelope(self, data: Any = None, error: Refused | None = None) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        body: dict[str, Any] = {
            "request_id": request_id, "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "system_boot_id": self.equipment.boot_id, "config_generation": 0, "status": "ok" if error is None else "error",
        }
        if data is not None:
            body["data"] = data
        if error is not None:
            body["error"] = {"code": error.code, "message": str(error), "retryable": ERRORS[error.code][1], "correlation_id": request_id}
            if error.details is not None:
                body["error"]["details"] = error.details
        return body

    def _identity(self, authorization: str | None) -> tuple[str, str]:
        match = re.fullmatch(r"Bearer (\S{1,512})", authorization or "")
        if match:
            digest = hashlib.sha256(match[1].encode()).digest()
            for actor, role, expected in self.users:
                if hmac.compare_digest(digest, expected):
                    return actor, role
        raise Refused("UNAUTHENTICATED", "Authentication is required.")

    def handle(self, method: str, url: str, authorization: str | None = None, body: Any = None) -> tuple[int, dict[str, Any]]:
        parts = urlsplit(url)
        if method == "GET" and parts.path == "/api/health":
            return 200, status()
        if method == "GET" and parts.path == "/api/info":
            return 200, {"ecosystem": "SYNWAVE", "name": SERVICE, "version": status()["version"]}
        with self.lock:
            try:
                actor, role = self._identity(authorization)
                if method == "GET":
                    # Who the token belongs to is told to every role; the rest is closed to the auditor.
                    if parts.path != "/api/v1/me":
                        self._allow(role, "audit" if parts.path.startswith("/api/v1/audit/") else "read")
                    return 200, self._envelope(self._read(parts.path, parse_qs(parts.query), actor, role))
                return self._command(parts.path, actor, role, body)
            except Refused as refusal:
                return ERRORS[refusal.code][0], self._envelope(error=refusal)

    def _allow(self, role: str, permission: str) -> None:
        if role not in PERMISSIONS[permission]:
            raise Refused("PERMISSION_DENIED", "This role may not do that.")

    def _read(self, path: str, query: dict[str, list[str]], actor: str, role: str) -> dict[str, Any]:
        equipment = self.equipment
        if path == "/api/v1/me":
            return {"actor": actor, "role": role, "permissions": [p for p, roles in PERMISSIONS.items() if role in roles]}
        if path == "/api/v1/system":
            return {"health": equipment.health(), "transmitter": equipment.transmitter_view(), "config_generation": 0, "simulated": True}
        if path == "/api/v1/capabilities":
            # What is present, so that a client offers no more than that; null is a figure that is not known.
            return {
                "simulated": True, "evidence": "simulator", "transmit": "never", "simulator_control": True,
                "arm": False, "modes": ["SIMULATION"], "dac_module": None, "max_carriers": {"fm": None, "dab": None},
                "pa": False, "analyzer": False, "pair": False, "input_modules": [], "services": list(self.services),
            }
        if path == "/api/v1/transmitter":
            return equipment.transmitter_view()
        if path == "/api/v1/telemetry":
            return {"readings": equipment.telemetry()}
        if path in ("/api/v1/telemetry/fm", "/api/v1/telemetry/dab"):
            snapshot = equipment.snapshot(path.rsplit("/", 1)[1])
            return {"channels": [] if snapshot is None else [snapshot]}
        if path == "/api/v1/alarms":
            return {"alarms": [dict(a) for a in equipment.alarms.values()]}
        if path == "/api/v1/events":
            raw = query.get("sequence", [""])[0]
            return equipment.events_after(query.get("boot_id", [None])[0], int(raw) if re.fullmatch(r"[0-9]{1,15}", raw) else None)
        if path == "/api/v1/sim/equipment":
            return equipment.status()
        if path == "/api/v1/sim/readings":
            return equipment.readings()
        raise Refused("NOT_FOUND", "There is no such resource.")

    def _route(self, path: str, parameters: dict[str, Any]) -> tuple[str, str, Any]:
        """(permission, action, target) of a POST route."""
        acknowledge = re.fullmatch(r"/api/v1/alarms/([^/]+)/acknowledge", path)
        if acknowledge:
            return "acknowledge", "alarm.acknowledge", acknowledge[1]
        routes = {
            "/api/v1/rf/inhibit": ("inhibit", "rf.inhibit", "rf"),
            "/api/v1/maintenance/clear-fault": ("clear_fault", "fault.clear", parameters.get("alarm_id")),
            "/api/v1/sim/faults": ("simulate", "sim.fault", "simulator"),
        }
        if path not in routes:
            raise Refused("NOT_FOUND", "There is no such resource.")
        return routes[path]

    def _command(self, path: str, actor: str, role: str, body: Any) -> tuple[int, dict[str, Any]]:
        parameters = body.get("parameters") if isinstance(body, dict) else None
        parameters = parameters if isinstance(parameters, dict) else {}
        permission, action, target = self._route(path, parameters)
        self._allow(role, permission)
        if (not isinstance(body, dict) or set(body) - set(COMMAND_REQUIRED + COMMAND_OPTIONAL)
                or any(not isinstance(body.get(key), str) or not body[key] for key in COMMAND_REQUIRED)):
            raise Refused("INVALID_SCHEMA", "The request does not match its schema.")
        if body["actor"] != actor:
            raise Refused("PERMISSION_DENIED", "The actor is not the authenticated user.")
        if body["action"] != action or body["target"] != target:
            raise Refused("INVALID_SCHEMA", "The action or the target does not match the route.")
        fingerprint = json.dumps({k: v for k, v in body.items() if k != "timestamp_utc"}, sort_keys=True)
        known = self._done.get(body["command_id"])
        if known is not None:
            if known[0] == fingerprint:
                return known[1], known[2]
            raise Refused("ID_CONFLICT", "This identifier was already used for something else.")
        mute = action == "rf.inhibit"
        result = {"command_id": body["command_id"], "operation_id": str(uuid.uuid4()), "outcome": "ACCEPTED"}
        try:
            # A request to mute is never held back by its age.
            if not mute:
                try:
                    age = datetime.now(timezone.utc) - datetime.fromisoformat(body["timestamp_utc"].replace("Z", "+00:00"))
                    fresh = abs(age.total_seconds()) <= MAX_AGE_S
                except (ValueError, TypeError) as error:
                    raise Refused("INVALID_SCHEMA", "timestamp_utc needs a date, a time and a zone.") from error
                if not fresh:
                    raise Refused("STALE_COMMAND", "The time of the command is outside the accepted window.")
            answer = 202 if mute else 200, self._envelope({"command": result, "resource": self._order(action, target, actor, parameters)})
        except Refused as refusal:
            result["outcome"] = "CONFLICT" if ERRORS[refusal.code][0] == 409 else "REJECTED"
            result["detail"] = refusal.code
            answer = ERRORS[refusal.code][0], self._envelope({"command": result}, refusal)
        self._done[body["command_id"]] = (fingerprint, *answer)
        while len(self._done) > 1000:
            del self._done[next(iter(self._done))]
        return answer

    def _order(self, action: str, target: str, actor: str, parameters: dict[str, Any]) -> Any:
        if action == "rf.inhibit":
            self.equipment.inhibit()
            return self.equipment.transmitter_view()
        if action == "alarm.acknowledge":
            return self.equipment.acknowledge(target, actor)
        if action == "fault.clear":
            return self.equipment.clear_fault(target)
        fault, active = parameters.get("fault"), parameters.get("active")
        if not isinstance(fault, str) or not isinstance(active, bool):
            raise Refused("INVALID_SCHEMA", "Unknown fault.")
        self.equipment.inject(fault, active)
        self.equipment.tick()
        return {"faults": sorted(self.equipment.faults)}


class MqttFeed:
    """Publishes what the equipment knows on the four topics of the server. It subscribes to nothing."""

    def __init__(self, facade: Facade, host: str, port: int) -> None:
        self.facade = facade
        will = Message(TOPICS["status"], json.dumps(mqtt_status("offline")).encode(), 1, True)
        self.client = Publisher(host, port, f"synwave-test-{facade.equipment.boot_id[:8]}", will)
        self._events: list[dict[str, Any]] = []
        facade.equipment.listeners.append(self._events.append)
        facade.services.append("mqtt")
        self._send("status", mqtt_status(), 1, True)

    def _send(self, topic: str, message: Any, qos: int, retain: bool = False) -> None:
        self.client.publish(TOPICS[topic], json.dumps(message).encode(), qos=qos, retain=retain)

    def publish(self) -> None:
        """The events since the last call, then the readings and the active alarms."""
        with self.facade.lock:
            equipment = self.facade.equipment
            events, self._events[:] = list(self._events), []
            stamp = {"boot_id": equipment.boot_id, "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
            readings = equipment.telemetry()
            alarms = [dict(a) for a in equipment.alarms.values() if a["active"]]
        for event in events:
            self._send("events", event, 1)
        self._send("telemetry", {**stamp, "readings": readings}, 0)
        self._send("alarms", {**stamp, "alarms": alarms}, 1)

    def close(self) -> None:
        self._send("status", mqtt_status("offline"), 1, True)
        self.client.close()


def http_server(facade: Facade, port: int = 0) -> ThreadingHTTPServer:
    """An HTTP server on 127.0.0.1 over the facade; port 0 takes a free one. The caller starts and stops it."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            pass

        def _answer(self, code: int, body: dict[str, Any]) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self, method: str, body: Any = None) -> None:
            self._answer(*facade.handle(method, self.path, self.headers.get("Authorization"), body))

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_POST(self) -> None:  # noqa: N802
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= MAX_BODY:
                    self.close_connection = True
                    self._answer(413, facade._envelope(error=Refused("PAYLOAD_TOO_LARGE", "The request is too large.")))
                    return
                body = json.loads(self.rfile.read(length))
            except ValueError:
                body = None
            self._handle("POST", body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(security_file: str, port: int = 8471, mqtt: tuple[str, int] | None = None, stop: threading.Event | None = None,
          scenario: str | None = None, seed: int | None = None) -> None:
    """Run the simulator until `stop` is set or the program is interrupted. No request arms or transmits; a scenario
    named by whoever starts the program gives its own simulated orders."""
    stop = stop or threading.Event()
    script = SCENARIOS[scenario] if scenario else None
    equipment = Equipment(seed=seed, dab=script.dab if script else True, wall=lambda: datetime.now(timezone.utc))
    facade = Facade(equipment, load_tokens(security_file))
    server = http_server(facade, port)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    feed = None
    try:
        if mqtt:
            feed = MqttFeed(facade, *mqtt)
        print(f"simulated equipment on http://127.0.0.1:{server.server_address[1]} (transmit inhibited)", flush=True)
        step = 0
        while not stop.wait(facade.equipment.period_ms / 1000):
            step += 1
            with facade.lock:
                for at, order, arguments in script.orders if script else ():
                    if at == step:
                        give(equipment, order, arguments)
                facade.tick()
            if feed:
                feed.publish()
    except KeyboardInterrupt:
        pass
    finally:
        if feed:
            feed.close()
        server.shutdown()
        server.server_close()
