# Integration report

## Scope integrated in this branch update

- Simplified edge pin/device profile and opt-in Pi sensors for the connected components listed in `hardware/WIRING_AND_READINESS.md`.
- Retained the exact shared model input order and four-action order `[fan, light, window1, window2]`. No `ml/` model features or action order were changed.
- Added window-only safety arbitration, occupancy grace handling, teacher targets, unavailable fan/light enforcement and separate requested/allowed/actual/commanded-angle/unknown-position fields.
- Added durable local settings and command state, command polling/expiry/idempotency, restart fault acknowledgement, and explicit local/manual/output arming gates.
- Updated Flutter overview/history/settings/control/notification paths for the final components. In-app phone microphone capture is opt-in and stores/sends a derived dBFS value only.
- Updated API validation and route/storage code for raw ADC diagnostics, room-authenticated mobile noise samples and unknown-position servo acknowledgements.
- Rewrote setup, hardware evidence and implementation documentation for this profile.

## Acceptance status

| Layer | Status | Evidence / gap |
|---|---|---|
| Shared contracts | Local syntax validated | 41 policy feature names and action order kept unchanged; contract tests are among the 23 passing Python tests |
| Edge Python | Passed local test suite | 26 tests; fake sensors and mocked output/HTTP only |
| SQLite | Local tests pass | WAL/outbox, replay conflict, settings/command persistence and retry covered by software tests |
| Physical Pi | Not verified | SSH socket access blocked; no sensor measurements or servo actuation |
| Next.js/MongoDB | Changes authored; build/tests pending | npm registry unavailable; isolated Mongo integration not run |
| Flutter | Changes authored; build/tests pending | pub.dev unavailable; no generated lockfile update and no web/APK build |
| Firebase/Vercel | Not redeployed | No new deployment or production verification claimed |
| Agent 2 policy | Pending integration | Current policy is local mock/shadow; exported artifact, scaler, decoder, signature/checksum and golden vectors remain required |

## Important behavior

Events are queued locally and sent to the server using the device credential. Room teacher operations use Firebase ID-token verification and the existing room ACL. The app's mobile noise endpoint requires room authorization. Device/API errors leave the record queued or command pending/rejected; they do not cause the UI to claim a command ran. `actual_window_states` stays `unknown` because the simplified wiring has no mechanical feedback.

Auto mode is locked in the edge command executor and UI until an approved deployable policy and physical commissioning are complete. Manual servo movement additionally needs an in-person operator, separate power verification, measured endpoints, local environment arming, non-expired command and a successful output driver initialization.

## Remaining end-to-end work

1. Re-run dependency installs and full CI with the pinned Flutter/Node toolchains when package registries are reachable.
2. Configure the Pi only after SSH and physical identity are verified; run the per-sensor tests and store actual output logs.
3. Measure MQ divider/baseline/span and servo electrical/mechanical endpoints; resolve power flags before unloaded supervised movements.
4. Run API integration against an isolated MongoDB and Firebase Auth test/emulator project, including room-001 ACL and command ACK replay/fault tests.
5. Validate edge sync through a network drop/restart/partial ACK and 24-hour offline simulation, then test with real Pi sensor events.
6. Integrate Agent 2's export and golden vectors, stay in shadow, then request owner review before any automatic physical control or production promotion.
