# Build, CI and deployment

## Tool versions

The intended CI versions are Node `24.20.0` (`.nvmrc`), Flutter `3.50.0` / Dart `3.14.0` (`.flutter-version`), and Python `3.11.11` in `.github/workflows/ci.yml`. Direct npm and pub dependency versions are exact in `backend/package.json` and `app/mobile/pubspec.yaml`. Dependency lockfiles could not be regenerated/reviewed in this laptop environment because npm and pub registries did not resolve; the CI workflows currently use `npm install` and `flutter pub get` pending an online run.

## CI

`.github/workflows/ci.yml` checks backend TypeScript/tests/build, edge Python tests/compile/status, and a simulated Flutter web/APK build. `.github/workflows/firebase-hosting.yml` validates Flutter, then builds pull-request previews only when a separate preview API/Firebase project is configured. Production hosting is additionally gated by `CIEQ_FIREBASE_PRODUCTION_APPROVED=true` and the `firebase-production` GitHub environment. Environment variables and Firebase service-account credentials must be configured in GitHub; no secret is stored here.

The current worktree does not contain an observed CI run. Treat these workflow definitions as authored, not verified.

## Vercel and Atlas procedure

1. Use the owner-approved existing `cieq-ai-smart-classroom` repository and a separate feature branch. Do not create a duplicate project or replace existing production settings.
2. Create a least-privilege Atlas database user and restrict network access to the hosting provider’s approved egress. Select a cost tier with the owner.
3. Configure the Vercel project root to `backend/`, Node 24.x, and environment variables `MONGODB_URI`, `MONGODB_DB`, `FIREBASE_PROJECT_ID`, `APP_ORIGINS`, and required device credential hash/salts. Store secrets in Vercel settings only.
4. Deploy a preview first. Check liveness, authenticated readiness, scoped event insert/replay, room ACL rejection, feedback, command expiry and device acknowledgement with isolated test accounts/data.
5. Obtain owner approval before promoting a production deployment or incurring hosting/database cost. Record verified URLs, deployment ID, commit and test evidence after success.

No current deployment URL or database write is verified by this implementation run.

## Firebase Hosting and Android

The room-001 guest web view is built with `--dart-define=CIEQ_PUBLIC_GUEST=true`, `--dart-define=CIEQ_PUBLIC_ROOM_ID=room-001`, `--dart-define=CIEQ_MODE=live`, and the reviewed `CIEQ_API_BASE_URL`. It does not initialize Firebase Auth. The full classroom dashboard remains visible offline and caches the last sanitized overview locally; cached values are read-only. The Controls tab is enabled only while the API reports a fresh Pi heartbeat. It can send only short-lived manual/safe/shadow requests to the configured public room. Automatic mode stays blocked, and Pi-side local manual arming and hardware interlocks remain mandatory. Set Vercel `CIEQ_PUBLIC_ROOM_ID` to the one room intended for public display, and set `APP_ORIGINS` to the exact Firebase Hosting origins.

For the Vercel API production domain to serve these public routes, Vercel Authentication must leave production deployments public while previews remain protected. Public endpoints are room-scoped and rate-limited. The overview returns sanitized sensor values and output state; the command endpoint rejects offline Pi requests and auto mode. Review the exposed fields and public manual-control behavior before production release. Publish `app/mobile/build/web` through Firebase Hosting only after the API deployment is ready. The workflow includes PR preview and gated main deployment.

The CI workflow builds an Android APK artifact; this is not Play Store publication. Verify Android signing and client configuration separately before distributing it. The APK must use the same tested API and Firebase project as the preview.

## Pi release and rollback

Pi software releases are separate from web CI. Package a tagged, reviewed edge release with the code commit, dependency pins, config schema, model version/checksum and rollback version. Install the package only with supervised access; first use shadow mode. Check service health, sensor quality and local SQLite/outbox before continuing. Retain the last known-good policy and config. Do not auto-activate any model merely because events synced, and do not use an unreviewed `git pull` on connected hardware.
