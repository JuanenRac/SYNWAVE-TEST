"""The published comparison says what the recorded figures say, and nothing is shown as measured without one."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "community"))

import report  # noqa: E402

FUNCTIONS = json.loads((ROOT / "tools" / "community" / "functions.json").read_text(encoding="utf-8"))
ROWS = [row for area in FUNCTIONS["areas"] for row in area["functions"]]


class CommunityComparisonTest(unittest.TestCase):
    def test_the_page_is_what_the_program_writes(self):
        written = report.render(FUNCTIONS, report.load(report.RESULTS))
        self.assertEqual(written, report.PAGE.read_text(encoding="utf-8"), "run tools/community/report.py")

    def test_every_row_has_known_states(self):
        for name, theirs, ours, _ in ROWS:
            self.assertIn(theirs, report.STATES, name)
            self.assertIn(ours, report.STATES, name)

    def test_every_measurement_named_is_one_that_is_made(self):
        source = (ROOT / "tools" / "community" / "measure.py").read_text(encoding="utf-8")
        made = set(re.findall(r'check\(f?"([a-z0-9.]+)', source)) | {"mux.etisnoop.ours", "audio.aac", "audio.mp2"}
        self.assertEqual(set(), {key for *_, key in ROWS if key} - made)

    def test_a_row_without_figures_claims_nothing(self):
        page = report.render(FUNCTIONS, {})
        rows = [line for line in page.splitlines() if line.startswith("| ") and not line.startswith("| Function")]
        self.assertEqual(len(ROWS), len(rows))
        self.assertTrue(all(line.endswith("| not measured here |") for line in rows))

    def test_a_figure_below_the_community_program_is_marked(self):
        page = report.render(FUNCTIONS, {"checks": {"audio.aac": {"pass": False, "text": "closer in 1 of 5 cases"}}})
        self.assertIn("**below the community program:** closer in 1 of 5 cases", page)

    def test_the_pins_are_whole_commits(self):
        pins = json.loads((ROOT / "tools" / "community" / "pins.json").read_text(encoding="utf-8"))
        for name, commit in pins.items():
            self.assertRegex(commit, r"^[0-9a-f]{40}$", name)


if __name__ == "__main__":
    unittest.main()
