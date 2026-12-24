# Build, CI and deployment

## Tool versions

The CI versions are Node `24.20.0` (`.nvmrc`), Flutter `3.50.0` and Dart `3.10` (`.flutter-version`), and Python `3.11.11`. Backend dependencies are exact in `backend/package.json` with a committed `package-lock.json`; Flutter dependencies use the committed `pubspec.lock`. CI restores npm with `npm ci` and runs an audit gate.

## CI

`.github/workflows/ci.yml` checks backend TypeScript/tests/build, edge Python tests/compile/status, and a simulated Flutter web/APK build. `.github/workflows/firebase-hosting.yml` validates Flutter, then builds pull-request previews only when a separate preview API/Firebase project is configured. Production hosting is additionally gated by `CIEQ_FIREBASE_PRODUCTION_APPROVED=true` and the `firebase-production` GitHub environment. Environment variables and Firebase service-account credentials must be configured in GitHub; no secret is stored here.

GitHub Actions run 13 passed all three jobs on commit `933c9a27ec1556a316b05603bb023e89be84eed9`: backend typecheck/tests/production build and npm audit (0 vulnerabilities), edge tests/compile, and Flutter analyzer/widget tests/web/APK builds. The APK artifact is attached to the run. This verifies builds and unit checks, not live MongoDB/Firebase integration, Pi hardware, or a deployment.

## Vercel and Atlas procedure

1. Use the owner-approved existing `cieq-ai-smart-classroom` repository and a separate feature branch. Do not create a duplicate project or replace existing production settings.
2. Create a least-privilege Atlas database user and restrict network access to the hosting provider’s approved egress. Select a cost tier with the owner.
3. Configure the Vercel project root to `backend/`, Node 24.x, and environment variables `MONGODB_URI`, `MONGODB_DB`, `FIREBASE_PROJECT_ID`, `APP_ORIGINS`, and required device credential hash/salts. Store secrets in Vercel settings only.
4. Deploy a preview first. Check liveness, authenticated readiness, scoped event insert/replay, room ACL rejection, feedback, command expiry and device acknowledgement with isolated test accounts/data.
5. Obtain owner approval before promoting a production deployment or incurring hosting/database cost. Record verified URLs, deployment ID, commit and test evidence after success.

No current deployment URL or database write is verified by this implementation run.

## Firebase Hosting and Android

Build web with a reviewed API base and client Firebase options supplied using `--dart-define`. Configure Firebase Auth authorized domains and exact API CORS origins. Publish `app/mobile/build/web` through Firebase Hosting after a preview check. The workflow includes PR preview and gated main deployment, but it is not yet verified against the owner’s Firebase project.

The CI workflow builds an Android APK artifact; this is not Play Store publication. Verify Android signing and client configuration separately before distributing it. The APK must use the same tested API and Firebase project as the preview.

## Pi release and rollback

Pi software releases are separate from web CI. Package a tagged, reviewed edge release with the code commit, dependency pins, config schema, model version/checksum and rollback version. Install the package only with supervised access; first use shadow mode. Check service health, sensor quality and local SQLite/outbox before continuing. Retain the last known-good policy and config. Do not auto-activate any model merely because events synced, and do not use an unreviewed `git pull` on connected hardware.
