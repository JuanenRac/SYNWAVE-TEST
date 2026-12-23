# SYNWAVE-TEST architecture

Simulators, conformance vectors and test benches for the whole ecosystem.

It stands in for hardware that does not exist yet. A simulation never counts as proof of RF behaviour.

Flow: Scenarios (seeded) -> SYNWAVE-TEST (simulators) -> Components under test (no hardware).

## Today

A seeded simulator of amplifier module telemetry with faults, and a model of a transmitter with three power stages, a muting link, heartbeat, interlock and temperature sensor, with latencies and faults injected on a schedule. A contract (version 1) that states observations and commands as plain data, validated on both sides, and a reference controller that follows it, so the integration scenarios need no other repository (in process or through a pipe). A test bench with a simulated transmitter: a state machine with a supervisor stepped by eight scenarios, among them the hardware RF inhibit that wins over any command, loss of telemetry, high VSWR with power fold-back and an open load that trips a fault. A safety checker runs every scenario over many seeds, and a command line lists and runs them. Parameters live in strictly read configuration files. Nothing transmits and the numbers are illustrative. Tests included. It also has a whole simulated equipment with fault scenarios (audio inputs, DAB multiplex, RDS, transmitter chain, amplifier and supply protections, time reference), which can be served over the HTTP routes and MQTT topics of the server contracts on this computer, compared end to end with SYNWAVE-SERVER, and black-box acceptance tests of the server. No route arms or transmits.

![Architecture](../images/architecture.svg)
