# SYNWAVE-TEST tests

```bash
./build-test.sh      # Linux, macOS
build-test.bat       # Windows
```

| Files | What they cover |
|---|---|
| `test_bench.py`, `test_bench_sweep.py` | bench state machine, its configuration, the safety rules over many seeds |
| `test_transmitter_model.py`, `test_amplifier.py`, `test_limits.py` | transmitter model, faults, latencies, edges |
| `test_config_contract.py`, `test_integration_control.py` | strict configuration, contract validation, reference controller in process and through a pipe |
| `test_equipment.py`, `test_facade.py` | the whole simulated equipment, its scenarios and safety rules, and its HTTP and MQTT face |
| `test_unit.py` | the whole unit of 8 FM and 4 DAB outputs: fixed seed, faults of one output that leave the others as they were, causes of the whole unit, safety rules, command line |
| `test_frame.py` | the 29 shared frame cases, and the causes `ENGINE_ARM_REPLY` names for every bit and for faults of the simulated equipment |
| `test_server_acceptance.py`, `test_server_equipment.py` | a built SYNWAVE-SERVER from outside, and side by side with the simulated equipment; skipped without `SYNWAVE_SERVER_DIR` |
| `test_journeys*.py`, `test_matrix.py` | the operating journeys against the equipment simulator, the simulated supervisor and the server, and the matrix of requirements ([MATRIX.md](MATRIX.md)); the journeys that need a program are skipped without it |
| `test_station_e2e.py` | a built SYNWAVE-SERVER used through the client of SYNWAVE-SDK ([E2E.md](E2E.md)); skipped without `SYNWAVE_SERVER_DIR` and `SYNWAVE_SDK_DIR` |
| `test_resources.py` | the page of processor and memory figures ([RESOURCES.md](RESOURCES.md)) says what its recorded figures say, and the meter measures a real process (Linux) |
| `test_community.py` | the published comparison with the community programs ([COMMUNITY.md](COMMUNITY.md)) says what its recorded figures say |

CI runs all of them, and the server ones against the current `main` of SYNWAVE-SERVER.

Not covered: hardware, radio frequency behaviour, timing of a real controller and the values of any real limit. A pass here is evidence from a simulator only.
