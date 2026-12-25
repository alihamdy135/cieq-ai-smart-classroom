# System implementation status

Status as of 2026-12-25. This report describes code present in this worktree and evidence gathered on the laptop. It does not treat a simulated reading as physical evidence.

## Implemented

- Shared v1 contracts, JSON schemas, OpenAPI, simulated event fixture, ordered 41-feature manifest adapter, and action vector `[fan, light, window1, window2]`.
- Python edge contracts, deterministic fake sensors, weighted environmental score with coverage, shadow safety arbitration, SQLite WAL event storage, atomic event/outbox insertion, duplicate payload conflict detection, bounded HTTPS batch sync, partial acknowledgement handling, exponential backoff with jitter, and permanent-record quarantine.
- `cieq status`, `diagnose`, `test-sensor`, `test-actuator`, `sample`, `sync --once`, `set-mode`, and continuous `run` commands. The collector supports 5-second sensor acquisition, 10-second event logging, 60-second proposal updates and 45-second sync attempts; it records shadow proposals and does not dispatch actuator commands.
- Next.js App Router API with Zod request validation, Firebase ID token and room ACL checks, scoped/revocable device credentials stored as SHA-256 digests, event batch ingestion, feedback, preferences, device config/command poll and acknowledgement, model metadata/approval, training export, room history/status, and liveness/readiness endpoints.
- Flutter dashboard, room picker, sensor cards, history filters and CSV export, manual command confirmation, teacher feedback and consent, versioned preferences, sync/model/diagnostics pages, offline cache, and an explicit simulated badge. It does not label CIEQ as model accuracy.
- Public guest Flutter mode and room-001 API access. Guest room routes support bounded reads, versioned settings, anonymous feedback, and short-lived sync/shadow/safe requests. Guest fan/light/window requests are stored as proposal-only records and excluded from Pi polling; admin and device routes remain authenticated. The changes are on the feature branch and are not deployed to production.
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
| Flutter guest-mode analyzer, widget tests and build | Earlier public-view CI passed; guest write/control-guard changes are awaiting their new CI run | Pending |
| MongoDB/Firebase emulator integration | Docker API access denied; Firebase CLI/emulator dependencies unavailable | Not run |
| Raspberry Pi / Wi-Fi / I2C / I2S | Pi hostnames did not resolve and SSH was not reachable | Not tested |
| Physical outputs | Outputs are gated and not connected to the runtime | Not actuated |
| Firebase Hosting | CLI reported successful deployment at `https://cieq-ai-smart-classroom.web.app`; page responded to a web check | Existing version deployed; public-view update pending |
| Vercel/MongoDB | Earlier branch-preview overview returned HTTP 200 with no telemetry for `room-001`; room-001 guest writes are now implemented in source | New guest writes and production deployment are not yet verified |

The earlier read-only viewer was formatted locally, and its preceding CI run passed. The laptop worktree became unavailable during this guest-mode update, so the current code was committed through the GitHub connector and its new CI run is pending.

## Remaining integration work

1. Agent A to repair its mock module syntax, resolve the DQN integer mapping, and provide a deployable artifact, manifest, checksum, and golden vectors. Keep the 41 input names and action array order unchanged.
2. Add a Pi command executor that persists idempotency, checks expiry and local mode, invokes the safety guard, and writes separate proposal/allowed/actual acknowledgement records. The existing API poll and ack routes do not mean the Pi currently applies cloud commands.
3. Add live sensor and `RaspberryPiOutputs` commissioning tests only after the Pi, missing protection parts, relay interface, measured motor endpoints, and a supervisor are available. Current runtime never dispatches to these output drivers.
4. Restore Node 24.20 and Flutter 3.50 dependencies, generate and commit npm/pub lockfiles, and run the full CI matrix.
5. Deploy the room-001 guest API and web build after CI passes. Keep the Vercel project-wide protection setting unchanged; guest scope is enforced by the API routes so other production paths are not made public.
6. Verify room-001 reads, settings and feedback writes, safe-mode/sync requests, rejection of guest manual output commands, and continued Firebase/device authentication on protected routes.

## Phase checklist

| Phase | State |
|---|---|
| 0 Local stack and shared contract | Partially implemented; local dependency restore and emulator run blocked |
| 1 Pi OS and Wi-Fi | Blocked on Pi reachability |
| 2 Drivers and safety | Fake sensors and safe arbitration implemented; physical drivers uncommissioned; command execution not wired |
| 3 Local dataset and sync | SQLite outbox and batch sync implemented; config/model download and inbound command executor remain |
| 4 Next.js API and Atlas | Routes and schemas implemented; backend tests and DB integration not run |
| 5 Flutter app | Public guest dashboard and non-actuating writes implemented on the feature branch; production Hosting update remains pending |
| 6 CI and deployment | Existing Firebase Hosting deployment verified; guest-mode revision and API release remain pending. Vercel project-wide protection was left unchanged after automatic review rejected a broader production exposure. |
| 7 Model integration and final system | Mock contract adapter present; deployable Agent A release and end-to-end physical test remain |
