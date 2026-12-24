# Shared CIEQ contracts

`contracts/v1/` is the shared wire-contract source for the Flutter app, Next.js API, and Pi edge service. Event envelope version is `1.0`. The RL feature list is copied in its existing order from `ml/rl/spec.py`; no feature was reordered or renamed. Action vectors stay `[fan, light, window1, window2]`.

## DQN index compatibility note

The implementation specification defines `index = fan + 2*light + 4*window1 + 8*window2`. The current provisional helper in `ml/rl/spec.py` encodes the vector in the opposite significance order. This application branch uses the specification formula for any DQN index conversion and never changes the four-element action vector. Agent A should update its helper before exporting a discrete-action artifact; golden vectors currently exercise action arrays, not DQN integer indices.

## Mock policy compatibility

The supplied `ml/rl/dummy_policy_manifest.json` uses the same 41 features and action order, so the edge adapter accepts it as a non-deployable mock. The mock module currently has a Python syntax error in its `previous` action line; the edge fallback is implemented separately so local work can continue while Agent A fixes the owned file. The mock is not a trained policy and its actions are never evidence of accuracy.

## Provenance and time

Every event carries a durable UUID, UTC `observed_at`, `clock_synced`, and source `physical`, `simulated`, or `replay`. API receipt time is separate. Invalid measurements are `null` with a quality flag; adapters must not convert them to zero. No fixture is marked `physical`.

## Golden fixture

`v1/fixtures/telemetry.simulated.json` is a schema fixture only. The UI must badge it as simulated. Add any future cross-language golden vectors here and validate them in CI before changing a contract version.
