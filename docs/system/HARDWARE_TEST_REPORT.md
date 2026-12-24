# Hardware test report

## Result

No physical Raspberry Pi or sensor was reachable from this laptop. `cieq-pi.local` and `pi.local` did not resolve, and there was no verified SSH host/user. No Wi-Fi profile, OS file, overlay, GPIO, relay, servo, buzzer, or power rail was changed or actuated. All executed edge tests used deterministic fake drivers.

## Evidence table

| Component | Software/mock evidence | Physical evidence | State / blocker |
|---|---|---|---|
| BMP280 | Driver path and mock test exist | None | Address, wiring and live read not verified |
| DHT11 | Driver path and mock test exist | None | Pin and live read not verified |
| BH1750 | Driver path and mock test exist | None | I2C address and live read not verified |
| ADS1115 / MQ-135 | Driver preserves ADC/relative-index distinction | None | Divider voltage and MQ calibration not verified; no CO₂ claim |
| PIR | Motion semantics coded | None | GPIO and observation window not verified; not headcount |
| Dual I2S microphones | Stereo dBFS capture code exists | None | OS overlay/card and two-mic capture not verified; SPL calibration absent |
| OLED | CLI reports unavailable | None | OLED driver not wired into sampling/runtime |
| Fan/light relays | Gated output class exists | None | Relay interface and active polarity unverified; no driver call from runtime |
| SG90/windows | PCA9685 and switch-gated method exists | None | One limit switch missing; endpoints/pulse widths/clearance/rails not measured |
| Four buzzers | Pins and gated output setup exist | None | Two NPN driver stages missing; output path disabled |
| SQLite/outbox | Atomic insert, replay conflict, restart and partial ACK tests pass | N/A | Local mock-only evidence |
| Pi service/network | Service example and setup notes authored | None | Pi/Wi-Fi/SSH unavailable |

## Local commands executed

```text
python3 -m unittest discover -s edge/tests -v — 13 passed
python3 -m compileall -q edge — passed
```

These results are software tests only. They are not sensor calibration or hardware commissioning evidence.

## Required supervised next steps

1. Record actual Pi host/account, OS release, arm architecture, disk, power/throttle state, time and SSH key status.
2. Verify Wi-Fi `Shepl`, country `EG`, autoconnect, route, DNS, HTTPS and reboot recovery while Ethernet/console remains available.
3. Resolve supported I2S overlay/card based on the installed OS overlay README; capture a bounded stereo test without saving PCM.
4. Add the missing two NPN stages and one limit switch. Identify an electrically suitable relay interface. Inspect 3.3 V logic, MQ divider, pull-ups, power rails, fusing, current, mechanical travel and emergency disable.
5. Commission each sensor read-only, record quality/calibration/sample time, then verify each output path with motors/loads isolated and a supervising person present. Do not enable auto mode based on mock results.
