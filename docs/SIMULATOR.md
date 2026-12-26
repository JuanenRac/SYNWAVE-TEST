# The simulated equipment

`synwave_sim.equipment` is a whole equipment for tests: audio inputs, DAB multiplex, FM multiplex and RDS, the transmitter chain, the power amplifier and supplies with their protections, fans, temperatures, consumption, the reference clock, alarms, events and telemetry. Nothing here transmits or reaches hardware, and every figure (`src/synwave_sim/equipment.json`) is invented.

## Safety

The simulated RF is on only after two explicit orders, `start` and then `on_air`, and nothing turns it on again by itself: not the end of a fault, of an inhibit or of a lost link. Neither the HTTP routes nor the MQTT topics can give those orders; only a test or a scenario can. `on_air` also needs `SIGNAL_READY` (the audio input in use is not silent and a multiplex in use gets its input); losing the signal later does not stop an emission at once.

When no input has had valid audio for `audio.no_content_off_ticks`, `AUDIO_NO_CONTENT` is raised. Without DAB services the FM carrier goes down with a ramp (`audio.ramp_percent` per step) while the unit stays on air, and it comes back only after `audio.content_return_ticks` of audio with every condition still met: the one case in which the simulated RF returns without a new order. With DAB services the ensemble is stopped and needs new orders.

The time without the reference keeps adding up across short returns and is forgotten only after the reference has been good for `reference.recover_s`. A `HOLDOVER_NOTICE` event is given when `reference.notice_s` or less is left. All these figures are in `equipment.json` and are invented.

## Faults

The first group has the names and the meaning of the faults of the simulator of SYNWAVE-SERVER.

| Fault | What follows |
|---|---|
| `link_lost` | readings grow old, the RF is muted, `TELEMETRY_STALE` |
| `sensor_fault` | one reading marked faulty, `SIM_SENSOR_FAULT` |
| `critical_fault` | `SIM_CRITICAL_FAULT`, latched |
| `mute_lost`, `mute_command_lost`, `rf_permit_stuck` | a mute request ends in `RF_MUTE_FEEDBACK_MISMATCH` |
| `reference_lost` | holdover starts; at its end `CLOCK_HOLDOVER_LIMIT` |
| `local_only` | the local only lock is shown as set |
| `audio_main_silence`, `audio_backup_silence` | switch to the backup input, `AUDIO_SILENCE` or `AUDIO_ALL_SILENT`; after a long time, `AUDIO_NO_CONTENT` |
| `dab_input_lost` | the first service has no input, `DAB_INPUT_LOST` |
| `rds_fault` | RDS not injected, `RDS_FAULT` |
| `high_vswr` | the drive folds back, and returns when the antenna does |
| `open_load`, `forward_overpower`, `cooling_failure` | `PA_REFLECTED_POWER`, `PA_FORWARD_POWER`, `PA_OVER_TEMPERATURE` |
| `supply_undervoltage`, `supply_overvoltage`, `supply_no_start`, `supply_overcurrent` | `SUPPLY_VOLTAGE` or `SUPPLY_CURRENT` |
| `pa_sensor_lost`, `pa_sensor_impossible` | one missing sample mutes, repeated or impossible ones trip `PA_SENSOR` |
| `interlock_open` | the chain stops, `INTERLOCK_OPEN` |
| `fan_failure`, `fan_slow` | one fan stops or turns slowly, `FAN_FAILURE`; full power goes on while the temperature allows it |
| `aux_supply_fault` | a rail of the electronics sags, `AUX_SUPPLY_VOLTAGE` |
| `input_sag` | the input of the electronics falls: the service USB and then the front LEDs go off (`supply.load_shed`, `PWR_LOAD_SHED`) and come back one at a time when it recovers; the RF is not touched |
| `frequency_drift` | the reference error grows, `REFERENCE_FREQUENCY` |
| `fm_overdeviation`, `fm_pilot_lost` | `FM_OVERDEVIATION`, `FM_PILOT_LOST` |
| `eti_errors`, `edi_loss`, `tist_lost` | `DAB_ETI_ERRORS`, `DAB_EDI_LOSS`, `DAB_TIST_LOST` |

The protections follow the ones of SYNWAVE-CONTROL in their kinds (latched trips, fold-back, a reset only when the cause reads as gone, no stage before the supply rail is in its window). A cause that only exists with power on, such as an open load, reads as gone while off and trips again at the next attempt.

## Readings

`Equipment.readings()` gives, in the shapes of SYNWAVE-CORE, one telemetry document for every quantity of its catalog (amplifier, its supply, the supply of the carrier and its rails, temperatures, fans, frequency and reference, FM, DAB and system) and the FM and DAB snapshots, with sub-channels, services, FIC, ETI, EDI and time stamp. Every document says `origin: "SIMULATED"`, a value that cannot be read is null and never zero, and a reading that is old or not valid carries no value. The copies of the catalog and of the schemas in `tests/contracts` are those of SYNWAVE-CORE and the tests check every scenario against them.

As in the server, `GET /api/v1/telemetry` (and the MQTT telemetry topic) gives the readings of the catalog, and `GET /api/v1/telemetry/fm` and `/dab` the snapshots. `GET /api/v1/sim/readings` gives them all together and is not part of the contract. The route of the catalog is not imitated.

## Using it without a network

```bash
python -m synwave_sim feed on_air 1 --realtime     # one JSON line per step, until the scenario ends
python -m synwave_sim feed fan_failure 3 --steps 600
```

Each line says `simulated` and holds the step, the state, the new events, the telemetry, the active alarms, the transmitter view and the readings above. A program such as a server can start it and read its output. The scenario gives the simulated orders; nothing is read from the program.

## Scenarios

```bash
python -m synwave_sim equipment                    # the list
python -m synwave_sim equipment open_load 3        # events and the final state, seed 3
python -m synwave_sim equipment sweep 20           # all of them and made-up ones, against the safety rules
```

## A whole unit: 8 FM and 4 DAB

`synwave_sim.unit` runs the twelve outputs a unit has at once, `fm-1` to `fm-8` and `dab-1` to `dab-4` (the counts are those of the outputs catalog of SYNWAVE-CORE, copied in `tests/contracts/outputs.json`). Every output is a simulated equipment of its own, with its own amplifier, supply, fans, reference, alarms and events, and with a seed taken from the seed of the unit and its name. So a fault of one output changes nothing in the others, and the same seed gives the same run. This is a model for tests: it says nothing about what the outputs of a real unit share. Frequencies and ensembles are in `src/synwave_sim/unit.json` and are invented; the file is read strictly.

```bash
python -m synwave_sim unit                              # the scenarios
python -m synwave_sim unit one_fault_each 5             # the twelve outputs at the end, seed 5
python -m synwave_sim unit feed seeded 7 --steps 60     # one JSON line per step with the twelve outputs
python -m synwave_sim unit sweep 4                      # every scenario against the safety rules
```

| Scenario | What happens |
|---|---|
| `nominal` | the twelve outputs go on air and stay |
| `one_fault_each` | each output has a different fault of its own |
| `seeded` | each output draws its fault and times from its own seed |
| `reference_lost`, `interlock`, `input_sag` | one cause reaches the whole unit |

In a program, `Unit.inject(fault, output="dab-2")` gives a fault to one output; without `output` only the causes of the whole unit are taken (`reference_lost`, `interlock_open`, `input_sag`, `link_lost`, `local_only`). The faults of FM and RDS are refused on a DAB output, and those of the multiplex and its outputs on an FM one. `Unit.readings(output)` gives the FM or DAB snapshot of the output, with its channel number, and the quantities of its amplifier, carrier and band. The unit is not served over the HTTP routes or MQTT topics.

### The unit as the server shows it

`synwave_sim.unit_views` gives the data of five routes of SYNWAVE-SERVER (without the envelope) for a `Unit`: `outputs`, `alarms`, `telemetry`, `telemetry_fm` and `telemetry_dab`. `Unit.switch("fm-2", False)` switches an output off, as its setting `fm.2.enabled` would; switching it on again starts nothing. Two things differ from the server, because each output here has an amplifier, a supply and a reference of its own: the telemetry lists only the quantities of a channel (`fm.*`, `dab.*` and `frequency.*` with an instance), and an alarm names its output in `instance_id`.

### A long run

```bash
python -m synwave_sim unit soak 7                  # one simulated hour, seed 7, one JSON line per output
python -m synwave_sim unit soak 7 --steps 864000   # one simulated day (long to compute)
```

Every output draws its own series of fault episodes from the seed and its name, a simulated person clears the latched alarms and gives `start` and `on_air` again once the causes are gone, and the safety rules are checked after every step. The last minute has no new fault: an output that is not back on air by then counts as a failure. The same seed and length give the same result, and `trace` is a digest of what each output did. A step is 100 ms of simulated time; nothing waits for it.

### Contract test and report

```bash
python tools/unit_contract.py --report report.md                        # schemas, scenarios and one simulated hour
# with a built server (npm ci && npm run build in SYNWAVE-SERVER):
python tools/unit_contract.py --server ../SYNWAVE-SERVER --seed 7 --minutes 10 --report report.md
```

It holds the views of every scenario and of the long run to the schemas of the contracts, checks that a fault of one output changes no other and that an output switched off says nothing of its signal and, with `--server`, writes the twelve outputs to that server and compares its real routes with the simulator. The exit code is 1 when something does not hold. The report says for each output what was injected, which alarms were raised, how long it was on air, its longest outage and what failed. Allow a few minutes for one simulated hour. The workflow `station.yml` runs it against the current `main` of SYNWAVE-SERVER and keeps the report as an artifact.

The server has one pretend equipment, so it cannot be given a fault of one output: the faults per output are checked against the schemas only. Nothing of this has been tried on hardware.

## The frame to the FPGA

`synwave_sim.frame` writes and reads the frame of SYNWAVE-CORE, apart from the code of CORE, and both are held to the 29 shared cases of `tests/contracts/frame-cases.json`: 16 to accept and 13 to refuse, each with its result. It also answers `ENGINE_ARM_REQUEST` as the message engine of SYNWAVE-FPGA does: the reply names as causes the bits of `INHIBIT_REASON` without bit 0 ("not armed", always set before arming), and its result code is the first of `FAULT_LATCHED`, `INTERLOCK_ACTIVE`, `CLOCK_UNLOCKED` and `EXTERNAL_REF_REQUIRED` among them, else `NOT_READY`. `inhibit_reason` turns the unmet transmit conditions of the simulated equipment into those bits. It only makes bytes: nothing is sent or armed, and sessions, sequences and repeated transactions are not imitated. Simulation only.

## Behind the contracts of the server

```bash
python -m synwave_sim serve security.json 8471 127.0.0.1:1883
python -m synwave_sim serve security.json 8471 --scenario on_air --seed 3
```

The security file has the format of the one of SYNWAVE-SERVER (the SHA-256 of each token). The program listens on `127.0.0.1` only and serves the reading routes of `/api/v1`, `rf/inhibit`, alarm acknowledgement, `maintenance/clear-fault` and `sim/faults`; with a broker it publishes the four `synwave/server/*` topics. `GET /api/v1/sim/equipment` adds what only the simulator knows (audio, multiplex, RDS, stages, drive); it is not part of the contract. Without `--scenario` the equipment stays stopped, so most readings are unavailable; with it, whoever starts the program chooses the simulated orders (no request can arm or transmit). Configuration transactions, users, backups, updates, the audit and the WebSocket are not imitated. The role `auditor` is known: it is told who it is and every reading route is closed to it.

The server has no link to any equipment, so the simulator cannot feed it. The end-to-end tests (`tests/test_server_equipment.py`) send the same orders to both and compare alarms, states and messages.
