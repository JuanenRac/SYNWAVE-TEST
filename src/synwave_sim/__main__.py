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

python -m synwave_sim unit [scenario|sweep|feed] ...: a whole unit of 8 FM and 4 DAB outputs, each with a simulated
equipment of its own; `unit` alone lists its scenarios, `unit <scenario> [seed]` prints the state of the twelve outputs,
`unit sweep [seeds]` checks the safety rules, `unit feed [scenario] [seed] [--steps n]` prints one JSON line per step and
`unit soak [seed] [--steps n]` is a long accelerated run with repeated faults, one JSON line per output.

python -m synwave_sim serve <security file> [port] [mqtt host:port] [--scenario name] [--seed n]: the simulated equipment
behind the HTTP and MQTT contracts of the server, on this computer, until interrupted.

python -m synwave_sim feed [scenario] [seed] [--steps n] [--realtime]: one JSON line per step with the state, the new
events, the telemetry, the active alarms and all readings, so that a program can consume the simulator without any
network. Every line says it is simulated. The default scenario is on_air.
"""
import json
import sys
import time

from synwave_sim import bench, equipment_scenarios, facade, unit, unit_soak
from synwave_sim.amplifier import simulate
from synwave_sim.equipment import Equipment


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


def _option(argv: list[str], name: str) -> tuple[list[str], str | None]:
    """The arguments without `name value`, and the value; an option without a value stays and is refused as usage."""
    if name in argv and argv.index(name) + 1 < len(argv):
        at = argv.index(name)
        return argv[:at] + argv[at + 2:], argv[at + 1]
    return argv, None


def _feed(argv: list[str]) -> int:
    realtime = "--realtime" in argv
    argv, steps_text = _option([a for a in argv if a != "--realtime"], "--steps")
    name = argv[0] if argv else "on_air"
    seed = _number(argv[1], 10**9) if len(argv) > 1 else 1
    scenario = equipment_scenarios.SCENARIOS.get(name)
    steps = _number(steps_text, 1_000_000) if steps_text is not None else (scenario.steps if scenario else 0)
    if len(argv) > 2 or scenario is None or seed is None or steps is None:
        print("usage: feed [scenario] [seed] [--steps n] [--realtime]", file=sys.stderr)
        return 2
    equipment = Equipment(seed=seed, dab=scenario.dab)
    events: list[dict] = []
    equipment.listeners.append(events.append)
    try:
        for step in range(1, steps + 1):
            for at, order, arguments in scenario.orders:
                if at == step:
                    equipment_scenarios.give(equipment, order, arguments)
            equipment.tick()
            print(json.dumps({
                "simulated": True, "scenario": name, "seed": seed, "step": step, "state": equipment.state,
                "events": events, "telemetry": equipment.telemetry(),
                "alarms": [a for a in equipment.alarms.values() if a["active"]],
                "transmitter": equipment.transmitter_view(), "readings": equipment.readings(),
            }), flush=True)
            events.clear()
            if realtime:
                time.sleep(equipment.period_ms / 1000)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    return 0


def _serve(argv: list[str]) -> int:
    argv, scenario = _option(argv, "--scenario")
    argv, seed_text = _option(argv, "--seed")
    seed = None if seed_text is None else _number(seed_text, 10**9)
    if (scenario is not None and scenario not in equipment_scenarios.SCENARIOS) or (seed_text is not None and seed is None):
        print("usage: serve <security file> [port] [mqtt host:port] [--scenario name] [--seed n]", file=sys.stderr)
        return 2
    port = _number(argv[1], 65535) if len(argv) > 1 else 8471
    host, _, mqtt_port = argv[2].rpartition(":") if len(argv) > 2 else ("", "", "")
    if not 1 <= len(argv) <= 3 or port is None or (len(argv) > 2 and (not host or _number(mqtt_port, 65535) is None)):
        print("usage: serve <security file> [port] [mqtt host:port] [--scenario name] [--seed n]", file=sys.stderr)
        return 2
    try:
        facade.serve(argv[0], port, (host, int(mqtt_port)) if host else None, scenario=scenario, seed=seed)
    except (OSError, ValueError) as error:
        print(f"cannot start: {error}", file=sys.stderr)
        return 1
    return 0


def _unit(argv: list[str]) -> int:
    if not argv:
        for name, description in unit.SCENARIOS.items():
            print(json.dumps({"scenario": name, "steps": unit.STEPS, "description": description}))
        return 0
    usage = "usage: unit [scenario [seed] | sweep [seeds from 1 to 1000] | feed [scenario] [seed] [--steps n] | soak [seed] [--steps n]]"
    argv, steps_text = _option(argv, "--steps")
    if argv[0] == "soak":
        seed = _number(argv[1], 10**9) if len(argv) == 2 else 1
        steps = 36_000 if steps_text is None else _number(steps_text, 1_000_000)
        if len(argv) > 2 or seed is None or steps is None or steps < 2 * unit_soak.QUIET:
            print(usage, file=sys.stderr)
            return 2
        long_run = unit_soak.soak(seed, steps)
        for name, record in long_run.records.items():
            print(json.dumps({"simulated": True, "seed": long_run.seed, "steps": steps, "output": name,
                              "episodes": len(record.episodes), "alarms": dict(sorted(record.alarms.items())),
                              "on_air_steps": record.on_air_steps, "longest_outage_steps": record.longest_outage,
                              "returns": record.returns, "state": record.state, "radiating": record.radiating,
                              "trace": record.digest}))
        for text in long_run.violations:
            print(text, file=sys.stderr)
        return 1 if long_run.violations else 0
    feed = argv[0] == "feed"
    argv = (argv[1:] or ["nominal"]) if feed else argv
    sweep = not feed and argv[0] == "sweep"
    number = _number(argv[1], 1000 if sweep else 10**9) if len(argv) == 2 else 0
    steps = unit.STEPS if steps_text is None else _number(steps_text, 1_000_000)
    if len(argv) > 2 or number is None or steps is None or (steps_text is not None and not feed) \
            or (not sweep and argv[0] not in unit.SCENARIOS):
        print(usage, file=sys.stderr)
        return 2
    if sweep:
        violations = unit.sweep(number or 5)
        print(json.dumps({"seeds": number or 5, "violations": len(violations), "simulated": True}))
    else:
        def line(step: int, station: unit.Unit, events: list) -> None:
            print(json.dumps({"simulated": True, "scenario": argv[0], "seed": station.seed, "step": step,
                              "outputs": station.summary(), "events": events}), flush=True)

        result = unit.run(argv[0], number or None, steps=steps, after_step=line if feed else None)
        violations = result.violations
        if not feed:
            for entry in result.unit.summary():
                print(json.dumps({"simulated": True, "seed": result.unit.seed, **entry}))
    for text in violations:
        print(text, file=sys.stderr)
    return 1 if violations else 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "unit":
        try:
            return _unit(argv[1:])
        except (KeyboardInterrupt, BrokenPipeError):
            return 0
    if argv and argv[0] == "equipment":
        return _equipment(argv[1:])
    if argv and argv[0] == "feed":
        return _feed(argv[1:])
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
