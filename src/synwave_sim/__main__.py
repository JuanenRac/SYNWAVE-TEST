# =============================================================================
# SYNWAVE - src/synwave_sim/__main__.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""python -m synwave_sim [seed]: prints ten simulated readings, one JSON object per line.

python -m synwave_sim bench [scenario] [seed]: runs a simulated-transmitter scenario and prints its events and readings,
one JSON object per line; without a scenario it lists them. Nothing transmits: these are numbers.

python -m synwave_sim sweep [seeds]: runs every scenario and as many made-up ones with that many seeds (20 by default)
and prints the broken safety rules; exit 1 when there is one.

python -m synwave_sim equipment [scenario|sweep] [seed|seeds]: the same for the whole simulated equipment.

python -m synwave_sim serve <security file> [port] [mqtt host:port]: the simulated equipment behind the HTTP and MQTT
contracts of the server, on this computer, until interrupted.
"""
import json
import sys

from synwave_sim import bench, equipment_scenarios, facade
from synwave_sim.amplifier import simulate


def _number(text: str, most: int) -> int | None:
    return int(text) if text.isascii() and text.isdigit() and 1 <= int(text) <= most else None


def _equipment(argv: list[str]) -> int:
    scenarios = equipment_scenarios.SCENARIOS
    if not argv:
        for name, scenario in scenarios.items():
            print(json.dumps({"scenario": name, "steps": scenario.steps, "description": scenario.description}))
        return 0
    number = _number(argv[1], 10_000 if argv[0] == "sweep" else 10**9) if len(argv) == 2 else 0
    if len(argv) > 2 or number is None or (argv[0] != "sweep" and argv[0] not in scenarios):
        print("usage: equipment [scenario [seed] | sweep [seeds from 1 to 10000]]", file=sys.stderr)
        return 2
    if argv[0] == "sweep":
        violations = equipment_scenarios.sweep(number or 5)
        print(json.dumps({"seeds": number or 5, "violations": len(violations), "simulated": True}))
    else:
        result = equipment_scenarios.run(argv[0], number or 1)
        violations = result.violations
        for event in result.equipment.events:
            print(json.dumps({"event": event}))
        alarms = [alarm for alarm in result.equipment.alarms.values() if alarm["active"]]
        print(json.dumps({"state": result.equipment.state, "radiating": result.equipment.radiating(), "alarms": alarms}))
    for text in violations:
        print(text, file=sys.stderr)
    return 1 if violations else 0


def _serve(argv: list[str]) -> int:
    port = _number(argv[1], 65535) if len(argv) > 1 else 8471
    host, _, mqtt_port = argv[2].rpartition(":") if len(argv) > 2 else ("", "", "")
    if not 1 <= len(argv) <= 3 or port is None or (len(argv) > 2 and (not host or _number(mqtt_port, 65535) is None)):
        print("usage: serve <security file> [port] [mqtt host:port]", file=sys.stderr)
        return 2
    try:
        facade.serve(argv[0], port, (host, int(mqtt_port)) if host else None)
    except (OSError, ValueError) as error:
        print(f"cannot start: {error}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "equipment":
        return _equipment(argv[1:])
    if argv and argv[0] == "serve":
        return _serve(argv[1:])
    if argv and argv[0] == "sweep":
        if len(argv) > 2 or (len(argv) == 2 and not (argv[1].isascii() and argv[1].isdigit() and 1 <= int(argv[1]) <= 10_000)):
            print("usage: sweep [seeds from 1 to 10000]", file=sys.stderr)
            return 2
        seeds = int(argv[1]) if len(argv) == 2 else 20
        found = bench.sweep(seeds)
        for text in found:
            print(text, file=sys.stderr)
        print(json.dumps({"seeds": seeds, "violations": len(found), "simulated": True}))
        return 1 if found else 0
    if argv and argv[0] == "bench":
        if len(argv) == 1:
            for name, scenario in bench.SCENARIOS.items():
                print(json.dumps({"scenario": name, "steps": scenario.steps, "description": scenario.description}))
            return 0
        if argv[1] not in bench.SCENARIOS:
            print(f"unknown scenario {argv[1]!r}; run 'bench' alone to list them", file=sys.stderr)
            return 2
        report = bench.run(argv[1], int(argv[2]) if len(argv) > 2 else 1)
        for event in report.to_dict()["events"]:
            print(json.dumps({"event": event}))
        for reading in report.readings:
            print(json.dumps(reading.to_dict()))
        violations = bench.safety_violations(report)
        for text in violations:
            print(text, file=sys.stderr)
        return 1 if violations else 0
    for reading in simulate(int(argv[0]) if argv else 1, 10, silent_from=8):
        print(json.dumps(reading))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
