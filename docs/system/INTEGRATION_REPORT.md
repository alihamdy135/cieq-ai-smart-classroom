# Integration report

## Implemented in the integration worktree

- Four-action order remains `[fan, light, window1, window2]`; the 41-feature order is unchanged. Agent A package `cieq-full-control-ppo-seed42-v1.1.0` loads only for shadow inference. The manifest reports `safety_gate_passed: false`, no selected model, no physical approval, and automatic outputs disabled. Artifact executability does not approve its use for physical control.
- BMP280, BH1750, ADS1115/MQ-135, PIR and ALSA microphone input stay in the sensor layer. MQ values use a ten-sample median and only become a relative 0–100 index after divider verification. Missing values remain null and retain quality flags.
- GPIO27 and GPIO22 relay outputs and GPIO13/GPIO26 servos have separate readiness gates, power checks, polarity and interface checks, bounded dwell, fail-inactive relay startup, and explicit interactive supervised tests.
- Environmental arbitration combines heat, low illuminance, relative gas index, PIR occupancy/grace, teacher occupancy override, raw policy proposals and per-output availability. Noise only creates notifications.
- Edge events preserve raw model action, safety-filtered action, blocked bits, availability, latency, model version, actual GPIO acknowledgement, and unconfirmed servo position separately. Transition-based alert events are persisted to SQLite/outbox and sync over authenticated HTTPS into MongoDB `notifications`.
- Flutter manual controls now include the fan, strip and two windows; the dashboard exposes their action trace and the 41-feature model metadata; room settings include occupancy override.
- API manual action validation and command acknowledgements accept the four-output vector. Relay acknowledgements describe GPIO command state only, not proof the load worked. Window state stays unknown without feedback.

## Not verified

| Path | Evidence/status |
|---|---|
| Four-output schema and Python tests | `python3 -m compileall -q edge/cieq ml/rl` and `python3 -m unittest discover -s edge/tests -q`: passed (29 tests) |
| Agent A model and edge preprocessor | All 1,000 supplied vectors: zero action mismatches; max logit absolute error `2.2249e-7`; max edge feature-vector error `0.0` |
| Flutter source formatting | Dart formatter passed on the four changed Dart files; analyzer/build blocked by read-only Flutter SDK and Dart state paths |
| Backend test/build | Not run: backend dependencies are absent and offline npm cache has no package metadata; package-lock generation blocked without registry access |
| Device transport | Authenticated HTTPS batches and bounded command/config polling |
| Pi wiring, relay module, supplies, undervoltage | Not verified; Pi SSH socket could not be opened from this executor |
| Actual sensor measurements / combined operation | Not tested here |
| RL model | `cieq-full-control-ppo-seed42-v1.1.0` loads and can run in shadow. The release safety gate failed; no policy is selected or approved for physical automatic actuation |
| MongoDB live writes / Vercel deployment | Not run by this change; production backend previously audited as legacy, not the v1 integration API |
| Firebase Hosting deployment / APK | Not run by this change; deployment still requires passing CI and owner-controlled release credentials/approval |

Keep mode in shadow. Do not set the local physical-output gates until power, wiring, relay polarity/interface, calibration, servo endpoints and supervised tests have passed. The full connection is not yet verified end-to-end.
