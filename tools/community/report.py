#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/community/report.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Writes docs/COMMUNITY.md from the list of functions and the figures measure.py wrote.

    python3 tools/community/report.py [--results docs/community/results.json] [--out docs/COMMUNITY.md]

A row without a measurement says so: nothing is claimed as measured that is not in the figures. A test holds the published
page to what this program writes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RESULTS = ROOT / "docs" / "community" / "results.json"
PAGE = ROOT / "docs" / "COMMUNITY.md"
STATES = ("yes", "partial", "simulated", "no")
MEASUREMENTS = (
    ("mux.figs", "Signalling sent by each multiplexer",
     "The same four services from the same files, 500 frames of 24 ms. Read by the SYNWAVE inspector."),
    ("modulator", "Modulators on the same ETI",
     "Mode I at 2.048 MS/s, I/Q turned to 8 bits without noise. The band beside the block is a coarse figure from the samples, "
     "not an emission mask measurement."),
    ("audio", "Audio encoders on the same signals",
     "Generated signals, coded, decoded and measured the same way. Objective figures, not a listening test."),
    ("receiver", "Software receiver against dablin",
     "One ensemble with four services; the difference is that between the sound of the two receivers."),
    ("demodulator", "Demodulators on the same recordings",
     "Frames of sub-channel data without a wrong byte / frames of the recording, of those written, and when the first right "
     "one was sent. The other two are made for live use and need seconds to lock, which counts against them here."),
    ("demodulator.speed", "Processor time of the demodulators", "All cases of the table above."),
)


def escape(cell: str) -> str:
    return str(cell).replace("|", "\\|")


def table(rows: list[list[str]]) -> list[str]:
    head, *body = rows
    return ["| " + " | ".join(map(escape, head)) + " |", "|---" * len(head) + "|",
            *("| " + " | ".join(map(escape, row)) + " |" for row in body)]


def measured(results: dict, key: str | None) -> str:
    if key is None:
        return "not measured here"
    found = results.get("checks", {}).get(key)
    if found is None:
        return "not measured here"
    return ("" if found["pass"] else "**below the community program:** ") + found["text"]


def render(functions: dict, results: dict) -> str:
    out = [
        "# SYNWAVE's DAB chain beside the community programs",
        "",
        "Function by function, with the figures of a run that anyone can repeat. **Everything here is computed on a computer from "
        "simulated data: no radio, no transmitter and none of SYNWAVE's hardware.** The community programs are run as separate "
        "programs; none of their code is part of SYNWAVE.",
        "",
        "`yes`: it does it. `partial`: a part of it. `simulated`: only against a model. `no`: it does not. What a community "
        "program offers comes from its own documentation unless a figure here shows it. This page is written by "
        "`tools/community/report.py`; do not edit it by hand.",
    ]
    for area in functions["areas"]:
        out += ["", f"## {area['area']}", "", f"Community: {area['theirs']}. SYNWAVE: {area['ours']}.", ""]
        out += table([["Function", "Community", "SYNWAVE", "Measured"],
                      *([name, theirs, ours, measured(results, key)] for name, theirs, ours, key in area["functions"])])
    out += ["", "## Measurements"]
    tables = results.get("tables", {})
    if not any(key in tables for key, _, _ in MEASUREMENTS):
        out += ["", "No run has been recorded yet."]
    for key, title, note in MEASUREMENTS:
        if key in tables and len(tables[key]) > 1:
            out += ["", f"### {title}", "", note, "", *table(tables[key])]
    out += ["", "## Versions of the run", ""]
    if results.get("synwave"):
        out += [f"- {name} `{commit[:12]}`" for name, commit in sorted(results["synwave"].items())]
        out += [f"- {line}" for line in results.get("community", [])]
    else:
        out += ["No run has been recorded yet."]
    if results.get("failed"):
        out += ["", "Sections that could not run: " + ", ".join(results["failed"]) + "."]
    out += [
        "", "## Repeating it", "",
        "On Ubuntu 24.04 that may be thrown away (a container or a virtual machine), since it installs system packages:",
        "", "```sh",
        "bash tools/community/setup.sh build/community/tools",
        "python3 tools/community/measure.py --work build/community --out docs/community/results.json",
        "python3 tools/community/report.py",
        "```", "",
        "`--only mux,analyzer` runs some sections. The commits of the SYNWAVE repositories are those of "
        "`tools/community/pins.json`; the community programs built from source are at the commits written in `setup.sh`, the "
        "rest are the packages of the distribution. The workflow `Community comparison` runs the same three steps on a pull "
        "request that changes `tools/community/`.",
    ]
    return "\n".join(out) + "\n"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--out", type=Path, default=PAGE)
    options = parser.parse_args()
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_text(render(load(HERE / "functions.json"), load(options.results)), encoding="utf-8", newline="\n")
    print(f"wrote {options.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
