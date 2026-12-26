# =============================================================================
# SYNWAVE - tests/test_unit_contract.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The simulated unit held to the contracts, its long accelerated run and the report. All simulated.

The comparison with a running server is run by `tools/unit_contract.py --server`, which the workflow station.yml starts.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import unit_contract  # noqa: E402

from synwave_sim import equipment, unit, unit_soak, unit_views  # noqa: E402
from synwave_sim.__main__ import main  # noqa: E402

SHORT = 1800  # steps: three simulated minutes


class ViewsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = unit_contract.load_schemas()

    def test_the_views_of_every_scenario_keep_the_contracts(self):
        rows, problems = unit_contract.check_scenarios(3, self.schemas)
        self.assertEqual([], problems)
        self.assertEqual(list(unit.SCENARIOS), [row["scenario"] for row in rows])

    def test_the_outputs_are_those_of_the_route(self):
        result = unit.run("nominal", 1)
        found = unit_views.outputs(result.unit)
        self.assertEqual(list(range(1, 9)), [entry["channel"] for entry in found["fm"]])
        self.assertEqual(list(range(1, 5)), [entry["channel"] for entry in found["dab"]])
        self.assertTrue(all(entry["on_air"] for band in ("fm", "dab") for entry in found[band]))
        channels = {d["instance"] for d in unit_views.telemetry(result.unit)["readings"]
                    if d["metric_id"] == "frequency.carrier"}
        self.assertEqual({str(number) for number in range(1, 9)}, channels)

    def test_an_alarm_names_its_output(self):
        result = unit.run("one_fault_each", 1)
        found = unit_views.alarms(result.unit)["alarms"]
        self.assertTrue(found)
        self.assertTrue({alarm["instance_id"] for alarm in found} <= set(unit.OUTPUTS))

    def test_outputs_switched_off_say_nothing_of_their_signal(self):
        self.assertEqual([], unit_contract.check_switched_off(1, self.schemas))
        result = unit.run("nominal", 1)
        for name in unit.OUTPUTS:
            result.unit.switch(name, False)
        self.assertEqual([1], [s["channel"] for s in unit_views.telemetry_fm(result.unit)["channels"]])

    def test_a_fault_of_one_output_changes_no_other(self):
        self.assertEqual([], unit_contract.check_independence(2))

    def test_a_broken_answer_is_reported(self):
        result = unit.run("nominal", 1)
        answers = unit_contract.answers_of(result.unit)
        answers["outputs"]["fm"][0]["channel"] = 9
        del answers["outputs"]["dab"][0]["block"]
        answers["telemetry"]["readings"][0]["surprise"] = 1
        found = " | ".join(unit_contract.check_answers(answers, self.schemas))
        for text in ("above the maximum", "block is missing", "unknown field surprise"):
            self.assertIn(text, found)


class LongRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_of_all = unit_soak.soak(5, SHORT)

    def test_no_rule_is_broken_and_every_output_comes_back(self):
        self.assertEqual([], self.run_of_all.violations)
        self.assertEqual(list(unit.OUTPUTS), list(self.run_of_all.records))
        self.assertTrue(all(record.episodes and record.radiating for record in self.run_of_all.records.values()))
        self.assertTrue(any(record.returns for record in self.run_of_all.records.values()))

    def test_the_same_seed_repeats_it_and_an_output_alone_does_the_same(self):
        alone = unit_soak.soak(5, SHORT, only=["fm-3", "dab-2"])
        for name in ("fm-3", "dab-2"):
            self.assertEqual(self.run_of_all.records[name], alone.records[name])

    def test_each_output_has_its_own_episodes_and_the_seed_changes_them(self):
        plans = [tuple((e.at, e.fault) for e in unit_soak.plan(5, name, SHORT)) for name in unit.OUTPUTS]
        self.assertEqual(len(plans), len(set(plans)))
        self.assertNotEqual(unit_soak.plan(5, "fm-1", SHORT), unit_soak.plan(6, "fm-1", SHORT))
        self.assertTrue(all(e.until <= SHORT - unit_soak.QUIET for e in unit_soak.plan(5, "fm-1", SHORT)))

    def test_an_output_that_cannot_come_back_is_a_violation(self):
        forever = [unit_soak.Episode(100, 10 * SHORT, "interlock_open")]
        with mock.patch.object(unit_soak, "plan", lambda *arguments: list(forever)):
            found = unit_soak.soak(1, SHORT, only=["fm-1"]).violations
        self.assertIn("did not come back", " ".join(found))

    def test_it_is_refused_when_too_short(self):
        with self.assertRaises(ValueError):
            unit_soak.soak(1, 100)

    def test_the_closed_alarms_kept_are_limited(self):
        with mock.patch.object(equipment, "ALARMS_KEPT", 3):
            one = equipment.Equipment()
            for _ in range(10):
                one._raise("RDS_FAULT")
                one._close("RDS_FAULT")
            one._raise("FAN_FAILURE")
        self.assertEqual(3, len(one.alarms))
        self.assertEqual(["FAN_FAILURE"], [a["code"] for a in one.alarms.values() if a["active"]])


class ReportAndCommandTest(unittest.TestCase):
    def test_the_report_says_it_is_simulated_and_repeats(self):
        first, problems = unit_contract.check(4, SHORT)
        self.assertEqual([], problems)
        self.assertEqual(first, unit_contract.check(4, SHORT)[0])
        for text in ("Simulation only", "Result: **PASS**", "| fm-8 |", "| dab-4 |", "Not run: no built server"):
            self.assertIn(text, first)

    def test_the_command_of_the_long_run(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["unit", "soak", "7", "--steps", str(SHORT)])
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(0, code)
        self.assertEqual(list(unit.OUTPUTS), [line["output"] for line in lines])
        self.assertTrue(all(line["simulated"] for line in lines))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(2, main(["unit", "soak", "7", "--steps", "10"]))


if __name__ == "__main__":
    unittest.main()
