"""The 29 shared frame cases, and the causes an ENGINE_ARM_REPLY names for the states of the simulated equipment."""
import json
import unittest
from pathlib import Path

from synwave_sim import frame
from synwave_sim.equipment import Equipment

CASES = json.loads((Path(__file__).parent / "contracts" / "frame-cases.json").read_text(encoding="utf-8"))
BY_ID = {case["id"]: case for case in CASES["cases"]}


class SharedCasesTest(unittest.TestCase):
    def test_there_are_29_cases(self):
        self.assertEqual(29, len(CASES["cases"]))
        self.assertEqual(CASES["frame_version"], frame.CATALOG["frame_version"])

    def test_every_valid_case_is_read_as_it_says(self):
        for case in CASES["cases"]:
            if case["result"] != "OK":
                continue
            with self.subTest(case["id"]):
                raw = bytes.fromhex(case["frame"])
                found = frame.decode(raw)
                for name in ("message", "sequence", "transaction_id", "boot_id", "config_generation", "flags"):
                    self.assertEqual(case[name], found[name], name)
                if not found["minor"]:  # this end writes minor 0 and accepts a greater one
                    fields = {name: found[name] for name in
                              ("sequence", "transaction_id", "boot_id", "config_generation", "flags")}
                    self.assertEqual(raw, frame.encode(found["message_type"], found["payload"], **fields))

    def test_every_bad_case_is_refused_with_its_result(self):
        for case in CASES["cases"]:
            if case["result"] == "OK":
                continue
            with self.subTest(case["id"]), self.assertRaises(frame.FrameError) as refused:
                frame.decode(bytes.fromhex(case["frame"]))
            self.assertEqual((case["result"], case["answerable"]), (refused.exception.result, refused.exception.answerable))

    def test_a_changed_bit_anywhere_is_never_accepted(self):
        raw = bytes.fromhex(BY_ID["V-21"]["frame"])
        for bit in range(len(raw) * 8):
            changed = bytearray(raw)
            changed[bit // 8] ^= 1 << (bit % 8)
            with self.assertRaises(frame.FrameError):
                frame.decode(bytes(changed))


class ArmReplyTest(unittest.TestCase):
    request = bytes.fromhex(BY_ID["V-20"]["frame"])

    def reply(self, **kwargs):
        options = {"reason": frame.NOT_ARMED, "generation": 3, "sequence": 13, **kwargs}
        return frame.read_arm_reply(frame.arm_reply(self.request, **options))

    def test_the_shared_reply_is_reproduced_byte_for_byte(self):
        request = frame.decode(self.request)
        self.assertEqual(10, request["sequence"])
        made = frame.arm_reply(self.request, reason=frame.NOT_ARMED | 0x100, generation=3, sequence=13)
        self.assertEqual(BY_ID["V-21"]["frame"], made.hex())

    def test_not_armed_is_not_a_cause(self):
        found = self.reply()
        self.assertEqual(("OK", 0, 9), (found["result"], found["causes"], found["arm_id"]))

    def test_each_bit_alone_names_itself_and_its_result(self):
        expected = {6: "FAULT_LATCHED", 3: "INTERLOCK_ACTIVE", 2: "CLOCK_UNLOCKED", 8: "EXTERNAL_REF_REQUIRED"}
        for bit in range(1, 32):
            with self.subTest(bit=bit):
                found = self.reply(reason=frame.NOT_ARMED | 1 << bit)
                self.assertEqual((expected.get(bit, "NOT_READY"), 1 << bit, 0),
                                 (found["result"], found["causes"], found["arm_id"]))

    def test_the_first_result_of_the_list_wins_and_all_causes_are_named(self):
        order = [(6, "FAULT_LATCHED"), (3, "INTERLOCK_ACTIVE"), (2, "CLOCK_UNLOCKED"), (8, "EXTERNAL_REF_REQUIRED")]
        for first, (_, result) in enumerate(order):
            causes = sum(1 << bit for bit, _ in order[first:]) | 1 << 1
            found = self.reply(reason=causes)
            self.assertEqual((result, causes), (found["result"], found["causes"]))

    def test_an_order_without_causes_can_still_be_refused(self):
        for options, result in (({"generation": 0}, "NOT_READY"), ({"generation": 4}, "STALE_CONTEXT"),
                                ({"armed": True}, "BAD_STATE"), ({"over_ceiling": True}, "OUT_OF_RANGE")):
            with self.subTest(result):
                found = self.reply(**options)
                self.assertEqual((result, 0, 0), (found["result"], found["arm_id"], found["causes"]))


class EquipmentCausesTest(unittest.TestCase):
    """The simulated equipment, prepared and muted, then one fault: the reply names what the fault stops."""

    def causes_after(self, *faults, steps=10):
        equipment = Equipment(seed=1)
        equipment.start()
        equipment.run(10)
        self.assertEqual("READY_MUTED", equipment.state)
        for fault in faults:
            equipment.inject(fault)
        equipment.run(steps)
        mismatch = any(a["active"] and a["code"] == "RF_MUTE_FEEDBACK_MISMATCH" for a in equipment.alarms.values())
        reason = frame.inhibit_reason(equipment.blockers(requesting=True), mute_mismatch=mismatch)
        self.assertFalse(equipment.radiating())
        return frame.arm_causes(reason)

    def test_a_ready_equipment_has_no_cause(self):
        self.assertEqual(0, self.causes_after())

    def test_faults_give_their_bits(self):
        for fault, bit, result in (("interlock_open", 3, "INTERLOCK_ACTIVE"), ("critical_fault", 6, "FAULT_LATCHED"),
                                   ("link_lost", 1, None), ("reference_lost", 8, "EXTERNAL_REF_REQUIRED")):
            with self.subTest(fault):
                causes = self.causes_after(fault)
                self.assertTrue(causes & 1 << bit, hex(causes))
                self.assertFalse(causes & frame.NOT_ARMED)
                if result:  # without the link more than one cause shows, and the first of the list names the result
                    self.assertEqual(result, frame.cause_result(causes))
                else:
                    self.assertNotEqual("OK", frame.cause_result(causes))


if __name__ == "__main__":
    unittest.main()
