# CIEQ edge runtime

The default `mock` runtime only opens simulated drivers and writes simulated events to local SQLite. Importing modules does not access GPIO, I2C, ALSA, relays or servos. Physical output support remains disabled until a commissioned Raspberry Pi driver set and owner supervised approval are recorded.

## Laptop demo

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq test-sensor bmp280
python3 -m edge.cieq sample
python3 -m edge.cieq sync --once
python3 -m unittest discover -s edge/tests -v
```

Set `CIEQ_DB_PATH` to a disposable path for tests. Set `CIEQ_API_BASE_URL` and `CIEQ_DEVICE_TOKEN` to a local test backend only for sync tests. Never place a real token in a shell history, fixture, or repository. `CIEQ_MODE=mock` is the default and must remain visibly simulated in the app.

## Physical action gate

`cieq test-actuator <name>` always returns blocked in this worktree because no physical driver backend is commissioned. `--confirm-physical` plus `CIEQ_PHYSICAL_OUTPUTS=1` still does not activate outputs. Window endpoints, relay logic, power rails, missing protection components and sensor calibration must be verified first. Auto mode is unavailable unless an approved deployable policy and hardware readiness are present.
