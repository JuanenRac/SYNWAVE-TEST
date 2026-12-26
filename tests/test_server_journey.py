# =============================================================================
# SYNWAVE - tests/test_server_journey.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""End to end, as the people of a station would do it, over HTTP: signing in with each role, reading the status, changing
the configuration, scheduling the programme, silencing and clearing a fault, backing up and restoring, and updating.

The alarm journey runs twice, against a built SYNWAVE-SERVER and against the equipment simulator. SYNWAVE_SERVER_DIR names
the built server; without it these tests are skipped. Everything is simulated: nothing transmits.
"""
import hashlib
import json
import secrets
import shutil
import subprocess
import tempfile
import threading
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_server_acceptance import SERVER_DIR, SKIP, Server
from test_server_equipment import wait

from synwave_sim.equipment import Equipment
from synwave_sim.facade import PERMISSIONS, Facade, http_server, load_tokens

ROLES = ("viewer", "operator", "engineer", "service", "administrator", "auditor")
MAY = {
    "viewer": {"read"},
    "operator": {"read", "acknowledge", "inhibit", "programme", "arm", "transmit"},
    "engineer": {"read", "acknowledge", "configure", "inhibit", "simulate", "programme"},
    "service": {"read", "acknowledge", "inhibit", "clear_fault", "simulate"},
    "administrator": {"read", "acknowledge", "inhibit", "clear_fault", "audit", "administer", "level_ceiling",
                      "programme"},
    "auditor": {"audit"},
}


class Station(Server):
    """A server with one token of each role (the actor is the name of the role) and simulator control on."""

    def __init__(self, folder: Path, settings: dict[str, str] | None = None):
        super().__init__(folder, {"SYNWAVE_SIMULATOR_CONTROL": "1", **(settings or {})})
        self.tokens = {role: secrets.token_urlsafe(32) for role in ROLES}
        self.security.write_text(json.dumps({"tokens": [
            {"actor": role, "role": role, "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
            for role, token in self.tokens.items()
        ]}), encoding="utf-8")
        self.admin = self.tokens["administrator"]

    def read(self, path, role="viewer"):
        status, answer = self.call("GET", path, token=self.tokens[role])
        if status != 200:
            raise AssertionError(f"{path}: {status} {answer}")
        return answer["data"]

    def order(self, path, role, action, target, parameters=None, command_id=None):
        """(status, answer) of a command of /api/v1 sent by the user of that role."""
        body = {"command_id": command_id or str(uuid.uuid4()), "actor": role, "action": action, "target": target,
                "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        if parameters is not None:
            body["parameters"] = parameters
        return self.call("POST", path, body, token=self.tokens[role])

    def fault(self, name, active=True):
        status, answer = self.order("/api/v1/sim/faults", "engineer", "sim.fault", "simulator", {"fault": name, "active": active})
        if status != 200:
            raise AssertionError(f"fault {name}: {status} {answer}")

    def settled(self):
        """Waits until the request to mute is confirmed by a reading."""
        return wait(lambda: self.read("/api/v1/transmitter").get("mute_request", {}).get("status") == "CONFIRMED")


def refusal(answer):
    status, body = answer
    return status, body["error"]["code"]


def reason(answer):
    status, body = answer
    return status, body["error"].get("details", {}).get("reason")


class Journey(unittest.TestCase):
    SETTINGS: dict[str, str] = {}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.station = self.new_station("first")

    def new_station(self, name):
        (self.folder / name).mkdir()
        station = Station(self.folder / name, self.SETTINGS)
        self.addCleanup(station.stop)
        station.start()
        return station

    def user(self, name, role, station=None):
        station = station or self.station
        password = secrets.token_urlsafe(16)
        status, answer = station.call("POST", "/api/admin/users", {"name": name, "role": role, "password": password})
        self.assertEqual(status, 200, answer)
        return password

    def login(self, name, password, station=None):
        return (station or self.station).call("POST", "/api/auth/login", {"user": name, "password": password}, token=None)

    def commit(self, txn, level):
        """Takes one change of configuration up to the commit; returns the answer of the commit."""
        generation = self.station.read("/api/v1/configs")["generation"]
        status, answer = self.station.order("/api/v1/config-transactions", "engineer", "config.create", "config",
                                            {"txn_id": txn, "base_generation": generation, "settings": {"test.level": level}})
        self.assertEqual(status, 201, answer)
        for step in ("stage", "validate", "prepare"):
            status, answer = self.station.order(f"/api/v1/config-transactions/{txn}/{step}", "engineer", f"config.{step}", txn)
            self.assertEqual(status, 200, answer)
        return self.station.order(f"/api/v1/config-transactions/{txn}/commit", "engineer", "config.commit", txn)

    def timetable(self, label, base):
        table = {"time_zone": "Europe/Madrid", "defaults": {"service_label": label}, "events": [], "weekly": [
            {"id": "all", "name": "All day", "days": [1, 2, 3, 4, 5, 6, 7], "start": "00:00", "end": "24:00",
             "changes": {"dls": f"{label} all day"}}]}
        return self.station.order("/api/v1/programme/timetable", "engineer", "programme.timetable", "programme",
                                  {"base_revision": base, "timetable": table})


@unittest.skipUnless(SERVER_DIR, SKIP)
class SignInTest(Journey):
    def test_each_role_signs_in_and_is_told_what_it_may_do(self):
        for role in ROLES:
            password = self.user(f"u-{role}", role)
            self.assertEqual(self.login(f"u-{role}", password + "x")[0], 401)
            status, answer = self.login(f"u-{role}", password)
            self.assertEqual((status, answer["data"]["role"]), (200, role))
            session = answer["data"]["token"]
            me = self.station.call("GET", "/api/v1/me", token=session)[1]["data"]
            self.assertEqual((me["actor"], set(me["permissions"])), (f"u-{role}", MAY[role]), role)
            # The simulator of the equipment gives the same answer for the permissions it has.
            self.assertEqual({name for name, roles in PERMISSIONS.items() if role in roles}, MAY[role] & set(PERMISSIONS), role)
            self.assertEqual(self.station.call("POST", "/api/auth/logout", {}, token=session)[0], 200)
            self.assertEqual(self.station.call("GET", "/api/v1/me", token=session)[0], 401)


# Without a carrier (the server is not told to pretend one) and with EDI off, as from the factory, these have no figure.
UNREAD_AT_REST = {"pa.vswr", "pa.efficiency", "pa.input_level", "frequency.carrier_error", "frequency.output_level", "dab.mer",
                  "dab.edi_lost_packets", "frequency.level_ceiling"}


@unittest.skipUnless(SERVER_DIR, SKIP)
class StatusAndConfigurationTest(Journey):
    def test_the_status_of_a_station_at_rest(self):
        system = self.station.read("/api/v1/system")
        self.assertEqual((system["health"], system["simulated"]), ("ONLINE", True))
        self.assertEqual({key: system["transmitter"][key] for key in ("state", "rf_condition", "transmit")},
                         {"state": "STOPPED", "rf_condition": "MUTED", "transmit": "inhibited"})
        self.assertEqual(self.station.read("/api/v1/capabilities")["transmit"], "never")
        readings = self.station.read("/api/v1/telemetry")["readings"]
        # At rest and with no carrier some quantities cannot be read: exactly those, without a value. The rest are valid.
        unread = {reading["metric_id"] for reading in readings if reading["quality"] != "VALID"}
        self.assertEqual(unread, UNREAD_AT_REST, readings)
        for reading in readings:
            self.assertEqual(reading["origin"], "SIMULATED", reading)
            if reading["metric_id"] in UNREAD_AT_REST:
                self.assertEqual((reading["quality"], reading["value"]), ("UNAVAILABLE", None), reading)
            else:
                self.assertIsInstance(reading["value"], (int, float), reading)

    def test_a_configuration_change_from_start_to_end(self):
        self.assertEqual(refusal(self.station.order("/api/v1/config-transactions", "operator", "config.create", "config",
                                                    {"txn_id": "t0", "base_generation": 0, "settings": {"test.level": 1}})),
                         (403, "PERMISSION_DENIED"))
        status, answer = self.commit("t1", 3)
        self.assertEqual((status, answer["data"]["resource"]["state"]), (200, "COMPLETE"), answer)
        self.assertEqual(self.station.read("/api/v1/configs"), {"generation": 1, "settings": {"test.level": 3}})
        self.assertEqual(refusal(self.station.order("/api/v1/config-transactions", "engineer", "config.create", "config",
                                                    {"txn_id": "old", "base_generation": 0, "settings": {"test.level": 1}})),
                         (409, "STALE_REVISION"))
        # With the transmitter armed the commit is blocked, and the change can be abandoned.
        self.station.fault("armed")
        status, answer = self.commit("t2", 9)
        self.assertEqual((status, answer["error"]["details"]["blockers"]), (423, ["DISARMED"]), answer)
        self.station.fault("armed", False)
        status, answer = self.station.order("/api/v1/config-transactions/t2/abort", "engineer", "config.abort", "t2")
        self.assertEqual(answer["data"]["resource"]["state"], "ABORTED")
        self.assertEqual(self.station.read("/api/v1/configs")["settings"], {"test.level": 3})
        self.assertEqual(self.station.read("/api/v1/transmitter")["transmit"], "inhibited")


@unittest.skipUnless(SERVER_DIR, SKIP)
class ProgrammeTest(Journey):
    def test_a_schedule_is_previewed_overridden_and_kept(self):
        status, answer = self.timetable("Test", 0)
        self.assertEqual(status, 200, answer)
        now = self.station.read("/api/v1/programme")
        self.assertEqual((now["revision"], now["programme"]), (1, {"service_label": "Test", "dls": "Test all day"}))
        preview = self.station.read("/api/v1/programme/preview?days=7")
        self.assertEqual((preview["days"], preview["changes"]), (7, []))
        self.assertEqual(refusal(self.timetable("Older", 0)), (409, "STALE_REVISION"))
        forced = {"changes": {"dls": "Now"}, "minutes": 5}
        self.assertEqual(refusal(self.station.order("/api/v1/programme/override", "viewer", "programme.override", "programme",
                                                    forced)), (403, "PERMISSION_DENIED"))
        status, answer = self.station.order("/api/v1/programme/override", "operator", "programme.override", "programme", forced)
        self.assertEqual(status, 200, answer)
        self.assertEqual(self.station.read("/api/v1/programme")["programme"]["dls"], "Now")
        status, answer = self.station.order("/api/v1/programme/release", "operator", "programme.release", "programme")
        self.assertEqual(status, 200, answer)
        self.station.restart()
        self.assertEqual(self.station.read("/api/v1/programme")["programme"]["dls"], "Test all day")
        self.assertEqual(self.station.read("/api/v1/transmitter")["transmit"], "inhibited")


class AlarmJourney:
    """A critical fault, the request to silence, the acknowledgement and the clearing, with the events that tell it."""

    def state(self):
        return self.station.read("/api/v1/transmitter")["state"]

    def alarm(self):
        return next(a for a in self.station.read("/api/v1/alarms")["alarms"] if a["code"] == "SIM_CRITICAL_FAULT")

    def test_a_fault_is_silenced_acknowledged_and_cleared(self):
        station = self.station
        station.fault("critical_fault")
        self.assertTrue(wait(lambda: self.state() == "FAULT_MUTED"))
        status, answer = station.order("/api/v1/rf/inhibit", "viewer", "rf.inhibit", "rf")
        self.assertEqual(status, 403, answer)
        status, answer = station.order("/api/v1/rf/inhibit", "operator", "rf.inhibit", "rf")
        self.assertEqual(status, 202, answer)
        self.assertTrue(station.settled())
        alarm_id = self.alarm()["alarm_id"]
        status, answer = station.order(f"/api/v1/alarms/{alarm_id}/acknowledge", "operator", "alarm.acknowledge", alarm_id)
        self.assertEqual(status, 200, answer)
        self.assertEqual((self.alarm()["acknowledged_by"], self.alarm()["active"]), ("operator", True))

        def clear(role):
            return station.order("/api/v1/maintenance/clear-fault", role, "fault.clear", alarm_id, {"alarm_id": alarm_id})

        self.assertEqual(refusal(clear("operator")), (403, "PERMISSION_DENIED"))
        self.assertEqual(refusal(clear("service")), (423, "INTERLOCK_OPEN"))
        station.fault("critical_fault", False)
        self.assertTrue(self.alarm()["active"], "a latched alarm stays until a person clears it")
        status, answer = clear("service")
        self.assertEqual(status, 200, answer)
        self.assertFalse(self.alarm()["active"])
        self.assertEqual(self.state(), "STOPPED")
        self.assertEqual(refusal(clear("service")), (409, "INVALID_STATE"))

        boot = station.call("GET", "/api/v1/system", token=station.tokens["viewer"])[1]["system_boot_id"]
        data = station.read(f"/api/v1/events?boot_id={boot}&sequence=0")
        self.assertFalse(data["snapshot_required"])
        sequences = [event["sequence"] for event in data["events"]]
        self.assertEqual(sequences, sorted(set(sequences)))
        kinds = {event["event_type"] for event in data["events"]}
        self.assertLessEqual({"STOP_REQUESTED", "MUTE_CONFIRMED", "ALARM_ACKNOWLEDGED", "FAULT_CLEARED"}, kinds)
        self.assertTrue(station.read("/api/v1/events?boot_id=another&sequence=0")["snapshot_required"])


@unittest.skipUnless(SERVER_DIR, SKIP)
class ServerAlarmTest(AlarmJourney, Journey):
    def test_the_orders_are_audited(self):
        self.station.order("/api/v1/rf/inhibit", "operator", "rf.inhibit", "rf")
        self.station.order("/api/v1/rf/inhibit", "viewer", "rf.inhibit", "rf")
        entries = self.station.read("/api/v1/audit/events", "auditor")["entries"]
        seen = {(e["actor"], e["action"], e["outcome"]) for e in entries}
        self.assertLessEqual({("operator", "rf.inhibit", "ACCEPTED"), ("viewer", "rf.inhibit", "PERMISSION_DENIED")}, seen)

    def test_the_auditor_checks_the_chain_and_reads_nothing_else(self):
        self.station.order("/api/v1/rf/inhibit", "operator", "rf.inhibit", "rf")
        check = self.station.read("/api/v1/audit/verify", "auditor")
        self.assertEqual((check["intact"], check["broken_at"], check["unsealed"]), (True, None, 0), check)
        self.assertGreaterEqual(check["entries"], 1)
        for path, role in (("/api/v1/system", "auditor"), ("/api/v1/audit/events", "engineer"), ("/api/v1/audit/verify", "engineer")):
            self.assertEqual(refusal(self.station.call("GET", path, token=self.station.tokens[role])), (403, "PERMISSION_DENIED"), path)


class SimulatedStation(Station):
    """The equipment simulator of this repository behind its HTTP routes, with the same tokens."""

    def start(self):
        facade = Facade(Equipment(), load_tokens(self.security))
        self.http = http_server(facade)
        self.halt = threading.Event()

        def clock():
            while not self.halt.wait(0.1):
                facade.tick()

        self.threads = [threading.Thread(target=self.http.serve_forever, args=(0.05,)), threading.Thread(target=clock)]
        for thread in self.threads:
            thread.start()
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"

    def stop(self):
        self.halt.set()
        self.http.shutdown()
        self.http.server_close()
        for thread in self.threads:
            thread.join()


class SimulatorAlarmTest(AlarmJourney, unittest.TestCase):
    """Needs no server: the same journey against the simulated equipment."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.station = SimulatedStation(Path(folder.name))
        self.station.start()
        self.addCleanup(self.station.stop)


@unittest.skipUnless(SERVER_DIR, SKIP)
class BackupTest(Journey):
    def test_a_backup_brings_a_station_back_and_to_another_machine(self):
        password = self.user("kept", "engineer")
        session = self.login("kept", password)[1]["data"]["token"]
        self.assertEqual(self.commit("t1", 4)[0], 200)
        self.assertEqual(self.timetable("Saved", 0)[0], 200)
        passphrase = secrets.token_urlsafe(16)
        status, answer = self.station.call("POST", "/api/admin/backup", {"passphrase": passphrase})
        self.assertEqual(status, 200, answer)
        backup = answer["data"]
        self.assertNotIn(password, json.dumps(backup))

        self.assertEqual(self.commit("t2", 8)[0], 200)
        self.assertEqual(self.timetable("Changed", 1)[0], 200)
        self.assertEqual(self.station.call("POST", "/api/admin/users/kept/delete", {"confirm": True})[0], 200)
        order = {"passphrase": passphrase, "backup": backup, "confirm": True}
        restore = "/api/admin/backup/restore"
        self.assertEqual(reason(self.station.call("POST", restore, {**order, "passphrase": passphrase + "x"})),
                         (400, "wrong_passphrase"))
        self.assertEqual(reason(self.station.call("POST", restore, {**order, "confirm": False})), (400, "confirmation_missing"))
        self.station.fault("mute_lost")
        self.assertEqual(refusal(self.station.call("POST", restore, order)), (423, "INTERLOCK_OPEN"))
        self.assertEqual(self.station.read("/api/v1/configs")["settings"], {"test.level": 8})
        self.station.fault("mute_lost", False)

        status, answer = self.station.call("POST", restore, order)
        self.assertEqual(status, 200, answer)
        self.assertEqual(self.station.read("/api/v1/configs"),
                         {"generation": answer["data"]["config_generation"], "settings": {"test.level": 4}})
        self.assertGreater(answer["data"]["config_generation"], 2)
        self.assertEqual(self.station.read("/api/v1/programme")["programme"]["service_label"], "Saved")
        self.assertEqual(self.station.call("GET", "/api/v1/me", token=session)[0], 401)
        self.assertEqual(self.login("kept", password)[0], 200)

        other = self.new_station("second")
        status, answer = other.call("POST", restore, order)
        self.assertEqual(status, 200, answer)
        self.assertEqual(other.read("/api/v1/configs")["settings"], {"test.level": 4})
        self.assertEqual(self.login("kept", password, other)[0], 200)
        self.assertEqual(other.read("/api/v1/transmitter")["transmit"], "inhibited")


# Makes a key pair, a package of Studio for each version asked and its signature, as the signing tool of the server does.
SIGN = """
const c = require("node:crypto"), zlib = require("node:zlib"), fs = require("node:fs"), path = require("node:path");
const [folder, ...versions] = process.argv.slice(1);
const { publicKey, privateKey } = c.generateKeyPairSync("ed25519");
for (const version of versions) {
  const data = Buffer.from("<title>simulated " + version + "</title>"), header = Buffer.alloc(512);
  header.write("dist/index.html", 0);
  header.write(data.length.toString(8).padStart(11, "0") + "\\0", 124);
  header.write("0", 156);
  header.write("ustar\\0", 257);
  const archive = zlib.gzipSync(Buffer.concat([header, data, Buffer.alloc((512 - data.length % 512) % 512), Buffer.alloc(1024)]));
  const digest = c.createHash("sha256").update(archive).digest("hex");
  fs.writeFileSync(path.join(folder, version + ".tgz"), archive);
  const text = Buffer.from("synwave-pkg/1|studio|" + version + "|" + digest);
  fs.writeFileSync(path.join(folder, version + ".sig"), c.sign(null, text, privateKey).toString("hex"));
}
process.stdout.write(publicKey.export({ format: "der", type: "spki" }).subarray(-32).toString("hex"));
"""


@unittest.skipUnless(SERVER_DIR, SKIP)
class UpdateTest(Journey):
    """The installation is simulated by the server: nothing on the disk changes and nothing is asked of GitHub."""

    def setUp(self):
        packages = tempfile.TemporaryDirectory()
        self.addCleanup(packages.cleanup)
        self.packages = Path(packages.name)
        key = subprocess.run([shutil.which("node"), "-e", SIGN, str(self.packages), "9.0.0", "9.0.1"], check=True,
                             capture_output=True, text=True).stdout
        self.SETTINGS = {"SYNWAVE_UPDATE_SIMULATE": "1", "SYNWAVE_UPDATE_UPLOAD": "1", "SYNWAVE_UPDATE_PUBLIC_KEY": key}
        super().setUp()

    def upload(self, version, signature=None):
        headers = {"Authorization": "Bearer " + self.station.tokens["service"], "Content-Type": "application/octet-stream",
                   "X-Synwave-File": f"synwave-studio-{version}.tgz",
                   "X-Synwave-Signature": signature or (self.packages / f"{version}.sig").read_text(encoding="ascii")}
        request = Request(self.station.url + "/api/admin/update/upload", data=(self.packages / f"{version}.tgz").read_bytes(),
                          headers=headers, method="POST")
        try:
            with urlopen(request, timeout=20) as response:
                return response.status, json.load(response)
        except HTTPError as refused:
            with refused:
                return refused.code, json.load(refused)

    def twice(self, path, body):
        """An order that the server takes only when it is repeated with the identifier it answered."""
        service = self.station.tokens["service"]
        status, answer = self.station.call("POST", path, body, token=service)
        self.assertEqual(status, 200, answer)
        body = {**body, "confirmation": answer["data"]["confirmation"]["id"]}
        status, answer = self.station.call("POST", path, body, token=service)
        self.assertEqual(status, 200, answer)
        return answer["data"]

    def test_a_package_is_checked_installed_and_undone(self):
        service = self.station.tokens["service"]

        def view():
            return self.station.call("GET", "/api/admin/update", token=service)[1]["data"]

        def studio():
            return next(item for item in view()["components"] if item["id"] == "studio")

        self.assertEqual((view()["upload"], view()["github"]), (True, False))
        self.assertEqual(reason(self.station.call("POST", "/api/admin/update/github", {"component": "studio"}, token=service)),
                         (409, "disabled"))
        self.assertEqual(reason(self.upload("9.0.0", "0" * 128)), (400, "bad_signature"))
        for version in ("9.0.0", "9.0.1"):
            status, answer = self.upload(version)
            self.assertEqual((status, answer["data"]["plan"]["version"]), (200, version), answer)
            install = {"plan_id": answer["data"]["plan"]["plan_id"], "confirm": True}
            # Nothing is installed while the mute is not confirmed.
            self.station.fault("mute_lost")
            self.assertEqual(reason(self.station.call("POST", "/api/admin/update/install", install, token=service)),
                             (423, "not_quiet"))
            self.station.fault("mute_lost", False)
            self.twice("/api/admin/update/install", install)
            self.assertEqual(studio()["installed"], version)
        self.twice("/api/admin/update/rollback", {"component": "studio", "confirm": True})
        self.assertEqual(studio()["installed"], "9.0.0")


if __name__ == "__main__":
    unittest.main()
