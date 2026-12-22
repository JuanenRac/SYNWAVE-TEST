# SYNWAVE-TEST architecture

Simulators, conformance vectors and test benches for the whole ecosystem.

It stands in for hardware that does not exist yet. A simulation never counts as proof of RF behaviour.

Flow: Scenarios (seeded) -> SYNWAVE-TEST (simulators) -> Components under test (no hardware).

## Today

A seeded model of a transmitter (three power stages, the link that mutes the RF, a heartbeat, an interlock and a temperature sensor) with latencies and faults injected on a schedule, a contract that a supervisor must follow, a reference controller, and scenarios that run them together. The numbers are illustrative.

- `transmitter.py` is the model. Stages switch after a latency, commands arrive late, the sensor reports an older, noisy reading, and a stage switched out of order is counted. Faults: lost telemetry, open interlock, sensor dropout, stuck or out-of-range sensor, cooling failure, dropped commands and stages that fail to start.
- `transmitter.json` holds every tuned number (model and controller); `config.py` reads it strictly.
- `contract.py` defines what crosses the boundary: plain observations and commands, validated on both sides. `harness.py` runs a controller against the model and can drive an external program through one JSON object per line. See [CONTRACT.md](CONTRACT.md).
- `reference_controller.py` follows the contract and stands in for the supervisor of another repository, so nothing here depends on it and it depends on nothing here.
- `bench.py` is a separate, complementary bench: arm and transmit commands, the hardware inhibit, loss of telemetry and high VSWR with fold-back, stepped by scenarios. The model above covers the sequencing of the power stages and the supervisor contract; the two share no state.
- `amplifier.py` keeps the telemetry stream of a radiating module, now taken from the model.

Scenarios: start and stop order, RF inhibit with hysteresis, interlock while running and while starting, lost and briefly interrupted telemetry, sensor dropout, stuck and out-of-range readings, cooling failure, start retries and their limit, slow stages, slow or dropped commands, repeatability from a seed, and the same run through a pipe. A simulation is not proof of RF behaviour, and nothing here has run on hardware.

![Architecture](../images/architecture.svg)
