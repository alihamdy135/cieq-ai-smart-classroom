# CIEQ-AI full four-output wiring and readiness

This is the software target map, not proof that the connected Pi matches it. No GPIO, relay polarity, external rail, or load behavior was physically inspected in this session.

## Pin and interface map

| Component | BCM GPIO | Physical header pin | Interface / address | Driver readiness gate |
|---|---:|---:|---|---|
| I2C SDA | 2 | 3 | I2C bus 1 | 3.3 V compatible pull-ups |
| I2C SCL | 3 | 5 | I2C bus 1 | 3.3 V compatible pull-ups |
| BMP280 | — | — | `0x76` | I2C scan + independent read |
| BH1750 | — | — | `0x23` | I2C scan + independent read |
| ADS1115 | — | — | `0x48`, A0 | I2C scan, gain and voltage ceiling |
| MQ-135 | — | — | ADS1115 A0 | Verified divider; 10-sample median; 0.250–0.350 V module range |
| Analog sound module | — | — | ADS1115 A1 | Verified divider; 0.14–3.8 V mapped to relative index |
| PIR | 17 | 11 | 3.3 V GPIO input | Motion history and occupancy grace |
| Fan relay IN1 | 22 | 15 | Binary relay output | 3.3 V interface, polarity, external fan supply verified |
| LED Strip relay IN2 | 27 | 13 | Binary relay output | 3.3 V interface, polarity, external strip supply verified |
| Servo 1 / window 1 | 12 | 32 | PWM signal | Separate servo rail, common ground, measured pulse/angle endpoints |
| Servo 2 / window 2 | 16 | 36 | PWM signal | Separate servo rail, common ground, measured pulse/angle endpoints |

No DHT11, LDR, OLED, buzzer, push buttons or limit switches are required. GPIO numbering is BCM.

## Electrical interlocks

- The relay driver keeps both relay outputs inactive at process start and on process close. It will not open a relay channel until its polarity and 3.3 V interface have been checked and the matching external load supply is marked verified in the local, protected hardware config.
- Never connect a relay module that drives 5 V into a Pi GPIO. Confirm the exact relay board input circuit and use an appropriate transistor/level interface if required.
- Fan, LED strip and servos use correctly rated separate supplies. Do not power loads through GPIO or a breadboard high-current path. Check fuse, current and common-ground requirements from the component datasheets.
- `vcgencmd get_throttled` is checked before output initialization and before each requested output change. Active undervoltage blocks output commands. Historical flags are reported for investigation.
- Servo endpoints and pulse bounds are measured and clamped before commissioning. The first test is unloaded and supervised. No mechanical position feedback exists; commanded angles do not prove a window reached an endpoint.
- Fan/LED state is only the GPIO relay command state. There is no current, rotation, or illumination feedback sensor.
- MQ-135 module voltage is converted to the verified ADS-side/module ratio, median-filtered over exactly 10 samples, then mapped to API relative index 0–100 using 0.250–0.350 V. The normalized RL feature is API index / 100 exactly once. No CO2 accuracy is claimed.
- The A1 sound input is converted from a verified divider to a relative 0–100 index; thresholds are >30% active and <25% clear. It is not dBA and no raw audio is stored.

## Readiness gates

The example config leaves the relay interface/polarity, all external supplies, MQ divider, and servo endpoints unverified. Therefore physical output availability is false by default and automatic mode is locked. Enable each output separately only after the corresponding wiring and electrical check has been recorded. A partial hardware installation produces per-output availability rather than an assumed all-ready mask.

| Check | Evidence status |
|---|---|
| BCM-to-physical pin map checked for internal collision | Static review only; no conflicts found |
| Actual Pi wiring checked against this map | Not verified in this session |
| Relay IN1/IN2 polarity and 3.3 V interface | Not verified |
| External fan, strip, and servo supplies/current ratings | Not verified |
| Fan and LED ON/OFF | Not run |
| Both servos together | Not run |
| Combined sensor and actuator operation | Not run |
| I2C sensor values, MQ/sound calibration, and PIR | Not independently measured in this session |

Use `python3 -m edge.cieq test-actuator ...` only from an interactive Pi terminal with a supervisor beside the hardware. Do not run it remotely. `test-system --confirm-physical` is a separate supervised all-output test and refuses unless all four paths are commissioned.
