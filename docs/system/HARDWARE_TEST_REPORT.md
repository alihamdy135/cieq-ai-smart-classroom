# Hardware test report

Report date: 2026-12-27. This is the evidence available to the current integration session. No Pi shell, attached hardware, or supervised actuator station was accessible, so the table records unverified checks without inventing measurements.

## Target profile from the attached brief

| Component | Expected connection | Software test | Actual result |
|---|---|---|---|
| BMP280 | I2C `0x76` | `python -m edge.cieq test-sensor bmp280 --physical` | Not run; no measured temperature/pressure |
| BH1750 | I2C `0x23` | `python -m edge.cieq test-sensor bh1750 --physical` | Not run; no measured lux |
| ADS1115 | I2C `0x48` | `python -m edge.cieq test-sensor ads1115 --physical` | Not run; no ADC values |
| MQ-135 | ADS1115 A0 with verified divider | `python -m edge.cieq test-sensor mq135 --physical` | Not run; divider/direction and response not verified |
| Analog sound module | ADS1115 A1 with verified divider | `python -m edge.cieq test-sensor sound --physical` | Not run; no calibrated relative index |
| PIR | BCM17, physical 11 | `python -m edge.cieq test-sensor pir --physical` | Not run; no motion sample |
| Fan relay IN1 | BCM22, physical 15 | supervised fan test | Not run; interface, polarity, supply, and load unverified |
| LED strip relay IN2 | BCM27, physical 13 | supervised light test | Not run; interface, polarity, supply, and load unverified |
| Servo 1 | BCM12, physical 32 | supervised unloaded window 1 test | Not run; prior results for older GPIO assignments do not establish this pin |
| Servo 2 | BCM16, physical 36 | supervised unloaded window 2 test | Not run; prior results for older GPIO assignments do not establish this pin |
| Both servos | BCM12 and BCM16 | supervised `both-windows` test | Not run |
| Combined sensors and actuators | All listed paths | `python -m edge.cieq test-system --confirm-physical` | Not run |
| Pi power | `vcgencmd get_throttled` | checked before output initialization | Not available; active undervoltage status unknown |

## Software and power interlocks

The example config leaves relay polarity, relay interface compatibility, external fan/light supplies, ADC dividers, servo power, and servo endpoint values unverified. Output availability therefore remains false. The code refuses physical output initialization unless the operator opts in, the supervised confirmation matches, the Pi power check has no active undervoltage, and each output's readiness fields are set in the protected local configuration.

Use externally rated supplies for fan, LED strip, and servos. Do not power loads from Pi GPIO. Confirm the relay board accepts 3.3 V logic and check polarity with loads disconnected. Measure servo endpoints with the horns/linkages unloaded before any supervised movement. Keep a local power disconnect available. Never infer physical fan/strip operation from GPIO state or window position from commanded angle.

## Evidence to append onsite

Save the actual command output, timestamp, device path, sensor value, quality flag, supply notes, and pass/fail outcome for each check above. Do not paste Wi-Fi passwords or tokens into logs. The present report has no physical measurements and no physical pass claims.
