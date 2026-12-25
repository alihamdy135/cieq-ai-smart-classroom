# CIEQ-AI final wiring and readiness

This map is the implementation target. It is not evidence that the Pi wiring has been physically verified. No voltage, I2C address, microphone card, servo endpoint, or motor movement is claimed as measured from this work session.

## Active component profile

| Component | Interface | BCM GPIO / physical pin | Address / input | Code status |
|---|---|---:|---|---|
| BMP280 | I2C | SDA 2 / pin 3; SCL 3 / pin 5 | `0x76` | Read-only driver; physical scan pending |
| BH1750 | I2C | SDA 2 / pin 3; SCL 3 / pin 5 | `0x23` | Read-only driver; physical scan pending |
| ADS1115 + MQ-135 | I2C + analog | SDA 2 / pin 3; SCL 3 / pin 5 | ADS `0x48`, A0 | Read-only raw ADC path; relative index stays uncalibrated until divider and calibration are recorded |
| PIR | GPIO input | BCM 17 / pin 11 | 3.3 V logic | Motion history and vacancy grace; not a people counter |
| Microphone | ALSA capture or app microphone | ALSA card/device, or mobile browser/Android permission | Mono/stereo supported | dBFS features only; PCM is not retained or uploaded |
| Window 1 servo | PWM signal | BCM 13 / pin 33 | Configured angle endpoints | Output disabled until rail and angle checks are set in local config |
| Window 2 servo | PWM signal | BCM 26 / pin 37 | Configured angle endpoints | Output disabled until rail and angle checks are set in local config |

The policy input remains 41 ordered features. The action vector remains `[fan, light, window1, window2]`. Fan and light are unavailable, and API and edge gates force those action entries to zero. Without limit switches or another feedback sensor, the system records commanded servo angles separately and keeps physical window position `unknown`.

## Pin map review

The listed pin assignments do not overlap: the I2C bus uses BCM 2/3, PIR uses BCM 17, and the servo signals use BCM 13/26. Confirm the physical header numbering and ground before powering any signal. The Pi uses 3.3 V GPIO; never put a 5 V signal on an input pin.

## Electrical and calibration checks before servo power

- Keep each servo on a separate regulated supply sized for its stall current. Do not power servos from a Pi GPIO, breadboard power path, or an unverified Pi 5 V budget. Join signal and supply ground according to the servo and supply datasheets.
- Before enabling the servo path, check for current undervoltage/throttling with `vcgencmd get_throttled`. Any active fault blocks a movement test. Investigate a historical undervoltage flag before relying on the supply.
- Disconnect the servo horn/linkage for the first movement test. Confirm the external supply and polarity, then measure safe closed/open angles and pulse widths for each servo. Do not assume 0° and 180° are safe mechanical endpoints.
- The application does not show a window as open/closed from a commanded angle. No limit switch or position feedback is in this profile.
- Verify the MQ-135 module output at the divider and ADS1115 A0. The ADS input must stay within its supply range (at most 3.3 V here). Record the divider ratio; `gas_baseline_v` and `gas_span_v` are ADC-side voltages after the divider. The app calls the resulting number a relative gas index, never CO₂.
- Use only 3.3 V-compatible I2C pull-ups. Check the combined pull-up resistance if multiple breakout boards include resistors.
- For an INMP441, inspect the Pi OS release's installed overlay documentation and `arecord -l`/`arecord -L`. A configured ALSA capture card must exist before enabling `microphone_source=alsa_i2s`. Do not treat an I2S boot parameter by itself as a working sound card.

## Explicitly excluded

DHT11, LDR, OLED, buzzers, push buttons, fan, relays, LED strip and limit switches are not part of this deployment profile. The software must not require or label those devices as active.

## Readiness record

| Check | Result |
|---|---|
| Proposed BCM/physical pin mapping reviewed for code collisions | Pass (static review only) |
| Actual Pi header wiring verified | Not verified in this session |
| BMP280/BH1750/ADS1115 I2C addresses detected on Pi | Not tested; Pi SSH probe was blocked by session networking |
| MQ-135 divider voltage and calibration | Not measured; gas index remains uncalibrated |
| PIR grace behavior on physical input | Not tested |
| ALSA microphone capture source/card | Not tested; set card/device after checking installed OS |
| Servo power, pulse bounds, endpoints, clearance | Not tested; physical outputs remain disabled |
| Servo movement | Not performed |
