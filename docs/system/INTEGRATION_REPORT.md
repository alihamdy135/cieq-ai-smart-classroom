# Integration report

## Implemented software changes

- Added a local condition controller that keeps the frozen four-action vector `[fan, light, window1, window2]` and generates bounded deterministic proposals from the attached temperature, MQ-135, illuminance, PIR, and sound rules. Model inference remains a separate shadow proposal.
- Updated the Pi sensor profile to use BMP280, BH1750, ADS1115 A0 for MQ-135, ADS1115 A1 for the analog sound sensor, and PIR BCM17. GPIO targets are now fan BCM22, LED BCM27, and servos BCM12/16. Readiness flags remain false and output driver initialization stays gated.
- Added relative sound index to the observation schema and simulated fixture. It is not added to Agent A's feature vector. The MQ-135 stays relative 0–100 and its model feature preprocessing is unchanged.
- Public room-001 overview now returns sound index, motion/occupancy, recent sanitized notifications, and current device state. The public command route was removed from the feature tree. The read-only Flutter screen merges device-reported output state and displays an offline connection warning.
- Added authenticated teacher message routes and a Flutter teacher-message screen. The API checks Firebase identity and room access and stores messages in MongoDB; messages have no hardware side effect and cannot be submitted offline.
- Updated API, system, Pi and hardware reports to match the final profile and state actual evidence limits.

## Safety and release state

The policy manifest and 41 feature contract were not modified. The policy remains shadow-only and does not select physical actions. Deterministic proposals are recorded separately from safety-filtered requests and acknowledgements. No output was actuated. The current example config leaves divider, relay, supply, and servo endpoint verification false, so no physical path is ready.

## Evidence status

| Integration path | Result |
|---|---|
| Edge deterministic conditions / SQLite event generation | Passed: 34 Python tests, Python compile, mock sound test, and simulated SQLite event sample |
| Edge physical sensor reads | Not run; Pi was not reachable from this workspace |
| Relay/servo output test | Not run; requires supervised onsite testing and verified power/wiring |
| Public Vercel overview / MongoDB | Code route updated locally; live production endpoint and DB were not queried or written |
| Teacher Firebase auth and MongoDB message write | Code path implemented; no live test account/token or DB write was used |
| Flutter rendering | Dart analysis completed with informational lints only; release web build passed. Widget test startup was blocked because sandbox permissions deny a localhost socket bind |
| Firebase Hosting | Not deployed by this change |

## Remaining blockers

1. Confirm the actual Pi pins and ADC dividers on the board. The attached GPIO table supersedes older profile pins.
2. Run sensor-only physical tests and save output logs. Calibrate gas and sound channels without exposing ADC inputs above their safe limits.
3. Onsite, check active undervoltage and relay input compatibility/polarity. Only then run individually supervised unloaded output checks.
4. Push this implementation branch and inspect CI results. Confirm the Vercel production deployment actually contains the required routes and MongoDB indexes.
5. Deploy Flutter Hosting only after reviewing the built preview. Verify live room-001 display while the Pi is online and cached stale state while it is offline.
