# =============================================================================
# SYNWAVE - tests/test_journeys_server.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The operating journeys with two real programs together: SYNWAVE-SERVER in front of the simulated supervisor of
SYNWAVE-CONTROL, over its local socket.

SYNWAVE_SERVER_DIR names the built server and SYNWAVE_SUPERVISOR_SIM the built supervisor (Linux only); without both the
tests are skipped. Everything is simulated: nothing transmits.
"""
import tempfile
import unittest
from pathlib import Path

from supervisor_bench import SUPERVISOR_SIM, Supervisor
from test_server_acceptance import SERVER_DIR
from test_server_equipment import wait
from test_server_journey import Station

READY = bool(SERVER_DIR and SUPERVISOR_SIM)
SKIP = "SYNWAVE_SERVER_DIR and SYNWAVE_SUPERVISOR_SIM are not both set; the journeys with both programs are skipped"


class Together(unittest.TestCase):
    """A server in front of the simulated supervisor, both running."""

    ARMING = False

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.supervisor = Supervisor(root, socket_orders=self.ARMING)
        self.addCleanup(self.supervisor.close)
        self.supervisor.start()
        (root / "server").mkdir()
        self.station = Station(root / "server", {"SYNWAVE_BACKEND": "supervisor",
                                                 "SYNWAVE_SUPERVISOR_SOCKET": self.supervisor.socket_path,
                                                 "SYNWAVE_FRESHNESS_MS": "5000",
                                                 **({"SYNWAVE_ARM_ENABLED": "1"} if self.ARMING else {})})
        self.addCleanup(self.station.stop)
        self.station.start()
        self.assertTrue(wait(lambda: self.readings()["command_mute"] is True), "no reading of the supervisor arrived")

    def view(self):
        return self.station.read("/api/v1/transmitter")

    def readings(self):
        return self.view()["mute_feedback"]

    def on_air(self):
        self.supervisor.on_air()
        self.assertTrue(wait(lambda: self.readings()["rf_permit"] is True), self.view())

    def inhibit(self):
        status, answer = self.station.order("/api/v1/rf/inhibit", "operator", "rf.inhibit", "rf")
        self.assertEqual(status, 202, answer)

    def command(self, route, action, parameters=None, role="operator"):
        return self.station.order(f"/api/v1/transmitter/{route}", role, action, "transmitter", parameters)


@unittest.skipUnless(READY, SKIP)
class Journey02ArmAndEmit(Together):
    ARMING = True

    def arm(self):
        """The first order, and the arming the server shows once a reading confirms it."""
        parameters = {"config_generation": self.station.read("/api/v1/configs")["generation"],
                      "boot_id": self.station.call("GET", "/api/v1/system")[1]["system_boot_id"], "destination": "LOAD"}
        status, answer = self.command("arm-request", "transmitter.arm", parameters)
        self.assertLess(status, 300, answer)
        self.assertTrue(wait(lambda: self.view().get("arm") is not None), self.view())
        shown = self.view()["arm"]
        return {"arm_id": shown["arm_id"], "summary_digest": shown["summary_digest"]}

    def activate(self, confirmation):
        return self.command("activate-request", "transmitter.activate", confirmation)

    def test_a_person_arms_confirms_what_was_shown_and_only_then_it_is_on_air(self):
        status, answer = self.activate({"arm_id": "a-none", "summary_digest": "sha256:none"})
        self.assertEqual(status, 409, answer)
        confirmation = self.arm()
        self.assertEqual(self.supervisor.state(), "ARMED_MUTED")
        self.assertIs(self.readings()["rf_silent"], True)
        status, answer = self.activate({**confirmation, "summary_digest": "sha256:other"})
        self.assertEqual(status, 409, answer)
        status, answer = self.activate(confirmation)
        self.assertLess(status, 300, answer)
        self.assertTrue(wait(lambda: self.view()["tx_request"]["status"] == "CONFIRMED"), self.view())
        self.assertEqual((self.supervisor.state(), self.readings()["rf_silent"]), ("TX_ACTIVE", False))
        status, answer = self.command("stop", "transmitter.stop")
        self.assertEqual(status, 202, answer)
        self.assertTrue(wait(lambda: self.supervisor.state() == "DISARMED_READY"))

    def test_a_mute_between_the_two_orders_leaves_nothing_to_activate(self):
        confirmation = self.arm()
        self.inhibit()
        self.assertTrue(wait(lambda: self.supervisor.state() == "DISARMED_READY"))
        status, answer = self.activate(confirmation)
        self.assertEqual(status, 409, answer)
        self.assertEqual(self.supervisor.state(), "DISARMED_READY")


@unittest.skipUnless(READY, SKIP)
class Journey02ArmingOff(Together):
    def test_arming_is_refused_unless_switched_on(self):
        status, answer = self.command("arm-request", "transmitter.arm",
                                      {"config_generation": 0, "boot_id": "any", "destination": "LOAD"})
        self.assertGreaterEqual(status, 400, answer)
        self.assertEqual(self.supervisor.state(), "DISARMED_READY")


@unittest.skipUnless(READY, SKIP)
class Journey03RemoveRf(Together):
    def test_a_mute_from_the_server_reaches_the_supervisor_and_is_confirmed_by_its_readings(self):
        self.on_air()
        self.inhibit()
        self.assertTrue(wait(lambda: self.supervisor.state() == "DISARMED_READY"))
        self.assertTrue(self.station.settled(), self.view())
        self.assertEqual(self.supervisor.fault(), "")
        audit = self.station.read("/api/v1/audit/events", "auditor")["entries"]
        self.assertIn(("operator", "rf.inhibit", "ACCEPTED"), {(e["actor"], e["action"], e["outcome"]) for e in audit})

    def test_with_the_server_dead_the_unit_still_takes_the_mute(self):
        self.on_air()
        self.station.stop()
        self.assertIn("state=DISARMED_READY", self.supervisor.console("mute"))
        self.station.start()
        self.assertTrue(wait(lambda: self.readings()["rf_silent"] is True), self.view())

    def test_a_dead_supervisor_is_never_read_as_muted(self):
        self.on_air()
        self.supervisor.kill()
        self.assertTrue(wait(lambda: set(self.readings().values()) == {None}, 20), self.view())
        # The alarm follows the readings by one turn of the server.
        self.assertTrue(wait(lambda: "SUPERVISOR_HEARTBEAT_LOST" in {
            a["code"] for a in self.station.read("/api/v1/alarms")["alarms"] if a["active"]}), "the loss was not told")
        self.inhibit()
        self.assertNotEqual(self.view()["mute_request"]["status"], "CONFIRMED")


if __name__ == "__main__":
    unittest.main()
