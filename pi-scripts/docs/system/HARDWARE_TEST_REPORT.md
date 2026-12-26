# Hardware test report

Report date: 2026-12-25. This report records evidence available to the integration session; it does not infer a pass from the user's statement that earlier individual sensor and servo tests were completed.

## Static and software checks

| Component/check | Software path | Result in this session |
|---|---|---|
| I2C bus / BMP280 / BH1750 / ADS1115 | `cieq test-i2c`, `cieq test-sensor ... --physical` | Not run on Pi; SSH socket unavailable to executor |
| MQ-135 | ADS voltage, divider ratio, 10-sample rolling median, 0.250–0.600 V relative scale | Implemented; no divider or physical voltage evidence, remains unavailable/uncalibrated |
| PIR | Motion history and configurable vacancy grace | Implemented; no physical motion test |
| Microphone | ALSA capture and dBFS reduction in memory | Implemented; actual ALSA/INMP441 source not verified |
| Fan relay IN1 / GPIO27 | Fail-inactive GPIO output with per-channel polarity/interface/supply gates | Implemented; not physically toggled |
| LED Strip relay IN2 / GPIO22 | Fail-inactive GPIO output with per-channel polarity/interface/supply gates | Implemented; not physically toggled |
| Servo 1 / GPIO13 | Clamped measured-angle output and dwell interlock | Implemented; no endpoint or movement evidence |
| Servo 2 / GPIO26 | Clamped measured-angle output and dwell interlock | Implemented; no endpoint or movement evidence |
| Both servos together | `cieq test-actuator both-windows --target open --unloaded --confirm-physical` | Not run |
| Combined sensors + all four outputs | `cieq test-system --confirm-physical` | Not run; refuses unless all readiness flags are verified |
| Active undervoltage check | `vcgencmd get_throttled` before output initialization/action | Not available in this session; must pass on Pi before output testing |

## Hardware evidence

No measured temperature, pressure, lux, ADC voltage, gas response, noise, PIR state, relay state, power rail, or servo movement is recorded here. No physical output was actuated by this session. The example config keeps relay polarity and 3.3 V compatibility false, external load supplies false, MQ divider false, and servo endpoints/power false. Physical output availability is consequently false until an on-site supervised operator verifies and records each property.

The original hardware test result logs from the user's earlier test session were not attached as files. Add the actual raw CLI output and measured values to this report after the Pi is reachable; do not replace missing measurements with sample values.
