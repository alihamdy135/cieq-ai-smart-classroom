# CIEQ-AI Smart Classroom

CIEQ-AI is an offline-capable classroom environment monitoring and supervised control project. The Flutter app shows room telemetry and teacher feedback; a Next.js API authorizes room and device requests; a Raspberry Pi edge process records events locally and syncs them over HTTPS. Policy proposals are separate from acknowledged device state. Firebase Hosting is live at [cieq-ai-smart-classroom.web.app](https://cieq-ai-smart-classroom.web.app). This branch adds guest read/write access scoped to room-001; manual fan, light, and window commands remain blocked until supervised hardware commissioning. The API and Firebase updates are on the feature branch and have not been deployed to production. The preview overview route returned HTTP 200 with no room-001 telemetry. No Pi connection, physical sensor reading, or actuator operation is claimed.

The app uses the attached design’s charcoal surfaces with coral, cool blue, mint, and amber accents. All interface tokens live in `app/mobile/lib/theme/cieq_palette.dart`.

## Architecture and folders

```text
app/mobile/       Flutter web and Android app, including room-001 guest mode
backend/          Next.js Node API, MongoDB access, Firebase and device auth
contracts/v1/     JSON schemas, OpenAPI and simulated golden event fixture
edge/             Python edge contract, safety arbiter, SQLite outbox and drivers
hardware/         Wiring and component readiness record
infra/            Local stack and CI/deployment configuration
docs/system/      Implementation, commissioning and deployment reports
ml/               Agent A-owned RL environment, mock and policy export work
```

The shared action vector remains `[fan, light, window1, window2]`. The 41-feature policy order is frozen in `contracts/v1/policy-features.json`. Missing sensor values remain `null` with quality flags. CIEQ is an environmental score with coverage, not model accuracy. Motion means recent PIR motion, not headcount. MQ-135 is a raw ADC value and calibrated relative gas index only; it is not a CO₂ measurement. Noise is uncalibrated dBFS until microphone calibration is completed. The ML assets in `ml/results/` are synthetic research artifacts and must not be shown as live classroom performance.

## Laptop prerequisites

Version pins are in `.nvmrc`, `.flutter-version`, `backend/package.json`, `app/mobile/pubspec.yaml`, and `edge/requirements*.txt`. The intended CI versions are Node 24.20.0, Flutter 3.50.0 and Python 3.11.11. The project owner installed Flutter 3.50.0 / Dart 3.14.0 under `$HOME/develop/flutter-3.50.0` and restored Flutter dependencies. Firebase CLI 16.0.1 is installed under `$HOME/.local/share/firebase-cli` and authenticated to the CIEQ Firebase project.

Copy `.env.example` to `backend/.env.local` for local API configuration. Keep real credentials in untracked environment files or an approved secret manager. `backend/.env.example` uses Firebase Auth Emulator settings, a local Mongo URL and placeholder salts. The mock UI needs no credentials.

## Start the simulated edge path

```bash
python3 -m edge.cieq status
python3 -m edge.cieq diagnose
python3 -m edge.cieq test-sensor bmp280
python3 -m edge.cieq sample
python3 -m edge.cieq sync --once
python3 -m unittest discover -s edge/tests -v
```

The default edge mode uses deterministic fake readings and a local SQLite database at `edge/.local/cieq.sqlite3`. Override it with `CIEQ_DB_PATH=/tmp/cieq.sqlite3`. `cieq run` keeps the simulated shadow collector running and attempts bounded HTTPS sync every 45 seconds:

```bash
CIEQ_DB_PATH=/tmp/cieq.sqlite3 python3 -m edge.cieq run --sample-interval 5 --log-interval 10 --control-interval 60 --sync-interval 45
```

## Start the local API and Flutter mock

Docker is optional; the local MongoDB container is defined in `compose.yaml` and binds only to loopback.

```bash
docker compose up -d mongo
cd backend
npm install
cp .env.example .env.local
npm run db:migrate
npm run dev
```

In a second terminal, use Flutter 3.50.0 or newer with Dart 3.10:

```bash
cd app/mobile
flutter pub get
flutter run -d chrome --dart-define=CIEQ_MODE=mock
```

The mock UI displays a `SIMULATED` badge and does not call the API or imply a device connection. For a Firebase Auth Emulator integration run, start the emulator with the local Firebase CLI and build with `--dart-define=CIEQ_AUTH_EMULATOR_HOST=127.0.0.1`. To build the public guest app, use `--dart-define=CIEQ_MODE=live --dart-define=CIEQ_PUBLIC_GUEST=true --dart-define=CIEQ_PUBLIC_ROOM_ID=room-001 --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api`. Guest routes support room-001 only; settings, feedback, and safe mode/sync requests are public, while public fan/light/window requests are proposal-only and are never delivered to the Pi; admin actions remain gated. API health checks are `GET /api/v1/health` (liveness) and authenticated `GET /api/v1/health?detailed=1` (database readiness).

## Checks

```bash
python3 -m unittest discover -s edge/tests -v
python3 -m compileall -q edge
cd backend && npm run lint && npm test && npm run build
cd app/mobile && flutter analyze && flutter test && flutter build web --release
```

GitHub Actions runs backend, edge, Flutter web and Android checks. It also uploads an APK artifact. Firebase Hosting and Vercel deployment are separate from the local checks and require owner-configured credentials and approval. Current hardware and deployment evidence is recorded in `docs/system/`.

## Safety and current limits

The edge output constructor has explicit gates, but the live edge loop only records shadow decisions; it does not dispatch output commands. The actuator CLI remains blocked. The Pi is unreachable from this laptop; no real sensor, Wi-Fi, I2S overlay, or output test has been performed. Two buzzer NPN stages and one limit switch are known missing, and the relay interface/polarity still needs verification. Do not enable physical outputs until the supervised commissioning checklist is complete.

Read [the system implementation report](docs/system/SYSTEM_IMPLEMENTATION.md), [Pi setup](docs/system/PI_SETUP.md), [API notes](docs/system/API.md), [deployment notes](docs/system/DEPLOYMENT.md), [hardware evidence](docs/system/HARDWARE_TEST_REPORT.md), and [integration status](docs/system/INTEGRATION_REPORT.md) before connecting hardware or deploying.
