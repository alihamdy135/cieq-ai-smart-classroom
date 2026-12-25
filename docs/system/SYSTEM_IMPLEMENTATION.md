# System implementation status

Status as of 2026-12-25. This report describes code present in this worktree and evidence gathered on the laptop. It does not treat a simulated reading as physical evidence.

## Implemented

- Shared v1 contracts, JSON schemas, OpenAPI, simulated event fixture, ordered 41-feature manifest adapter, and action vector `[fan, light, window1, window2]`.
- Python edge contracts, deterministic fake sensors, weighted environmental score with coverage, shadow safety arbitration, SQLite WAL event storage, atomic event/outbox insertion, duplicate payload conflict detection, bounded HTTPS batch sync, partial acknowledgement handling, exponential backoff with jitter, and permanent-record quarantine.
- `cieq status`, `diagnose`, `test-sensor`, `test-actuator`, `sample`, `sync --once`, `set-mode`, and continuous `run` commands. The collector supports 5-second sensor acquisition, 10-second event logging, 60-second proposal updates and 45-second sync attempts; it records shadow proposals and does not dispatch actuator commands.
- Next.js App Router API with Zod request validation, Firebase ID token and room ACL checks, scoped/revocable device credentials stored as SHA-256 digests, event batch ingestion, feedback, preferences, device config/command poll and acknowledgement, model metadata/approval, training export, room history/status, and liveness/readiness endpoints.
- Flutter dashboard, room picker, sensor cards, history filters and CSV export, manual command confirmation, teacher feedback and consent, versioned preferences, sync/model/diagnostics pages, offline cache, and an explicit simulated badge. It does not label CIEQ as model accuracy.
- Public read-only Flutter viewer mode and a room-scoped API overview route. The public route whitelists sensor fields, omits user/teacher data and all actual output state, and returns a bounded recent history. The route is source-only in this worktree and is not yet deployed.
- Shared visual palette from the supplied app design: charcoal/slate background and panels with coral, blue, mint and amber accents.
- Local MongoDB Compose configuration, example environment files, CI checks, Firebase Hosting workflow gated for production, and deployment/setup documentation.

## Contract decisions kept fixed

The feature order stays exactly as supplied in the 41-field policy fixture. Action vectors remain four values in `[fan, light, window1, window2]` order. Actual window state may be `null` when it is unknown; unknown state never becomes a false claim that a window is closed. Observation timestamps are UTC ISO 8601 values with per-sensor sample metadata. Source is `physical`, `simulated`, or `replay`. Event IDs are UUIDs; duplicate IDs with different payload hashes are conflicts. The mock policy is non-deployable and is not evidence of accuracy.

There is a discrete DQN index discrepancy between the written contract and Agent A’s current helper. This branch retains the written formula `fan + 2*light + 4*window1 + 8*window2` without editing Agent A files. Agent A must settle the integer encoding before an exported discrete policy is accepted.

## Current evidence and limits

| Area | Evidence | Status |
|---|---|---|
| Edge contract, fixture and SQLite | `python3 -m unittest discover -s edge/tests -v` | 13 local tests pass |
| Edge Python syntax | `python3 -m compileall -q edge` | Pass |
| Backend typecheck, unit tests and build | Backend dependencies are not present in this workspace | Not run |
| Flutter public-view analyzer, widget tests and build | Dart formatting completed; Flutter tool startup and analysis hit read-only SDK/home state in this execution environment | Not run here |
| MongoDB/Firebase emulator integration | Docker API access denied; Firebase CLI/emulator dependencies unavailable | Not run |
| Raspberry Pi / Wi-Fi / I2C / I2S | Pi hostnames did not resolve and SSH was not reachable | Not tested |
| Physical outputs | Outputs are gated and not connected to the runtime | Not actuated |
| Firebase Hosting | CLI reported successful deployment at `https://cieq-ai-smart-classroom.web.app`; page responded to a web check | Existing version deployed; public-view update pending |
| Vercel/MongoDB | Branch-preview public overview returned HTTP 200 with an empty result for `room-001`; `MONGODB_URI` and `MONGODB_DB=cieq_ai` are configured | Preview read path verified; no database write or public production access verified |

The public viewer files were formatted with Dart 3.14.0. The Flutter SDK copy used by this execution environment was placed under `/tmp`; package-dependent analysis and a fresh public-view build did not complete because Flutter tool startup attempted to use read-only SDK/home state. The project owner has a writable Flutter 3.50.0 installation and can run the commands in the README.

## Remaining integration work

1. Agent A to repair its mock module syntax, resolve the DQN integer mapping, and provide a deployable artifact, manifest, checksum, and golden vectors. Keep the 41 input names and action array order unchanged.
2. Add a Pi command executor that persists idempotency, checks expiry and local mode, invokes the safety guard, and writes separate proposal/allowed/actual acknowledgement records. The existing API poll and ack routes do not mean the Pi currently applies cloud commands.
3. Add live sensor and `RaspberryPiOutputs` commissioning tests only after the Pi, missing protection parts, relay interface, measured motor endpoints, and a supervisor are available. Current runtime never dispatches to these output drivers.
4. Restore Node 24.20 and Flutter 3.50 dependencies, generate and commit npm/pub lockfiles, and run the full CI matrix.
5. Deploy the public overview API and public-view web build. Production Vercel deployment protection must allow the API request while keeping previews protected; the automatic review blocked that production access setting pending explicit owner approval.
6. Test the public route and verify that only the configured room's sanitized sensor fields are returned. Test protected write routes separately against isolated MongoDB and Firebase Auth projects.

## Phase checklist

| Phase | State |
|---|---|
| 0 Local stack and shared contract | Partially implemented; local dependency restore and emulator run blocked |
| 1 Pi OS and Wi-Fi | Blocked on Pi reachability |
| 2 Drivers and safety | Fake sensors and safe arbitration implemented; physical drivers uncommissioned; command execution not wired |
| 3 Local dataset and sync | SQLite outbox and batch sync implemented; config/model download and inbound command executor remain |
| 4 Next.js API and Atlas | Routes and schemas implemented; backend tests and DB integration not run |
| 5 Flutter app | Public read-only entry path implemented in source; current public-view build and browser interaction remain unverified |
| 6 CI and deployment | Existing Firebase Hosting deployment verified; public-view revision, backend route deployment and Vercel production access change remain pending |
| 7 Model integration and final system | Mock contract adapter present; deployable Agent A release and end-to-end physical test remain |
