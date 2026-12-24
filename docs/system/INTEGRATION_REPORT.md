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

Python edge unit tests pass, including policy fixture/golden parity, null sensor values, action shape, safety eligibility, persistent outbox, replay conflict, restart recovery, retry timing and a mocked HTTP partial-ack path. Python compileall passes. Dart formatting completed after fixing parse errors. Full Flutter analysis/tests/build and backend lint/tests/build could not run because the installed Flutter/Dart SDK is older than the project pin and npm/pub DNS is unavailable. Docker daemon access was denied. No GitHub CI result, Mongo/Firebase integration, hardware test, or deployment was verified.

## Integration blockers and owners

| Blocker | Owner / action |
|---|---|
| `ml/rl/mock_policy.py` syntax issue and DQN index parity | Agent A; keep 41 feature labels/order and action array order fixed |
| Physical Pi unreachable; missing two NPN stages and one limit switch; relay interface unknown | Hardware owner and supervised operator |
| Pi inbound command executor/idempotent actual ack not connected to runtime | Edge/integrator follow-up after hardware readiness |
| npm/pub lockfiles and package-dependent local checks absent | Restore registry access, run pinned CI toolchains, review lockfiles |
| Local folder has no usable Git metadata and the laptop `gh` token is invalid | Changes are being committed through the connected GitHub integration on the existing feature branch; owner/integrator review and CI remain |
| Firebase/Vercel/Atlas credentials and production approval not verified | Owner; configure isolated preview credentials and approve any cost-bearing promotion |

## Next acceptance sequence

1. Integrator and Agent A agree on DQN integer encoding and verify the mock manifest/golden vectors.
2. Restore toolchains and pass CI with pinned Flutter and Node dependencies.
3. Run backend integration tests on isolated MongoDB/Firebase Emulator.
4. Commission Pi OS/network and read-only sensors; record real logs.
5. Connect manual commands to local arbitration and actual status only after command expiry, duplicate, restart, disconnect and switch-fault tests pass.
6. Run shadow mode, review policy proposals versus the rule baseline, then seek explicit owner approval before any physical auto output or production release.
