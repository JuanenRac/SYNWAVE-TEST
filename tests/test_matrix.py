# =============================================================================
# SYNWAVE - tests/test_matrix.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The matrix of requirements, tests and gates is whole, and its report never calls covered what was not checked."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("matrix_report", ROOT / "tools" / "matrix_report.py")
matrix_report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(matrix_report)
MATRIX = json.loads(matrix_report.MATRIX.read_text(encoding="utf-8"))
JOURNEY_FILES = ("test_journeys", "test_journeys_supervisor", "test_journeys_server")


def names_in_the_tests():
    """module.Class.method of every test of this folder."""
    loader = unittest.TestLoader()
    found = loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    return {test.id() for test in matrix_report.every_test(found)}


class MatrixTest(unittest.TestCase):
    def test_the_ten_journeys_are_there_with_their_own_ids(self):
        self.assertEqual([journey["id"] for journey in MATRIX["journeys"]], [f"J{number:02d}" for number in range(1, 11)])
        ids = [row["id"] for row in matrix_report.rows(MATRIX)]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_row_has_a_known_gate_and_says_what_is_missing_when_nothing_checks_it(self):
        for row in matrix_report.rows(MATRIX):
            self.assertEqual(set(row), {"id", "gate", "text", "tests", "gap"}, row["id"])
            self.assertIn(row["gate"], MATRIX["gates"], row["id"])
            if not row["tests"]:
                self.assertTrue(row["gap"], row["id"])

    def test_the_tests_named_exist_and_every_journey_test_is_named(self):
        named = {name for row in matrix_report.rows(MATRIX) for name in row["tests"]}
        existing = names_in_the_tests()
        self.assertEqual(named - existing, set())
        self.assertEqual({name for name in existing if name.split(".")[0] in JOURNEY_FILES} - named, set())

    def test_what_was_not_checked_is_never_covered(self):
        def told(tests, gate="simulated", gap="", **outcomes):
            return matrix_report.status({"tests": tests, "gate": gate, "gap": gap}, outcomes)

        self.assertEqual(told([]), "NOT COVERED")
        self.assertEqual(told(["a"]), "NOT VERIFIED")
        self.assertEqual(told(["a"], a="skipped"), "NOT VERIFIED")
        self.assertEqual(told(["a", "b"], a="passed", b="skipped"), "NOT VERIFIED")
        self.assertEqual(told(["a", "b"], a="skipped", b="failed"), "FAILED")
        self.assertEqual(told(["a"], gate="unit", a="passed"), "NOT COVERED")
        self.assertEqual(told(["a"], gap="not all of it", a="passed"), "PARTIAL")
        self.assertEqual(told(["a"], a="passed"), "COVERED")

    def test_the_report_shows_a_requirement_without_a_test(self):
        text = matrix_report.report(MATRIX, {})
        self.assertIn("| J07-1 |", text)
        row = next(line for line in text.splitlines() if line.startswith("| J07-1 |"))
        self.assertIn("NOT COVERED", row)
        self.assertIn("| none |", row)


if __name__ == "__main__":
    unittest.main()
