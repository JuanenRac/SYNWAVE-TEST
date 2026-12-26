"""The resource bench: what the page says comes from the recorded figures, and the meter measures a real process."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "resources"))

import resource_report as report  # noqa: E402


def side(program: str, cpu: float, memory: int) -> dict:
    return {"program": program, "cpu_per_s": cpu, "cores_peak": 1.0, "rss_steady_kb": memory, "rss_peak_kb": memory}


def result(rows: list) -> dict:
    return {"machine": {"arch": "aarch64", "cpu": "Test", "processors": 4}, "synwave": {"SYNWAVE-MUX": "0" * 40},
            "community": [], "failed": [], "rows": rows}


class ResourceBenchTest(unittest.TestCase):
    def test_the_page_is_what_the_program_writes(self):
        written = report.render(report.load(sorted(report.RESULTS.glob("*.json"))))
        self.assertEqual(written, report.PAGE.read_text(encoding="utf-8"), "run tools/resources/report.py")

    def test_the_largest_gain_comes_first_and_a_better_figure_is_not_listed(self):
        rows = [{"area": "Modulator", "function": "slow", "note": "", "ours": side("a", 0.2, 9000),
                 "theirs": {"X": side("x", 0.1, 9000)}},
                {"area": "Audio encoder", "function": "many of them", "note": "", "ours": side("b", 0.02, 9000),
                 "theirs": {"Y": side("y", 0.01, 2000)}},
                {"area": "Multiplexer", "function": "better", "note": "", "ours": side("c", 0.001, 1000),
                 "theirs": {"Z": side("z", 0.002, 2000)}}]
        cpu = "\n".join(report.behind([result(rows)], "cpu"))
        self.assertLess(cpu.index("many of them"), cpu.index("slow"))
        self.assertNotIn("better", cpu)
        memory = "\n".join(report.behind([result(rows)], "memory"))
        self.assertIn("many of them", memory)
        self.assertNotIn("slow", memory)

    def test_dab2eti_is_told_the_word_size_only_where_its_source_has_it_wrong(self):
        import bench
        self.assertEqual(["-D__alpha__"], bench.word_size_flags("aarch64", 64))
        self.assertEqual([], bench.word_size_flags("x86_64", 64))
        self.assertEqual([], bench.word_size_flags("armv7l", 32))

    def test_the_pins_are_whole_commits(self):
        pins = json.loads((ROOT / "tools" / "resources" / "pins.json").read_text(encoding="utf-8"))
        for name, commit in pins.items():
            self.assertRegex(commit, r"^[0-9a-f]{40}$", name)

    @unittest.skipUnless(sys.platform == "linux" and os.path.exists("/usr/bin/time"), "needs Linux and /usr/bin/time")
    def test_the_meter_sees_the_memory_and_the_processor_time_of_a_process(self):
        import meter
        code = "import time\nx = bytearray(80 << 20)\nend = time.process_time() + 0.5\nwhile time.process_time() < end: pass"
        found = meter.measure([sys.executable, "-c", code])
        self.assertEqual(0, found["code"])
        self.assertGreater(found["cpu_s"], 0.4)
        self.assertGreater(found["rss_peak_kb"], 80 * 1024)
        self.assertGreater(found["rss_steady_kb"], 80 * 1024)


if __name__ == "__main__":
    unittest.main()
