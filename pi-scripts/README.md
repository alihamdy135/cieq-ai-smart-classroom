# Raspberry Pi scripts

This is a read-only source snapshot of the full four-output edge runtime at integration commit e6bfaed30f07cbd29d80e3eb30f7fca7c670afee, not a direct copy of the current Raspberry Pi filesystem. The original repository paths on the integration branch remain unchanged.

- `edge/cieq/`: physical sensor drivers, model loading, preprocessing, safety controller, SQLite, HTTPS sync, command polling and CLI.
- `edge/config/`: example hardware configuration; commissioning flags remain off.
- `edge/tests/`: automated tests.
- `edge/systemd/`: example service.
- `contracts/`: matching API and feature schemas.
- `docs/system/`: installation, hardware tests and integration documentation.
- `ml/results/rl/full_control/deployment/`: identical model export snapshot retained at the expected relative path for the edge tests.
- `legacy/`: standalone reconstruction of the original v1.0 PPO local adapter, preserved for comparison only.

The current four-actuator order is [fan, light, window1, window2]. BCM pins: fan relay IN1=27, light relay IN2=22, servo1=13, servo2=26, PIR=17. Verify against physical wiring. BMP280 0x76, BH1750 0x23, ADS1115 0x48 A0 for MQ-135. MQ-135 reference voltage range 0.250–0.600 V; calibration direction must be verified. No DHT11, LDR, OLED, buzzer, push buttons or limit switches are required. A microphone requires a verified source; INMP441 is I2S.

From this directory, after activating the Pi virtual environment:

```bash
cd pi-scripts
python -m edge.cieq status
python -m unittest discover -s edge/tests -v
```

For the live Pi deployment follow [docs/system/PI_SETUP.md](docs/system/PI_SETUP.md). The v1.1.0 candidate is shadow-only. Do not run physical actuator tests remotely or bypass hardware commissioning. Keep automatic output disabled. Do not copy device tokens, .env files, databases, or recorded audio into this public repository.

Standalone scripts and ZIPs previously transferred to the Pi may differ from this Git snapshot. Archive actual on-device files separately after reviewing them for secrets; never describe a reconstructed script as a verified copy from the Pi.
