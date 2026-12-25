# CIEQ-AI Smart Classroom

CIEQ-AI monitors classroom conditions and proposes safe window-servo requests. The Flutter application uses a Next.js API and MongoDB; the Raspberry Pi keeps a SQLite event/outbox copy and syncs over HTTPS. Model proposals, allowed requests, servo angle commands, and confirmed physical window position are separate records.

The current implementation profile uses a Raspberry Pi 3 Model B+, BMP280, BH1750, ADS1115 + MQ-135, PIR, a microphone source (Pi ALSA/INMP441 or an explicitly enabled mobile microphone), and two window servos. No fan, light strip, relay, DHT11, LDR, OLED, button, buzzer, or limit switch is required.

## Project map

```text
app/mobile/       Flutter web and Android UI
backend/          Next.js API, Firebase Auth verification and MongoDB access
contracts/v1/     JSON schemas, OpenAPI and golden fixtures
edge/             Python drivers, arbitration, SQLite outbox and command sync
hardware/         Final pin map and commissioning evidence
infra/            local stack and CI/deployment configuration
docs/system/      implementation, Pi setup, API, deployment and test reports
ml/               Agent A's RL work; feature and action contracts remain frozen
```

The model input remains the existing ordered 41-feature contract. Action order remains exactly `[fan, light, window1, window2]`; the edge and API force fan/light entries to zero because those outputs are unavailable. The servo layer stores requested angle commands separately from actual window position. With no mechanical feedback, physical position remains `unknown`.

## Local mock run

Use Python 3.11+ for the edge runtime, Node 24 for the API, and the pinned Flutter SDK from `.flutter-version`.

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq test-sensor bmp280
python3 -m edge.cieq sample
python3 -m edge.cieq sync --once
python3 -m unittest discover -s edge/tests -v
```

Mock sensor samples are explicitly marked `simulated`. Missing sensors stay null with quality flags; no physical sensor value is invented. Use a disposable database during development:

```bash
CIEQ_DB_PATH=/tmp/cieq-edge.sqlite3 python3 -m edge.cieq run \
  --sample-interval 5 --log-interval 10 --control-interval 60 --sync-interval 45
```

The default edge mode is mock and the policy stays in shadow. The SQLite database uses WAL and an outbox. Events are queued locally, sync is retried with backoff, and per-event ACKs are durable. Device configuration and commands are polled through the authenticated API. A command is idempotently recorded before any execution; after a restart during an output command, the edge reports a fault and does not repeat the servo movement.

## Backend and MongoDB

```bash
docker compose up -d mongo
cd backend
npm install
cp .env.example .env.local
npm run db:migrate
npm run dev
```

The API verifies Firebase ID tokens and room ACLs. Device requests use a separate scoped token. Mobile microphone submissions contain only a dBFS feature and timestamp; raw audio is never sent. Use an isolated Mongo database and Firebase Auth emulator for local integration. Set secrets only in environment settings, never in the app or repository.

## Flutter web and Android

```bash
cd app/mobile
flutter pub get
flutter analyze
flutter test
flutter build web --release \
  --dart-define=CIEQ_MODE=live \
  --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
```

The current UI shows temperature, pressure, light, relative gas index, noise dBFS, motion/occupancy, Pi status, sensor health, and requested servo states. Mobile microphone monitoring is opt-in and requires microphone permission. It processes PCM in memory into a short dBFS feature and discards the PCM. It is not calibrated dBA. High temperature, high relative gas index, excessive noise, sensor faults, Pi offline, and rejected/faulted servo requests appear as in-app notifications.

Automatic mode stays locked pending an approved deployable policy and completed supervised physical commissioning. Manual mode sends an expiring request; the Pi must also be locally armed after commissioning. Offline app requests are not shown as executed.

## Raspberry Pi 3B+ target map

| Device | Pin/address |
|---|---|
| I2C SDA/SCL | BCM 2/3, physical 3/5 |
| BMP280 | I2C `0x76` |
| BH1750 | I2C `0x23` |
| ADS1115 + MQ-135 | I2C `0x48`, A0 |
| PIR | BCM 17, physical 11 |
| Window 1 servo signal | BCM 13, physical 33 |
| Window 2 servo signal | BCM 26, physical 37 |

Review [final wiring and readiness](hardware/WIRING_AND_READINESS.md) before connecting or powering anything. The MQ-135 needs a verified divider and remains an uncalibrated relative index until configured. Servo endpoints and external power are not assumed. Do not test a loaded servo until rails, travel and supervision are checked.

On the Pi after copying the repository and installing the ARM packages, set `CIEQ_MODE=physical` and `CIEQ_PHYSICAL_SENSORS=1` for read-only collection. The individual commands now report explicit checks and fail when an expected sensor value is missing:

```bash
python3 -m edge.cieq test-i2c
python3 -m edge.cieq test-sensor bmp280 --physical
python3 -m edge.cieq test-sensor bh1750 --physical
python3 -m edge.cieq test-sensor ads1115 --physical
python3 -m edge.cieq test-sensor mq135 --physical
python3 -m edge.cieq test-sensor pir --physical
python3 -m edge.cieq test-sensor microphone --physical
python3 -m edge.cieq sample
```

These commands have not been run against the Pi in this work session. A supervised unloaded servo test requires an interactive terminal, the `--unloaded` and `--confirm-physical` flags, no active power fault, measured/clamped servo endpoints, external servo power verification, and local physical-output enablement. Do not use the test command remotely.

## Verification status

- Python edge contract, SQLite, arbitration, command gates and fake-driver suite: 26 tests pass locally with `python3 -m unittest discover -s edge/tests -q`.
- `python3 -m compileall -q edge/cieq` and syntax parsing of 12 contract/config JSON files pass.
- Physical Pi access: blocked from this session by the environment's socket/network restriction. No real sensor readings or servo moves are claimed.
- Backend and Flutter package resolution/build: registry access is blocked in this session; full lint/build and dependency lock review remain to run with network access.
- Firebase/Vercel/MongoDB deployment: existing project URLs are documented elsewhere; this change does not claim a deployment of the final hardware UI or API changes.

Read [system implementation](docs/system/SYSTEM_IMPLEMENTATION.md), [Pi setup](docs/system/PI_SETUP.md), [API](docs/system/API.md), [deployment](docs/system/DEPLOYMENT.md), [hardware test report](docs/system/HARDWARE_TEST_REPORT.md), and [integration report](docs/system/INTEGRATION_REPORT.md) for detailed evidence and blockers.
