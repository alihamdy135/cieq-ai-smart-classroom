# CIEQ-AI Smart Classroom

CIEQ-AI monitors environmental conditions and offers supervised four-output classroom control. Flutter uses the Next.js API and MongoDB; the Raspberry Pi stores a local SQLite event/outbox and synchronizes over authenticated HTTPS. Model proposals, safety-filtered actions, acknowledged GPIO relay commands, commanded servo angles, and physical window positions are recorded separately.

## Project map

```text
app/mobile/       Flutter web and Android app
backend/          Next.js API, Firebase Auth verification and MongoDB
contracts/v1/     JSON schemas, OpenAPI and fixtures
edge/             Raspberry Pi drivers, arbitration, SQLite outbox and command sync
hardware/         BCM wiring and readiness evidence
infra/            local stack and CI/deployment configuration
docs/system/      implementation, commissioning, API and test reports
ml/               Agent A RL environment and exported candidate
```

## Hardware and action contract

- Sensors: BMP280 (`0x76`), BH1750 (`0x23`), ADS1115 (`0x48`, A0) + MQ-135, PIR BCM17, and an ALSA/I2S or explicitly enabled mobile microphone.
- Outputs: fan relay IN1 BCM27, LED strip relay IN2 BCM22, window servo 1 BCM13, window servo 2 BCM26. I2C is BCM2/3.
- Policy features retain their frozen 41-value order. Action order is exactly `[fan, light, window1, window2]`.
- Fan/LED values indicate GPIO relay command state only; no load feedback is installed. Servo angles are commanded values; physical window position remains unknown.
- MQ-135 index stays unavailable until the divider and calibration are verified. Ten-sample median; 0.250–0.600 V maps to API index 0–100; RL feature divides by 100 once. No CO2 accuracy claim.
- Model `cieq-full-control-ppo-seed42-v1.1.0` loads with the exact four-action order and stays in shadow. Its artifact is executable, but `safety_gate_passed` is false, no model is selected, physical control is not approved, and automatic outputs remain disabled.

## Local mock commands

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq sample
python3 -m edge.cieq run --sample-interval 5 --log-interval 10 --control-interval 60 --sync-interval 45
python3 -m unittest discover -s edge/tests -v
```

Mock values are labelled simulated and never describe live classroom measurements.

## Raspberry Pi setup and test commands

After copying the reviewed branch and installing Pi-compatible dependencies, verify wiring and config onsite before enabling outputs:

```bash
python3 -m edge.cieq test-i2c
python3 -m edge.cieq test-sensor bmp280 --physical
python3 -m edge.cieq test-sensor bh1750 --physical
python3 -m edge.cieq test-sensor ads1115 --physical
python3 -m edge.cieq test-sensor mq135 --physical
python3 -m edge.cieq test-sensor pir --physical
python3 -m edge.cieq test-sensor microphone --physical
python3 -m edge.cieq test-actuator fan --target on --confirm-physical
python3 -m edge.cieq test-actuator light --target on --confirm-physical
python3 -m edge.cieq test-actuator both-windows --target open --unloaded --confirm-physical
python3 -m edge.cieq test-system --confirm-physical
```

Actuator commands require a person at the Pi, verified relay polarity/interface/supplies, external servo supply, measured endpoints, no active undervoltage, and the protected local hardware config. Do not run physical output tests remotely. Commands above are instructions; no physical test is claimed as complete.

See [Pi setup](docs/system/PI_SETUP.md) for `Shepl` Wi-Fi, I2C and ALSA commissioning, credentials, and systemd setup. Never commit `.env`, device tokens, service keys or database URLs.

## Application build and deployment

```bash
cd app/mobile
flutter pub get
flutter analyze
flutter test
flutter build web --release \
  --dart-define=CIEQ_MODE=live \
  --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
```

Android package instructions and CI deployment gates are in [deployment docs](docs/system/DEPLOYMENT.md). The app/API changes are not deployed by this update. Firebase Hosting and the current Vercel production API must be checked against the integration branch before live mode.

## Current evidence

The integration implementation is under `feat/app-edge-cloud`. Physical wiring and Pi tests were not verified in this session; production API and Firebase deployments were not updated. The current RL package is executable for shadow inference, but release safety and physical approval gates are false. Detailed status and next checks are in `docs/system/SYSTEM_IMPLEMENTATION.md` and `docs/system/HARDWARE_TEST_REPORT.md`.
