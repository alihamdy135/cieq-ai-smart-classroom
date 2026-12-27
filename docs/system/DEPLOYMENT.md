# Build, CI and deployment

## Tool versions

The intended CI versions are Node `24.20.0` (`.nvmrc`), Flutter `3.50.0` / Dart `3.14.0` (`.flutter-version`), and Python `3.11.11` in `.github/workflows/ci.yml`. Direct npm and pub dependency versions are exact in `backend/package.json` and `app/mobile/pubspec.yaml`. Dependency lockfiles could not be regenerated/reviewed in this laptop environment because npm and pub registries did not resolve; the CI workflows currently use `npm install` and `flutter pub get` pending an online run.

## CI

`.github/workflows/ci.yml` checks backend TypeScript/tests/build, edge Python tests/compile/status, and Flutter web/APK builds. `.github/workflows/firebase-hosting.yml` validates Flutter, then builds pull-request previews only when a separate preview API/Firebase project is configured. Production Hosting can deploy from main pushes or a manual workflow dispatch, and is gated by `CIEQ_FIREBASE_PRODUCTION_APPROVED=true` and the `firebase-production` GitHub environment. Environment variables and Firebase service-account credentials must be configured in GitHub; no secret is stored here.

GitHub Actions run #120 for `808b935` passed the backend lint/test/build, edge test/compile/status, Flutter analyze/test, mock and live web builds, and the live Android APK build. The run published the `cieq-android-apk` artifact.

## Vercel and Atlas procedure

1. Use the owner-approved existing `cieq-ai-smart-classroom` repository and a separate feature branch. Do not create a duplicate project or replace existing production settings.
2. Create a least-privilege Atlas database user and restrict network access to the hosting provider’s approved egress. Select a cost tier with the owner.
3. Configure the Vercel project root to `backend/`, Node 24.x, and environment variables `MONGODB_URI`, `MONGODB_DB`, `FIREBASE_PROJECT_ID`, `APP_ORIGINS`, and required device credential hash/salts. Store secrets in Vercel settings only.
4. Deploy a preview first. Check liveness, authenticated readiness, scoped event insert/replay, room ACL rejection, feedback, command expiry and device acknowledgement with isolated test accounts/data.
5. Obtain owner approval before promoting a production deployment or incurring hosting/database cost. Record verified URLs, deployment ID, commit and test evidence after success.

### Current high-frequency release evidence

- Backend production deployment: `dpl_B6TUJyovaHrCa9D3SyccVrQRmjZX`, READY from commit `808b935`, aliased to `https://cieq-ai-backend.vercel.app`.
- Production `/api/v1/health` returned HTTP 200. The room-001 live feed and history returned HTTP 200; a request for another room returned HTTP 404.
- The configured physical device `cieq-pi-001` was online in `room-001`, and MongoDB returned physical telemetry with real event and receipt timestamps. The API preserved null gas, sound, and actuator values.
- A five-minute physical history query returned 27 records. At that check, observed-event intervals had a 10.139 s median; clock-synced observation-to-server-receipt delay had a 23.309 s median and 42.914 s P95. This is not browser latency and does not verify the prototype's 1 s/2 s cadence.
- Flutter web release and Android APK builds passed in GitHub Actions with the production API base and public room-001 mode. Firebase Hosting was not published because the laptop Firebase CLI reported expired credentials. `firebase.json` now pins the existing Hosting site ID to `cieq-ai-smart-classroom`.
- Current MongoDB events still report `physical_outputs_enabled: false` and null actuator actions. This release does not enable or verify physical actuation. Recent Pi uploads also had missing gas and sound readings, so actual noise alert transitions were not verified.

## Firebase Hosting and Android

The room-001 guest web view is built with `--dart-define=CIEQ_PUBLIC_GUEST=true`, `--dart-define=CIEQ_PUBLIC_ROOM_ID=room-001`, `--dart-define=CIEQ_MODE=live`, and the reviewed `CIEQ_API_BASE_URL`. Classroom viewing is public and read-only. Firebase client initialization is used only for the separately authenticated teacher-message page. The dashboard caches the last sanitized readings locally and marks cached readings stale/offline. Its navigation is Dashboard, Live Curves, History, Notifications, Teacher Messages, and System Status; no public actuator controls or preference editors are present. Live polling is 2 seconds, not a per-millisecond request. Set Vercel `CIEQ_PUBLIC_ROOM_ID` to `room-001`, and set `APP_ORIGINS` to the exact Firebase Hosting origins.

For the Vercel API production domain to serve the public overview, production deployment access must allow the public room-scoped GET while preview deployments remain protected. The overview is rate-limited and returns sanitized sensor values and output reports. Teacher messages remain protected by Firebase authentication and room ACL. Publish `app/mobile/build/web` through Firebase Hosting only after checking that the API route and MongoDB deployment are live. The workflow includes PR preview, gated main deployment, and gated manual production dispatch.

Manual Hosting update after reauthentication:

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

If Firebase reports expired credentials, run `firebase login --reauth` in the same terminal first. A local release build is not evidence that Hosting updated; confirm the CLI's deploy-complete message and inspect the Hosting URL afterward.

The Android test APK uses the same public room view and API base:

```bash
cd app/mobile
flutter build apk --release \
  --dart-define=CIEQ_MODE=live \
  --dart-define=CIEQ_PUBLIC_GUEST=true \
  --dart-define=CIEQ_PUBLIC_ROOM_ID=room-001 \
  --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
```

The CI workflow uploads `app-release.apk`; it is not Play Store publication. Current Android Gradle config signs the test release with the debug key. Configure an owner-managed release key separately before store distribution.

## Pi release and rollback

Pi software releases are separate from web CI. Package a tagged, reviewed edge release with the code commit, dependency pins, config schema, model version/checksum and rollback version. Install the package only with supervised access; first use shadow mode. Check service health, sensor quality and local SQLite/outbox before continuing. Retain the last known-good policy and config. Do not auto-activate any model merely because events synced, and do not use an unreviewed `git pull` on connected hardware.
