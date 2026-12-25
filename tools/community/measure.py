#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/community/measure.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Measures SYNWAVE's DAB chain beside community programs and writes the figures as JSON. SIMULATED data, no radio.

    python3 tools/community/measure.py --work DIRECTORY --out results.json [--only mux,analyzer,...]

Run setup.sh first (Ubuntu 24.04). The SYNWAVE repositories are fetched at the commits of pins.json and built in the work
directory; the comparisons each of them already has are run from there. The community programs are only run, never copied.
Each section stands alone: one that fails is written down as failed and the others go on. Exit code 1 if any failed.
"""
from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMES = 500  # logical frames of 24 ms: twelve seconds of a multiplex
#: (protection, kbit/s, level) of the sub-channels of the multiplex both multiplexers build
ROWS = [("EEP_A", 64, 3), ("EEP_A", 96, 3), ("UEP", 128, 3), ("UEP", 64, 3)]

PINS = json.loads((HERE / "pins.json").read_text(encoding="utf-8"))
CHECKS: dict[str, dict] = {}
TABLES: dict[str, list[list[str]]] = {}


class Context:
    def __init__(self, work: Path):
        self.work = work
        self.src = work / "src"
        self.build = work / "build"

    def repo(self, name: str) -> Path:
        path = self.src / name
        if not (path / ".git").is_dir():
            path.mkdir(parents=True, exist_ok=True)
            run(["git", "init", "-q"], cwd=path)
            run(["git", "fetch", "-q", "--depth", "1", f"https://github.com/JuanenRac/{name}.git", PINS[name]], cwd=path)
            run(["git", "checkout", "-q", "FETCH_HEAD"], cwd=path)
        return path

    def program(self, repository: str, target: str) -> str:
        build = self.build / repository
        if not (build / "CMakeCache.txt").is_file():
            run(["cmake", "-S", str(self.repo(repository)), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release"])
        run(["cmake", "--build", str(build), "--parallel", "4", "--target", target], timeout=1200)
        return str(build / target)

    def folder(self, name: str) -> Path:
        path = self.work / name
        path.mkdir(parents=True, exist_ok=True)
        return path


def run(command: list, cwd: Path | None = None, timeout: int = 900, env: dict | None = None,
        check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run([str(part) for part in command], cwd=cwd, capture_output=True, timeout=timeout,
                          env={**os.environ, **(env or {})}, check=False)
    if check and done.returncode:
        raise RuntimeError(f"{command[0]} ended with {done.returncode}: "
                           + (done.stderr + done.stdout).decode(errors="replace")[-1500:])
    return done


def processor_seconds(command: list, **options) -> tuple[float, subprocess.CompletedProcess]:
    before = os.times()
    done = run(command, **options)
    after = os.times()
    return (after.children_user - before.children_user + after.children_system - before.children_system), done


def check(key: str, passed: bool, text: str) -> None:
    """One measured claim of the published table."""
    CHECKS[key] = {"pass": bool(passed), "text": text}
    print(f"{'PASS' if passed else 'DIFF'} {key}: {text}", flush=True)


def imports(*folders: Path) -> None:
    for folder in folders:
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))


# ---------------------------------------------------------------------------------------------------------------------
# Multiplexer

def ensemble(ctx: Context, folder: Path) -> tuple[Path, Path, float, float]:
    """The same multiplex from odr-dabmux and from synwave-muxd, fed with the same files."""
    analyzer = ctx.repo("SYNWAVE-RF-ANALYZER")
    imports(analyzer / "tests" / "chain", analyzer / "python")
    import reference_bench
    theirs, ours = folder / "odr.eti", folder / "synwave.eti"
    (folder / "odr.mux").write_text(reference_bench.mux_config(ROWS, FRAMES, theirs), encoding="utf-8")
    text = "[ensemble]\nid = 4FFF\necc = E1\nlabel = Bench\nshort_label = Bench\nalarm = off\n"
    settings = f"multiplex_file = multiplex.conf\neti_file = synwave.eti\npace = fast\nmax_frames = {FRAMES}\ntime_stamps = off\n"
    for n, (profile, rate, level) in enumerate(ROWS, 1):
        long = profile == "UEP"
        text += f"\n[subchannel {n}]\nbitrate_kbps = {rate}\nprotection = {'uep' if long else 'eep-a'}\nlevel = {level}\n"
        settings += f"input.{n} = file:{'layer2' if long else 'dabplus'}_{rate}.{'mp2' if long else 'dabp'}\n"
    for n, (profile, _, _) in enumerate(ROWS, 1):
        text += f"\n[service {0x4000 + n:X}]\nlabel = S{n}\nshort_label = S{n}\ncomponent = {n} {'dab' if profile == 'UEP' else 'dab+'}\n"
    (folder / "multiplex.conf").write_text(text, encoding="utf-8")
    (folder / "muxd.conf").write_text(settings, encoding="utf-8")
    muxd = ctx.program("SYNWAVE-MUX", "synwave-muxd")
    theirs.unlink(missing_ok=True)
    their_cpu, _ = processor_seconds(["odr-dabmux", folder / "odr.mux"], cwd=folder)
    our_cpu, _ = processor_seconds([muxd, "--config", folder / "muxd.conf"], cwd=folder)
    return theirs, ours, their_cpu / (FRAMES * 0.024), our_cpu / (FRAMES * 0.024)


def inspect(ctx: Context, stream: Path) -> dict:
    tools = ctx.repo("SYNWAVE-TOOLS")
    done = run([sys.executable, "-m", "synwave_tools.inspector", stream, "--json", "--figs"],
               env={"PYTHONPATH": str(tools / "src")}, check=False)
    return json.loads(done.stdout)


def comparable(text: str) -> str:
    """Two things of etisnoop's output that the comparison of SYNWAVE-TOOLS would read wrongly, put its way.

    For a packet mode component of FIG 0/2 it prints six bits of the SCId under the name of a sub-channel, which the
    component does not have; and in FIG 0/6 it names the FM identifiers of a list "RDS PI", not "DAB SId".
    """
    text = re.sub(r"(MSC Packet[^\n]*\n)[^\n]*SubChannel ID[^\n]*\n", r"\1", text)
    return re.sub(r"RDS PI([:=])", r"DAB SId\1", text)


def agreement(ctx: Context, stream: Path, report: dict) -> tuple[int, int]:
    """(values compared, differences) between what etisnoop and the SYNWAVE inspector read in one file."""
    ours, theirs = stream.with_suffix(".json"), stream.with_suffix(".snoop.txt")
    ours.write_text(json.dumps(report), encoding="utf-8")
    printed = run(["etisnoop", "-i", stream], check=False).stdout.decode("utf-8", errors="replace")
    theirs.write_text(comparable(printed), encoding="utf-8")
    done = run([sys.executable, ctx.repo("SYNWAVE-TOOLS") / "tools" / "inspect_compare.py", ours, theirs], check=False)
    found = re.search(r"values=(\d+) differences=(\d+)", done.stdout.decode(errors="replace"))
    if not found:
        raise RuntimeError("inspect_compare gave no result: " + done.stderr.decode(errors="replace")[-800:])
    for line in done.stdout.decode(errors="replace").splitlines():
        if "DIFFERENT" in line:
            print(f"{stream.name}: {line.strip()}", flush=True)
    return int(found.group(1)), int(found.group(2))


def mux(ctx: Context) -> None:
    folder = ctx.folder("mux")
    theirs, ours, their_load, our_load = ensemble(ctx, folder)
    import compare_eti
    totals = compare_eti.compare(compare_eti.frames_of(str(theirs)), compare_eti.frames_of(str(ours)))
    # Content is matched wherever it is: the two multiplexers need not number their first frame alike.
    check("mux.data", totals["data_right"] == totals["decoded_frames"] > 0,
          f"{totals['data_right']} of {totals['decoded_frames']} frames carry the same sub-channel bytes as those of ODR-DabMux")
    reports = {"ODR-DabMux": inspect(ctx, theirs), "synwave-muxd": inspect(ctx, ours)}
    rows = [["FIG", "ODR-DabMux: count", "longest gap (frames)", "synwave-muxd: count", "longest gap (frames)"]]
    names = sorted(set().union(*(r["fig_rates"] for r in reports.values())), key=lambda n: tuple(map(int, n.split("/"))))
    for name in names:
        row = [name]
        for report in reports.values():
            rate = report["fig_rates"].get(name)
            row += [str(rate["count"]), str(rate["max_gap_frames"])] if rate else ["-", "-"]
        rows.append(row)
    TABLES["mux.figs"] = rows
    errors = {name: report["errors"] for name, report in reports.items()}
    check("mux.errors", errors["synwave-muxd"] == 0,
          f"errors found by the inspector: {errors['synwave-muxd']} in synwave-muxd, {errors['ODR-DabMux']} in ODR-DabMux")
    for name, stream in (("synwave-muxd", ours), ("ODR-DabMux", theirs)):
        values, different = agreement(ctx, stream, reports[name])
        check(f"mux.etisnoop.{'ours' if name == 'synwave-muxd' else 'odr'}", different == 0,
              f"{name}: etisnoop and our inspector differ in {different} of {values} values")
    loads = [f"{load:.3f}" if load >= 0.001 else "under 0.001" for load in (our_load, their_load)]
    check("mux.load", our_load < 1, f"processor seconds per second of multiplex: synwave-muxd {loads[0]}, ODR-DabMux {loads[1]}")


# ---------------------------------------------------------------------------------------------------------------------
# Analyzer

def analyzer(ctx: Context) -> None:
    folder = ctx.folder("analyzer")
    tools, multiplexer = ctx.repo("SYNWAVE-TOOLS"), ctx.repo("SYNWAVE-MUX")
    imports(tools / "tests", tools / "src")
    import fig_samples
    items = fig_samples.every_fig()
    (folder / "every.eti").write_bytes(fig_samples.stream(items, fig_samples.cycle(items) * 3))
    (folder / "multiplex.conf").write_bytes((multiplexer / "docs" / "examples" / "multiplex_signalling.conf").read_bytes())
    (folder / "muxd.conf").write_text("multiplex_file = multiplex.conf\neti_file = signalling.eti\nmax_frames = 500\n"
                                      "time_stamps = on\npace = fast\n", encoding="utf-8")
    run([ctx.program("SYNWAVE-MUX", "synwave-muxd"), "--config", folder / "muxd.conf"], cwd=folder)
    total = different = 0
    where: list[str] = []
    for name in ("every.eti", "signalling.eti"):
        values, wrong = agreement(ctx, folder / name, inspect(ctx, folder / name))
        total, different = total + values, different + wrong
        if wrong:
            where.append(f"{wrong} in the multiplex with {'every FIG invented for the test' if name == 'every.eti' else 'the signalling example of SYNWAVE-MUX'}")
    check("analyzer.agreement", different == 0, f"{different} differences with etisnoop in {total} values"
          + (f" ({'; '.join(where)})" if where else ""))
    stream = folder / "signalling.eti"
    their_time, _ = processor_seconds(["etisnoop", "-i", stream], check=False)
    our_time, _ = processor_seconds([sys.executable, "-m", "synwave_tools.inspector", stream], check=False,
                                    env={"PYTHONPATH": str(tools / "src")})
    check("analyzer.speed", our_time < 12, f"processor time for 12 s of ETI: inspector (Python) {our_time:.2f} s, "
                                            f"etisnoop (C++) {their_time:.2f} s")


# ---------------------------------------------------------------------------------------------------------------------
# Receiver

def receiver(ctx: Context) -> None:
    folder = ctx.folder("receiver")
    tools = ctx.repo("SYNWAVE-TOOLS")
    done = run([sys.executable, tools / "tools" / "receiver_check.py", ctx.program("SYNWAVE-ENCODER", "synwave-encoderd"),
                ctx.program("SYNWAVE-MUX", "synwave-muxd"), "/usr/local/bin/odr-audioenc", folder],
               timeout=1800, check=False, env={"GITHUB_STEP_SUMMARY": ""})
    text = done.stdout.decode(errors="replace")
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in text.splitlines()
            if line.startswith("|") and not line.startswith("|---")]
    TABLES["receiver"] = rows
    failed = re.findall(r"RECEIVER_CHECK=FAIL (.*)", text)
    sound = [row for row in rows[1:]]
    check("receiver.sound", done.returncode == 0 and len(sound) == 4,
          f"{len(sound)} of 4 services (AAC LC, Layer II, HE-AAC, HE-AAC v2) give the sound of dablin"
          + (f"; not met: {', '.join(failed)}" if failed else ""))
    if done.returncode:
        print(text[-3000:], done.stderr.decode(errors="replace")[-3000:])


# ---------------------------------------------------------------------------------------------------------------------
# Audio encoders

def audio(ctx: Context) -> None:
    folder = ctx.folder("audio")
    encoder = ctx.repo("SYNWAVE-ENCODER")
    imports(encoder / "tools")
    import numpy as np
    import compare_references as reference
    tools = (ctx.program("SYNWAVE-ENCODER", "synwave-aacenc"), ctx.program("SYNWAVE-ENCODER", "synwave-mp2enc"))

    def odr(mode: str, bitrate: int, sound) -> object:
        reference.write_wav(folder / "in.wav", sound)
        command = ["odr-audioenc", "-i", folder / "in.wav", "-b", str(bitrate), "-r", "48000", "-c", "2"]
        if mode == "MP2":
            run(command + ["--dab", "-o", folder / "odr.mp2"])
            return reference.ffmpeg_decode(folder / "odr.mp2")
        option = {"AAC LC": "--aaclc", "HE-AAC": "--sbr", "HE-AAC v2": "--ps"}[mode]
        run(command + [option, "-o", folder / "odr.dabp"])
        data = (folder / "odr.dabp").read_bytes()
        return reference.decode_dab_plus(data, bitrate, 1 if mode == "HE-AAC v2" else 2, 2, mode != "AAC LC")

    def twolame(mode: str, bitrate: int, sound) -> object:
        if mode != "MP2":
            return None
        reference.write_wav(folder / "in.wav", sound)
        run(["twolame", "--bitrate", str(bitrate), "--mode", "s", folder / "in.wav", folder / "two.mp2"])
        return reference.ffmpeg_decode(folder / "two.mp2")

    encoders = {
        "SYNWAVE": lambda mode, rate, sound: reference.ours(tools, mode, rate, sound, folder),
        "ODR-AudioEnc": odr,
        "twolame": twolame,
        "FFmpeg": lambda mode, rate, sound: reference.reference("FFmpeg", mode, rate, sound, folder),
        "fdkaac": lambda mode, rate, sound: reference.reference("FDK", mode, rate, sound, folder),
    }
    rows = [["mode", "kbit/s", "encoder", "spectral distance dB (lower is closer)", "left/right error dB", "segmental SNR dB"]]
    means: dict[tuple, dict[str, float]] = {}
    material = reference.signals()
    for mode, bitrate in reference.CASES:
        for name, code in encoders.items():
            got = []
            try:
                for sound in material.values():
                    decoded = code(mode, bitrate, sound)
                    if decoded is None:
                        break
                    got.append(reference.measures(sound, decoded))
            except Exception as error:  # a mode one program cannot code leaves only its own row out
                print(f"audio: {name} {mode} {bitrate}: {str(error)[-400:]}", flush=True)
                rows.append([mode, str(bitrate), name, "not measured", "-", "-"])
                continue
            if not got:
                continue
            distance, balance, snr = np.mean(got, axis=0)
            means.setdefault((mode, bitrate), {})[name] = float(distance)
            rows.append([mode, str(bitrate), name, f"{distance:.2f}", f"{balance:.2f}",
                         f"{snr:.1f}" if mode in ("AAC LC", "MP2") else "-"])
    TABLES["audio"] = rows
    for key, modes in (("audio.aac", ("AAC LC", "HE-AAC", "HE-AAC v2")), ("audio.mp2", ("MP2",))):
        closer, cases = [], 0
        for (mode, bitrate), found in means.items():
            if mode in modes and "ODR-AudioEnc" in found and "SYNWAVE" in found:
                cases += 1
                if found["SYNWAVE"] <= found["ODR-AudioEnc"]:
                    closer.append(f"{mode} {bitrate}")
        check(key, cases > 0 and len(closer) == cases,
              f"SYNWAVE is further from the source than ODR-AudioEnc in {cases - len(closer)} of {cases} cases"
              f" (figures below)")


# ---------------------------------------------------------------------------------------------------------------------
# Modulator

def welle(recording: Path, seconds: int = 45) -> dict | None:
    """What the web server of welle-cli (welle.io) says of a recording of unsigned 8-bit I/Q it plays in a loop."""
    log = recording.with_suffix(".welle.log")
    with log.open("wb") as out:
        process = subprocess.Popen(["welle-cli", "-f", str(recording), "-C", "1", "-w", "7979"], stdout=out, stderr=out)
    best = None
    try:
        for _ in range(seconds):
            time.sleep(1)
            try:
                with urllib.request.urlopen("http://127.0.0.1:7979/mux.json", timeout=5) as answer:
                    found = json.load(answer)
            except (OSError, ValueError):
                continue
            if found.get("services"):
                best = found
            if process.poll() is not None:
                break
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
    if best is None:
        print("welle-cli gave no services:", log.read_bytes()[-2000:].decode(errors="replace"))
    return best


def text_of(label: object) -> str:
    """A label of mux.json, which is a text or an object holding it."""
    while isinstance(label, dict):
        label = label.get("label", "")
    return str(label).strip()


def spectrum(samples) -> tuple[float, float]:
    """(99.99 % PAPR dB without the null symbols, level beside the block in dB against that inside it)."""
    import numpy as np
    power = np.abs(samples) ** 2
    mean = power[power > power.mean() * 0.01].mean()
    papr = 10 * np.log10(np.percentile(power, 99.99) / mean)
    size = 2048
    window = np.hanning(size)
    blocks = samples[:len(samples) // size * size].reshape(-1, size)
    density = (np.abs(np.fft.fft(blocks * window, axis=1)) ** 2).mean(axis=0)
    frequency = np.abs(np.fft.fftfreq(size, 1 / 2048000))
    inside = density[(frequency > 1e4) & (frequency < 700e3)].mean()
    beside = density[(frequency > 900e3) & (frequency < 1000e3)].mean()
    return float(papr), float(10 * np.log10(beside / inside + 1e-30))


def modulator(ctx: Context) -> None:
    folder = ctx.folder("modulator")
    theirs_eti, eti, _, _ = ensemble(ctx, folder)
    del theirs_eti
    import numpy as np
    import compare_eti
    import impair
    original = compare_eti.frames_of(str(eti))
    dabmod = ctx.program("SYNWAVE-RF", "synwave-dabmod")
    iq2eti = ctx.program("SYNWAVE-RF-ANALYZER", "synwave-iq2eti")

    def odr_settings(name: str, fir: int) -> Path:
        path = folder / f"{name}.ini"
        config = configparser.ConfigParser()
        config.read_dict({"log": {"syslog": "0"}, "input": {"transport": "file", "source": str(eti), "loop": "0"},
                          "modulator": {"mode": "1", "gainmode": "var", "rate": "2048000"}, "firfilter": {"enabled": str(fir)},
                          "tii": {"enable": "0"}, "output": {"output": "file"},
                          "fileoutput": {"filename": str(folder / f"{name}.cf32"), "format": "complexf"}})
        with path.open("w", encoding="ascii") as out:
            config.write(out)
        return path

    makers = {
        "synwave-dabmod": [dabmod, eti, folder / "ours.cf32"],
        "synwave-dabmod without FIR": [dabmod, eti, folder / "ours_plain.cf32", "--no-fir"],
        "ODR-DabMod": ["odr-dabmod", odr_settings("odr_plain", 0)],
        "ODR-DabMod with its FIR": ["odr-dabmod", odr_settings("odr_fir", 1)],
    }
    files = {"synwave-dabmod": "ours.cf32", "synwave-dabmod without FIR": "ours_plain.cf32",
             "ODR-DabMod": "odr_plain.cf32", "ODR-DabMod with its FIR": "odr_fir.cf32"}
    rows = [["modulator", "PAPR 99.99 % dB", "900-1000 kHz against the block dB", "processor s per s of signal",
             "synwave-iq2eti: identical frames / written", "welle.io: services received"]]
    good = []
    welle_counts = {}
    for name, command in makers.items():
        load, _ = processor_seconds(command, cwd=folder)
        samples = np.fromfile(folder / files[name], dtype=np.complex64)
        papr, beside = spectrum(samples)
        recording = folder / (files[name][:-5] + ".iq")
        cu8 = recording.with_suffix(".cu8")
        impair.write(str(cu8), impair.impair(samples))
        cu8.replace(recording)
        decoded = folder / (files[name][:-5] + ".eti")
        run([iq2eti, recording, decoded, "--format", "cu8"])
        totals = compare_eti.compare(original, compare_eti.frames_of(str(decoded)))
        received = welle(recording)
        count = len(received["services"]) if received else 0
        welle_counts[name] = count
        good.append(totals["decoded_frames"] > 0 and totals["data_right"] == totals["decoded_frames"])
        rows.append([name, f"{papr:.2f}", f"{beside:.1f}", f"{load / (FRAMES * 0.024):.3f}",
                     f"{totals['data_right']} / {totals['decoded_frames']}", f"{count} of {len(ROWS)}"])
    TABLES["modulator"] = rows
    check("modulator.data", all(good[:2]), "what synwave-dabmod sends comes back byte for byte through synwave-iq2eti")
    check("modulator.welle", welle_counts["synwave-dabmod"] == len(ROWS),
          f"welle.io lists {welle_counts['synwave-dabmod']} of {len(ROWS)} services from synwave-dabmod "
          f"and {welle_counts['ODR-DabMod']} from ODR-DabMod")


def programme_data(ctx: Context) -> None:
    """The label and slideshow of the SYNWAVE encoder read by welle.io, from the ensemble of the receiver section."""
    folder = ctx.folder("pad")
    eti = ctx.work / "receiver" / "out.eti"
    if not eti.is_file():
        raise RuntimeError("the receiver section has not made its ensemble")
    imports(ctx.repo("SYNWAVE-RF-ANALYZER") / "tests" / "chain", ctx.repo("SYNWAVE-TOOLS") / "tools",
            ctx.repo("SYNWAVE-TOOLS") / "src")
    import numpy as np
    import impair
    import chain_check
    run([ctx.program("SYNWAVE-RF", "synwave-dabmod"), eti, folder / "pad.cf32"])
    recording = folder / "pad.iq"
    impair.write(str(folder / "pad.cu8"), impair.impair(np.fromfile(folder / "pad.cf32", dtype=np.complex64)))
    (folder / "pad.cu8").replace(recording)
    received = welle(recording, 75) or {}
    services = received.get("services", [])
    labels = [text_of(service.get("label")) for service in services]
    check("pad.services", sorted(labels) == sorted(["Simulated LC", "Simulated MP2", "Simulated SBR", "Simulated PS"]),
          f"welle.io reads the service labels: {', '.join(labels) or 'none'}")
    heard = [text_of(service.get("dls")) for service in services]
    check("pad.label", chain_check.LABEL in heard, "welle.io reads the dynamic label of the SYNWAVE encoder"
          if chain_check.LABEL in heard else "welle.io did not give the dynamic label in this run")


# ---------------------------------------------------------------------------------------------------------------------
# Demodulator

def demodulator(ctx: Context) -> None:
    folder = ctx.folder("demodulator")
    repository = ctx.repo("SYNWAVE-RF-ANALYZER")
    ours = ctx.program("SYNWAVE-RF-ANALYZER", "synwave-iq2eti")
    others = folder / "others"
    run(["bash", repository / "tests" / "chain" / "build_others.sh", others], timeout=1800)
    report = folder / "report.md"
    done = run([sys.executable, repository / "tests" / "chain" / "reference_bench.py", "--ours", ours, "--work",
                folder / "bench", "--dab2eti", str(others / "dab2eti_file.sh"),
                "--eti-cmdline", str(others / "eti-build" / "eti-cmdline-rawfiles"), "--report", report],
               timeout=2400, check=False)
    text = report.read_text(encoding="utf-8")
    tables = [[[cell.strip() for cell in line.strip("|").split("|")] for line in block.splitlines()
               if line.startswith("|") and not line.startswith("|---")] for block in re.split(r"\n\s*\n", text)]
    tables = [table for table in tables if table]
    TABLES["demodulator"], TABLES["demodulator.speed"] = tables[0], tables[1]
    check("demodulator.bytes", done.returncode == 0,
          f"{len(tables[0]) - 1} cases of simulated noise, offsets, clock error, echoes and protection profiles: "
          + ("synwave-iq2eti misses no byte where it has to decode" if done.returncode == 0 else "some cases fail"))


SECTIONS = {"mux": mux, "analyzer": analyzer, "receiver": receiver, "audio": audio, "modulator": modulator,
            "pad": programme_data, "demodulator": demodulator}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", help="comma separated sections")
    options = parser.parse_args()
    ctx = Context(options.work.resolve())
    ctx.work.mkdir(parents=True, exist_ok=True)
    # The audio comparison runs only when asked for by name: its figures are not published.
    names = options.only.split(",") if options.only else [name for name in SECTIONS if name != "audio"]
    failed = []
    for name in names:
        print(f"== {name}", flush=True)
        try:
            SECTIONS[name](ctx)
        except Exception:  # one section that cannot run must not hide the figures of the others
            traceback.print_exc()
            failed.append(name)
    versions = ctx.work / "tools" / "versions.txt"
    result = {"simulated": True, "synwave": PINS,
              "community": versions.read_text(encoding="utf-8").split("\n")[:-1] if versions.is_file() else [],
              "sections": names, "failed": failed, "checks": CHECKS, "tables": TABLES}
    options.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"COMMUNITY_MEASURE={'FAIL ' + ','.join(failed) if failed else 'DONE'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
