# SYNWAVE-TEST usage and configuration

Python 3.11 or newer, no dependencies. From a checkout, set `PYTHONPATH=src` (the launchers do it). Nothing here transmits or arms anything: every figure is made up by a program.

| Command | What it does | Exit code |
|---|---|---|
| `python -m synwave_sim [seed]` | ten simulated amplifier readings, one JSON object per line | 0 |
| `python -m synwave_sim bench` | the list of scenarios | 0 |
| `python -m synwave_sim bench <scenario> [seed]` | events and readings of one scenario | 1 when a safety rule is broken, 2 for an unknown name |
| `python -m synwave_sim sweep [seeds]` | every scenario and as many made-up ones over the seeds (20 by default, 10000 at most) | 1 when a safety rule is broken, 2 for a wrong number |
| `python -m synwave_sim equipment [scenario\|sweep] [seed\|seeds]` | scenarios of the [whole simulated equipment](SIMULATOR.md) | 1 when a safety rule is broken, 2 for a wrong argument |
| `python -m synwave_sim serve <security file> [port] [mqtt host:port]` | the simulated equipment behind the HTTP and MQTT contracts of the server | 1 when it cannot start, 2 for a wrong argument |

The same scenario, seed and configuration give the same output, so a broken rule can be run again. A made-up scenario is called `random_<seed>`; `synwave_sim.bench.random_scenario(seed)` builds it.

## Safety rules that are checked

No output unless transmitting; no output while the inhibit is asserted; never above the nominal power; a missing reading carries no value; no return to the air straight after an inhibit; no restart from muted or faulted without a disarm or reset; a tripped fault stays until it is reset, also through an inhibit.

## Configuration

The files are read strictly: an unknown or missing key, a wrong type or limits that contradict each other are refused. The values are illustrative, not figures of a real transmitter.

- `src/synwave_sim/bench.json`: the bench (power, VSWR fold-back and trip limits, telemetry timeout and recovery, in steps).
- `src/synwave_sim/equipment.json`: the [simulated equipment](SIMULATOR.md) (timing, audio, multiplex, amplifier and supply protections, holdover).
- `src/synwave_sim/transmitter.json`: the sections `model` (latencies, sensor noise, thermal behaviour) and `controller` (retries, timeouts, temperature limits, start and stop order) used by the transmitter model and the reference controller.

The contract of observations and commands is in [CONTRACT.md](CONTRACT.md); the checks of a built server are in [ACCEPTANCE.md](ACCEPTANCE.md).
