# Integration report

## Shared contract

The application/API/edge layers consume the existing 41-input order and keep the action vector `[fan, light, window1, window2]`. This branch does not edit `ml/`. `contracts/README.md` records the unresolved discrete DQN index mismatch and the syntax issue in Agent A’s mock module. The current edge adapter verifies the manifest and golden action vectors using a local compatibility path. No accuracy or real control claim is attached to the mock.

## Changes by layer

- `contracts/v1`: schemas for observations, event, proposed/actual actions, policy manifest, OpenAPI and simulated golden event.
- `edge/cieq`: input validation, deterministic simulator, feature adapter, score/coverage, safety decision, SQLite outbox, batch sync and diagnostics. Continuous `run` is shadow collection only; cloud commands are not applied.
- `backend`: versioned route set, auth, validation, indexes/migration, room data, settings, feedback, device commands/ack and model metadata.
- `app/mobile`: mock/live mode separation, color theme from design PDF, live/null sensor rendering, history/export, bounded foreground polling, feedback, settings and status views.
- `hardware`, `docs/system`, workflows and examples: readiness and operational evidence, with unverified steps clearly separated.

## What was actually checked

Python edge unit tests (13) and compileall pass locally. GitHub Actions run 13 passes backend lint/tests/build, npm audit, edge checks, Flutter analysis/tests, web release build and Android APK build. npm audit reports zero vulnerabilities. The laptop Flutter SDK is older than the project pin; the pinned CI toolchain supplied current build evidence. The API tests do not exercise a live database. No Mongo/Firebase emulator integration, hardware test, or deployment was verified.

## Integration blockers and owners

| Blocker | Owner / action |
|---|---|
| `ml/rl/mock_policy.py` syntax issue and DQN index parity | Agent A; keep 41 feature labels/order and action array order fixed |
| Physical Pi unreachable; missing two NPN stages and one limit switch; relay interface unknown | Hardware owner and supervised operator |
| Pi inbound command executor/idempotent actual ack not connected to runtime | Edge/integrator follow-up after hardware readiness |
| Local SDK and emulator mismatch | Use the pinned CI toolchain; run isolated MongoDB/Firebase emulator integration before claiming live integration |
| Firebase/Vercel/Atlas credentials and production approval not verified | Owner; configure isolated preview credentials and approve any cost-bearing promotion |

## Next acceptance sequence

1. Resolve Agent A’s DQN encoding discrepancy and verify manifest/golden-vector parity.
2. Run authenticated API integration tests against isolated MongoDB and Firebase Auth Emulator projects.
3. Commission Pi OS/network and read-only sensors; record real readings and calibration.
4. Finish local command execution and safe output tests under supervision, including expiry, replay, reboot, disconnect and switch-fault cases.
5. Run shadow mode against live sensors and compare policy proposals with the approved rule baseline.
6. Seek owner approval before physical auto output or a production release.
