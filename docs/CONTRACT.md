# Transmitter contract (version 1)

The boundary between a simulated transmitter and the supervisor that drives it. Only plain data crosses it, so a supervisor written in any language can sit on the other side and neither repository imports the other.

## Observation (transmitter to supervisor, once per tick)

```json
{"tick": 12, "heartbeat": 12, "interlock_closed": true, "muted": true, "temperature_c": 31.2,
 "stages": {"psu": {"on": true, "busy": false, "failed": false},
            "exciter": {"on": true, "busy": false, "failed": false},
            "pa": {"on": false, "busy": true, "failed": false}}}
```

- `heartbeat` advances every tick while the telemetry is alive; a value that stops changing means the telemetry is lost.
- `reference` is present, as `false`, only while the external time reference is lost.
- `temperature_c` is `null` when the sensor says nothing. It is never a zero then.
- A stage is `busy` while it switches and `failed` after an attempt to switch it on did not succeed, until the next command for it.

## Commands (supervisor to transmitter)

| Command | Meaning |
|---|---|
| `{"cmd": "stage", "stage": "psu", "on": true}` | Switch a stage (`psu`, `exciter`, `pa`) after the command latency and the stage latency. |
| `{"cmd": "mute"}` | Silence the RF. |
| `{"cmd": "unmute"}` | Ask for the RF; refused while the heartbeat is lost or the interlock is open. |

A stage may only be on while every lower stage is on (`psu` below `exciter` below `pa`); the model counts a breach instead of hiding it. The link also mutes by itself when the telemetry is lost or the interlock opens, and it stays muted until an `unmute` is accepted.

## Supervisor

A supervisor offers `step(observation) -> commands`, `request(name) -> bool` with `start`, `on_air`, `stop` and `clear_fault`, and `status() -> {"state", "fault", ...}`. States: `off`, `starting`, `ready`, `on_air`, `shutting_down`, `faulted`. Faults: `none`, `interlock`, `telemetry_lost`, `sensor_fault`, `over_temperature`, `stage_failure`, `holdover_limit`.

Without the reference a supervisor goes on only for `holdover_ticks`, counted from the loss and kept over `stop` and `start`; then it mutes with `holdover_limit`, and only a `clear_fault` by a person starts a new period. With `needs_reference` (DAB, single frequency networks) `on_air` and that `clear_fault` also wait for the reference. The figures of `transmitter.json` are examples.

A supervisor never asks for the RF on its own. After an inhibit (high temperature, a reading in doubt or a mute made by the link) it goes back to `ready`, muted, and only a new `on_air` request may send `unmute`. After a mute or a trip for temperature, that request is refused until the reading is back at the release limit, even after a `stop`, a new `start` or `clear_fault`.

Over a pipe each call is one line of JSON and one line back: `{"op": "step", "observation": {...}}` answers `{"commands": [...]}`; `{"op": "request", "name": "start"}` answers `{"ok": true}`; `{"op": "status"}` answers `{"status": {...}}`. The reference controller serves this with `python -m synwave_sim.reference_controller`.

Every observation and every command the harness handles is validated against this contract, so a supervisor that breaks it fails the scenario at once.
