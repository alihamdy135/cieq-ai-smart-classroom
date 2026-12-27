# CIEQ-AI Smart Classroom

CIEQ-AI collects room readings on a Raspberry Pi, stores events in a local SQLite outbox, and syncs them to the Next.js API and MongoDB over authenticated HTTPS. The Flutter web/Android client shows room-001 readings, recent history, notifications, device status, and authenticated teacher messages. Public classroom viewing is read-only; messages never create hardware commands.

## Project map

```text
app/mobile/       Flutter web and Android app
backend/          Next.js API, Firebase Auth verification and MongoDB
contracts/v1/     JSON schemas, OpenAPI and fixtures
edge/             Raspberry Pi drivers, local rules, SQLite outbox and sync
hardware/         BCM wiring and readiness evidence
infra/            local stack and CI/deployment configuration
docs/system/      implementation, commissioning, API and test reports
ml/               Agent A RL environment and exported candidate
```

## Current hardware profile

| Device | Interface / pin | Current software behavior |
|---|---|---|
| BMP280 | I2C `0x76` | Temperature and pressure |
| BH1750 | I2C `0x23` | Illuminance in lux |
| ADS1115 + MQ-135 | I2C `0x48`, A0 | Ten-sample median; 0.250–0.350 V maps to a relative 0–100 index after divider and direction verification |
| Analog sound module | ADS1115 A1 | 0.14–3.8 V maps to relative 0–100 after divider verification; not dBA |
| PIR | BCM17 | Motion history; no headcount claim |
| Fan relay | BCM22, physical pin 15 | GPIO command only; relay readiness stays false until checked onsite |
| LED strip relay | BCM27, physical pin 13 | GPIO command only; relay readiness stays false until checked onsite |
| Window servos | BCM12 / BCM16, physical pins 32 / 36 | Open-loop angle commands; window position is unknown without feedback |

The model action order remains `[fan, light, window1, window2]` and its 41-feature input is unchanged. RL inference is shadow-only. The current deterministic Pi conditions generate local proposals; no real output is enabled by the checked-in configuration. The learned policy does not operate physical outputs.

## Local mock run

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq sample
python3 -m edge.cieq run --sample-interval 5 --log-interval 10 --control-interval 60 --sync-interval 45
python3 -m unittest discover -s edge/tests -v
```

Mock readings are labeled simulated and do not represent the classroom.

## Pi install and sensor checks

Use a local checkout of the reviewed branch, install the Pi requirements into the project venv, and verify the wiring before enabling sensor access. Physical reads are opt-in:

```bash
export CIEQ_MODE=physical
export CIEQ_PHYSICAL_SENSORS=1
export CIEQ_HARDWARE_CONFIG=/etc/cieq/hardware.json
python3 -m edge.cieq test-i2c
python3 -m edge.cieq test-sensor bmp280 --physical
python3 -m edge.cieq test-sensor bh1750 --physical
python3 -m edge.cieq test-sensor ads1115 --physical
python3 -m edge.cieq test-sensor mq135 --physical
python3 -m edge.cieq test-sensor pir --physical
python3 -m edge.cieq test-sensor sound --physical
python3 -m edge.cieq sample
```

The sample intervals are 5 seconds for acquisition, 10 seconds for SQLite telemetry, 60 seconds for shadow inference, and 45 seconds for synchronization. Do not enable a relay or servo until local supervised verification establishes wiring, polarity, 3.3 V compatibility, power health, external supplies, and safe servo endpoints. No physical verification is claimed by this repository update.

## Firebase Hosting update

For the public read-only classroom application, build from `app/mobile` with the live API URL and public guest view enabled:

```bash
cd app/mobile
flutter pub get
flutter build web --release \
  --dart-define=CIEQ_MODE=live \
  --dart-define=CIEQ_PUBLIC_GUEST=true \
  --dart-define=CIEQ_PUBLIC_ROOM_ID=room-001 \
  --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
cd ../..
firebase deploy --only hosting --project cieq-ai-smart-classroom
```

This manual command updates the production Hosting channel after `firebase login`. The GitHub workflow uses a protected `firebase-production` environment and only deploys from `main` when its approval variable and client/API configuration are present. It is not triggered by a feature-branch push.

To build an Android APK with the same public room view, use the same Dart defines and run `flutter build apk --release` from `app/mobile`. CI publishes a test release APK at `app/mobile/build/app/outputs/flutter-apk/app-release.apk`; the current Android Gradle config uses the debug signing key, so this is not a store-release artifact.

## Evidence and limitations

The attached brief changed the hardware map from earlier revisions. The current code validates software behavior only. It does not verify the Pi wiring, sensor calibration, relay polarity, supplies, servo movement, Vercel/MongoDB production connectivity, or Firebase deployment. See [system implementation](docs/system/SYSTEM_IMPLEMENTATION.md), [hardware report](docs/system/HARDWARE_TEST_REPORT.md), [Pi setup](docs/system/PI_SETUP.md), and [API contract](docs/system/API.md) for exact status.
