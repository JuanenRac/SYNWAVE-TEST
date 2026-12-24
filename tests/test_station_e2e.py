# =============================================================================
# SYNWAVE - tests/test_station_e2e.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""End to end against a built SYNWAVE-SERVER, used through the Python client of SYNWAVE-SDK where it has the call and
over plain HTTP where it has not: the roles with the auditor, the second factor, the event channel of a session, alarms,
the programme with RDS, the simulated nodes, the audit chain and the packages of an update that are refused.

SYNWAVE_SERVER_DIR names the built server and SYNWAVE_SDK_DIR a checkout of SYNWAVE-SDK; without both the tests are
skipped. Everything is simulated: nothing transmits and no hardware is used.
"""
import base64
import gzip
import hashlib
import hmac
import io
import json
import os
import secrets
import shutil
import sqlite3
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from test_server_acceptance import SERVER_DIR
from test_server_journey import ROLES, Station, reason, refusal

SDK_DIR = os.environ.get("SYNWAVE_SDK_DIR", "")
SKIP = "SYNWAVE_SERVER_DIR and SYNWAVE_SDK_DIR are not both set; the station tests are skipped"
READY = bool(SERVER_DIR and SDK_DIR)
if SDK_DIR:
    sys.path.insert(0, str(Path(SDK_DIR).resolve() / "python" / "src"))
    from synwave_sdk._websocket import WebSocket, WebSocketClosed
    from synwave_sdk.client import ApiError, SynwaveClient, confirmation_id

# Every route that answers only to somebody who is signed in.
READS = ("/api/v1/me", "/api/v1/system", "/api/v1/capabilities", "/api/v1/transmitter", "/api/v1/telemetry", "/api/v1/alarms",
         "/api/v1/events", "/api/v1/configs", "/api/v1/config-transactions/x", "/api/v1/operations/x", "/api/v1/programme",
         "/api/v1/programme/timetable", "/api/v1/programme/preview", "/api/v1/rds", "/api/v1/audit/events",
         "/api/v1/audit/verify", "/api/nodes", "/api/auth/account", "/api/admin/users", "/api/admin/update", "/api/admin/system",
         "/api/admin/system/logs", "/api/admin/system/diagnostics")
ORDERS = ("/api/v1/programme/timetable", "/api/v1/programme/override", "/api/v1/programme/release", "/api/v1/rds/settings",
          "/api/v1/rds/traffic", "/api/v1/config-transactions", "/api/v1/alarms/x/acknowledge", "/api/v1/maintenance/clear-fault",
          "/api/v1/rf/inhibit", "/api/v1/sim/faults", "/api/nodes/pa-1/enrol", "/api/nodes/pa-1/delete", "/api/auth/logout",
          "/api/auth/password", "/api/admin/users", "/api/admin/backup", "/api/admin/backup/restore", "/api/admin/system/restart",
          "/api/admin/update/github", "/api/admin/update/install", "/api/admin/update/rollback", "/api/admin/update/cancel")
AUDIT_READERS = ("administrator", "auditor")


def one_time_code(secret: str, offset: int = 0) -> str:
    """RFC 6238 with SHA-1, 6 digits, 30 s, as an authenticator application computes it."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", int(time.time() // 30) + offset), hashlib.sha1).digest()
    start = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[start:start + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


class AuditedStation(Station):
    """A station with a token for the auditor too, and room for the refusals that these tests make on purpose."""

    def __init__(self, folder: Path, settings: dict[str, str] | None = None):
        super().__init__(folder, {"SYNWAVE_AUTH_FAILURES_PER_MINUTE": "1000", **(settings or {})})
        self.tokens["auditor"] = secrets.token_urlsafe(32)
        self.security.write_text(json.dumps({"tokens": [
            {"actor": role, "role": role, "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
            for role, token in self.tokens.items()
        ]}), encoding="utf-8")


class StationCase(unittest.TestCase):
    SETTINGS: dict[str, str] = {}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.station = AuditedStation(self.folder, self.SETTINGS)
        self.addCleanup(self.station.stop)
        self.station.start()

    def client(self, role=None) -> "SynwaveClient":
        """The SDK client, with the token of a role or with none."""
        return SynwaveClient(self.station.url, token=None if role is None else self.station.tokens[role], timeout=20)

    def user(self, name, role) -> str:
        password = secrets.token_urlsafe(16)
        self.client("administrator").create_user(name, role, password)
        return password

    def signed_in(self, name, password, code=None) -> "SynwaveClient":
        client = self.client()
        client.login(name, password, code)
        return client

    def refused(self, call, *arguments, **named) -> "ApiError":
        with self.assertRaises(ApiError) as caught:
            call(*arguments, **named)
        return caught.exception

    def entries(self):
        return self.client("auditor").audit_events()["entries"]

    def audited(self):
        return {(entry["actor"], entry["action"], entry["outcome"]) for entry in self.entries()}

    def event_types(self):
        boot = self.station.call("GET", "/api/v1/system")[1]["system_boot_id"]
        return [event["event_type"] for event in self.station.read(f"/api/v1/events?boot_id={boot}&sequence=0")["events"]]

    def first_event(self):
        """Makes an event now: `?sequence=0` asks for what came after the first one of this start of the server."""
        self.station.fault("sensor_fault")
        self.station.fault("sensor_fault", False)

    def transmitter(self):
        return {key: value for key, value in self.station.read("/api/v1/transmitter").items()
                if key in ("state", "rf_condition", "transmit")}


@unittest.skipUnless(READY, SKIP)
class RolesTest(StationCase):
    def test_without_a_token_nothing_is_answered(self):
        for method, paths in (("GET", READS), ("POST", ORDERS)):
            for path in paths:
                with self.subTest(method=method, path=path):
                    body = None if method == "GET" else {}
                    self.assertEqual(self.station.call(method, path, body, token=None)[0], 401)
                    self.assertEqual(self.station.call(method, path, body, token=secrets.token_urlsafe(32))[0], 401)

    def test_the_auditor_reads_the_audit_and_nothing_else(self):
        auditor = self.signed_in("inspector", self.user("inspector", "auditor"))
        self.assertEqual(auditor.me(), {"actor": "inspector", "role": "auditor", "permissions": ["audit"]})
        self.assertIn(("inspector", "auth.login", "ACCEPTED"), {(e["actor"], e["action"], e["outcome"])
                                                                for e in auditor.audit_events()["entries"]})
        token = auditor._token
        self.assertTrue(self.station.call("GET", "/api/v1/audit/verify", token=token)[1]["data"]["intact"])
        for call in (auditor.system, auditor.transmitter, auditor.telemetry, auditor.alarms, auditor.configs, auditor.users,
                     auditor.updates, auditor.server_info, auditor.server_logs, auditor.diagnostics):
            with self.subTest(call=call.__name__):
                self.assertEqual(self.refused(call).status, 403)
        for path in ("/api/v1/rds", "/api/v1/programme", "/api/nodes"):
            self.assertEqual(refusal(self.station.call("GET", path, token=token)), (403, "PERMISSION_DENIED"), path)
        self.assertEqual(self.refused(auditor.inhibit_rf).status, 403)
        self.assertEqual(self.refused(auditor.acknowledge_alarm, "x").status, 403)
        self.assertEqual(self.refused(auditor.clear_fault, "x").status, 403)
        self.assertIn(("inspector", "rf.inhibit", "PERMISSION_DENIED"), self.audited())
        self.assertNotIn("mute_request", self.station.read("/api/v1/transmitter"))

    def test_only_the_administrator_and_the_auditor_read_the_audit(self):
        for role in (*ROLES, "auditor"):
            for path in ("/api/v1/audit/events", "/api/v1/audit/verify"):
                status = self.station.call("GET", path, token=self.station.tokens[role])[0]
                self.assertEqual(status, 200 if role in AUDIT_READERS else 403, f"{role} {path}")

    def test_a_changed_account_loses_its_sessions(self):
        password = self.user("worker", "operator")
        admin = self.client("administrator")
        for label, change in (("role", {"role": "viewer"}), ("disabled", {"disabled": True})):
            session = self.signed_in("worker", password)
            admin.change_user("worker", **change)
            self.assertEqual(self.refused(session.me).status, 401, label)
        self.assertEqual(self.refused(self.signed_in, "worker", password).status, 401)
        admin.change_user("worker", disabled=False)
        session = self.signed_in("worker", password)
        self.assertEqual(session.me()["role"], "viewer")
        admin.delete_user("worker", confirm=True)
        self.assertEqual(self.refused(session.me).status, 401)


@unittest.skipUnless(READY, SKIP)
class SecondFactorTest(StationCase):
    def test_the_codes_are_asked_for_once_switched_on(self):
        password = self.user("careful", "engineer")
        client = self.signed_in("careful", password)
        secret = client.setup_two_factor(password)["secret"]
        self.assertEqual(self.refused(client.confirm_two_factor, "000000" if one_time_code(secret) != "000000" else "111111").status, 403)
        recovery = client.confirm_two_factor(one_time_code(secret))["recovery_codes"]
        self.assertEqual(len(recovery), 10)
        self.assertTrue(client.account()["two_factor"])

        self.assertEqual(self.refused(self.signed_in, "careful", password).reason, "code_required")
        self.assertEqual(self.refused(self.signed_in, "careful", password, "no").reason, "bad_code")
        later = one_time_code(secret, 1)
        self.assertEqual(self.signed_in("careful", password, later).me()["role"], "engineer")
        # A code that was used is not good again.
        self.assertEqual(self.refused(self.signed_in, "careful", password, later).reason, "bad_code")

        # A recovery code stands in for the application, once.
        rescued = self.signed_in("careful", password, recovery[0].lower().replace("-", " "))
        self.assertEqual(rescued.account()["recovery_codes_left"], 9)
        self.assertEqual(self.refused(self.signed_in, "careful", password, recovery[0]).reason, "bad_code")
        self.assertIn(("careful", "auth.recovery_code_used", "ACCEPTED"), self.audited())

        self.client("administrator").change_user("careful", reset_two_factor=True)
        self.assertEqual(self.refused(rescued.me).status, 401)
        self.assertFalse(self.signed_in("careful", password).account()["two_factor"])
        trail = json.dumps(self.entries())
        for hidden in (password, secret, *recovery):
            self.assertNotIn(hidden, trail)

    def test_the_second_factor_survives_a_restart(self):
        password = self.user("kept", "operator")
        client = self.signed_in("kept", password)
        secret = client.setup_two_factor(password)["secret"]
        client.confirm_two_factor(one_time_code(secret))
        self.station.restart()
        self.assertEqual(self.refused(self.signed_in, "kept", password).reason, "code_required")
        self.assertEqual(self.signed_in("kept", password, one_time_code(secret, 1)).me()["actor"], "kept")
        for path in (self.folder / "data").rglob("*"):
            if path.is_file():
                self.assertNotIn(secret.encode(), path.read_bytes(), path.name)


@unittest.skipUnless(READY, SKIP)
class EventChannelTest(StationCase):
    def channel(self, token):
        """An authenticated channel that has received its snapshot."""
        socket = WebSocket(self.station.url.replace("http", "ws", 1) + "/ws", 10, 10)
        self.addCleanup(socket.close)
        socket.send_text(json.dumps({"type": "auth", "token": token}))
        while json.loads(socket.receive_text()).get("type") != "snapshot":
            pass
        return socket

    def closing(self, socket, seconds=10.0):
        """The close code and reason of a channel that has to end."""
        deadline = time.monotonic() + seconds
        try:
            while time.monotonic() < deadline:
                socket.receive_text()
        except WebSocketClosed as closed:
            return closed.code, closed.reason
        self.fail("the channel stayed open")

    def open(self, socket):
        for _ in range(5):
            self.assertIn(json.loads(socket.receive_text())["type"], ("telemetry", "event", None))

    def test_logging_out_ends_the_channel_of_that_session_only(self):
        password = self.user("listener", "viewer")
        first, second = self.signed_in("listener", password), self.signed_in("listener", password)
        ended, other = self.channel(first._token), self.channel(second._token)
        token_channel = self.channel(self.station.tokens["viewer"])
        first.logout()
        self.assertEqual(self.closing(ended), (1008, "session ended"))
        self.open(other)
        self.open(token_channel)

    def test_an_account_that_changes_ends_its_channels(self):
        password = self.user("listener", "viewer")
        own, other = self.signed_in("listener", password), self.signed_in("listener", password)
        kept, ended = self.channel(own._token), self.channel(other._token)
        own.change_password(password, password + "-new")
        self.assertEqual(self.closing(ended), (1008, "session ended"))
        self.open(kept)
        self.client("administrator").change_user("listener", disabled=True)
        self.assertEqual(self.closing(kept), (1008, "session ended"))

    def test_the_client_of_the_sdk_stops_when_its_session_ends(self):
        client = self.signed_in("follower", self.user("follower", "operator"))
        token = client._token
        items = client.follow_events(max_failures=1)
        self.addCleanup(items.close)
        self.assertEqual(next(items)["reason"], "first")
        self.assertEqual(self.station.call("POST", "/api/auth/logout", {}, token=token)[0], 200)
        with self.assertRaises(ApiError) as caught:
            for _ in range(100):
                next(items)
        self.assertEqual(caught.exception.status, 401)

    def test_no_channel_for_a_bad_token_or_the_auditor(self):
        for token in (secrets.token_urlsafe(32), self.station.tokens["auditor"]):
            socket = WebSocket(self.station.url.replace("http", "ws", 1) + "/ws", 10, 10)
            self.addCleanup(socket.close)
            socket.send_text(json.dumps({"type": "auth", "token": token}))
            self.assertEqual(self.closing(socket), (1008, "authentication failed"))


@unittest.skipUnless(READY, SKIP)
class AlarmTest(StationCase):
    def alarm(self, code):
        return next(a for a in self.client("viewer").alarms()["alarms"] if a["code"] == code)

    def test_a_closed_alarm_is_kept_and_can_still_be_acknowledged(self):
        self.station.fault("sensor_fault")
        self.assertTrue(self.alarm("SIM_SENSOR_FAULT")["active"])
        self.station.fault("sensor_fault", False)
        closed = self.alarm("SIM_SENSOR_FAULT")
        self.assertFalse(closed["active"])
        operator = self.client("operator")
        operator.acknowledge_alarm(closed["alarm_id"])
        operator.acknowledge_alarm(closed["alarm_id"])
        self.assertEqual(self.alarm("SIM_SENSOR_FAULT")["acknowledged_by"], "operator")
        self.assertEqual(self.event_types().count("ALARM_ACKNOWLEDGED"), 1)
        self.client("engineer").acknowledge_alarm(closed["alarm_id"])
        self.assertEqual(self.alarm("SIM_SENSOR_FAULT")["acknowledged_by"], "operator")

    def test_a_latched_fault_and_its_acknowledgement_survive_a_restart(self):
        self.station.fault("critical_fault")
        alarm_id = self.alarm("SIM_CRITICAL_FAULT")["alarm_id"]
        self.client("operator").acknowledge_alarm(alarm_id)
        self.station.restart()
        kept = self.alarm("SIM_CRITICAL_FAULT")
        self.assertEqual((kept["alarm_id"], kept["active"], kept["acknowledged_by"]), (alarm_id, True, "operator"))
        self.assertEqual(self.transmitter()["transmit"], "inhibited")
        self.assertEqual(self.refused(self.client("operator").clear_fault, alarm_id).status, 403)
        self.client("service").clear_fault(alarm_id)
        self.assertFalse(self.alarm("SIM_CRITICAL_FAULT")["active"])
        self.assertIn(("service", "fault.clear", "ACCEPTED"), self.audited())


@unittest.skipUnless(READY, SKIP)
class ProgrammeAndRdsTest(StationCase):
    def rds(self, role="viewer"):
        return self.station.read("/api/v1/rds", role)

    def settings(self, **changes):
        return {**self.rds()["settings"], "enabled": True, "pi": "2C01", "ps": "OWN", "radiotext": "Own text", "tp": True, **changes}

    def save(self, settings, base, role="engineer"):
        return self.station.order("/api/v1/rds/settings", role, "rds.settings", "rds",
                                  {"base_revision": base, "settings": settings})

    def override(self, **changes):
        status, answer = self.station.order("/api/v1/programme/override", "operator", "programme.override", "programme",
                                            {"changes": changes, "minutes": 5})
        self.assertEqual(status, 200, answer)

    def traffic(self, role, on):
        parameters = {"on": on, "minutes": 5} if on else {"on": on}
        return self.station.order("/api/v1/rds/traffic", role, "rds.traffic", "rds", parameters)

    def test_a_timetable_that_overlaps_is_refused_whole(self):
        entry = {"days": [1, 2, 3, 4, 5, 6, 7], "start": "00:00", "end": "24:00", "changes": {"dls": "one"}}
        table = {"time_zone": "UTC", "defaults": {"service_label": "New"}, "events": [],
                 "weekly": [{"id": "a", "name": "A", **entry}, {"id": "b", "name": "B", **entry}]}
        def programme():
            return {key: value for key, value in self.station.read("/api/v1/programme").items() if not key.startswith("now_")}

        before = programme()
        status, answer = self.station.order("/api/v1/programme/timetable", "engineer", "programme.timetable", "programme",
                                            {"base_revision": 0, "timetable": table})
        self.assertEqual((status, answer["error"]["code"]), (400, "INVALID_SCHEMA"))
        self.assertTrue(answer["error"]["details"]["problems"])
        self.assertEqual(programme(), before)
        self.assertEqual(refusal(self.station.order("/api/v1/programme/timetable", "operator", "programme.timetable",
                                                    "programme", {"base_revision": 0, "timetable": table})),
                         (403, "PERMISSION_DENIED"))

    def test_the_rds_follows_the_programme_and_is_kept(self):
        start = self.transmitter()
        self.assertFalse(self.rds()["settings"]["enabled"])
        self.assertEqual(refusal(self.save(self.settings(), 0, "operator")), (403, "PERMISSION_DENIED"))
        self.assertEqual(refusal(self.save(self.settings(pi=""), 0)), (400, "INVALID_SCHEMA"))
        status, answer = self.save(self.settings(), 0)
        self.assertEqual(status, 200, answer)
        self.assertEqual(refusal(self.save(self.settings(ps="OLDER"), 0)), (409, "STALE_REVISION"))
        self.assertEqual((self.rds()["effective"]["ps"], self.rds()["encoder_connected"]), ("OWN", False))

        self.override(short_label="NEWS", radiotext="Informaci\u00f3n", announcements=["road_traffic"])
        effective = self.rds()["effective"]
        self.assertEqual({key: effective[key] for key in ("ps", "radiotext", "ta", "ta_source")},
                         {"ps": "NEWS", "radiotext": "Informacion", "ta": True, "ta_source": "programme"})
        self.assertIn("radiotext", effective["altered"])
        self.assertIn("rds_ta = true", self.rds()["encoder_settings"])
        status, answer = self.station.order("/api/v1/programme/release", "operator", "programme.release", "programme")
        self.assertEqual(status, 200, answer)
        self.assertEqual((self.rds()["effective"]["ps"], self.rds()["effective"]["ta"]), ("OWN", False))

        self.assertEqual(refusal(self.traffic("viewer", True)), (403, "PERMISSION_DENIED"))
        self.assertEqual(self.traffic("operator", True)[0], 200)
        self.assertEqual(self.rds()["effective"]["ta_source"], "manual")
        self.station.restart()
        view = self.rds()
        self.assertEqual((view["revision"], view["settings"]["pi"], view["announcements"]), (1, "2C01", []))
        self.assertEqual(self.transmitter(), start)


@unittest.skipUnless(READY, SKIP)
class NodeTest(StationCase):
    def nodes(self, role="viewer"):
        return {node["node_id"]: node for node in self.station.read("/api/nodes", role)["nodes"]}

    def order(self, node, what, body, role="administrator"):
        return self.station.call("POST", f"/api/nodes/{node}/{what}", body, token=self.station.tokens[role])

    def test_a_node_is_enrolled_kept_and_removed(self):
        start = self.transmitter()
        found = self.nodes()
        self.assertEqual({node["status"] for node in found.values()}, {"discovered"})
        body = {"fingerprint": found["pa-1"]["fingerprint"], "confirm": True}
        for role in (*ROLES, "auditor"):
            if role != "administrator":
                self.assertEqual(refusal(self.order("pa-1", "enrol", body, role)), (403, "PERMISSION_DENIED"), role)
        self.assertEqual(reason(self.order("pa-1", "enrol", {**body, "confirm": False})), (400, "confirmation_missing"))
        self.assertEqual(reason(self.order("pa-1", "enrol", {**body, "fingerprint": "0" * 12})), (409, "fingerprint_mismatch"))
        self.assertEqual(refusal(self.order("pa-9", "enrol", body)), (404, "NOT_FOUND"))
        self.assertFalse(self.nodes()["pa-1"]["enrolled"])
        self.first_event()

        self.assertEqual(self.order("pa-1", "enrol", body)[0], 200)
        node = self.nodes()["pa-1"]
        self.assertEqual((node["enrolled"], node["status"], node["enrolled_by"]), (True, "online", "administrator"))
        self.assertEqual(reason(self.order("pa-1", "enrol", body)), (409, "already_enrolled"))
        self.assertIn("NODE_ENROLLED", self.event_types())

        passphrase = secrets.token_urlsafe(16)
        backup = self.station.call("POST", "/api/admin/backup", {"passphrase": passphrase})[1]["data"]
        self.station.restart()
        self.assertTrue(self.nodes()["pa-1"]["enrolled"])
        self.first_event()

        self.assertEqual(refusal(self.order("pa-1", "delete", {"confirm": True}, "service")), (403, "PERMISSION_DENIED"))
        self.assertEqual(reason(self.order("pa-1", "delete", {})), (400, "confirmation_missing"))
        self.assertEqual(self.order("pa-1", "delete", {"confirm": True})[0], 200)
        self.assertEqual(self.nodes()["pa-1"]["status"], "discovered")
        self.assertEqual(refusal(self.order("pa-1", "delete", {"confirm": True})), (404, "NOT_FOUND"))
        self.assertIn("NODE_REMOVED", self.event_types())

        status, answer = self.station.call("POST", "/api/admin/backup/restore",
                                           {"passphrase": passphrase, "backup": backup, "confirm": True})
        self.assertEqual(status, 200, answer)
        self.assertTrue(self.nodes()["pa-1"]["enrolled"])
        self.assertLessEqual({("administrator", "node.enrol", "ACCEPTED"), ("administrator", "node.remove", "ACCEPTED"),
                              ("administrator", "node.enrol", "fingerprint_mismatch"),
                              ("engineer", "node.enrol", "PERMISSION_DENIED")}, self.audited())
        self.assertEqual(self.transmitter(), start)


@unittest.skipUnless(READY, SKIP)
class AuditChainTest(StationCase):
    def verify(self):
        return self.station.read("/api/v1/audit/verify", "auditor")

    def make_a_trail(self):
        for _ in range(3):
            self.client("operator").inhibit_rf()

    def rewrite(self, change):
        """Stops the server, changes the saved audit in its database by hand and starts it again."""
        self.station.stop()
        with closing(sqlite3.connect(self.folder / "data" / "synwave.db")) as database, database:
            entries = [json.loads(line) for (line,) in database.execute("SELECT line FROM audit ORDER BY n")]
            change(entries)
            database.execute("DELETE FROM audit")
            database.executemany("INSERT INTO audit (utc, action, hash, line) VALUES (?, ?, ?, ?)",
                                 [(e["timestamp_utc"], e["action"], e.get("hash"), json.dumps(e)) for e in entries])
        self.station.start()

    def test_the_chain_is_whole_across_a_restart(self):
        self.make_a_trail()
        before = self.verify()
        self.assertEqual((before["intact"], before["unsealed"], before["broken_at"]), (True, 0, None))
        self.assertEqual(before["head"], self.entries()[-1]["hash"])
        self.station.restart()
        self.make_a_trail()
        after = self.verify()
        self.assertEqual((after["intact"], after["broken_at"]), (True, None))
        self.assertGreater(after["entries"], before["entries"])

    def test_a_changed_line_is_found(self):
        self.make_a_trail()
        self.rewrite(lambda audit: audit[1].update(actor="somebody"))
        found = self.verify()
        self.assertEqual((found["intact"], found["broken_at"]), (False, 1), found)

    def test_a_removed_line_is_found(self):
        self.make_a_trail()
        self.rewrite(lambda audit: audit.pop(1))
        found = self.verify()
        self.assertEqual((found["intact"], found["broken_at"]), (False, 1), found)


def archive(entries) -> bytes:
    """A .tgz of (name, text) files; a (name, None) entry is a symbolic link."""
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as zipped, tarfile.open(fileobj=zipped, mode="w",
                                                                              format=tarfile.USTAR_FORMAT) as tar:
        for name, text in entries:
            entry = tarfile.TarInfo(name)
            if text is None:
                entry.type, entry.linkname = tarfile.SYMTYPE, "/etc/passwd"
                tar.addfile(entry)
            else:
                data = text.encode()
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
    return out.getvalue()


@unittest.skipUnless(READY, SKIP)
class UpdateRefusalTest(StationCase):
    """The installation is simulated by the server: nothing on the disk changes and nothing is asked of GitHub."""

    STUDIO = [("dist/index.html", "<title>simulated</title>")]

    def setUp(self):
        keys = tempfile.TemporaryDirectory()
        self.addCleanup(keys.cleanup)
        self.keys = Path(keys.name)
        self.key, public = self.new_key("release")
        self.SETTINGS = {"SYNWAVE_UPDATE_SIMULATE": "1", "SYNWAVE_UPDATE_UPLOAD": "1", "SYNWAVE_UPDATE_PUBLIC_KEY": public,
                         "SYNWAVE_UPDATE_MAX_MB": "1"}
        super().setUp()
        self.service = self.client("service")

    def new_key(self, name):
        key = self.keys / f"{name}.pem"
        public = subprocess.run(
            [shutil.which("node"), "-e", "const c=require('node:crypto'),p=c.generateKeyPairSync('ed25519');"
             "require('node:fs').writeFileSync(process.argv[1],p.privateKey.export({format:'pem',type:'pkcs8'}));"
             "process.stdout.write(p.publicKey.export({format:'der',type:'spki'}).subarray(-32).toString('hex'))", str(key)],
            check=True, capture_output=True, text=True).stdout
        return key, public

    def signed(self, name, data, key=None):
        """The signature that the signing tool of the server writes for a package of that name."""
        folder = Path(tempfile.mkdtemp(dir=self.keys))
        (folder / name).write_bytes(data)
        tool = Path(SERVER_DIR).resolve() / "tools" / "sign_package.mjs"
        subprocess.run([shutil.which("node"), str(tool), "--key", str(key or self.key), str(folder / name)], check=True,
                       capture_output=True)
        return (folder / (name + ".sig")).read_text(encoding="utf-8").strip()

    def upload(self, version, entries=None, component="studio"):
        name = f"synwave-{component}-{version}.tgz"
        data = archive(entries or self.STUDIO)
        return self.service.upload_update(name, data, self.signed(name, data))

    def install(self, plan_id, **named):
        first = self.service.install_update(plan_id, confirm=True, **named)
        return self.service.install_update(plan_id, confirm=True, confirmation=confirmation_id(first), **named)

    def nothing_waits(self):
        view = self.service.updates()
        self.assertIsNone(view["plan"])
        self.assertEqual({c["id"]: c["installed"] for c in view["components"]}["studio"], None)

    def test_a_package_that_does_not_check_out_is_refused(self):
        good = archive(self.STUDIO)
        name = "synwave-studio-9.0.0.tgz"
        signature = self.signed(name, good)
        stranger, _ = self.new_key("stranger")
        cases = {
            "another key": ("bad_signature", name, good, self.signed(name, good, stranger)),
            "a changed package": ("bad_signature", name, good + b"\0", signature),
            "another version": ("bad_signature", "synwave-studio-9.9.9.tgz", good, signature),
            "another component": ("bad_signature", "synwave-server-9.0.0.tgz", good, signature),
            "no signature": ("bad_signature", name, good, ""),
            "another name": ("bad_name", "studio.tgz", good, signature),
        }
        for label, entries, component, why in (
            ("a path out of the folder", [*self.STUDIO, ("../outside", "x")], "studio", "unsafe_path"),
            ("a symbolic link", [*self.STUDIO, ("dist/link", None)], "studio", "unsafe_path"),
            ("no page", [("readme", "x")], "studio", "wrong_content"),
            ("another version inside", [("dist/server.mjs", "//"), ("package.json", '{"version":"1.0.0"}')], "server",
             "wrong_content"),
        ):
            data = archive(entries)
            other = f"synwave-{component}-9.0.0.tgz"
            cases[label] = (why, other, data, self.signed(other, data))
        broken = b"not an archive"
        cases["not an archive"] = ("bad_archive", name, broken, self.signed(name, broken))
        for label, (why, file_name, data, proof) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.refused(self.service.upload_update, file_name, data, proof).reason, why)
        large = secrets.token_bytes(1024 * 1024 + 1)
        self.assertEqual(self.refused(self.service.upload_update, name, large, signature).reason, "too_large")
        for role in ("viewer", "operator", "engineer", "auditor"):
            self.assertEqual(self.refused(self.client(role).upload_update, name, good, signature).status, 403, role)
        self.nothing_waits()
        self.assertEqual(self.refused(self.service.install_update, "x", confirm=True).reason, "plan_changed")
        self.assertIn(("service", "update.upload", "bad_signature"), self.audited())

    def test_an_order_that_is_not_complete_installs_nothing(self):
        plan = self.upload("9.0.1")["plan"]["plan_id"]
        self.assertEqual(self.refused(self.service.install_update, plan).reason, "confirmation_missing")
        self.assertEqual(self.refused(self.service.install_update, plan, confirm=True, confirmation="0" * 24).reason,
                         "confirmation_expired")
        self.assertEqual(self.refused(self.service.rollback_update, "studio", confirm=True).reason, "nothing_to_restore")
        self.assertEqual(self.refused(self.service.cancel_update).reason, "nothing_scheduled")
        self.assertEqual({c["id"]: c["installed"] for c in self.service.updates()["components"]}["studio"], None)
        self.install(plan)
        older = self.upload("9.0.0")["plan"]
        self.assertEqual(older["change"], "downgrade")
        self.assertEqual(self.refused(self.service.install_update, older["plan_id"], confirm=True).reason,
                         "downgrade_unconfirmed")
        same = self.upload("9.0.1")["plan"]
        self.assertEqual(self.refused(self.service.install_update, same["plan_id"], confirm=True).reason, "already_installed")
        self.assertEqual({c["id"]: c["installed"] for c in self.service.updates()["components"]}["studio"], "9.0.1")


@unittest.skipUnless(READY, SKIP)
class UpdateOffTest(StationCase):
    def test_nothing_is_taken_while_updates_are_off(self):
        service = self.client("service")
        data = archive([("dist/index.html", "x")])
        self.assertEqual(self.refused(service.upload_update, "synwave-studio-9.0.0.tgz", data, "0" * 128).reason, "disabled")
        self.assertEqual(self.refused(service.check_github_update, "studio").reason, "disabled")
        self.assertIsNone(service.updates()["plan"])


if __name__ == "__main__":
    unittest.main()
