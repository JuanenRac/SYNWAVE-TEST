#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/resources/resource_report.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Writes docs/RESOURCES.md from the figures bench.py wrote on each kind of processor.

    python3 tools/resources/resource_report.py [RESULTS.json ...] [--out docs/RESOURCES.md]

Without arguments it takes docs/resources/*.json. A test holds the published page to what this program writes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS = ROOT / "docs" / "resources"
PAGE = ROOT / "docs" / "RESOURCES.md"
#: How many of each piece a computer runs for four multiplexes of 32 services: what a saving is multiplied by.
INSTANCES = {"Multiplexer": 4, "Modulator": 4, "Audio encoder": 128, "Programme data": 128, "Stream analyzer": 1,
             "Software receiver": 1, "Demodulator": 1}
ARCH = {"x86_64": "x86-64", "aarch64": "ARM64"}
#: A difference below both of these is the noise of a shared runner, not a place to work on.
CPU_NOISE, MEMORY_NOISE_KB = 1.05, 512


def number(value: float) -> str:
    return "0" if value <= 0 else f"{value:.5f}" if value < 0.001 else f"{value:.4f}" if value < 0.1 else f"{value:.3f}"


def megabytes(kilobytes: float) -> str:
    return f"{kilobytes / 1024:.1f}"


def ratio(ours: float, theirs: float) -> str:
    return "-" if theirs <= 0 or ours <= 0 else f"{ours / theirs:.2f}x"


def table(head: list[str], body: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|---" * len(head) + "|", *("| " + " | ".join(row) + " |" for row in body)]


def pairs(result: dict):
    """(row, name of the community program, ours, theirs) of every comparison that has both figures."""
    for row in result["rows"]:
        for name, theirs in row["theirs"].items():
            if row["ours"]:
                yield row, name, row["ours"], theirs


def figures(result: dict) -> list[str]:
    body = []
    for row in result["rows"]:
        ours = row["ours"]
        for found in ([ours] if ours else []) + list(row["theirs"].values()):
            mine = found is ours
            body.append([row["area"] if mine else "", row["function"] if mine else "", found["program"],
                         number(found["cpu_per_s"]), f"{found['cores_peak']:.2f}", megabytes(found["rss_steady_kb"]),
                         megabytes(found["rss_peak_kb"]),
                         "-" if mine or not ours else ratio(ours["cpu_per_s"], found["cpu_per_s"]),
                         "-" if mine or not ours else ratio(ours["rss_steady_kb"], found["rss_steady_kb"])])
    return table(["Piece", "Function", "Program", "CPU s per s of signal", "Most cores at once", "Memory held MB",
                  "Memory peak MB", "SYNWAVE / this: CPU", "SYNWAVE / this: memory"], body)


def behind(results: list[dict], kind: str) -> list[str]:
    """Where SYNWAVE takes more than the community program, the largest gain first."""
    found = []
    for result in results:
        arch = ARCH.get(result["machine"]["arch"], result["machine"]["arch"])
        for row, name, ours, theirs in pairs(result):
            count = INSTANCES.get(row["area"], 1)
            if kind == "cpu":
                saved = ours["cpu_per_s"] - theirs["cpu_per_s"]
                if ours["cpu_per_s"] <= theirs["cpu_per_s"] * CPU_NOISE:
                    continue
                found.append((saved * count, [arch, row["area"], row["function"], name, number(ours["cpu_per_s"]),
                                              number(theirs["cpu_per_s"]), ratio(ours["cpu_per_s"], theirs["cpu_per_s"]),
                                              str(count), number(saved * count)]))
            else:
                saved = ours["rss_steady_kb"] - theirs["rss_steady_kb"]
                if saved <= MEMORY_NOISE_KB:
                    continue
                found.append((saved * count, [arch, row["area"], row["function"], name, megabytes(ours["rss_steady_kb"]),
                                              megabytes(theirs["rss_steady_kb"]),
                                              ratio(ours["rss_steady_kb"], theirs["rss_steady_kb"]), str(count),
                                              megabytes(saved * count)]))
    if not found:
        return ["Nothing measured takes more than the community program."]
    unit = "Cores saved" if kind == "cpu" else "MB saved"
    return table(["Processor", "Piece", "Function", "Against", "SYNWAVE", "Community", "Ratio", "Instances", unit],
                 [row for _, row in sorted(found, key=lambda item: -item[0])])


def render(results: list[dict]) -> str:
    out = [
        "# Processor and memory beside the community programs",
        "",
        "Each piece of SYNWAVE's DAB chain and the community program that does the same work, on the same input and the same "
        "machine. **Simulated data in files on a shared runner of GitHub: no radio and none of SYNWAVE's hardware; neither a "
        "CM5 nor a CM7S has been measured.** What each program can do is in [COMMUNITY.md](COMMUNITY.md). This page is "
        "written by `tools/resources/resource_report.py`; do not edit it by hand.",
        "",
        "- **CPU s per s of signal**: processor time (user and system, all cores) divided by the length of the signal; "
        "0.01 is one hundredth of a core in real time. Median of the runs.",
        "- **Most cores at once**: the busiest half second. A program that goes as fast as it can shows about 1 per thread "
        "that works.",
        "- **Memory held**: resident memory of all its processes, median over the second half of the run. **Memory peak**: "
        "the most it held.",
        "- Memory includes the shared libraries each program loads.",
        "",
        "## Behind in processor time, by what fixing it gains",
        "",
        "`Instances`: how many a computer runs for four multiplexes of 32 services; the gain is the difference times that. "
        "Differences under 5 % are left out.",
        "",
        *behind(results, "cpu"),
        "",
        "## Behind in memory, by what fixing it gains",
        "",
        *behind(results, "memory"),
    ]
    for result in results:
        machine = result["machine"]
        out += ["", f"## Figures on {ARCH.get(machine['arch'], machine['arch'])}", "",
                f"{machine['cpu'] or 'processor not named'}, {machine['processors']} logical processors.", "",
                *figures(result)]
        notes = [f"- {row['area']}, {row['function']}: {row['note']}." for row in result["rows"] if row["note"]]
        if notes:
            out += ["", *notes]
        if result["failed"]:
            out += ["", "Could not be measured:", "", *("- " + " ".join(f.split())[:300] for f in result["failed"])]
    if results:
        out += ["", "## Versions of the run", "",
                *(f"- {name} `{commit[:12]}`" for name, commit in sorted(results[0]["synwave"].items())),
                *(f"- {line}" for line in results[0]["community"])]
    else:
        out += ["", "No run has been recorded yet."]
    out += [
        "", "## Repeating it", "",
        "On Ubuntu 24.04 that may be thrown away, x86-64 or ARM64:", "", "```sh",
        "bash tools/community/setup.sh build/resources/tools",
        "sudo apt-get install --yes time",
        "python3 tools/resources/bench.py --work build/resources --out docs/resources/$(uname -m).json",
        "python3 tools/resources/resource_report.py",
        "```", "",
        "`--only mux,encoder` runs some sections and `--repeat` sets the runs of each program. The workflow `Resource bench` "
        "does the same on both processors: by hand, or on a pull request that changes `tools/resources/`.",
    ]
    return "\n".join(out) + "\n"


def load(paths: list[Path]) -> list[dict]:
    results = [json.loads(path.read_text(encoding="utf-8")) for path in paths if path.is_file()]
    return sorted(results, key=lambda r: r["machine"]["arch"] != "aarch64")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results", type=Path, nargs="*")
    parser.add_argument("--out", type=Path, default=PAGE)
    options = parser.parse_args()
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_text(render(load(options.results or sorted(RESULTS.glob("*.json")))), encoding="utf-8", newline="\n")
    print(f"wrote {options.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
