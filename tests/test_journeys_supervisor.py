# =============================================================================
# SYNWAVE - tests/test_journeys_supervisor.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The operating journeys against the simulated supervisor of SYNWAVE-CONTROL, the program that decides about the RF.

SYNWAVE_SUPERVISOR_SIM names the built program (Linux only); without it these tests are skipped, and a skipped test
covers nothing. It is a simulation: its conditions come from a simulated bench and no pin is driven.
"""
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from supervisor_bench import SKIP, SUPERVISOR_SIM, Supervisor

from synwave_sim.equipment import TX_CONDITIONS

CONDITIONS = tuple(name for name in TX_CONDITIONS if name not in ("TX_REQUEST", "NO_LATCHED_FAULT"))


class SupervisorCase(unittest.TestCase):
    ORDERS_ON_SOCKET = False
    LIMITS: dict[str, int] = {}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.supervisor = Supervisor(self.folder, socket_orders=self.ORDERS_ON_SOCKET, **self.LIMITS)
        self.addCleanup(self.supervisor.close)
        self.supervisor.start()

    def silent(self):
        reading = self.supervisor.reading()
        return (reading["rf_requested"], reading["command_mute"], reading["rf_permit"], reading["rf_silent"]) == (
            False, True, False, True)


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey01ColdStart(SupervisorCase):
    def test_it_starts_disarmed_and_asks_for_no_rf(self):
        time.sleep(1)
        self.assertEqual(self.supervisor.state(), "DISARMED_READY")
        self.assertTrue(self.silent())
        self.assertIs(self.supervisor.reading()["simulated"], True)

    def test_a_record_that_cannot_be_read_comes_back_latched(self):
        self.supervisor.kill()
        (self.supervisor.state_dir / "state.a").write_bytes(b"damaged")
        self.supervisor.start()
        self.assertEqual((self.supervisor.state(), self.supervisor.fault()), ("FAULT_LATCHED", "STATE_UNREADABLE"))
        self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey02ArmAndEmit(SupervisorCase):
    def test_arming_gives_no_rf_and_only_its_activation_does(self):
        self.assertTrue(self.supervisor.console("activate").startswith("refused"))
        self.assertIn("state=ARMED_MUTED", self.supervisor.console("arm"))
        self.assertIs(self.supervisor.reading()["rf_silent"], True)
        self.assertIn("state=TX_ACTIVE", self.supervisor.console("activate"))
        for order in ("activate", "arm"):
            self.assertTrue(self.supervisor.console(order).startswith("refused"), order)
        self.assertEqual(self.supervisor.state(), "TX_ACTIVE")

    def test_every_condition_that_is_not_met_refuses_the_arming_and_is_named(self):
        for condition in CONDITIONS:
            with self.subTest(condition=condition):
                self.supervisor.console(f"break {condition}")
                answer = self.supervisor.console("arm")
                self.assertTrue(answer.startswith("refused"), answer)
                self.assertIn(condition, answer)
                self.assertTrue(self.silent())
                self.supervisor.console(f"restore {condition}")
        self.assertIn("state=ARMED_MUTED", self.supervisor.console("arm"))

    def test_a_mute_between_the_two_orders_cancels_the_arming(self):
        self.supervisor.console("arm")
        self.supervisor.console("mute")
        self.assertTrue(self.supervisor.console("activate").startswith("refused"))
        self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey02ArmingExpires(SupervisorCase):
    LIMITS = {"arm_validity_ms": 500}

    def test_an_arming_that_is_not_activated_in_time_is_dropped(self):
        self.supervisor.console("arm")
        self.assertTrue(self.supervisor.wait_state("DISARMED_READY"))
        self.assertTrue(self.supervisor.console("activate").startswith("refused"))
        self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey02OrdersOnTheSocket(SupervisorCase):
    ORDERS_ON_SOCKET = True

    def test_two_people_arm_and_only_one_arming_stands(self):
        first = self.supervisor.ask({"v": 1, "action": "arm"})
        second = self.supervisor.ask({"v": 1, "action": "arm"})
        self.assertEqual((first["status"], second["status"]), ("completed", "rejected"), (first, second))
        wrong = self.supervisor.ask({"v": 1, "action": "activate", "arm_id": first["arm_id"] + 1})
        self.assertEqual(wrong["status"], "rejected")
        self.assertTrue(self.silent_or_armed())
        right = self.supervisor.ask({"v": 1, "action": "activate", "arm_id": first["arm_id"]})
        self.assertEqual((right["status"], self.supervisor.state()), ("completed", "TX_ACTIVE"))

    def silent_or_armed(self):
        return self.supervisor.reading()["rf_silent"] is True


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey02SocketWithoutOrders(SupervisorCase):
    def test_unless_started_for_it_the_socket_takes_no_order_towards_the_air(self):
        self.assertEqual(self.supervisor.ask({"v": 1, "action": "arm"})["status"], "rejected")
        self.assertEqual(self.supervisor.state(), "DISARMED_READY")


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey03RemoveRf(SupervisorCase):
    def test_mute_and_stop_take_the_rf_off_armed_or_on_air_and_leave_no_fault(self):
        for order in ("mute", "stop"):
            for on_air in (False, True):
                with self.subTest(order=order, on_air=on_air):
                    if on_air:
                        self.supervisor.on_air()
                    else:
                        self.supervisor.console("arm")
                    self.assertIn("state=DISARMED_READY", self.supervisor.console(order))
                    self.assertTrue(self.silent())
                    self.assertEqual(self.supervisor.fault(), "")

    def test_ten_clients_at_once_are_all_answered(self):
        self.supervisor.on_air()
        with ThreadPoolExecutor(10) as pool:
            answers = list(pool.map(lambda _: self.supervisor.ask({"v": 1, "action": "mute"}), range(10)))
        self.assertEqual({answer["status"] for answer in answers}, {"completed"})
        self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey04FaultAndRecovery(SupervisorCase):
    def test_the_first_cause_latches_and_only_recovery_ends_it_disarmed(self):
        self.supervisor.on_air()
        self.supervisor.console("break CLOCKS_VALID")
        self.assertEqual((self.supervisor.state(), self.supervisor.fault()), ("FAULT_LATCHED", "CLOCKS_VALID"))
        self.assertTrue(self.silent())
        self.supervisor.console("break DAC_READY")
        self.assertEqual(self.supervisor.fault(), "CLOCKS_VALID")
        for order in ("mute", "stop"):
            self.supervisor.console(order)
        for order in ("arm", "activate"):
            self.assertTrue(self.supervisor.console(order).startswith("refused"), order)
        self.assertEqual(self.supervisor.state(), "FAULT_LATCHED")

        # With the cause still there the recovery gives up and the fault stays.
        self.supervisor.console("recover")
        self.assertTrue(self.supervisor.wait_state("FAULT_LATCHED"))
        self.assertEqual(self.supervisor.fault(), "CLOCKS_VALID")

        for condition in ("CLOCKS_VALID", "DAC_READY"):
            self.supervisor.console(f"restore {condition}")
        self.assertEqual(self.supervisor.state(), "FAULT_LATCHED", "it does not clear by itself")
        self.supervisor.console("recover")
        self.assertTrue(self.supervisor.wait_state("DISARMED_READY"))
        self.assertTrue(self.silent())
        self.assertTrue(self.supervisor.console("activate").startswith("refused"))

    def test_a_restart_in_the_middle_keeps_the_first_cause(self):
        self.supervisor.on_air()
        self.supervisor.console("break RF_PATH_VALID")
        self.supervisor.restart()
        self.assertEqual((self.supervisor.state(), self.supervisor.fault()), ("FAULT_LATCHED", "RF_PATH_VALID"))
        self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey05ChangeFrequency(SupervisorCase):
    """The configuration is an opaque text for the supervisor: what is checked is when it is taken and what is kept."""

    def test_a_configuration_is_taken_only_with_the_rf_off(self):
        self.supervisor.console("config first")
        self.assertEqual(self.supervisor.reading()["config_revision"], 1)
        self.supervisor.console("arm")
        self.assertTrue(self.supervisor.console("config second").startswith("refused"))
        self.supervisor.console("activate")
        self.assertTrue(self.supervisor.console("config second").startswith("refused"))
        self.assertEqual((self.supervisor.reading()["config_revision"], self.supervisor.state()), (1, "TX_ACTIVE"))
        self.supervisor.console("stop")
        self.supervisor.console("config second")
        self.assertEqual(self.supervisor.reading()["config_revision"], 2)
        self.assertEqual(self.supervisor.state(), "DISARMED_READY", "applying it gives no RF")

    def test_the_last_good_configuration_is_kept_over_a_restart(self):
        self.supervisor.console("config first")
        self.supervisor.restart()
        self.assertEqual(self.supervisor.reading()["config_revision"], 1)


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey09PowerCut(SupervisorCase):
    def test_a_supervisor_that_was_on_air_comes_back_disarmed(self):
        for cut in range(5):
            with self.subTest(cut=cut):
                self.supervisor.on_air()
                self.supervisor.restart()
                self.assertEqual((self.supervisor.state(), self.supervisor.fault()), ("DISARMED_READY", ""))
                self.assertTrue(self.silent())


@unittest.skipUnless(SUPERVISOR_SIM, SKIP)
class Journey10ReferenceLost(SupervisorCase):
    def test_a_reference_no_longer_good_is_a_normal_stop_and_its_return_gives_nothing_back(self):
        self.supervisor.on_air()
        self.supervisor.console("break REFERENCE_OK")
        self.assertEqual((self.supervisor.state(), self.supervisor.fault()), ("DISARMED_READY", ""))
        self.assertTrue(self.silent())
        self.assertTrue(self.supervisor.console("arm").startswith("refused"))
        self.supervisor.console("restore REFERENCE_OK")
        time.sleep(1)
        self.assertTrue(self.silent())


if __name__ == "__main__":
    unittest.main()
