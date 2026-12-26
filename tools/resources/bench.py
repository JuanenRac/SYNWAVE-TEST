#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/resources/bench.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Processor and memory of each piece of SYNWAVE's DAB chain beside the community program that does the same work.

    python3 tools/resources/bench.py --work DIRECTORY --out results.json [--only mux,encoder,...] [--repeat 3]

SIMULATED data, files only, no radio. Run tools/community/setup.sh first (Ubuntu 24.04, x86-64 or ARM64) and install
the `time` package. The SYNWAVE repositories are fetched at the commits of pins.json and built in the work directory;
the community programs are only run. Each case stands alone: one that fails is written down as failed and the others go
on. Exit code 1 if a piece of SYNWAVE or a whole section could not be measured; a community program that fails on a
processor is written down and the run stands.
"""
from __future__ import annotations

import argparse
import configparser
import json
import os
import platform
import statistics
import struct
import subprocess
import sys
import traceback
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "community"))

import measure as community  # noqa: E402 - the fetch and build of the comparison of functions
from meter import measure  # noqa: E402

PINS = json.loads((HERE / "pins.json").read_text(encoding="utf-8"))
FIELDS = ("cpu_s", "wall_s", "rss_peak_kb", "rss_steady_kb", "cores_peak")


class Bench:
    def __init__(self, work: Path, repeat: int):
        community.PINS.clear()
        community.PINS.update(PINS)
        self.ctx = community.Context(work)
        self.repeat = repeat
        self.rows: list[dict] = []
        self.failed: list[str] = []
        self.broken = False  # a piece of SYNWAVE, or a whole section, could not be measured

    def side(self, program: str, command: list, seconds: float, repeat: int | None = None, codes: tuple = (0,),
             **options) -> dict:
        """The median of the runs of one program. `seconds` is the length of the signal it works through."""
        runs = []
        for _ in range(repeat or self.repeat):
            found = measure(command, **options)
            if found["code"] not in codes:
                raise RuntimeError(f"{program} ended with {found['code']}: {found['error']}")
            runs.append(found)
        out = {key: statistics.median(run[key] for run in runs) for key in FIELDS}
        out.update({"program": program, "runs": len(runs), "signal_s": seconds, "cpu_per_s": out["cpu_s"] / seconds,
                    "cpu_spread": (max(r["cpu_s"] for r in runs) - min(r["cpu_s"] for r in runs)) / seconds,
                    "processes": runs[-1]["processes"]})
        return out

    def case(self, area: str, function: str, ours, theirs: dict, note: str = "") -> None:
        """One function: `ours` and each of `theirs` are called to measure; what fails is written down."""
        row = {"area": area, "function": function, "note": note, "ours": None, "theirs": {}}
        for name, take in [(None, ours), *theirs.items()]:
            try:
                found = take()
            except Exception as error:
                traceback.print_exc()
                self.failed.append(f"{area}: {function}: {name or 'SYNWAVE'}: {str(error)[-300:]}")
                self.broken = self.broken or name is None
                continue
            if name is None:
                row["ours"] = found
            else:
                row["theirs"][name] = found
            print(f"{area} | {function} | {found['program']}: cpu {found['cpu_per_s']:.5f} s/s, resident "
                  f"{found['rss_steady_kb']:.0f} kB (peak {found['rss_peak_kb']:.0f}), {found['cores_peak']:.2f} cores",
                  flush=True)
        self.rows.append(row)

    def python(self, repository: str) -> dict:
        return {"PYTHONPATH": str(self.ctx.repo(repository) / "src")}


# ---------------------------------------------------------------------------------------------------------------------
# Multiplexer

FOUR = community.ROWS
THIRTY_TWO = [("EEP_A", 32, 3)] * 32


def multiplex(bench: Bench, folder: Path, rows: list, frames: int, ours_eti: str, theirs_eti: str) -> None:
    """The settings of the same multiplex for synwave-muxd (muxd.conf) and ODR-DabMux (odr.mux), with the same inputs."""
    analyzer = bench.ctx.repo("SYNWAVE-RF-ANALYZER")
    community.imports(analyzer / "tests" / "chain", analyzer / "python")
    import reference_bench
    folder.mkdir(parents=True, exist_ok=True)
    text = reference_bench.mux_config(rows, frames, folder / "odr.eti")
    text = text.replace(f"file://{(folder / 'odr.eti').as_posix()}?type=raw", f"file://{theirs_eti}?type=raw")
    (folder / "odr.mux").write_text(text, encoding="utf-8")
    text = "[ensemble]\nid = 4FFF\necc = E1\nlabel = Bench\nshort_label = Bench\nalarm = off\n"
    settings = (f"multiplex_file = multiplex.conf\neti_file = {ours_eti}\npace = fast\nmax_frames = {frames}\n"
                "time_stamps = off\n")
    for n, (profile, rate, level) in enumerate(rows, 1):
        long = profile == "UEP"
        text += f"\n[subchannel {n}]\nbitrate_kbps = {rate}\nprotection = {'uep' if long else 'eep-a'}\nlevel = {level}\n"
        settings += f"input.{n} = file:{'layer2' if long else 'dabplus'}_{rate}.{'mp2' if long else 'dabp'}\n"
    for n, (profile, _, _) in enumerate(rows, 1):
        text += (f"\n[service {0x4000 + n:X}]\nlabel = S{n}\nshort_label = S{n}\n"
                 f"component = {n} {'dab' if profile == 'UEP' else 'dab+'}\n")
    (folder / "multiplex.conf").write_text(text, encoding="utf-8")
    (folder / "muxd.conf").write_text(settings, encoding="utf-8")


def mux(bench: Bench) -> None:
    muxd = bench.ctx.program("SYNWAVE-MUX", "synwave-muxd")
    frames = 100_000
    for label, rows in (("4 services", FOUR), ("32 services", THIRTY_TWO)):
        folder = bench.ctx.folder(f"mux{len(rows)}")
        multiplex(bench, folder, rows, frames, "/dev/null", "/dev/null")
        bench.case("Multiplexer", f"ETI of a multiplex, {label}",
                   lambda: bench.side("synwave-muxd", [muxd, "--config", folder / "muxd.conf"], frames * 0.024, cwd=folder),
                   {"ODR-DabMux": lambda: bench.side("ODR-DabMux", ["odr-dabmux", folder / "odr.mux"], frames * 0.024,
                                                     cwd=folder)})


def eti_of(bench: Bench, name: str, rows: list, frames: int) -> Path:
    """An ETI file from synwave-muxd, the input of the modulator and the analyzer."""
    folder = bench.ctx.folder(name)
    multiplex(bench, folder, rows, frames, "out.eti", "/dev/null")
    (folder / "muxd.conf").write_text((folder / "muxd.conf").read_text() + "file_max_mb = 4000\n", encoding="utf-8")
    eti = folder / "out.eti"
    eti.unlink(missing_ok=True)
    community.run([bench.ctx.program("SYNWAVE-MUX", "synwave-muxd"), "--config", folder / "muxd.conf"], cwd=folder)
    if eti.stat().st_size != frames * 6144:
        raise RuntimeError(f"{eti} holds {eti.stat().st_size // 6144} frames, not {frames}")
    return eti


# ---------------------------------------------------------------------------------------------------------------------
# Modulator

def modulator(bench: Bench) -> None:
    frames = 2500
    eti = eti_of(bench, "modulator", FOUR, frames)
    dabmod = bench.ctx.program("SYNWAVE-RF", "synwave-dabmod")
    for label, fir in (("without FIR filter", 0), ("with FIR filter", 1)):
        settings = eti.parent / f"odr{fir}.ini"
        config = configparser.ConfigParser()
        config.read_dict({"log": {"syslog": "0"}, "input": {"transport": "file", "source": str(eti), "loop": "0"},
                          "modulator": {"mode": "1", "gainmode": "var", "rate": "2048000"}, "firfilter": {"enabled": str(fir)},
                          "tii": {"enable": "0"}, "output": {"output": "file"},
                          "fileoutput": {"filename": "/dev/null", "format": "complexf"}})
        with settings.open("w", encoding="ascii") as out:
            config.write(out)
        ours = [dabmod, eti, "/dev/null", "--format", "cf32", "--no-report", "--fir" if fir else "--no-fir"]
        bench.case("Modulator", f"ETI to I/Q at 2.048 MS/s, {label}",
                   lambda: bench.side("synwave-dabmod", ours, frames * 0.024),
                   {"ODR-DabMod": lambda: bench.side("ODR-DabMod", ["odr-dabmod", settings], frames * 0.024)},
                   "each with its own default filter" if fir else "")


# ---------------------------------------------------------------------------------------------------------------------
# Audio encoder and programme data

ENCODER_CASES = (
    ("DAB+ AAC LC 128 kbit/s", "aac", 128, "", ["--aaclc"]),
    ("DAB+ HE-AAC 64 kbit/s", "aac", 64, "sbr = on\n", ["--sbr"]),
    ("DAB+ HE-AAC v2 32 kbit/s", "aac", 32, "sbr = on\nps = on\n", ["--ps"]),
    ("DAB Layer II 128 kbit/s", "mp2", 128, "", ["--dab"]),
)
#: One minute: ODR-AudioEnc does not go as fast as it can with a file, so a longer signal only makes the run longer.
ENCODER_FRAMES = 2_500


def material(folder: Path) -> None:
    """A signal of 12 s with tones and noise, different on each side; and the same one repeated to the length the encoders work through."""
    import numpy as np
    rate = 48000
    t = np.arange(rate * 12) / rate
    noise = np.random.default_rng(1).uniform(-0.05, 0.05, (len(t), 2))
    left = 0.3 * np.sin(2 * np.pi * (200 * t + 150 * t * t))
    right = 0.25 * np.sin(2 * np.pi * (3000 * t - 80 * t * t))
    sound = np.round((np.stack([left, right], 1) + noise) * 32767).astype("<i2").tobytes()
    for name, times in (("loop.wav", 1), ("long.wav", int(ENCODER_FRAMES * 0.024 / 12))):
        with wave.open(str(folder / name), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(rate)
            for _ in range(times):
                out.writeframes(sound)


def encoder_settings(folder: Path, name: str, source: str, bitrate: int, extra: str, pad: bool) -> Path:
    path = folder / f"{name}.conf"
    path.write_text(f"source = {source}\nbitrate_kbps = {bitrate}\nsubchannel_id = 1\ndab_input = file:loop.wav\n"
                    f"superframe_file = {name}.out\npace = fast\nmax_frames = {ENCODER_FRAMES}\nsilence_after_s = 0\n"
                    + extra + ("pad_file = pad.conf\nslides_dir = slides\n" if pad else ""), encoding="utf-8")
    return path


def written(folder: Path, name: str, bitrate: int, take):
    """Runs `take`, then holds the output to its size: a program that stopped early must not look fast."""
    out = folder / name
    out.unlink(missing_ok=True)
    found = take()
    wanted = ENCODER_FRAMES * 3 * bitrate
    if not out.is_file() or out.stat().st_size < wanted * 0.95:
        raise RuntimeError(f"{name} holds {out.stat().st_size if out.is_file() else 0} bytes of {wanted}")
    return found


def encoder(bench: Bench) -> None:
    folder = bench.ctx.folder("encoder")
    material(folder)
    encoderd = bench.ctx.program("SYNWAVE-ENCODER", "synwave-encoderd")
    seconds = ENCODER_FRAMES * 0.024
    for number, (label, source, bitrate, extra, option) in enumerate(ENCODER_CASES):
        name = f"c{number}"
        settings = encoder_settings(folder, name, source, bitrate, extra, False)
        command = ["odr-audioenc", "-i", folder / "long.wav", "-b", str(bitrate), *option, "-o", folder / f"{name}.odr"]
        bench.case("Audio encoder", label,
                   lambda: written(folder, f"{name}.out", bitrate, lambda: bench.side(
                       "synwave-encoderd", [encoderd, "--config", settings], seconds, cwd=folder)),
                   {"ODR-AudioEnc": lambda: written(folder, f"{name}.odr", bitrate, lambda: bench.side(
                       "ODR-AudioEnc", command, seconds, cwd=folder))})


def programme_data(bench: Bench) -> None:
    """The encoder with a dynamic label and a slide: synwave-encoderd holds them itself, ODR needs ODR-PadEnc beside."""
    community.imports(bench.ctx.repo("SYNWAVE-TOOLS") / "tools", bench.ctx.repo("SYNWAVE-TOOLS") / "src")
    import chain_check
    folder = bench.ctx.folder("pad")
    material(folder)
    (folder / "slides").mkdir(exist_ok=True)
    (folder / "slides" / "chain.png").write_bytes(chain_check.picture())
    (folder / "pad.conf").write_text(f"xpad = variable\ncharset = utf8\ntext = {chain_check.LABEL}\n", encoding="utf-8")
    (folder / "dls.txt").write_text(chain_check.LABEL + "\n", encoding="utf-8")
    encoderd = bench.ctx.program("SYNWAVE-ENCODER", "synwave-encoderd")
    seconds = ENCODER_FRAMES * 0.024
    with_pad = encoder_settings(folder, "withpad", "aac", 128, "", True)
    plain = encoder_settings(folder, "plain", "aac", 128, "", False)
    script = folder / "odr.sh"
    script.write_text("#!/bin/bash\n"
                      "odr-padenc -o synwavebench -t dls.txt -d slides > padenc.log 2>&1 &\n"
                      "pad=$!\n"
                      "sleep 0.2\n"
                      "odr-audioenc -i long.wav -b 128 --aaclc -P synwavebench -p 58 -o odr.out 2> audioenc.log\n"
                      "code=$?\n"
                      "kill $pad; wait $pad\n"
                      "exit $code\n", encoding="utf-8", newline="\n")

    def theirs() -> dict:
        found = written(folder, "odr.out", 128, lambda: bench.side("ODR-AudioEnc + ODR-PadEnc", ["bash", script], seconds,
                                                                   cwd=folder))
        own = found["processes"].get("odr-padenc")
        if not own or (folder / "odr.out").read_bytes() == (folder / "plain.odr").read_bytes():
            raise RuntimeError("ODR-PadEnc gave no programme data: " + (folder / "padenc.log").read_text(errors="replace")[-600:]
                               + (folder / "audioenc.log").read_text(errors="replace")[-600:])
        return found

    written(folder, "plain.odr", 128, lambda: community.run(
        ["odr-audioenc", "-i", "long.wav", "-b", "128", "--aaclc", "-o", "plain.odr"], cwd=folder))

    def ours() -> dict:
        found = written(folder, "withpad.out", 128, lambda: bench.side(
            "synwave-encoderd with PAD", [encoderd, "--config", with_pad], seconds, cwd=folder))
        written(folder, "plain.out", 128, lambda: community.run([encoderd, "--config", plain], cwd=folder))
        if (folder / "withpad.out").read_bytes() == (folder / "plain.out").read_bytes():
            raise RuntimeError("the encoder gave no programme data")
        return found

    bench.case("Programme data", "AAC LC 128 kbit/s with dynamic label and slideshow", ours,
               {"ODR-AudioEnc + ODR-PadEnc": theirs}, "two processes against one; the slide is small and sent as it is")


# ---------------------------------------------------------------------------------------------------------------------
# Analyzer and receiver

def analyzer(bench: Bench) -> None:
    frames = 12_500
    eti = eti_of(bench, "analyzer", THIRTY_TWO, frames)
    env = bench.python("SYNWAVE-TOOLS")
    bench.case("Stream analyzer", "Read five minutes of ETI with 32 services",
               lambda: bench.side("synwave inspector (Python)", [sys.executable, "-m", "synwave_tools.inspector", eti],
                                  frames * 0.024, codes=(0, 1), env=env),
               {"etisnoop": lambda: bench.side("etisnoop", ["etisnoop", "-i", eti], frames * 0.024)},
               "the two print different reports, both thrown away")


def native_receiver(bench: Bench) -> str:
    """synwave-rx of SYNWAVE-TOOLS, the receiver that is meant to run unattended; it has its own CMake project."""
    build = bench.ctx.build / "SYNWAVE-TOOLS"
    community.run(["cmake", "-S", bench.ctx.repo("SYNWAVE-TOOLS") / "src" / "native", "-B", build,
                   "-DCMAKE_BUILD_TYPE=Release"])
    community.run(["cmake", "--build", build, "--parallel", "4"], timeout=1200)
    return str(build / "synwave-rx")


def receiver(bench: Bench) -> None:
    folder = bench.ctx.folder("receiver")
    tools = bench.ctx.repo("SYNWAVE-TOOLS")
    community.imports(tools / "tools", tools / "src")
    import receiver_check
    receiver_check.FRAMES, receiver_check.SECONDS = 2500, 62
    seconds = receiver_check.FRAMES * 0.024
    receiver_check.build(folder, bench.ctx.program("SYNWAVE-ENCODER", "synwave-encoderd"),
                         bench.ctx.program("SYNWAVE-MUX", "synwave-muxd"), "/usr/local/bin/odr-audioenc")
    program = native_receiver(bench)
    for sid, (_, name, _) in receiver_check.SLOTS.items():
        ours = [program, folder / "out.eti", "--service", sid, "--pcm", "/dev/null"]
        theirs = ["dablin", "-f", "eti", "-s", f"0x{sid}", "-p", folder / "out.eti"]
        bench.case("Software receiver", f"Sound of one {name} service from ETI",
                   lambda: bench.side("synwave-rx", ours, seconds, codes=(0, 1)),
                   {"dablin": lambda: bench.side("dablin", theirs, seconds, repeat=1, timeout=300)},
                   "dablin keeps to real time, the receiver goes as fast as it can")


# ---------------------------------------------------------------------------------------------------------------------
# Demodulator

def word_size_flags(machine: str, long_bits: int) -> list[str]:
    """What the Viterbi decoder of dab2eti needs to be compiled with on this processor, or nothing.

    As written it takes `unsigned long` to be 64 bits wide on x86-64 and Alpha only, and 32 elsewhere. On a 64-bit ARM it
    then stores 64 decisions in a word and reads them back as if it held 32, and no frame comes out. Defining the Alpha
    macro for that one file gives it the right width; no line of the program is changed.
    """
    return ["-D__alpha__"] if long_bits == 64 and machine in ("aarch64", "arm64") else []


def rebuild_dab2eti(others: Path) -> str:
    """dab2eti, built again where its decoder would be wrong. Returns what to say of it in the results."""
    flags = word_size_flags(platform.machine(), struct.calcsize("l") * 8)
    if not flags:
        return ""
    source = others / "dabtools" / "src"
    usb = community.run(["pkg-config", "--cflags", "librtlsdr"]).stdout.decode().split()
    (source / "dab2eti").unlink(missing_ok=True)
    community.run(["gcc", "-O3", "-W", "-Wall", "-g", *usb, *flags, "-c", "viterbi.c", "-o", "viterbi.o"], cwd=source)
    community.run(["make", "-s", "dab2eti"], cwd=source)
    return ". dab2eti: its Viterbi decoder is compiled for the 64-bit words of this processor, which its source gives to x86-64 only"


def demodulator(bench: Bench) -> None:
    import numpy as np
    frames = 2500
    analyzer_repo = bench.ctx.repo("SYNWAVE-RF-ANALYZER")
    community.imports(analyzer_repo / "tests" / "chain")
    import compare_eti
    import impair
    eti = eti_of(bench, "demodulator", FOUR, frames)
    folder = eti.parent
    community.run([bench.ctx.program("SYNWAVE-RF", "synwave-dabmod"), eti, folder / "clean.cf32", "--no-report"])
    recording = folder / "clean.cu8"
    impair.write(str(recording), np.fromfile(folder / "clean.cf32", dtype=np.complex64))
    (folder / "clean.cf32").unlink()
    seconds = recording.stat().st_size / 2 / 2_048_000
    original = compare_eti.frames_of(str(eti))
    good: dict[str, str] = {}

    def judged(program: str, command: list, **options) -> dict:
        out = folder / f"{program}.eti"
        out.unlink(missing_ok=True)
        if options.get("stdout"):
            options["stdout"] = out
        found = bench.side(program, command, seconds, timeout=300, **options)
        right = compare_eti.compare(original, compare_eti.frames_of(str(out)))["data_right"] if out.is_file() else 0
        good[program] = f"{program} {right}"
        if right < frames / 2:
            raise RuntimeError(f"{program}: only {right} of {frames} frames came out right: {found['processes']}")
        return found

    others = folder / "others"
    built = subprocess.run(["bash", str(analyzer_repo / "tests" / "chain" / "build_others.sh"), str(others)],
                           capture_output=True, timeout=1800, check=False)
    if built.returncode:
        print((built.stdout + built.stderr).decode(errors="replace")[-3000:])
    try:
        word_size = rebuild_dab2eti(others)
    except Exception:  # the case then says that dab2eti gives no frames
        traceback.print_exc()
        word_size = ""
    ours = bench.ctx.program("SYNWAVE-RF-ANALYZER", "synwave-iq2eti")
    theirs = {
        "dab2eti": lambda: judged("dab2eti", [others / "dab2eti_file.sh", recording], repeat=1, stdout=True),
        "eti-cmdline": lambda: judged("eti-cmdline", [others / "eti-build" / "eti-cmdline-rawfiles", "-F", recording, "-O",
                                                      folder / "eti-cmdline.eti"], repeat=1, codes=tuple(range(256))),
    }
    bench.case("Demodulator", "I/Q recording to ETI, clean signal",
               lambda: judged("synwave-iq2eti", [ours, recording, folder / "synwave-iq2eti.eti"]), theirs,
               "the other two are made for a tuner: they keep to real time and need seconds to lock" + word_size)
    bench.rows[-1]["note"] += ". Right frames of " + str(frames) + ": " + ", ".join(good.values())


SECTIONS = {"mux": mux, "modulator": modulator, "encoder": encoder, "pad": programme_data, "analyzer": analyzer,
            "receiver": receiver, "demodulator": demodulator}


def machine() -> dict:
    model = ""
    for line in subprocess.run(["lscpu"], capture_output=True, text=True, check=False).stdout.splitlines():
        if line.startswith("Model name:"):
            model = line.split(":", 1)[1].strip()
    return {"arch": platform.machine(), "cpu": model, "processors": os.cpu_count()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", help="comma separated sections")
    parser.add_argument("--repeat", type=int, default=3)
    options = parser.parse_args()
    bench = Bench(options.work.resolve(), options.repeat)
    bench.ctx.work.mkdir(parents=True, exist_ok=True)
    names = options.only.split(",") if options.only else list(SECTIONS)
    for name in names:
        print(f"== {name}", flush=True)
        try:
            SECTIONS[name](bench)
        except Exception as error:  # one section that cannot run must not hide the figures of the others
            traceback.print_exc()
            bench.failed.append(f"{name}: {str(error)[-300:]}")
            bench.broken = True
        write(bench, names, options.out)  # kept after each section: a run cut short still leaves its figures
    for failure in bench.failed:
        print("RESOURCE_BENCH=FAIL", failure)
    if not bench.failed:
        print("RESOURCE_BENCH=DONE")
    return 1 if bench.broken else 0


def write(bench: Bench, names: list[str], out: Path) -> None:
    versions = bench.ctx.work / "tools" / "versions.txt"
    result = {"simulated": True, "machine": machine(), "synwave": PINS,
              "community": versions.read_text(encoding="utf-8").split("\n")[:-1] if versions.is_file() else [],
              "sections": names, "failed": bench.failed, "rows": bench.rows}
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
