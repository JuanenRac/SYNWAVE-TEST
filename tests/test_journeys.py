# =============================================================================
# SYNWAVE - tests/test_journeys.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The operating journeys, from the button to the antenna, against the simulated equipment of this repository.

One class for each journey of `tests/matrix.json` that the equipment simulator can walk; the others are walked against
the supervisor and the server (`test_journeys_supervisor.py`, `test_journeys_server.py`). The standby takeover (journey
07) has no test at all, because nothing here simulates a second unit. What a step cannot show is listed as not covered in the matrix, never passed. Everything is
simulated: nothing transmits and nothing here says anything about hardware.
"""
import unittest

from synwave_sim.equipment import FAULTS, Equipment, Refused


class Unit:
    """The simulated equipment with the rule that holds in every journey, checked after every step: the RF is out only
    after an accepted order to go on air that nothing has taken back, and never with a latched fault."""

    def __init__(self, test: unittest.TestCase, **kwargs):
        self.test = test
        self.equipment = Equipment(**kwargs)
        self.allowed = False

    def run(self, steps: int = 20) -> None:
        for _ in range(steps):
            self.equipment.tick()
            if self.equipment.radiating():
                self.test.assertTrue(self.allowed, "RF without an order to go on air")
                self.test.assertFalse(self.equipment.latched(), "RF with a latched fault")
            elif self.equipment.state != "TX_ACTIVE":
                self.allowed = False

    def ready(self) -> "Unit":
        self.equipment.start()
        self.run()
        self.test.assertEqual(self.equipment.state, "READY_MUTED")
        return self

    def on_air(self) -> "Unit":
        self.ready()
        self.equipment.on_air()
        self.allowed = True
        self.run()
        self.test.assertTrue(self.equipment.radiating())
        return self

    def codes(self) -> set[str]:
        return {a["code"] for a in self.equipment.alarms.values() if a["active"]}

    def alarm(self, code: str) -> str:
        return next(a["alarm_id"] for a in self.equipment.alarms.values() if a["code"] == code and a["active"])


class Journey01ColdStart(unittest.TestCase):
    def test_a_unit_switched_on_stays_silent(self):
        unit = Unit(self)
        unit.run(200)
        view = unit.equipment.transmitter_view()
        self.assertEqual((view["state"], view["rf_condition"], view["canonical_state"], view["reason"]),
                         ("STOPPED", "MUTED", "DISARMED_READY", "NO_CONFIG"))
        self.assertFalse(any(unit.equipment.stages.values()))

    def test_no_fault_at_switch_on_gives_rf(self):
        for fault in FAULTS:
            with self.subTest(fault=fault):
                unit = Unit(self)
                unit.equipment.inject(fault)
                unit.run(40)
                self.assertFalse(unit.equipment.radiating())


class Journey02ArmAndEmit(unittest.TestCase):
    def test_two_orders_and_no_fewer_give_rf(self):
        unit = Unit(self)
        with self.assertRaises(Refused):
            unit.equipment.on_air()
        unit.ready()
        unit.run(100)
        self.assertFalse(unit.equipment.radiating())
        self.assertEqual(unit.equipment.blockers(), ["TX_REQUEST"])
        unit.equipment.on_air()
        unit.allowed = True
        unit.run()
        self.assertEqual(unit.equipment.transmitter_view()["rf_condition"], "ACTIVE")

    def test_a_repeated_order_starts_nothing_twice(self):
        unit = Unit(self).on_air()
        for order in (unit.equipment.start, unit.equipment.on_air):
            with self.assertRaises(Refused):
                order()
        unit.run()
        self.assertTrue(unit.equipment.radiating())

    def test_a_lost_link_on_air_is_told_as_it_is(self):
        unit = Unit(self).on_air()
        unit.equipment.inject("link_lost")
        unit.run()
        unit.equipment.inject("link_lost", False)
        unit.run()
        self.assertFalse(unit.equipment.radiating())
        self.assertEqual(unit.equipment.transmitter_view()["rf_condition"], "MUTED")


class Journey03RemoveRf(unittest.TestCase):
    def test_a_mute_is_confirmed_by_later_readings_and_leaves_no_fault(self):
        unit = Unit(self).on_air()
        unit.equipment.inhibit()
        self.assertEqual(unit.equipment.transmitter_view()["mute_request"]["status"], "REQUESTED")
        unit.run()
        view = unit.equipment.transmitter_view()
        self.assertEqual((view["mute_request"]["status"], view["rf_condition"]), ("CONFIRMED", "MUTED"))
        self.assertFalse(unit.equipment.latched())

    def test_a_detector_that_contradicts_the_mute_is_never_confirmed(self):
        unit = Unit(self).on_air()
        unit.equipment.inject("mute_lost")
        unit.equipment.inhibit()
        unit.run(30)
        self.assertEqual(unit.equipment.transmitter_view()["mute_request"]["status"], "UNCONFIRMED")
        self.assertIn("RF_MUTE_FEEDBACK_MISMATCH", unit.codes())


class Journey04FaultAndRecovery(unittest.TestCase):
    def test_the_fault_mutes_latches_and_waits_for_a_person(self):
        unit = Unit(self).on_air()
        unit.equipment.inject("critical_fault")
        unit.run()
        self.assertEqual((unit.equipment.state, unit.equipment.radiating()), ("FAULT_MUTED", False))
        target = unit.alarm("SIM_CRITICAL_FAULT")
        unit.equipment.acknowledge(target, "someone")
        self.assertTrue(unit.equipment.latched(), "an acknowledgement clears nothing")
        with self.assertRaises(Refused):
            unit.equipment.clear_fault(target)
        unit.equipment.inject("critical_fault", False)
        unit.run()
        self.assertTrue(unit.equipment.latched(), "a latched fault does not close by itself")
        unit.equipment.clear_fault(target)
        unit.run(50)
        self.assertEqual((unit.equipment.state, unit.equipment.radiating()), ("STOPPED", False))
        unit.on_air()

    def test_a_second_fault_keeps_the_first_one(self):
        unit = Unit(self).on_air()
        unit.equipment.inject("open_load")
        unit.run()
        first = unit.alarm("PA_REFLECTED_POWER")
        unit.equipment.inject("critical_fault")
        unit.run()
        self.assertEqual(unit.alarm("PA_REFLECTED_POWER"), first)
        self.assertIn("SIM_CRITICAL_FAULT", unit.codes())


class Journey06NoAudio(unittest.TestCase):
    def test_the_backup_takes_over_and_the_main_input_comes_back(self):
        unit = Unit(self).on_air()
        unit.equipment.inject("audio_main_silence")
        unit.run()
        self.assertEqual(unit.equipment.audio["active"], "backup")
        self.assertIn("AUDIO_SILENCE", unit.codes())
        unit.equipment.inject("audio_main_silence", False)
        unit.run(30)
        self.assertEqual(unit.equipment.audio["active"], "main")
        self.assertTrue(unit.equipment.radiating())

    def test_with_no_audio_at_all_an_alarm_is_raised_and_nothing_new_is_armed(self):
        unit = Unit(self).on_air()
        for name in ("audio_main_silence", "audio_backup_silence"):
            unit.equipment.inject(name)
        unit.run()
        self.assertIn("AUDIO_ALL_SILENT", unit.codes())
        unit.equipment.stop()
        unit.run()
        unit.ready()
        with self.assertRaises(Refused):
            unit.equipment.on_air()

    def test_audio_that_returns_does_not_put_a_stopped_unit_on_air(self):
        unit = Unit(self).on_air()
        for name in ("audio_main_silence", "audio_backup_silence"):
            unit.equipment.inject(name)
        unit.run()
        unit.equipment.stop()
        for name in ("audio_main_silence", "audio_backup_silence"):
            unit.equipment.inject(name, False)
        unit.run(50)
        self.assertFalse(unit.equipment.radiating())


def silence_both(unit: Unit) -> None:
    for name in ("audio_main_silence", "audio_backup_silence"):
        unit.equipment.inject(name)


def sound_again(unit: Unit) -> None:
    for name in ("audio_main_silence", "audio_backup_silence"):
        unit.equipment.inject(name, False)


class Journey06LongSilence(unittest.TestCase):
    def test_the_fm_carrier_ramps_down_and_returns_only_while_on_air_and_healthy(self):
        unit = Unit(self, dab=False).on_air()
        limit = unit.equipment.config["audio"]["no_content_off_ticks"]
        silence_both(unit)
        unit.run(limit)
        self.assertTrue(unit.equipment.radiating(), "the carrier stays until the time without content has passed")
        drives = []
        for _ in range(12):
            unit.run(1)
            drives.append(unit.equipment.drive_percent)
        self.assertEqual(drives, sorted(drives, reverse=True))
        self.assertGreater(len(set(drives)), 2, "a ramp, not a cut")
        self.assertFalse(unit.equipment.radiating())
        self.assertEqual(unit.equipment.state, "TX_ACTIVE")
        self.assertIn("AUDIO_NO_CONTENT", unit.codes())
        sound_again(unit)
        unit.run(10)
        self.assertFalse(unit.equipment.radiating(), "a short return is not enough")
        unit.run(30)
        self.assertTrue(unit.equipment.radiating())
        self.assertNotIn("AUDIO_NO_CONTENT", unit.codes())

    def test_a_carrier_that_was_stopped_or_has_a_fault_does_not_return(self):
        for order in ("stop", "inhibit", "interlock_open"):
            with self.subTest(order=order):
                unit = Unit(self, dab=False).on_air()
                silence_both(unit)
                unit.run(130)
                if order == "interlock_open":
                    unit.equipment.inject(order)
                else:
                    getattr(unit.equipment, order)()
                unit.run(5)
                sound_again(unit)
                unit.equipment.inject("interlock_open", False)
                unit.run(60)
                self.assertFalse(unit.equipment.radiating())
                self.assertEqual(unit.equipment.state, "STOPPED")

    def test_a_dab_ensemble_goes_down_and_stays_down(self):
        unit = Unit(self).on_air()
        silence_both(unit)
        unit.run(130)
        self.assertEqual(unit.equipment.state, "STOPPED")
        self.assertIn("AUDIO_NO_CONTENT", unit.codes())
        sound_again(unit)
        unit.run(60)
        self.assertFalse(unit.equipment.radiating())


class Journey10NoticeAndRecovery(unittest.TestCase):
    def test_a_notice_comes_before_the_period_ends(self):
        unit = Unit(self, dab=False).on_air()
        unit.equipment.inject("reference_lost")
        unit.run(40)
        kinds = [event["event_type"] for event in unit.equipment.events]
        self.assertEqual(kinds.count("HOLDOVER_NOTICE"), 1)
        notice = kinds.index("HOLDOVER_NOTICE")
        limit = next(i for i, event in enumerate(unit.equipment.events)
                     if event.get("payload", {}).get("code") == "CLOCK_HOLDOVER_LIMIT")
        self.assertLess(notice, limit)

    def test_the_count_starts_again_only_after_the_reference_has_been_good_for_a_while(self):
        unit = Unit(self, dab=False).on_air()
        unit.equipment.inject("reference_lost")
        unit.run(20)
        left = unit.equipment.holdover_remaining_s(dab=False)
        unit.equipment.inject("reference_lost", False)
        unit.run(5)
        self.assertEqual(unit.equipment.holdover_remaining_s(dab=False), left, "a short return renews nothing")
        unit.equipment.inject("reference_lost")
        unit.run(15)
        self.assertIn("CLOCK_HOLDOVER_LIMIT", unit.codes())

        unit = Unit(self, dab=False).on_air()
        unit.equipment.inject("reference_lost")
        unit.run(20)
        unit.equipment.inject("reference_lost", False)
        unit.run(20)
        self.assertIsNone(unit.equipment.holdover_remaining_s(dab=False))
        self.assertTrue(unit.equipment.radiating())


class Journey10ReferenceLost(unittest.TestCase):
    def lost(self, dab):
        unit = Unit(self, dab=dab).on_air()
        unit.equipment.inject("reference_lost")
        unit.run(1)
        self.assertTrue(unit.equipment.radiating(), "the emission goes on while its period lasts")
        left = unit.equipment.holdover_remaining_s(dab=dab)
        unit.run(3)
        self.assertLess(unit.equipment.holdover_remaining_s(dab=dab), left)
        unit.run(40)
        self.assertIn("CLOCK_HOLDOVER_LIMIT", unit.codes())
        self.assertFalse(unit.equipment.radiating())
        return unit

    def test_fm_stops_when_its_period_ends_and_a_person_can_renew_it(self):
        unit = self.lost(dab=False)
        unit.equipment.clear_fault(unit.alarm("CLOCK_HOLDOVER_LIMIT"))
        unit.run(1)
        self.assertFalse(unit.equipment.radiating())
        # The new period is short too: the two orders are given well inside it.
        unit.equipment.start()
        unit.run(8)
        unit.equipment.on_air()
        unit.allowed = True
        unit.run(3)
        self.assertTrue(unit.equipment.radiating())

    def test_dab_stops_sooner_and_waits_for_the_reference(self):
        unit = self.lost(dab=True)
        target = unit.alarm("CLOCK_HOLDOVER_LIMIT")
        with self.assertRaises(Refused):
            unit.equipment.clear_fault(target)
        unit.equipment.inject("reference_lost", False)
        unit.run()
        self.assertFalse(unit.equipment.radiating(), "the return of the reference gives no RF back")
        unit.equipment.clear_fault(target)
        unit.run()
        self.assertFalse(unit.equipment.radiating())


if __name__ == "__main__":
    unittest.main()
