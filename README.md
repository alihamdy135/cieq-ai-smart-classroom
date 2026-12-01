# CIEQ-AI Smart Classroom Application

CIEQ-AI is a Flutter application for monitoring classroom environment sensors, reviewing history and model results, and sending control targets to a Raspberry Pi 3 Model B+. The interface follows the supplied dark charcoal/navy design with coral accents. The same Flutter project can build a mobile application and a Flutter web/PWA bundle for Firebase Hosting.

## Project layout

| Folder | Purpose |
|---|---|
| `app/mobile/` | Flutter app: live dashboard, cached readings, history, charts, analytics, controls |
| `backend/` | Next.js App Router API for Vercel; MongoDB telemetry and commands |
| `pi-agent/` | Raspberry Pi sensor upload, local control policy, and cloud command polling |
| `ml/` | Simulated scenario generation, Random Forest training, evaluation, and figures |
| `docs/` | Methodology, metrics, deployment and hardware notes |

## Dashboard screens

- **Live:** temperature, humidity, light, noise, MQ-135 ADC reading, PIR occupancy, environment classification, trend plots and a sensor-to-action link graph.
- **History:** timestamped readings from MongoDB, with locally cached readings available while offline.
- **Analytics:** seven test metrics, train/validation learning curve, all-metric curves, one-vs-rest ROC curves, confusion matrix, class counts, feature importance, and metric equations.
- **Controls:** fan and warm/cool lighting targets, buzzer mute, and command delivery state.

The app refreshes the cloud dashboard every five seconds and caches the latest data. Raspberry Pi control rules execute locally so internet loss does not stop the basic control loop. Cloud commands are queued on the app and retried when the API connection and Firebase sign-in are available.

## Model and results

Run from the repository root:

```bash
python3 ml/train.py
```

The script uses only the Python standard library. It generates a 6,000-row simulated dataset, stratifies it into 70% training, 15% validation and 15% test sets, chooses forest size/depth on validation data, then evaluates once on the held-out test split.

The current simulated test accuracy is **90.7%**. The remaining six metrics, results tables, class summary, dataset statistics, and figures are in `ml/results/`. These are simulation results only. They do not establish 85% accuracy on real classroom measurements. Do not report that number as validated project performance until the model has been trained and tested on measured classroom data with defensible Good / Moderate / Poor labels.

The closest public classroom benchmark found is the KU Leuven occupant-satisfaction dataset (6,834 assessments). It measures temperature, humidity, illuminance, sound and CO₂ with occupant satisfaction labels, but it lacks the project’s MQ-135 ADC data and PIR occupancy. CO₂ is not interchangeable with an MQ-135 raw reading. The public CSV download is included as a script but could not be fetched in this runtime. Source, license, file URL and limits are documented in `ml/data/README.md`.

## Local backend setup

Use Node.js 20.9 or later. Create `backend/.env.local` from `backend/.env.example`, then install and run:

```bash
cd backend
npm install
npm run dev
```

The API base is `http://localhost:3000/api`. Configure a MongoDB Atlas database and set:

- `MONGODB_URI`
- `MONGODB_DB=cieq_ai`
- `DEVICE_API_KEY` (long random secret shared with the Pi only)
- `APP_ORIGIN` (your Firebase Hosting origin)
- `FIREBASE_SERVICE_ACCOUNT` (JSON service account for verifying Firebase ID tokens)

Do not commit `.env.local`, service-account JSON, MongoDB credentials or the device key.

## Flutter app setup

Flutter is required to build or run the application. The current workspace did not include the Flutter SDK. After installing Flutter:

```bash
cd app/mobile
flutter pub get
flutter run -d chrome --dart-define=CIEQ_API_BASE_URL=http://localhost:3000/api
```

Set Firebase client configuration with compile-time `--dart-define` values, or as the same GitHub Actions secrets listed in `docs/deployment.md`. Enable anonymous sign-in in Firebase Authentication for control commands. For Android builds, generate the Android platform files once with `flutter create . --platforms=android,web --project-name=cieq_ai_app`, then build with `flutter build apk`.

## Firebase Hosting deployment

`firebase.json` publishes the Flutter web build from `app/mobile/build/web`. The GitHub Actions workflow builds and deploys it after the repository and Firebase secrets have been configured. For a manual release:

```bash
cd app/mobile
flutter build web --release --dart-define=CIEQ_API_BASE_URL=https://YOUR-VERCEL-PROJECT.vercel.app/api
cd ../..
firebase deploy --only hosting --project YOUR_FIREBASE_PROJECT_ID
```

## Vercel backend deployment

Import the GitHub repository in Vercel and set the project root directory to `backend`; Vercel will detect the Next.js App Router application. Add the MongoDB, Firebase service-account, device-key and Firebase-origin environment variables before deploying. Route handlers are under `backend/app/api/`.

| Endpoint | Use |
|---|---|
| `GET /api/health` | API and MongoDB status |
| `POST /api/telemetry` | Pi upload, guarded by `X-Device-Key` |
| `GET /api/telemetry/latest` | Latest room reading |
| `GET /api/telemetry` | History, with room/date/limit filters |
| `GET /api/analytics` | Static model result artifact |
| `POST /api/predict` | Random Forest prediction for a sensor record |
| `POST /api/control` | Firebase-authenticated control command queue |
| `GET /api/device/commands` | Pi command polling, guarded by `X-Device-Key` |
| `POST /api/device/commands/ack` | Pi command acknowledgement |

## Raspberry Pi connection

Install `pi-agent/requirements.txt`, configure the sensor addresses and GPIO pins in `/etc/cieq-ai.env`, then run `pi-agent/device_agent.py` under the supplied systemd service example. The agent posts measurements to Vercel and polls for commands while applying local fallback rules.

Before powering hardware, confirm the actual wiring and relay polarity. Never power a 12 V fan or LED strip from Pi GPIO. The relay board is on/off only; variable speed/dimming needs rated PWM/MOSFET drivers. MQ-135 values need calibration. INMP441 amplitude is not calibrated dBA by default. One microphone cannot identify a sound’s direction; four-corner localization requires suitable synchronized corner microphones and a localization method. Details are in `docs/methodology.md`.

## Current deployment blockers

The workspace contained no Git repository or application source, and the connected GitHub account had no CIEQ-AI/classroom repository. No CIEQ-AI Vercel project was present. A Firebase project, MongoDB URI, repository URL and deployment secrets are not available in this workspace, so remote sync and live deployment still require the project’s actual destinations and credentials. The source and deployment workflows are prepared here without placing secrets in the repository.

