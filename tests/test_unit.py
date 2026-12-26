"""The whole simulated unit: 8 FM and 4 DAB outputs, independent faults and a fixed seed."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from synwave_sim import unit
from synwave_sim.__main__ import main
from synwave_sim.config import ConfigError
from synwave_sim.equipment import Refused

CONTRACTS = Path(__file__).parent / "contracts"


def said(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, [json.loads(line) for line in out.getvalue().splitlines()], err.getvalue()


class UnitTest(unittest.TestCase):
    def test_it_has_the_outputs_of_the_catalog(self):
        catalog = json.loads((CONTRACTS / "outputs.json").read_text(encoding="utf-8"))
        self.assertEqual({band: catalog[band]["outputs"] for band in unit.BANDS}, unit.BANDS)
        self.assertEqual(12, len(unit.Unit().outputs))

    def test_every_output_goes_on_air_with_its_own_frequency_and_channel(self):
        result = unit.run("nominal", 1)
        self.assertEqual([], result.violations)
        self.assertEqual(list(unit.OUTPUTS), result.unit.radiating())
        summary = result.unit.summary()
        self.assertEqual(12, len({entry["frequency_hz"] for entry in summary}))
        for entry in summary:
            readings = result.unit.readings(entry["output"])
            self.assertEqual(entry["channel"], readings["snapshot"]["channel"])
            self.assertEqual(entry["frequency_hz"], readings["snapshot"]["frequency_hz"])
            other = "dab." if entry["band"] == "fm" else "fm."
            self.assertFalse([d for d in readings["telemetry"] if d["metric_id"].startswith(other)])
            own = {d["instance"] for d in readings["telemetry"] if d["metric_id"].startswith(f"{entry['band']}.")}
            self.assertEqual({str(entry["channel"])}, own)

    def test_the_same_seed_gives_the_same_run_and_another_seed_does_not(self):
        first, again, other = (unit.run("seeded", seed) for seed in (7, 7, 8))
        self.assertEqual(first.traces, again.traces)
        for name in unit.OUTPUTS:
            self.assertEqual(first.unit.outputs[name].events, again.unit.outputs[name].events)
            self.assertEqual(first.unit.readings(name), again.unit.readings(name))
        self.assertNotEqual(unit.orders("seeded", 7), unit.orders("seeded", 8))
        self.assertNotEqual(first.unit.readings("fm-1"), other.unit.readings("fm-1"))

    def test_a_fault_of_one_output_changes_nothing_in_the_others(self):
        nominal = unit.run("nominal", 3)
        for target, fault in (("fm-2", "open_load"), ("dab-4", "critical_fault"), ("fm-8", "interlock_open")):
            with self.subTest(target):
                plan = unit.orders("nominal", 3)
                plan[target].append((30, "inject", (fault, True)))
                faulted = unit.run("nominal", 3, plan=plan)
                self.assertNotIn(target, faulted.unit.radiating())
                for name in unit.OUTPUTS:
                    if name != target:
                        self.assertEqual(nominal.traces[name], faulted.traces[name], name)
                        self.assertEqual(nominal.unit.readings(name), faulted.unit.readings(name), name)

    def test_one_fault_each_raises_on_its_own_output_only(self):
        summary = {entry["output"]: entry for entry in unit.run("one_fault_each", 1).unit.summary()}
        for name, alarm in (("fm-3", "PA_REFLECTED_POWER"), ("fm-4", "RDS_FAULT"), ("dab-2", "DAB_ETI_ERRORS"),
                            ("dab-4", "DAB_TIST_LOST")):
            self.assertIn(alarm, summary[name]["alarms"])
            self.assertEqual([name], [other for other, entry in summary.items() if alarm in entry["alarms"]])

    def test_a_cause_of_the_whole_unit_reaches_all(self):
        summary = unit.run("interlock", 1).unit.summary()
        self.assertFalse([entry for entry in summary if entry["radiating"]])
        lost = unit.run("reference_lost", 1)
        self.assertEqual([], lost.refused)
        for entry in lost.unit.summary():
            self.assertIn("CLOCK_HOLDOVER_LIMIT", entry["alarms"], entry["output"])

    def test_the_safety_rules_hold_over_many_seeds(self):
        self.assertEqual([], unit.sweep(4))

    def test_faults_are_refused_where_they_mean_nothing(self):
        station = unit.Unit(1)
        for fault, output in (("eti_errors", "fm-1"), ("rds_fault", "dab-1"), ("open_load", None), ("nothing", "fm-1")):
            with self.subTest(fault=fault, output=output), self.assertRaises(Refused):
                station.inject(fault, output=output)
        with self.assertRaises(Refused):
            station.inject("open_load", output="fm-9")

    def test_the_configuration_is_read_strictly(self):
        good = json.loads(unit.DEFAULT_PATH.read_text(encoding="utf-8"))
        bad = [{"fm": good["fm"]}, {**good, "fm": good["fm"][:7]}, {**good, "fm": [good["fm"][0]] * 8},
               {**good, "dab": [{**good["dab"][0], "extra": 1}, *good["dab"][1:]]}]
        with tempfile.TemporaryDirectory() as folder:
            for index, value in enumerate(bad):
                path = Path(folder) / f"{index}.json"
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.subTest(index), self.assertRaises(ConfigError):
                    unit.load_unit_config(path)

    def test_the_command_lists_runs_feeds_and_sweeps(self):
        code, lines, _ = said("unit")
        self.assertEqual((0, list(unit.SCENARIOS)), (code, [line["scenario"] for line in lines]))
        code, lines, _ = said("unit", "one_fault_each", "5")
        self.assertEqual((0, 12), (code, len(lines)))
        self.assertTrue(all(line["simulated"] and line["seed"] == 5 for line in lines))
        code, lines, _ = said("unit", "feed", "nominal", "2", "--steps", "15")
        self.assertEqual((0, 15, 12), (code, len(lines), len(lines[-1]["outputs"])))
        code, lines, _ = said("unit", "sweep", "1")
        self.assertEqual((0, 0), (code, lines[0]["violations"]))
        for argv in (("unit", "nothing"), ("unit", "nominal", "x"), ("unit", "nominal", "--steps", "4")):
            code, _, err = said(*argv)
            self.assertEqual(2, code, argv)
            self.assertIn("usage", err)


if __name__ == "__main__":
    unittest.main()
