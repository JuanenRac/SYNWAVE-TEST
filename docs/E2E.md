# End-to-end coverage

What is checked with the programs running together, what is not, and where. Everything is simulated: the server has a simulated subsystem, the nodes are simulated, updates are only played out and nothing transmits. A pass here is no evidence about hardware.

## Where the tests are

| Tests | Programs | When they run |
|---|---|---|
| `tests/test_station_e2e.py` | SYNWAVE-SERVER and the Python client of SYNWAVE-SDK | workflow `station.yml`, current `main` of each |
| `tests/test_server_journey.py`, `tests/test_server_acceptance.py` | SYNWAVE-SERVER (the alarm journey also against the equipment simulator) | workflow `station.yml`, current `main` of the server |
| `tests/test_server_equipment.py` | SYNWAVE-SERVER and the equipment simulator, side by side | workflow `station.yml`, current `main` of the server |
| `tools/unit_contract.py --server` | SYNWAVE-SERVER and the simulated unit of 8 FM and 4 DAB: the five reading routes | workflow `station.yml`, current `main` of the server |
| `npm run test:server` and `tools/e2e` of SYNWAVE-STUDIO | Studio (client, and the built pages in Chromium) and SYNWAVE-SERVER | workflow `station.yml`, current `main` of each |

## Flows

| Flow | Server and SDK | Studio in a browser |
|---|---|---|
| Sign in and out, wrong password, held back after many attempts | yes | yes (not the holding back) |
| Six roles; no route answers without a token; the auditor reads the audit and nothing else | yes | roles only, without the auditor |
| A changed, disabled or deleted account loses its sessions | yes | disabled and deleted |
| Second factor: switching on, code asked for, a used code refused, recovery code once, reset by an administrator, restart | yes | switching on, recovery code, switching off |
| Event channel closed on sign-out, password change and disabling; token channels stay; bad token and auditor refused | yes | no |
| Alarms: raised, acknowledged, kept when closed, latched over a restart, cleared by the right role | yes | silenced, acknowledged, cleared |
| Programme and timetable: saved, previewed, overridden, released, overlap refused, kept over a restart | yes | timetable edited and saved |
| RDS: settings, roles, revision, following the programme, traffic announcement, restart | yes | no |
| Nodes: discovered, enrolled and removed by an administrator, confirmation, fingerprint, restart, backup | yes | no |
| Audit: recorded refusals, chain verified, a changed or removed line found | yes | no |
| Update packages refused: signature, name, archive, unsafe path, content, size, role, switched off, incomplete order, downgrade | yes | installing and undoing a good one |
| Configuration transaction, silence request, backup and restore | yes | yes |

Every journey that orders something also checks, where it could matter, that the transmitter stays inhibited.

## Running them

```bash
# in SYNWAVE-SERVER: npm ci && npm run build
SYNWAVE_SERVER_DIR=../SYNWAVE-SERVER SYNWAVE_SDK_DIR=../SYNWAVE-SDK PYTHONPATH=src \
  python -m unittest discover -s tests -p "test_station*.py" -v
```

Without both variables the tests are skipped; `station.yml` fails if any of them is. The server of `test_station_e2e.py` raises `SYNWAVE_AUTH_FAILURES_PER_MINUTE` to 1000, because the tests try many routes without a token on purpose; the holding back itself is checked in `test_server_acceptance.py` with the default.

## Not covered

- Hardware, radio frequency, and anything about timing or limits of a real unit.
- Node states `silent`, `fault`, `replaced` and `conflict`: the simulated nodes live inside the server process and nothing outside can change them. SYNWAVE-SERVER tests them in its own suite.
- The Python client of the SDK has no call for the nodes, the RDS, the programme, the audit verification or the new recovery codes: those are used here over plain HTTP.
- Studio has no browser test of the RDS, the nodes or the live channel, and none with the auditor role.
- The TypeScript client of the SDK, MQTT beyond what `test_server_equipment.py` compares, TLS behind a proxy and webhook notices.
- Session expiry by time (the shortest life the server accepts is one minute) and alarm delays.
- The real installation of an update by the update agent, the search on GitHub and a scheduled installation.
- The Android and watch applications and the HMI.
