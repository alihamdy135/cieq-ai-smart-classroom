# Deployment checklist

## 1. GitHub repository

The complete source is synced to https://github.com/alihamdy135/cieq-ai-smart-classroom as a public repository.

## 2. MongoDB Atlas and Vercel

1. Create or select a MongoDB Atlas database and allow the Vercel runtime to reach it.
2. Vercel project `cieq-ai-backend` is connected to this repository with `backend/` as the root directory.
3. Add `MONGODB_URI` and `DEVICE_API_KEY` in Vercel Project Settings → Environment Variables. `MONGODB_DB=cieq_ai`, `FIREBASE_PROJECT_ID`, and `APP_ORIGIN` are already configured. The backend verifies Firebase ID tokens using Google's public signing certificates, so it does not need a service-account private key.
4. Set `APP_ORIGIN=https://cieq-ai-smart-classroom.web.app` after Hosting is deployed.
5. Redeploy the backend and confirm `GET /api/health` reports MongoDB connected.
6. The backend is deployed at `https://cieq-ai-backend.vercel.app`. Vercel SSO protection currently applies to Vercel URLs, so configure public access or a custom domain before connecting an unauthenticated public Firebase client.

## 3. Firebase Hosting and Flutter

1. Firebase project `cieq-ai-smart-classroom` and Web app `CIEQ-AI Flutter Web` are registered, with Firebase Hosting selected.
2. Enable Firebase Authentication anonymous sign-in for dashboard control commands.
3. The workflow builds the Flutter bundle and uploads it as an artifact. The Firebase client configuration, Hosting project ID, and Vercel API URL are in the public app source.
4. Deploy from the project root with `firebase deploy --only hosting --project cieq-ai-smart-classroom` after signing in using `firebase login`.
5. `APP_ORIGIN=https://cieq-ai-smart-classroom.web.app` is configured in Vercel.

## 4. Raspberry Pi

1. Create a virtual environment, install `pi-agent/requirements.txt`, and set `CIEQ_API_BASE_URL`, `DEVICE_API_KEY`, room/device IDs, and actual sensor/GPIO configuration in `/etc/cieq-ai.env`.
2. Confirm I²C addresses with `i2cdetect -y 1`; common starting values are BME280 `0x76`, BH1750 `0x23`, ADS1115 `0x48`.
3. Calibrate the microphone and MQ-135 before using thresholds. Store the model and sensor mapping version with each experiment.
4. Install and start the systemd service. Check `journalctl -u cieq-agent -f`, then verify Mongo history and the Flutter Live/History pages.
5. Begin with actuators disconnected. Validate output logic, relay polarity, external power, flyback/protection and isolation before reconnecting loads.

## 5. Evaluation update

Replace `ml/data/cieq_synthetic_scenarios.csv` with measured, labelled classroom records only after reviewing data privacy and sensor calibration. Split by classroom or session, not random adjacent sensor rows. Re-run `python3 ml/train.py` after adapting the loader to the real schema; regenerate the model and metrics artifacts and use the untouched test split for final results.

