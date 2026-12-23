# The simulated equipment

`synwave_sim.equipment` is a whole equipment for tests: audio inputs, DAB multiplex status, RDS, the transmitter chain, the power amplifier and supply with their protections, the reference clock, alarms, events and telemetry. Nothing here transmits or reaches hardware, and every figure (`src/synwave_sim/equipment.json`) is invented.

## Safety

The simulated RF is on only after two explicit orders, `start` and then `on_air`, and nothing turns it on again by itself: not the end of a fault, of an inhibit or of a lost link. Neither the HTTP routes nor the MQTT topics can give those orders; only a test or a scenario can. `on_air` also needs `SIGNAL_READY` (the audio input in use is not silent and a multiplex in use gets its input); losing the signal later does not stop an emission.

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
| `audio_main_silence`, `audio_backup_silence` | switch to the backup input, `AUDIO_SILENCE` or `AUDIO_ALL_SILENT` |
| `dab_input_lost` | the first service has no input, `DAB_INPUT_LOST` |
| `rds_fault` | RDS not injected, `RDS_FAULT` |
| `high_vswr` | the drive folds back, and returns when the antenna does |
| `open_load`, `forward_overpower`, `cooling_failure` | `PA_REFLECTED_POWER`, `PA_FORWARD_POWER`, `PA_OVER_TEMPERATURE` |
| `supply_undervoltage`, `supply_overvoltage`, `supply_no_start`, `supply_overcurrent` | `SUPPLY_VOLTAGE` or `SUPPLY_CURRENT` |
| `pa_sensor_lost`, `pa_sensor_impossible` | one missing sample mutes, repeated or impossible ones trip `PA_SENSOR` |
| `interlock_open` | the chain stops, `INTERLOCK_OPEN` |

The protections follow the ones of SYNWAVE-CONTROL in their kinds (latched trips, fold-back, a reset only when the cause reads as gone, no stage before the supply rail is in its window). A cause that only exists with power on, such as an open load, reads as gone while off and trips again at the next attempt.

## Scenarios

```bash
python -m synwave_sim equipment                    # the list
python -m synwave_sim equipment open_load 3        # events and the final state, seed 3
python -m synwave_sim equipment sweep 20           # all of them and made-up ones, against the safety rules
```

## Behind the contracts of the server

```bash
python -m synwave_sim serve security.json 8471 127.0.0.1:1883
```

The security file has the format of the one of SYNWAVE-SERVER (the SHA-256 of each token). The program listens on `127.0.0.1` only and serves the reading routes of `/api/v1`, `rf/inhibit`, alarm acknowledgement, `maintenance/clear-fault` and `sim/faults`; with a broker it publishes the four `synwave/server/*` topics. `GET /api/v1/sim/equipment` adds what only the simulator knows (audio, multiplex, RDS, stages, drive); it is not part of the contract. Configuration transactions, users, backups, updates, the audit and the WebSocket are not imitated. The role `auditor` is known: it is told who it is and every reading route is closed to it.

The server has no link to any equipment, so the simulator cannot feed it. The end-to-end tests (`tests/test_server_equipment.py`) send the same orders to both and compare alarms, states and messages.
