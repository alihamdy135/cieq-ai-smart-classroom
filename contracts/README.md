# Shared CIEQ contracts

`contracts/v1/` is the shared wire-contract source for the Flutter app, Next.js API, and Pi edge service. Event envelope version is `1.0`. The RL feature list is copied in its existing order from `ml/rl/spec.py`; no feature was reordered or renamed. Action vectors stay `[fan, light, window1, window2]`.

## DQN index compatibility note

The implementation specification defines `index = fan + 2*light + 4*window1 + 8*window2`. The current provisional helper in `ml/rl/spec.py` encodes the vector in the opposite significance order. This application branch uses the specification formula for any DQN index conversion and never changes the four-element action vector. Agent A should update its helper before exporting a discrete-action artifact; golden vectors currently exercise action arrays, not DQN integer indices.

## Mock policy compatibility

`v1/fixtures/policy.mock.json` and `policy.golden.json` are contract snapshots of Agent A's non-deployable interface fixture and expected vectors. They keep its existing 41-feature names/order and four-action order unchanged. They are not training results, do not assert accuracy, and cannot be approved as deployable. Keeping these small fixture snapshots in `contracts/` lets the application branch test independently while Agent A's `ml/` work remains on its own branch. When Agent A updates the mock, update these snapshots only after reviewing the feature/action contract and golden vectors together.

## Provenance and time

Every event carries a durable UUID, UTC `observed_at`, `clock_synced`, and source `physical`, `simulated`, or `replay`. API receipt time is separate. Invalid measurements are `null` with a quality flag; adapters must not convert them to zero. No fixture is marked `physical`.

## Golden fixture

`v1/fixtures/telemetry.simulated.json` is a schema fixture only. The UI must badge it as simulated. Add any future cross-language golden vectors here and validate them in CI before changing a contract version.
