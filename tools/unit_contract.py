#!/usr/bin/env python3
# =============================================================================
# SYNWAVE - tools/unit_contract.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Contract test of the simulated unit (8 FM and 4 DAB) with a report a person can read.

    python tools/unit_contract.py [--server DIR] [--seed n] [--minutes n] [--report FILE]

It runs every scenario of the unit and a long accelerated run, holds what the unit shows to the schemas of the contracts,
and, with `--server` (a built SYNWAVE-SERVER), writes the same outputs to a running server and compares its real routes
with those of the simulator. Exit 1 when something does not hold. Everything is simulated: nothing transmits and no
figure comes from hardware.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from synwave_sim import unit, unit_soak, unit_views  # noqa: E402

CONTRACTS = ROOT / "tests" / "contracts"
SCHEMAS = ("alarm", "telemetry", "fm-telemetry", "dab-telemetry")
KNOWN = {"$schema", "title", "description", "type", "required", "properties", "additionalProperties", "items", "enum",
         "const", "minLength", "minimum", "maximum", "minItems", "maxItems", "format", "if", "then"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def _is(value: object, kind: str) -> bool:
    if kind == "null":
        return value is None
    if kind in ("integer", "number"):
        return isinstance(value, int if kind == "integer" else (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[kind])


def errors(value: object, schema: dict, where: str = "$") -> list[str]:
    """The keywords the schemas of these contracts use; any other one is an error, so no rule is skipped in silence."""
    unknown = set(schema) - KNOWN
    if unknown:
        return [f"{where}: keywords this check does not know: {sorted(unknown)}"]
    kinds = schema.get("type")
    if kinds is not None and not any(_is(value, kind) for kind in ([kinds] if isinstance(kinds, str) else kinds)):
        return [f"{where}: wrong type"]
    found = []
    if "const" in schema and value != schema["const"]:
        found.append(f"{where}: not the constant")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where}: {value!r} is not allowed")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            found.append(f"{where}: too short")
        if schema.get("format") == "date-time" and datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None:
            found.append(f"{where}: no time zone")
    if _is(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            found.append(f"{where}: below the minimum")
        if "maximum" in schema and value > schema["maximum"]:
            found.append(f"{where}: above the maximum")
    if isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            found.append(f"{where}: {len(value)} items")
        for index, item in enumerate(value):
            found += errors(item, schema.get("items", {}), f"{where}[{index}]")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        found += [f"{where}: {key} is missing" for key in schema.get("required", []) if key not in value]
        for key, item in value.items():
            if key in properties:
                found += errors(item, properties[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{where}: unknown field {key}")
    if "if" in schema and not errors(value, schema["if"], where):
        found += errors(value, schema.get("then", {}), where)
    return found


def load_schemas(server: Path | None = None) -> dict[str, dict]:
    """Those of the server when there is one (it carries the current copies of SYNWAVE-CORE), else the copies here."""
    folder = server / "schemas" if server else CONTRACTS
    found = {name: json.loads((folder / f"{name}.schema.json").read_text(encoding="utf-8")) for name in SCHEMAS}
    found["outputs"] = json.loads((CONTRACTS / "outputs.schema.json").read_text(encoding="utf-8"))
    return found


def check_answers(answers: dict[str, dict], schemas: dict[str, dict]) -> list[str]:
    """`answers` holds the data of the five routes."""
    found = errors(answers["outputs"], schemas["outputs"], "outputs")
    for alarm in answers["alarms"]["alarms"]:
        found += errors(alarm, schemas["alarm"], "alarm")
    ids = [alarm["alarm_id"] for alarm in answers["alarms"]["alarms"]]
    if len(ids) != len(set(ids)):
        found.append("alarm: two alarms share an alarm_id")
    for reading in answers["telemetry"]["readings"]:
        found += errors(reading, schemas["telemetry"], f"telemetry {reading['metric_id']}")
    for band in ("fm", "dab"):
        for snapshot in answers[f"telemetry/{band}"]["channels"]:
            found += errors(snapshot, schemas[f"{band}-telemetry"], f"telemetry/{band}")
    return found


def answers_of(station: unit.Unit) -> dict[str, dict]:
    return {"outputs": unit_views.outputs(station), "alarms": unit_views.alarms(station),
            "telemetry": unit_views.telemetry(station), "telemetry/fm": unit_views.telemetry_fm(station),
            "telemetry/dab": unit_views.telemetry_dab(station)}


def check_scenarios(seed: int, schemas: dict[str, dict]) -> tuple[list[dict], list[str]]:
    rows, found = [], []
    for name, description in unit.SCENARIOS.items():
        raised: Counter = Counter()
        broken: list[str] = []

        def look(step: int, station: unit.Unit, events: list, name: str = name) -> None:
            raised.update(f"{e['output']} {e['payload']['code']}" for e in events if e["event_type"] == "FAULT_RAISED")
            if step % 10 == 0 or step == unit.STEPS:
                broken.extend(f"{name} step {step}: {text}" for text in check_answers(answers_of(station), schemas))

        result = unit.run(name, seed, after_step=look)
        found += result.violations + broken
        rows.append({"scenario": name, "description": description, "on_air_at_the_end": len(result.unit.radiating()),
                     "alarms_raised": sorted(raised), "safety": len(result.violations), "contract": len(broken)})
    return rows, found


def check_independence(seed: int) -> list[str]:
    """A fault of one output changes nothing in the eleven others, whichever it is."""
    nominal = unit.run("nominal", seed)
    faults = unit.orders("one_fault_each", seed)
    found = []
    for faulted in unit.OUTPUTS:
        plan = unit.orders("nominal", seed)
        plan[faulted] = faults[faulted]
        result = unit.run("nominal", seed, plan=plan)
        found += [f"independence: the fault of {faulted} changed {other}" for other in unit.OUTPUTS
                  if other != faulted and result.traces[other] != nominal.traces[other]]
    return found


def check_switched_off(seed: int, schemas: dict[str, dict]) -> list[str]:
    result = unit.run("nominal", seed)
    for name in ("fm-2", "dab-3"):
        result.unit.switch(name, False)
    result.unit.tick()
    found = check_answers(answers_of(result.unit), schemas)
    outputs = unit_views.outputs(result.unit)
    if outputs["fm"][1]["on_air"] is not None or outputs["dab"][2]["frequency_hz"] is not None:
        found.append("outputs: an output switched off still says something of its signal")
    if len(result.unit.radiating()) != len(unit.OUTPUTS) - 2:
        found.append("outputs: switching two outputs off did not leave ten on air")
    return found


def long_run(seed: int, steps: int, schemas: dict[str, dict]) -> tuple[unit_soak.Soak, list[str]]:
    broken: list[str] = []
    every = max(1, steps // 60)

    def look(step: int, station: unit.Unit) -> None:
        if step % every == 0:
            broken.extend(f"long run step {step}: {text}" for text in check_answers(answers_of(station), schemas))

    result = unit_soak.soak(seed, steps, after_step=look)
    return result, broken


# --- against a running server -----------------------------------------------------------------------------------------

def _shape(value: object) -> str:
    return "null" if value is None else "number" if _is(value, "number") else type(value).__name__


def _channel_keys(telemetry: dict) -> set[tuple[str, str]]:
    return {(d["metric_id"], d["instance"]) for d in telemetry["readings"]
            if d["metric_id"].startswith(("fm.", "dab.", "frequency.")) and "instance" in d}


def _outputs_block(server: Path) -> list[list[str]]:
    """The `required` lists of the schema `Outputs` of the server's own description of its API."""
    text = (server / "schemas" / "synwave-server.yaml").read_text(encoding="utf-8")
    block = re.search(r"^    Outputs:\n((?:      .*\n|\s*\n)+)", text, re.MULTILINE)
    if block is None:
        return []
    found = [sorted(x.strip() for x in one.split(",")) for one in re.findall(r"required: \[([^\]]*)\]", block.group(1))]
    return found[:3]  # the outputs, one FM output and one DAB output


def check_server(server: Path, seed: int, schemas: dict[str, dict]) -> tuple[list[str], list[str]]:
    """What was compared, and what differs."""
    import test_server_acceptance as acceptance

    acceptance.SERVER_DIR = str(server)
    compared, found = [], []
    mine = schemas["outputs"]["properties"]
    ours = [sorted(schemas["outputs"]["required"]), sorted(mine["fm"]["items"]["required"]),
            sorted(mine["dab"]["items"]["required"])]
    if _outputs_block(server) != ours:
        found.append(f"server: the schema Outputs of its API has other required fields: {_outputs_block(server)}")
    compared.append("required fields of the schema Outputs in synwave-server.yaml")

    result = unit.run("nominal", seed)
    station = result.unit
    with tempfile.TemporaryDirectory() as folder:
        process = acceptance.Server(Path(folder))
        try:
            process.start()

            def get(path: str) -> dict:
                status, answer = process.call("GET", f"/api/v1/{path}")
                if status != 200:
                    raise AssertionError(f"GET /api/v1/{path} answered {status}")
                return answer["data"]

            off = unit.run("nominal", seed).unit
            for name in unit.OUTPUTS:
                off.switch(name, False)
            found += _compare_outputs(get("outputs"), unit_views.outputs(off), schemas, "as shipped", on=False)
            compared.append("GET /api/v1/outputs with every output off (factory settings)")

            changes: dict[str, object] = {}
            for band, count in unit.BANDS.items():
                for number in range(1, count + 1):
                    own = station.outputs[f"{band}-{number}"].config[band]
                    changes[f"{band}.{number}.enabled"] = True
                    if band == "fm":
                        changes[f"fm.{number}.frequency_hz"] = round(own["frequency_mhz"] * 1e6)
                    else:
                        changes[f"dab.{number}.block"] = own["block"]
            command = {"command_id": str(uuid.uuid4()), "actor": "bench", "action": "settings.write", "target": "settings",
                       "timestamp_utc": datetime.now().astimezone().isoformat(),
                       "parameters": {"base_generation": get("settings")["generation"], "changes": changes, "confirm": True}}
            status, answer = process.call("POST", "/api/v1/settings", command, token=process.engineer)
            if status != 200:
                return compared, found + [f"server: the settings of the twelve outputs were refused: {answer.get('error')}"]
            compared.append("POST /api/v1/settings switching the twelve outputs on, each with its frequency or block")

            # A carrier can only be shown once the settings that need the RF off are written.
            process.settings = {"SYNWAVE_SIM_CARRIER": "1"}
            process.restart()
            time.sleep(0.5)
            real = {name: get(name) for name in ("outputs", "alarms", "telemetry", "telemetry/fm", "telemetry/dab")}
            found += [f"server answer: {text}" for text in check_answers(real, schemas)]
            compared.append("the five routes of the server against the same schemas as the simulator")
            found += _compare_outputs(real["outputs"], unit_views.outputs(station), schemas, "all on", on=True)
            compared.append("GET /api/v1/outputs with the twelve on: channels, frequencies, blocks, types")

            simulated = answers_of(station)
            theirs, ours_keys = _channel_keys(real["telemetry"]), _channel_keys(simulated["telemetry"])
            if theirs != ours_keys:
                found.append(f"telemetry: only the server has {sorted(theirs - ours_keys)}; "
                             f"only the simulator has {sorted(ours_keys - theirs)}")
            compared.append(f"GET /api/v1/telemetry: {len(theirs)} quantities of a channel (metric_id, instance)")
            for band in ("fm", "dab"):
                first, second = real[f"telemetry/{band}"]["channels"], simulated[f"telemetry/{band}"]["channels"]
                if [s["channel"] for s in first] != [s["channel"] for s in second]:
                    found.append(f"telemetry/{band}: the channels differ")
                elif any(set(a) != set(b) for a, b in zip(first, second)):
                    found.append(f"telemetry/{band}: the fields of a snapshot differ")
                compared.append(f"GET /api/v1/telemetry/{band}: channels and fields")

            fault = {"command_id": str(uuid.uuid4()), "actor": "bench", "action": "sim.fault", "target": "simulator",
                     "timestamp_utc": datetime.now().astimezone().isoformat(),
                     "parameters": {"fault": "critical_fault", "active": True}}
            process.settings = {"SYNWAVE_SIMULATOR_CONTROL": "1"}
            process.restart()
            status, answer = process.call("POST", "/api/v1/sim/faults", fault, token=process.engineer)
            if status != 200:
                return compared, found + [f"server: the simulated fault was refused: {answer.get('error')}"]
            deadline = time.monotonic() + 10
            while not get("alarms")["alarms"] and time.monotonic() < deadline:
                time.sleep(0.1)
            alarms = get("alarms")["alarms"]
            if "SIM_CRITICAL_FAULT" not in {a["code"] for a in alarms}:
                found.append("alarms: the server did not raise SIM_CRITICAL_FAULT as the simulator does")
            for alarm in alarms:
                found += errors(alarm, schemas["alarm"], "server alarm")
            compared.append("GET /api/v1/alarms after a simulated critical fault")
        finally:
            process.stop()
    return compared, found


def _compare_outputs(real: dict, simulated: dict, schemas: dict, label: str, *, on: bool) -> list[str]:
    found = [f"outputs {label}: {text}" for text in errors(real, schemas["outputs"], "server")]
    for band in unit.BANDS:
        if len(real[band]) != len(simulated[band]):
            found.append(f"outputs {label}: {band} counts differ")
            continue
        for first, second in zip(real[band], simulated[band]):
            where = f"outputs {label} {band}-{second['channel']}"
            if set(first) != set(second):
                found.append(f"{where}: fields differ")
                continue
            same = ["channel", "enabled"] + (["on_air"] if on else [])
            same += ["frequency_hz"] if on else []
            same += ["block"] if on and band == "dab" else []
            found += [f"{where}: {key} is {first[key]!r} on the server and {second[key]!r} here"
                      for key in same if first[key] != second[key]]
            # name follows the RDS setting and chain the chain service, which the simulator does not imitate.
            free = {"name", "chain", "block", "frequency_hz"}
            found += [f"{where}: {key} is {_shape(first[key])} on the server and {_shape(second[key])} here"
                      for key in set(first) - free if _shape(first[key]) != _shape(second[key])]
    return found


# --- the report -------------------------------------------------------------------------------------------------------

def _table(rows: list[list[object]]) -> list[str]:
    head, *body = rows
    return ["| " + " | ".join(map(str, head)) + " |", "|---" * len(head) + "|",
            *("| " + " | ".join(map(str, row)) + " |" for row in body)]


def render(seed: int, scenarios: list[dict], result: unit_soak.Soak, compared: list[str] | None, failures: list[str]) -> str:
    """The same seed and length give the same report."""
    seconds = result.steps * result.period_ms / 1000
    out = ["# Simulated unit: contract report", "",
           "**Simulation only.** Eight FM and four DAB outputs made by software; nothing transmits and nothing has run on "
           "hardware. No figure here says anything about a real unit.", "",
           f"Seed {seed}. Result: **{'FAIL' if failures else 'PASS'}** ({len(failures)} problems).", "",
           "## Scenarios", ""]
    out += _table([["Scenario", "What happens", "On air at the end", "Alarms raised", "Safety", "Contract"],
                   *([row["scenario"], row["description"], f"{row['on_air_at_the_end']} of 12", len(row["alarms_raised"]),
                      row["safety"], row["contract"]] for row in scenarios)])
    out += ["", "## Long accelerated run", "",
            f"{result.steps} steps of {result.period_ms} ms, that is {seconds / 3600:.2f} h of simulated time. Every output "
            "has its own fault episodes and a simulated person puts it back on air once the cause is gone.", ""]
    rows = [["Output", "Episodes", "Alarms raised", "On air", "Longest outage", "Back on air", "Orders refused",
             "At the end", "Trace"]]
    for name, record in result.records.items():
        rows.append([name, len(record.episodes),
                     ", ".join(f"{code} {count}" for code, count in sorted(record.alarms.items())) or "none",
                     f"{100 * record.on_air_steps / result.steps:.1f} %",
                     f"{record.longest_outage * result.period_ms / 1000:.0f} s", record.returns,
                     sum(record.refused.values()), record.state, f"`{record.digest}`"])
    out += _table(rows)
    out += ["", "Faults injected in the long run: " + ", ".join(
        f"`{fault}` {count}" for fault, count in sorted(Counter(
            e.fault for record in result.records.values() for e in record.episodes).items())) + "."]
    out += ["", "## Against SYNWAVE-SERVER", ""]
    if compared is None:
        out += ["Not run: no built server was given (`--server`)."]
    else:
        out += [f"- {line}" for line in compared]
        out += ["", "Not compared: the server has one pretend equipment, so it has no fault of one output to set beside those "
                "of the simulator; `name` and `chain` of an output follow settings and services the simulator does not imitate."]
    out += ["", "## Problems", ""]
    out += [f"- {line}" for line in failures[:100]] or ["None."]
    if len(failures) > 100:
        out += [f"- and {len(failures) - 100} more"]
    return "\n".join(out) + "\n"


def check(seed: int = 1, steps: int = 36_000, server: Path | None = None) -> tuple[str, list[str]]:
    """The report and the problems."""
    schemas = load_schemas(server)
    scenarios, failures = check_scenarios(seed, schemas)
    failures += check_independence(seed) + check_switched_off(seed, schemas)
    result, broken = long_run(seed, steps, schemas)
    failures += result.violations + broken
    compared = None
    if server is not None:
        compared, differs = check_server(server, seed, schemas)
        failures += differs
    return render(seed, scenarios, result, compared, failures), failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contract test of the simulated unit. Simulation only.")
    parser.add_argument("--server", type=Path, help="folder of a built SYNWAVE-SERVER (npm ci && npm run build)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--minutes", type=int, default=60, help="simulated time of the long run (2 to 1440)")
    parser.add_argument("--report", type=Path, help="write the report here instead of printing it")
    args = parser.parse_args(argv)
    if not 2 <= args.minutes <= 1440:
        parser.error("--minutes goes from 2 to 1440")
    period = unit.Unit().outputs[unit.OUTPUTS[0]].period_ms
    report, failures = check(args.seed, args.minutes * 60_000 // period, args.server.resolve() if args.server else None)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8", newline="\n")
    else:
        print(report, end="")
    for line in failures[:20]:
        print(line, file=sys.stderr)
    print(f"UNIT_CONTRACT={'FAIL' if failures else 'PASS'} seed={args.seed} problems={len(failures)}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
