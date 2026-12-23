# Acceptance of the server

`tests/test_server_acceptance.py` starts a built SYNWAVE-SERVER and checks it from outside, over HTTP:

- only an administrator reaches the routes of users and backups; the role `service` also reaches updates;
- with the time reference lost, the time left without it runs out and ends when it is back (skipped on a server that does not report it);
- updates are off until switched on;
- guessing a password is held back;
- users and the audit survive a restart, sessions do not, and no password is written down; the hash chain of the audit stays intact, and the role `auditor` reads the audit and nothing else;
- a mute is claimed only when confirmed, and a restart does not unmute.

`tests/test_server_journey.py` follows whole journeys with a user of each role: signing in, status, a configuration transaction, the programme schedule, a request to mute with alarm acknowledgement, fault clearing and events (also against the equipment simulator, which needs no server), backup and restore, and a signed update that the server only plays out.

The subsystem of the server is simulated: nothing transmits and nothing here says anything about hardware.

```bash
# in SYNWAVE-SERVER: npm ci && npm run build
SYNWAVE_SERVER_DIR=../SYNWAVE-SERVER python -m unittest discover -s tests -p "test_server*.py"
```

Without `SYNWAVE_SERVER_DIR` the tests are skipped. CI builds the current `main` of the server.
