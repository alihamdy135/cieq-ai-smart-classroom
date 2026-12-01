# CIEQ-AI Smart Classroom Application

CIEQ-AI is a Flutter application for monitoring classroom environment sensors, reviewing history and model results, and sending control targets to a Raspberry Pi 3 Model B+. The interface follows the supplied dark charcoal/navy design with coral accents. The same Flutter project can build a mobile application and a Flutter web/PWA bundle for Firebase Hosting.

## Project layout

| Folder | Purpose |
|---|---|
| `app/mobile/` | Flutter app: live dashboard, cached readings, history, charts, analytics, controls |
| `backend/` | Next.js App Router API for Vercel; MongoDB telemetry and commands |
| `pi-agent/` | Raspberry Pi sensor upload, local control policy, and cloud command polling |
| `ml/` | Simulated scenario generation, Random Forest training, evaluation, and figures |
| `docs/` | Full implementation guide, methodology, deployment and hardware notes |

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
- `FIREBASE_PROJECT_ID=cieq-ai-smart-classroom` (used to verify Firebase ID tokens with Google's public signing certificates; no service-account key is needed)

Do not commit `.env.local`, service-account JSON, MongoDB credentials or the device key.

## Flutter app setup

Flutter is required to build or run the application. The current workspace did not include the Flutter SDK. After installing Flutter:

```bash
cd app/mobile
flutter pub get
flutter run -d chrome --dart-define=CIEQ_API_BASE_URL=http://localhost:3000/api
```

The Firebase Web app configuration is included in `app/mobile/lib/firebase_options.dart`; these are public client settings used by the Flutter app. The default API base URL points to the deployed Vercel backend. Enable anonymous sign-in in Firebase Authentication for control commands. For Android builds, generate the Android platform files once with `flutter create . --platforms=android,web --project-name=cieq_ai_app`, then build with `flutter build apk`.

## Firebase Hosting deployment

`firebase.json` publishes the Flutter web build from `app/mobile/build/web`. GitHub Actions builds the Flutter web bundle and uploads it as an artifact. Deploy through Firebase CLI with the signed-in Google account:

```bash
cd app/mobile
flutter build web --release --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
cd ../..
firebase deploy --only hosting --project cieq-ai-smart-classroom
```

## Vercel backend deployment

Vercel project `cieq-ai-backend` is connected to this repository with `backend/` as the root directory. Add `MONGODB_URI` and `DEVICE_API_KEY` before enabling live telemetry and Pi uploads. `MONGODB_DB=cieq_ai`, `FIREBASE_PROJECT_ID`, and `APP_ORIGIN` are configured. Firebase ID tokens are verified against Google's public signing certificates; Vercel does not need a Firebase service-account key. Route handlers are under `backend/app/api/`.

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

## Deployment status

- Public source repository: https://github.com/alihamdy135/cieq-ai-smart-classroom
- Vercel backend: https://cieq-ai-backend.vercel.app (production build ready)
- Firebase project and Hosting site: `cieq-ai-smart-classroom`; the Flutter Web app is registered and Hosting is ready for its first deploy.
- Live MongoDB storage and Pi telemetry need a MongoDB Atlas URI and device API key in Vercel.
- Vercel deployment protection is enabled for Vercel-hosted URLs. Configure public access or a custom domain before connecting a public Firebase client.
- GitHub Actions builds the Flutter bundle. Firebase Hosting deployment uses Firebase CLI under the signed-in Google account.

For the complete system methodology, API/database design, Raspberry Pi setup, model equations, evaluation metrics, dataset limits, figures, and validation plan, see [docs/full_project_documentation.md](docs/full_project_documentation.md).

**Frontend URL:** Firebase Hosting has not received the first deploy yet, so there is no confirmed public Flutter frontend link. The expected default URL is `https://cieq-ai-smart-classroom.web.app`; confirm it only after `firebase deploy --only hosting --project cieq-ai-smart-classroom` succeeds. The current live service link is the backend: https://cieq-ai-backend.vercel.app.
