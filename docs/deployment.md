# Deployment checklist

## 1. GitHub repository

Upload this complete repository to the project’s dedicated GitHub repository. The local workspace did not have a Git remote, and the connected GitHub account did not expose a CIEQ-AI repository. Keep the repository private unless the project owner explicitly chooses public visibility.

## 2. MongoDB Atlas and Vercel

1. Create or select a MongoDB Atlas database and allow the Vercel runtime to reach it.
2. Import this repository into Vercel with `backend/` as the root directory.
3. Add `MONGODB_URI`, `MONGODB_DB`, `DEVICE_API_KEY`, `APP_ORIGIN`, and `FIREBASE_SERVICE_ACCOUNT` in Vercel Project Settings → Environment Variables.
4. Deploy the Next.js backend and confirm `GET /api/health` reports MongoDB connected.
5. Use the resulting Vercel URL as `CIEQ_API_BASE_URL`, including the trailing `/api`.

## 3. Firebase Hosting and Flutter

1. Select the Firebase project and enable Firebase Hosting and Firebase Authentication anonymous sign-in.
2. Add these GitHub Actions secrets: `FIREBASE_PROJECT_ID`, `FIREBASE_SERVICE_ACCOUNT`, `FIREBASE_API_KEY`, `FIREBASE_APP_ID`, `FIREBASE_MESSAGING_SENDER_ID`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_STORAGE_BUCKET`, and `CIEQ_API_BASE_URL`.
3. Set `APP_ORIGIN` in Vercel to the Firebase Hosting origin (for example, `https://project-id.web.app`).
4. Push to `main`; `.github/workflows/firebase-hosting.yml` builds the Flutter web app and deploys it to Firebase Hosting.

## 4. Raspberry Pi

1. Create a virtual environment, install `pi-agent/requirements.txt`, and set `CIEQ_API_BASE_URL`, `DEVICE_API_KEY`, room/device IDs, and actual sensor/GPIO configuration in `/etc/cieq-ai.env`.
2. Confirm I²C addresses with `i2cdetect -y 1`; common starting values are BME280 `0x76`, BH1750 `0x23`, ADS1115 `0x48`.
3. Calibrate the microphone and MQ-135 before using thresholds. Store the model and sensor mapping version with each experiment.
4. Install and start the systemd service. Check `journalctl -u cieq-agent -f`, then verify Mongo history and the Flutter Live/History pages.
5. Begin with actuators disconnected. Validate output logic, relay polarity, external power, flyback/protection and isolation before reconnecting loads.

## 5. Evaluation update

Replace `ml/data/cieq_synthetic_scenarios.csv` with measured, labelled classroom records only after reviewing data privacy and sensor calibration. Split by classroom or session, not random adjacent sensor rows. Re-run `python3 ml/train.py` after adapting the loader to the real schema; regenerate the model and metrics artifacts and use the untouched test split for final results.

