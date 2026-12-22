# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Added

- Model of a transmitter with three power stages, a muting link, heartbeat, interlock and temperature sensor, with switching, command and sensor latencies and faults injected on a schedule (lost telemetry, open interlock, sensor dropout, stuck or out-of-range sensor, cooling failure, dropped commands, stages that fail to start).
- Configuration file for the model and the controller, read strictly (unknown keys, wrong types and contradictory limits are refused).
- Transmitter contract (observations and commands as plain data, validated on both sides) with a document, and a harness that can drive a controller in process or as a program on a pipe.
- Reference controller that follows the contract, so integration scenarios need no other repository.
- Integration scenarios: start and stop order, RF inhibit with hysteresis, interlocks, telemetry loss and gaps, sensor faults, cooling failure, retries, slow stages, slow and dropped commands, repeatability from a seed and the run through a pipe; plus unit tests of the model, the configuration and the contract.

### Changed

- The amplifier telemetry now comes from the transmitter model (a first-order heating curve with seeded noise) instead of a random walk.

- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- README (eight languages): SYNWAVE-UPDATER added to the related repositories.
- The workflows use the newer pinned versions of the actions they call.

## [0.0.1]

- Repository skeleton: Seeded simulator of the telemetry of an amplifier module with faults; tests.
