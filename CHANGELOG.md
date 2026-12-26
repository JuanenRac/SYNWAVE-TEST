# Changelog

All notable changes to this project are documented here.

## [Unreleased]

- Simulated unit seen through the routes of SYNWAVE-SERVER (`synwave_sim.unit_views`): the data of `GET /api/v1/outputs`, `/alarms`, `/telemetry`, `/telemetry/fm` and `/dab` for the 8 FM and 4 DAB outputs, and outputs that can be switched off. Simulation only.
- Long accelerated run of the unit (`python -m synwave_sim unit soak`): each output draws its own fault episodes from the seed, is put back on air once they are gone, and is checked against the safety rules after every step.
- Contract test of the unit with a report (`tools/unit_contract.py`): schemas, independence of the outputs, outputs switched off, the long run and, with a built server, the same outputs written to it and its real routes compared. The workflow `station.yml` runs it against the current `main` of SYNWAVE-SERVER and keeps the report.
- Fixed: the `frequency.*` readings of a simulated equipment that is one output of a unit named channel 1 for every output.
- CI: `station.yml` also runs the tests of the server (`test_server_*.py`), which `ci.yml` skipped for lack of a server; the administrator is expected to have the permission `programme`, as the current server gives it.
- Community comparison: SYNWAVE commits brought up to date (`tools/community/pins.json`).
- The simulated equipment forgets the oldest closed alarms beyond a limit, so that a long run does not grow without end.

## [0.0.6] - Simulator of a whole station and measured comparison

- Simulator of a whole unit: 8 FM and 4 DAB outputs at once (`synwave_sim.unit`, `python -m synwave_sim unit`), each with faults of its own and a seed taken from that of the unit, plus causes that reach the whole unit. Frequencies and ensembles in `unit.json`. Simulation only.
- The simulated equipment can carry a channel number: its FM and DAB snapshots and `fm.*` and `dab.*` readings give it (1 as before).
- The frame between the compute module and the FPGA (`synwave_sim.frame`), held to the 29 shared cases of SYNWAVE-CORE, and the answer to `ENGINE_ARM_REQUEST` with its causes and result, also from the states of the simulated equipment. Nothing is sent or armed.
- Resource bench on ARM64: dab2eti gave no frames there, because its source gives its Viterbi decoder the 64-bit word of the processor on x86-64 and Alpha only. The bench now builds that file for the width of the processor, without changing a line of it.
- Community comparison: SYNWAVE commits brought up to date (`tools/community/pins.json`, `tools/resources/pins.json`), and the states of what SYNWAVE now does (modes II to IV and packet data in the multiplexer, its remote control, JACK, VLC and GStreamer inputs, picture resizing, a player in the browser). Both pages of figures (COMMUNITY.md, RESOURCES.md) measured again with those commits.
- Resource bench: the software receiver measured is the native one (`synwave-rx` of SYNWAVE-TOOLS).
- Bench of processor and memory beside the community programs (`tools/resources/`, workflow `Resource bench`, by hand or on a pull request that changes it): multiplexer, modulator, audio encoder, programme data, analyzer, receiver and demodulator, each against the program that does the same work, on x86-64 and ARM64; the page `docs/RESOURCES.md` lists where SYNWAVE takes more, the largest gain first. Simulation only.
- README (eight languages): the comparison with the community programs, its pinned versions and the memory seen with ten stations.
- CI: the workflow `Community comparison` runs on pull requests only (no run by hand, which ran in the context of the default branch).
- Comparison of the DAB chain with the community programs (`docs/COMMUNITY.md`): function by function, with figures from one program that runs our multiplexer, modulator, analyzer, receiver and demodulator beside ODR-DabMux, ODR-DabMod, etisnoop, dablin, welle.io, dab2eti and eti-cmdline on the same simulated data. The community programs are run as programs; none of their code is included. `tools/community/` repeats it on Ubuntu 24.04, and the workflow `Community comparison` runs it on a pull request that changes it (no schedule). Simulation only.

## [0.0.5] - Journeys and pretend station closer to the server

- README (eight languages) and architecture page: what the repository does today and the current number of automated tests.
- CI: a push starts the workflow only on `main`, so a pull request is checked once; the test against the server is run on a development machine.
- The journeys with the simulated supervisor store a ceiling of the output level before arming, which SYNWAVE-CONTROL and SYNWAVE-SERVER now require.
- The pretend station numbers the events of a boot from 1, as SYNWAVE-SERVER does, so `sequence=0` asks for all of them.

## [0.0.4] - Requirement matrix, operating journeys and fuller simulator

- The simulated equipment and the journeys against the server know the permission `level_ceiling` (administrator).  The stored ceiling of the output level is one of the readings without a value at rest.

- The simulated equipment sheds loads: with the new fault `input_sag` (scenario of the same name) `supply.load_shed` goes to 1 and then 2 and back, and `PWR_LOAD_SHED` is raised and closed; the RF is not touched.

### Added

- The end-to-end tests of a changed or removed line of the audit change it in the database where SYNWAVE-SERVER now keeps it.
- Simulated equipment: after a configurable time with no valid audio at all (`AUDIO_NO_CONTENT`) the FM carrier goes down with a ramp and returns only while the unit is still on air and healthy, and a DAB ensemble is stopped; the time without the reference keeps adding up until the reference has been good for a configurable while, and a `HOLDOVER_NOTICE` event comes before the period ends. New scenario `audio_no_content`; requirements J06-4 and J10-4 of the matrix now have tests. Simulation only.
- Copies of the SYNWAVE-CORE catalog (1.2) and DAB telemetry schema brought up to date; the simulated equipment gives the heatsink base temperature, the running hours of each fan, the load shedding state (it never switches a load off) and the level ceiling (unavailable: none is stored).
- Matrix of requirements, tests and gates (`tests/matrix.json`, `docs/MATRIX.md`): `tools/matrix_report.py` runs the named tests and writes the report, and the workflow `matrix.yml` publishes it on every change. A requirement without a test, with a skipped test or that only the physical unit can close is never shown as covered.
- The ten operating journeys as tests against the equipment simulator, the simulated supervisor of SYNWAVE-CONTROL and SYNWAVE-SERVER in front of it (`tests/test_journeys*.py`). What cannot be checked yet, the takeover by a standby unit among it, is listed as not covered. Simulation only.
- The simulated equipment gives every quantity of the SYNWAVE-CORE catalog (amplifier and its supply, supply of the carrier and rails, consumption and energy, temperatures, fans, frequency and reference, FM, DAB, system) and the FM and DAB snapshots with sub-channels, services, FIC, ETI, EDI and time stamp. All of it is marked `SIMULATED`, a figure that cannot be read is null, and the tests check every scenario against copies of the catalog and schemas. `GET /api/v1/sim/readings` serves it.
- `python -m synwave_sim feed [scenario] [seed] [--steps n] [--realtime]`: one JSON line per step, so that a program can consume the simulator without a network. `serve` takes `--scenario` and `--seed`.
- New faults and scenarios: a fan that stops or turns slowly, an auxiliary rail that sags, a drifting reference, too much FM deviation, a lost stereo pilot, ETI errors, lost EDI packets and a lost time stamp, each with its alarm; and `on_air`, which starts and stays.
- The simulated equipment serves `GET /api/v1/telemetry/fm` and `/dab`, as SYNWAVE-SERVER does.

### Changed

- The DAB multiplex of the simulated equipment has the 864 capacity units of mode I, with 48 units for a new service. The telemetry of `/api/v1/telemetry` and of MQTT is that of the catalog, as the server now gives it, in place of the `sim.*` readings; a sensor fault shows in `pa.module_temperature`.
- The end-to-end journey of a station at rest expects exactly the quantities that cannot be read without a carrier as unavailable, and every other one as valid.
- The project manifest and the texts of the README files (eight languages) describe what the repository does today in place of calling it a skeleton.
- README (eight languages): the quick facts give the number of automated tests. The list of repositories includes SYNWAVE-IOS.
- The sign-in journey expects the server to tell an operator the `arm` and `transmit` permissions. The simulated equipment still has no route that arms or transmits.

## [0.0.3] - Simulated station and end-to-end tests

### Changed

- README (eight languages) brought up to date from the shared sources: what is here today and the features row of the status table now say what is in the repository.

### Added

- End-to-end tests of a simulated station (`tests/test_station_e2e.py`, `.github/workflows/station.yml`): the current `main` of SYNWAVE-SERVER with the Python client of SYNWAVE-SDK (roles with the auditor, second factor, event channel on sign-out, alarms, programme and RDS, nodes, audit verification, refused update packages), and Studio with the server in a browser. `docs/E2E.md` lists what is covered and what is not. Simulation only.
- The simulated equipment tells the state to show (`canonical_state`, `reason`) and, in `serve`, what is present in `capabilities`, as the server does; both are compared side by side. The administrator is told the permission `administer`, as by the server. The audit export and the input modules are not imitated.
- The MQTT status of the simulated equipment (on connection, offline and in its last will) carries `contract` "1.0", as that of the server.
- The simulated equipment follows the contract: the transmit condition `SIGNAL_READY` (asked for to start, not while emitting) and, in `serve`, the role `auditor` with the permissions of the server. The journeys and the acceptance check the audit chain (`GET /api/v1/audit/verify`) and that the audit is read by the administrator and the auditor only.
- End-to-end journeys against SYNWAVE-SERVER (`tests/test_server_journey.py`): sign-in and permissions of each role, status, a configuration transaction, the programme schedule, a silence request with alarm acknowledgement, fault clearing and events, backup and restore (also onto a second server) and a signed simulated update. The alarm journey also runs against the equipment simulator. Simulation only.
- A whole simulated equipment (`synwave_sim.equipment`, `docs/SIMULATOR.md`): audio inputs with silence failover, DAB multiplex status, RDS, transmitter chain, power amplifier and supply protections, reference clock with holdover, alarms, events and telemetry, with seeded fault scenarios checked against safety rules (`python -m synwave_sim equipment`). The RF is on only after explicit `start` and `on_air` orders. All figures are invented; simulation only.
- `python -m synwave_sim serve`: that equipment behind the HTTP routes and MQTT topics of the SYNWAVE-SERVER contracts, on this computer, with the tokens of a security file; no route arms or transmits.
- End-to-end tests against the current `main` of SYNWAVE-SERVER (`tests/test_server_equipment.py`): the shapes against its schemas, and the same faults and orders sent to both, compared over HTTP and MQTT.
- Scenarios for the loss of the external time reference and the holdover: a `reference_loss` fault, the `holdover_limit` fault of the reference controller (only `clear_fault` by a person starts a new period, and a profile that needs the reference waits for it), and an acceptance test of the server with invented durations. The observation carries `reference: false` only while it is lost. Simulation only.
- `python -m synwave_sim sweep [seeds]`: every bench scenario and as many made-up ones (commands in any order, inhibit and telemetry windows, a moving load) over many seeds, checked against the safety rules; tests of 300 seeds. Simulation only.
- Documentation of the commands, the configuration files and the tests (`docs/USAGE.md`, `docs/TESTING.md`).

### Fixed

- The acceptance of the server follows it: the role `service` reaches the routes of updates, and the new cancellation route is checked.
- A tripped VSWR fault of the test bench was cleared by the hardware inhibit: after the inhibit was released the operator could arm and transmit without a reset. The fault is now kept and only a reset clears it; the safety rules check it and a regression test covers it.
- The reference controller no longer unmutes the RF by itself. After an automatic inhibit (high temperature, a reading in doubt, a short heartbeat gap or an unmute lost on the way) it goes back to `ready` and stays muted until a new `on_air` request, which is accepted only with a live heartbeat and the temperature at or below the release limit; a lost mute is repeated. After a mute or a trip for temperature the release limit also holds across a stop and a new start. The contract document says so. Regression tests in `tests/test_integration_control.py`, in simulation only.

### Added

- Black-box acceptance of the accounts, backups, updates and mute state of SYNWAVE-SERVER (`tests/test_server_acceptance.py`, `docs/ACCEPTANCE.md`), run in CI against the current `main` of the server. The subsystem is simulated.
- Screenshots in the README files (`docs/screenshots`), with `tools/screenshots.py` and the `Screenshots` workflow that take them again. The data shown is simulated.

## [0.0.2] - First release

### Added

- Manual package build (`package-build.yml`, started by hand): the Python wheel and source archive, with `SHA256SUMS` and a build-provenance attestation. The files are not signed and no release is published by it.
- Tests of the gaps left by the scenarios: every safety rule of the bench report against hand-made reports, refused and accepted bench commands, the command line when a rule is broken and its module entry point, the harness around a program on a pipe (closed output, error reply, a program killed after the end of input), unknown states and faults, and the contract served over lines of JSON (coverage of the repository goes from 94% to 99%).
- Boundary and failure tests of the configuration reader and of the contract validators (booleans, wrong types, integer minimums, open and closed ranges, stage orders, unreadable and non-object files, a trailing newline, extra and missing fields).
- Model of a transmitter with three power stages, a muting link, heartbeat, interlock and temperature sensor, with switching, command and sensor latencies and faults injected on a schedule (lost telemetry, open interlock, sensor dropout, stuck or out-of-range sensor, cooling failure, dropped commands, stages that fail to start).
- Configuration file for the model and the controller, read strictly (unknown keys, wrong types and contradictory limits are refused).
- Transmitter contract (observations and commands as plain data, validated on both sides) with a document, and a harness that can drive a controller in process or as a program on a pipe.
- Reference controller that follows the contract, so integration scenarios need no other repository.
- Integration scenarios: start and stop order, RF inhibit with hysteresis, interlocks, telemetry loss and gaps, sensor faults, cooling failure, retries, slow stages, slow and dropped commands, repeatability from a seed and the run through a pipe; plus unit tests of the model, the configuration and the contract.
- Test bench with a simulated transmitter (`bench.py`): a state machine (DISARMED, ARMED, TRANSMITTING, INHIBITED, MUTED, FAULT) with a supervisor, stepped by seeded scenarios; the figures are illustrative and nothing transmits.
- Fault scenarios: hardware RF inhibit (which wins over any command, in the same step, and leaves the transmitter disarmed afterwards), an inhibit asserted in the step of a command, loss of telemetry (readings unavailable, never zero; output muted after a timeout and not resumed by itself), a single missing reading, high VSWR with power fold-back and release, an open load that trips a fault only a reset with a good load clears, and an inhibit together with a loss of telemetry.
- Bench parameters in a configuration file (`bench.json`, validated): nominal power, noise, VSWR limits, fold-back factor and the telemetry timeout and recovery steps.
- Safety checker (`safety_violations`) that every scenario has to pass over many seeds, and a command line (`python -m synwave_sim bench [scenario] [seed]`) that lists and runs the scenarios.
- Host tests of the configuration, the scenario definitions, each fault scenario, the safety rules and the command line.

### Changed

- The configuration reader and the observation validator refuse a value that is not finite (NaN or infinity, including the NaN literal of a JSON file) and a configuration section that is not an object, which used to end in a TypeError instead of a configuration error.
- The project manifest now declares `evidence: simulator`: the transmitter model, the contract, the reference controller and the integration and fault scenarios (`tests/test_transmitter_model.py`, `tests/test_integration_control.py`, `tests/test_bench.py`, `tests/test_config_contract.py`) run with `python -m unittest discover -s tests` in CI. Nothing has run on SYNWAVE hardware: the evidence is simulation only, and maturity stays scaffolding.
- READMEs (eight languages) and `docs/ARCHITECTURE.md` regenerated from the shared source, and the `notes` field of the project manifest now describes the simulator models instead of the old skeleton.
- The amplifier telemetry now comes from the transmitter model (a first-order heating curve with seeded noise) instead of a random walk.
- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- README (eight languages): SYNWAVE-UPDATER added to the related repositories.
- The workflows use the newer pinned versions of the actions they call.

### Known limitations

- The reference controller (`src/synwave_sim/reference_controller.py`) removes a mute on its own, with no new request from the operator: while on air, after a heartbeat gap shorter than the telemetry timeout, after a brief unusable temperature reading or after a temperature inhibit, it asks to unmute as soon as the temperature reading is usable and at or below the release limit.

## [0.0.1]

- Repository skeleton: Seeded simulator of the telemetry of an amplifier module with faults; tests.
