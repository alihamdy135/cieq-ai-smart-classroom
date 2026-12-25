# Physical hardware test report

Report date: 2026-12-25. The supplied Pi target is `new@10.42.0.55`. A connection attempt from this execution environment failed with a socket permission error. No Pi shell, I2C bus, sensor, microphone, power rail, servo or production API was reached. Therefore no physical readings are available and every physical test below is **BLOCKED / NOT RUN**, not passed.

## Requested physical checks

| Test | Expected evidence | Actual value / result | Status |
|---|---|---|---|
| I2C device detection | `i2cdetect -y 1` shows `0x76`, `0x23`, `0x48` | No Pi bus output available | Blocked, not run |
| BMP280 temperature | Celsius value plus quality/sample time | No physical reading | Blocked, not run |
| BMP280 pressure | hPa value plus quality/sample time | No physical reading | Blocked, not run |
| BH1750 illuminance | lux value plus quality/sample time | No physical reading | Blocked, not run |
| ADS1115 A0 | ADC raw and scaled input voltage | No physical reading; voltage divider unverified here | Blocked, not run |
| MQ-135 response | raw ADC/voltage and calibrated relative index | No response captured; ratio/baseline/span are unset in example config | Blocked, not run |
| PIR motion | instant input diagnostic and grace-based occupancy state | No physical reading | Blocked, not run |
| Microphone | capture source and dBFS feature, no saved PCM | ALSA/I2S/mobile source not verified on Pi | Blocked, not run |
| Servo 1 | power check, unloaded supervised command and angle command | Not actuated; power/endpoints not verified | Blocked, deliberately not run |
| Servo 2 | power check, unloaded supervised command and angle command | Not actuated; power/endpoints not verified | Blocked, deliberately not run |
| Combined acquisition | One physical telemetry event with timestamps/quality | No physical event | Blocked, not run |

No fabricated measured value is substituted for the unavailable readings. The checked-in example marks gas calibration, divider verification, servo power and endpoints as unknown/false. Servo commands never count as confirmed window positions.

## Software evidence available

| Component | Test evidence | Scope |
|---|---|---|
| Edge contracts, policy fixture, arbitration, command gates, storage and mocked sync | 26 Python unit tests passed | Local CPU tests; fake sensors/mocked outputs/network only |
| Edge Python compilation | `python3 -m compileall -q edge/cieq` passed | Syntax check only |
| JSON contract/config validation | 12 JSON files parsed | Syntax only; does not establish physical wiring |
| Flutter / API / MongoDB | Not run successfully | Flutter pub and npm dependency resolution were unavailable |

## Safe physical sequence for the operator

Follow [PI_SETUP.md](PI_SETUP.md) from the Pi/laptop network. First establish SSH and record OS/architecture/time/power. Run `cieq test-i2c`, then separate physical sensor reads and a combined `cieq sample`. Only use the physical sensor flag for read-only acquisition. Configure and verify MQ divider/calibration from measured voltages. Inspect `vcgencmd get_throttled` and resolve active undervoltage before any motor power. Servo tests require both the interactive `--confirm-physical` flow and `--unloaded` while a person is physically present; they were not run as part of this work.
