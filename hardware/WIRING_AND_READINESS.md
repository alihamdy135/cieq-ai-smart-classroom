# Wiring and readiness record

This map records code assumptions and required electrical checks. It is not evidence that the physical board matches this wiring. Do not connect or energize loads from the code map alone.

## Pin and bus assumptions in the driver

| Function | Code pin / address | Readiness |
|---|---|---|
| I2C bus | Raspberry Pi I2C bus 1 | Enable/measure and confirm every device is 3.3 V logic compatible |
| BMP280 | `0x76`, fallback `0x77` | Detect actual address; no live check |
| BH1750 | `0x23` | Detect actual address; no live check |
| ADS1115 | `0x48`, input A0 | Verify MQ output divider at worst-case sensor voltage and ADC input range |
| PCA9685 | `0x40` | Window path disabled until safe OE bias, measured pulses and all switches verified |
| DHT11 | GPIO4 | Pin/3.3 V signal path unverified |
| PIR | GPIO17 | Pin/voltage and warmup behavior unverified |
| Fan relay | GPIO27 | Interface/polarity unknown; inactive startup required |
| Light relay | GPIO26 | Interface/polarity unknown; binary on/off only |
| Buzzers 1–4 | GPIO22, GPIO23, GPIO24, GPIO25 | Two of four NPN stages are missing; buzzer path disabled |
| Window 1 | closed GPIO5, open GPIO6 | NC wiring and debounce must be tested; window travel disabled without both switches |
| Window 2 | closed GPIO13, open GPIO16 | One limit switch is missing; window travel disabled |
| Dual I2S mics | ALSA capture device configured in JSON | OS overlay/card is not verified; do not assume an I2S flag creates a card |

## Electrical rules

- Raspberry Pi GPIO is 3.3 V logic. Do not connect 5 V logic directly to a Pi GPIO input. Use proper level shifting where needed.
- Keep I2C pull-ups on the bus at a compatible voltage; avoid stacking pull-ups from multiple breakout boards without checking the total.
- Power the MQ-135 heater/module according to its board specification. Scale the analog output so the ADS1115 input never exceeds its configured supply/reference range; record divider values and measured maximum voltage.
- Use separate, rated rails for servos/motors and high-current loads. Join grounds only according to the reviewed interface design. Do not power motors or fans through Pi GPIO, a breadboard rail, or the Pi 5 V pin beyond its approved budget.
- Use a properly rated relay/driver module with known active polarity, flyback/suppression and isolation appropriate to the load. Until verified, relay outputs remain disabled.
- Wire each NC limit circuit so open wire/fault can be distinguished from an asserted limit. Debounce switches, reject contradictory open+closed states, serialize window travel, clamp endpoints and enforce a timeout.
- Four buzzers each need a transistor/NPN driver stage and suitable base resistor; the current inventory is short by two stages.
- Add a local emergency disable and safe startup bias. Verify fan/light inactive state before attaching loads.

## Readiness gaps

The Pi is not reachable from the laptop. Two NPN stages and one limit switch remain missing. Relay interface and polarity, rails, fuse/current ratings, servo endpoints, mechanism clearance, supported I2S overlay and sensor calibration are unknown. Therefore every physical output path is blocked and the application stays in mock/shadow mode.
