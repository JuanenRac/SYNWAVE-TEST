#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/matrix_report.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Runs the tests named by tests/matrix.json and writes the matrix of requirements, tests and gates.

A requirement is COVERED only when it has tests, every one of them ran and passed, and no gap is written down. A test
that was skipped or not found checks nothing (NOT VERIFIED), a requirement without a test is NOT COVERED, one with a
gap is PARTIAL at most, and one that only the physical unit can close is NOT COVERED whatever runs on a computer.

    python tools/matrix_report.py [--output FOLDER] [--strict]

The exit code is 1 when a test fails or the matrix names a test that does not exist; with --strict also when a named
test was skipped. CI uses --strict, with every program the tests need.
"""
from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATRIX = ROOT / "tests" / "matrix.json"
STATUSES = ("FAILED", "NOT VERIFIED", "NOT COVERED", "PARTIAL", "COVERED")


def rows(matrix: dict) -> list[dict]:
    """Every requirement: the rules that hold in all journeys, then those of each journey."""
    return [*matrix["rules"], *(row for journey in matrix["journeys"] for row in journey["requirements"])]


def status(row: dict, outcomes: dict[str, str]) -> str:
    results = [outcomes.get(name, "missing") for name in row["tests"]]
    if "failed" in results:
        return "FAILED"
    if any(result != "passed" for result in results):
        return "NOT VERIFIED"
    if row["gate"] == "unit" or not results:
        return "NOT COVERED"
    return "PARTIAL" if row["gap"] else "COVERED"


class Outcomes(unittest.TestResult):
    """passed, failed or skipped for every test; one failed part of a test fails it."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: dict[str, str] = {}

    def _set(self, test, outcome: str) -> None:
        if self.outcomes.get(test.id()) != "failed":
            self.outcomes[test.id()] = outcome

    def addSuccess(self, test) -> None:
        self._set(test, "passed")

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._set(test, "failed")

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._set(test, "failed")

    def addSkip(self, test, reason) -> None:
        self._set(test, "skipped")

    def addExpectedFailure(self, test, err) -> None:
        self._set(test, "failed")

    def addUnexpectedSuccess(self, test) -> None:
        self._set(test, "failed")

    def addSubTest(self, test, subtest, err) -> None:
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._set(test, "failed")


def every_test(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from every_test(item)
        else:
            yield item


def run(names: set[str]) -> dict[str, str]:
    """The outcome of each named test; a name that does not exist has none."""
    for folder in (ROOT / "src", ROOT / "tests"):
        sys.path.insert(0, str(folder))
    found = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    chosen = unittest.TestSuite(test for test in every_test(found) if test.id() in names)
    result = Outcomes()
    chosen.run(result)
    for test, trace in [*result.failures, *result.errors]:
        print(f"--- {test.id()}\n{trace}", file=sys.stderr)
    return result.outcomes


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def report(matrix: dict, outcomes: dict[str, str]) -> str:
    totals = {name: 0 for name in STATUSES}
    for row in rows(matrix):
        totals[status(row, outcomes)] += 1
    lines = ["# Requirements, tests and gates", "",
             "Everything is simulated: nothing here is evidence about hardware.", "",
             "| " + " | ".join(STATUSES) + " |", "|" + "---|" * len(STATUSES),
             "| " + " | ".join(str(totals[name]) for name in STATUSES) + " |", "", "## Gates", ""]
    lines += [f"- `{name}`: {text}" for name, text in matrix["gates"].items()]
    groups = [("Rules of every journey", matrix["rules"])]
    groups += [(f"{journey['id']} {journey['title']}", journey["requirements"]) for journey in matrix["journeys"]]
    for title, group in groups:
        lines += ["", f"## {title}", "", "| ID | Requirement | Gate | Status | Tests | Not covered |", "|---|---|---|---|---|---|"]
        for row in group:
            tests = "<br>".join(f"`{name}` ({outcomes.get(name, 'missing')})" for name in row["tests"]) or "none"
            lines.append(f"| {row['id']} | {cell(row['text'])} | {row['gate']} | {status(row, outcomes)} | {tests} | {cell(row['gap'])} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--output", type=Path, help="folder for matrix.md and matrix.json")
    parser.add_argument("--strict", action="store_true", help="a skipped test is an error too")
    options = parser.parse_args(argv)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    names = {name for row in rows(matrix) for name in row["tests"]}
    outcomes = run(names)
    text = report(matrix, outcomes)
    if options.output:
        options.output.mkdir(parents=True, exist_ok=True)
        (options.output / "matrix.md").write_text(text, encoding="utf-8", newline="\n")
        summary = {row["id"]: {"gate": row["gate"], "status": status(row, outcomes),
                               "tests": {name: outcomes.get(name, "missing") for name in row["tests"]}} for row in rows(matrix)}
        (options.output / "matrix.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    else:
        print(text)
    unknown = sorted(name for name in names if name not in outcomes)
    bad = {"failed", "skipped"} if options.strict else {"failed"}
    broken = sorted(name for name, outcome in outcomes.items() if outcome in bad)
    for name in unknown:
        print(f"MATRIX=FAIL no such test: {name}", file=sys.stderr)
    for name in broken:
        print(f"MATRIX=FAIL {outcomes[name]}: {name}", file=sys.stderr)
    if unknown or broken:
        return 1
    counts = [status(row, outcomes) for row in rows(matrix)]
    print("MATRIX=PASS " + " ".join(f"{name.lower().replace(' ', '_')}={counts.count(name)}" for name in STATUSES), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
