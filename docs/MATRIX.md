# Requirements, tests and gates

`tests/matrix.json` lists what each operating journey has to do, from switching on to losing the time reference, which tests check it and which gate closes it. `tools/matrix_report.py` runs those tests and writes the matrix; the workflow `matrix.yml` does it on every change, with the current `main` of SYNWAVE-SERVER, SYNWAVE-SDK and the simulated supervisor of SYNWAVE-CONTROL, shows it in the summary of the run and keeps it as the artifact `requirements-matrix`.

## Gates

| Gate | Closed by |
|---|---|
| `simulated` | a test on a computer against the equipment simulator or the simulated supervisor |
| `programs` | a test with the real programs running together on a computer |
| `unit` | the physical unit only; a test on a computer is a rehearsal and never closes it |

## Status of a requirement

| Status | Meaning |
|---|---|
| `COVERED` | it has tests, all ran and passed, and no gap is written down |
| `PARTIAL` | its tests passed, and the matrix says what they leave out |
| `NOT COVERED` | no test, or only the physical unit can close it |
| `NOT VERIFIED` | a named test was skipped or not found, so nothing was checked |
| `FAILED` | a named test failed |

`COVERED` means covered by a simulation. It is no evidence about hardware.

## Running it

```bash
# SYNWAVE-SERVER built with npm ci && npm run build; the supervisor with
# cmake -S SYNWAVE-CONTROL -B control-build && cmake --build control-build --target synwave-supervisor-sim
SYNWAVE_SERVER_DIR=../SYNWAVE-SERVER SYNWAVE_SDK_DIR=../SYNWAVE-SDK \
SYNWAVE_SUPERVISOR_SIM=control-build/synwave-supervisor-sim python tools/matrix_report.py --output matrix-report
```

Without them the tests that need them are skipped and their requirements read `NOT VERIFIED`. The supervisor runs on Linux only.

## Changing it

A new journey test has to be named by a requirement, and a requirement without a test has to say what is missing: `tests/test_matrix.py` checks both.
