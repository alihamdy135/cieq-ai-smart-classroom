# CIEQ-AI system implementation

Status: four-output software profile updated 2026-12-25. Software and mock validation are separate from physical commissioning. The current session did not verify hardware, live MongoDB, Firebase Hosting, or Vercel deployment.

## Hardware target and contract

Sensors: BMP280 temperature/pressure at `0x76`; BH1750 lux at `0x23`; ADS1115 at `0x48`, A0 connected to the MQ-135 through a voltage divider; PIR at BCM17; ALSA/INMP441 or explicitly enabled mobile microphone. Outputs: fan relay IN1 BCM27, LED strip relay IN2 BCM22, window servos BCM13 and BCM26. I2C uses BCM2/3. No DHT11, LDR, OLED, buzzer, push button, or limit switch is required.

The model features and action order are frozen. The action vector is exactly `[fan, light, window1, window2]`. PPO/A2C use 8 paired logits; DQN uses 16 joint values and `fan + 2*light + 4*window1 + 8*window2`. The edge adapter does not change this decoder. Per-output readiness and safety gates act after the raw model proposal.

## Edge runtime

- Acquisition is configured at 5 s; local telemetry/outbox at 10 s; model proposal at 60 s; cloud/config/command poll at 45 s.
- Missing readings remain null with quality flags. Temperature, pressure, illuminance, ADC/raw gas voltage, PIR motion history, occupancy, and microphone dBFS retain timestamps and source metadata. Humidity is not fabricated.
- The MQ-135 driver keeps a rolling median of 10 verified module-voltage samples, maps 0.250–0.600 V to API relative gas index 0–100, and edge-normalizes the API value by 100 once for the model. Until divider and calibration settings are verified, gas index is unavailable.
- Sensor and policy inputs follow the Agent A v1 41-feature layout. The shadow loader verifies policy checksum, action/feature order, dimensions and manifest version. It loads Agent A package `cieq-full-control-ppo-seed42-v1.1.0` only in shadow; no download or model execution from cloud is allowed. The artifact is executable, while the manifest safety gate and physical approval remain false.
- The action arbiter applies heat/poor-air ventilation priority, low-light LED and natural-light requests, PIR vacancy/grace and teacher override. Noise is notification-only. Safety gates apply actual per-output readiness, sensor validity, mode, dwell and expiry.
- SQLite WAL and outbox persist events and command acknowledgements. The event keeps `policy_proposal`, arbitration request, `allowed_action`, `blocked_action`, availability, inference latency, actual GPIO state, commanded servo angles, and unknown physical window position separately.
- The relay driver starts outputs inactive and requires 3.3 V compatibility, verified polarity and external supply per relay. Servo initialization requires verified external power and measured pulse/angle limits. Active Pi undervoltage blocks output operations. Manual mode requires local arming and an exact supervised confirmation. Auto is locked.

## RL release status

Agent A package `cieq-full-control-ppo-seed42-v1.1.0` is loadable and passes exported runtime parity, but it is not approved for physical control. The manifest reports `safety_gate_passed: false`, `selected_model: null`, `physical_control_approved: false`, and `automatic_outputs_enabled: false`; it also identifies the weights as simulation-only. The exported NumPy runtime matches all 1,000 supplied vectors with zero action mismatches and maximum absolute logit error `2.2249e-7`; the edge feature adapter matches all 1,000 vectors with zero mismatches and maximum error `0.0`. These parity results do not override the failed safety gate or certify hardware behavior. The integrated policy therefore runs shadow inference only.

## Flutter and API

The dashboard presents physical/simulated provenance, sensor quality/timestamps, motion/occupancy, fan and LED relay command states, window requests, Pi status, raw policy action, safety-filtered action, model version, latency, and in-app notifications. Relay state is a GPIO command, not fan rotation or strip illumination. Window position stays unknown. Controls support all four actions but require manual mode and an expiring confirmation. Automatic mode remains locked.

Teacher settings include temperature target/tolerance, light target/tolerance, relative gas threshold, noise threshold, occupancy grace and occupancy override. The device fetches versioned settings on its authenticated config poll. Firebase user authorization and scoped device authentication remain in the v1 API; production endpoint compatibility and deployment must be re-established before live sync.

## Verification evidence

| Check | Result |
|---|---|
| Edge Python unit suite | Passed: `python3 -m unittest discover -s edge/tests -q` (29 tests) |
| Edge compile check | Passed: `python3 -m compileall -q edge/cieq ml/rl` |
| Policy + edge preprocessing vs supplied vectors | Passed: 1,000 vectors, zero action mismatches, maximum logit error `2.2249e-7`, maximum feature-vector error `0.0`. This is parity only; model release safety gate remains false. |
| Flutter formatting | Passed: `dart format` on the four changed Dart files |
| Flutter analyze, widget tests and web build | Blocked: the available Flutter SDK attempts to write its SDK lockfile under a read-only SDK path; Dart analysis also cannot create `/home/alihamdi/.dartServer` in this executor |
| Backend TypeScript/tests/build | Blocked: dependencies and `package-lock.json` are absent; offline npm has no cached registry metadata and network access is unavailable |
| Pi sensor/relay/servo/end-to-end tests | Not run; Pi SSH unavailable to this executor |
| Live MongoDB/Vercel/Firebase/APK deployment | Not run by this change |

No physical sensor values or actuator outcomes are claimed. See [HARDWARE_TEST_REPORT.md](HARDWARE_TEST_REPORT.md), [PI_SETUP.md](PI_SETUP.md), and [API.md](API.md) for exact tests and release gates.
