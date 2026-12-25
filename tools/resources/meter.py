#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/resources/meter.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Processor time and resident memory of one command and the processes it starts (Linux).

The command runs under /usr/bin/time, which gives the exact processor time and the largest resident set. While it runs,
/proc is read every few milliseconds for what the whole tree holds over time. The peak of the kernel counters of this
script itself never counts: a child of /usr/bin/time starts with its own.
"""
from __future__ import annotations

import os
import signal
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

TICK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def children(pid: int) -> list[int]:
    out = []
    try:
        for task in os.listdir(f"/proc/{pid}/task"):
            out += [int(word) for word in Path(f"/proc/{pid}/task/{task}/children").read_text().split()]
    except OSError:
        pass
    return out


def tree(pid: int) -> list[int]:
    """The processes started by pid, itself left out."""
    found, todo = [], children(pid)
    while todo:
        one = todo.pop()
        found.append(one)
        todo += children(one)
    return found


def process(pid: int) -> tuple[str, int, int, float] | None:
    """(name, resident kB, peak resident kB, processor seconds) of one process, None when it has gone."""
    try:
        status = Path(f"/proc/{pid}/status").read_text()
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
    if "VmRSS" not in fields:
        return None
    after = stat.rsplit(")", 1)[1].split()
    return (fields["Name"].strip(), int(fields["VmRSS"].split()[0]), int(fields["VmHWM"].split()[0]),
            (int(after[11]) + int(after[12])) / TICK)


def busiest(samples: list[tuple[float, float]], window: float) -> float:
    """The most processors in use at once: processor seconds per second over the busiest window of (time, total) samples."""
    best, first = 0.0, 0
    for at, total in samples:
        while first + 1 < len(samples) and samples[first + 1][0] <= at - window:
            first += 1
        start, before = samples[first]
        if at - start >= window:
            best = max(best, (total - before) / (at - start))
    return best


def measure(command: list, cwd: Path | None = None, env: dict | None = None, stdout: Path | None = None,
            timeout: float = 600, period: float = 0.01) -> dict:
    """Runs a command to its end and returns its figures. The exit code is returned, not judged."""
    with tempfile.TemporaryDirectory() as scratch:
        times, errors = Path(scratch) / "time", Path(scratch) / "err"
        out = open(stdout, "wb") if stdout else subprocess.DEVNULL
        started = time.monotonic()
        with errors.open("wb") as err:
            child = subprocess.Popen(["/usr/bin/time", "-q", "-o", str(times), "-f", "%M %U %S %e %x",
                                      *[str(part) for part in command]], cwd=cwd, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=err, env={**os.environ, **(env or {})}, start_new_session=True)
            resident: list[tuple[float, int]] = []
            used: list[tuple[float, float]] = [(0.0, 0.0)]
            names: dict[str, dict] = {}
            seen: dict[int, float] = {}
            late = False
            try:
                while child.poll() is None:
                    now = time.monotonic() - started
                    total = 0
                    for pid in tree(child.pid):
                        found = process(pid)
                        if found is None:
                            continue
                        name, rss, peak, cpu = found
                        total += rss
                        seen[pid] = cpu
                        mine = names.setdefault(name, {"rss_peak_kb": 0, "cpu_s": {}})
                        mine["rss_peak_kb"] = max(mine["rss_peak_kb"], peak)
                        mine["cpu_s"][pid] = cpu
                    if total:
                        resident.append((now, total))
                        used.append((now, sum(seen.values())))
                    if now > timeout:
                        late = True
                        break
                    time.sleep(period)
            finally:
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGKILL)  # the group made for this command alone
                child.wait()
                if stdout:
                    out.close()
        tail = errors.read_bytes()[-1500:].decode(errors="replace")
        if late:
            return {"code": -9, "error": f"not finished after {timeout:.0f} s. {tail}"}
        largest, user, system, wall, code = times.read_text().split()[-5:]
        wall = float(wall)
    half = [rss for at, rss in resident if at >= wall / 2] or [rss for _, rss in resident]
    cpu = float(user) + float(system)
    return {"code": int(code), "cpu_s": cpu, "wall_s": wall,
            "rss_peak_kb": max([int(largest), *(rss for _, rss in resident)]),
            "rss_steady_kb": int(statistics.median(half)) if half else int(largest),
            "cores_peak": busiest(used, 0.5) if wall >= 1 else cpu / max(wall, 0.01),
            "processes": {name: {"rss_peak_kb": v["rss_peak_kb"], "cpu_s": sum(v["cpu_s"].values())}
                          for name, v in names.items()},
            "error": tail}
