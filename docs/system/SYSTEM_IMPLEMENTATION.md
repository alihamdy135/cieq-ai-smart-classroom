# CIEQ-AI system implementation

Status: implementation updated on 2026-12-25. Local software evidence and physical commissioning evidence are reported separately. No physical Pi measurement, servo movement, or production deployment was completed in this environment.

## Final hardware profile

The runtime profile includes a BMP280 for temperature and pressure, BH1750 for illuminance, ADS1115 A0 plus MQ-135 for ADC voltage and a calibrated relative gas index, PIR for motion history, one supported microphone source, and two open-loop window servos. The static pin map is I2C SDA/SCL BCM 2/3 (physical 3/5), PIR BCM 17 (physical 11), and window servo signals BCM 13/26 (physical 33/37). I2C addresses are BMP280 `0x76`, BH1750 `0x23`, and ADS1115 `0x48`.

The software does not require DHT11, LDR, fan, relay, LED strip, OLED, buzzer, push buttons, or limit switches. The hardware map has only been checked for internal pin conflicts; it has not been verified against the connected board. The configuration keeps MQ divider/calibration and servo endpoints unset until measured.

## Implemented

- Read-only Raspberry Pi sensor drivers for BMP280, BH1750, ADS1115/MQ-135, PIR motion history, and ALSA microphone capture. The microphone is reduced in memory to dBFS; raw PCM is not stored or sent. Mobile microphone capture likewise sends only a dBFS feature when the signed-in user explicitly enables it.
- Missing values remain `null` and quality flags stay explicit. Occupancy is unknown through the initial grace period, then based on recent motion; a single inactive PIR sample is not treated as confirmed vacancy.
- Central environmental arbitration gives temperature and poor relative gas readings ventilation priority, allows light to request natural-light ventilation, and keeps noise as an alert only. A vacancy-close request is made only after the configured grace interval. Teacher manual requests remain subject to the local output interlocks.
- Two open-loop servo drivers with GPIO 13/26, measured endpoint and separate supply gates, local manual arming, command expiry, durable command receipt/ack state, and restart-after-uncertain-operation fault behavior. Every acknowledgement preserves physical window state as `unknown`; an angle command is not position feedback.
- Existing 41-feature model input and `[fan, light, window1, window2]` action order remain unchanged. Fan/light outputs are forced unavailable. The local policy is marked mock/shadow; Agent 2's deployable artifact, normalizer, decoder, manifest, checksum, and golden vectors have not been received or verified here. Automatic mode remains locked.
- Optional `CIEQ_POLICY_MANIFEST` loading verifies the frozen feature/action order, applies the manifest's 41-value scaler, checks a neighboring JSON MLP artifact against its SHA-256, and runs the referenced golden vectors before inference. The JSON MLP decoder supports four binary-action logits or an explicitly declared 16-value DQN decoder using the fixed fan-LSB action mapping. A malformed or unsupported artifact falls back to the mock shadow policy with a recorded `model_load_status`. This does not mean Agent 2's trained model has been integrated; only the existing mock manifest/golden vectors were available.
- SQLite WAL storage, event/outbox transactions, replay conflict detection, retry scheduling, per-event acknowledgements, versioned local settings, and command acknowledgement persistence. Runtime defaults are 5 s sensor sampling, 10 s event storage, 60 s policy proposal, and 45 s cloud/config/command synchronization.
- Next.js room-scoped API updates for relative gas ADC raw value, noise feature samples, device command acknowledgement and servo angle/unknown-position state. Firebase user/room authorization and separate scoped device credentials remain in place. Flutter surfaces final sensors, sensor quality, motion/occupancy, Pi/command status, two window requests, teacher targets, in-app threshold/fault alerts, and an opt-in mobile microphone.
- Simulated UI and driver data remain labelled simulated. The app does not present unavailable humidity, fan, or light-strip measurements/actions as live hardware values.

## Shared contract

The 41 policy feature names and order are unchanged. The action vector is exactly `[fan, light, window1, window2]` everywhere. Fan and light are unavailable and cannot be physically executed. `policy_proposal`, safety-arbitrated `proposed_action`, `allowed_action`, `actual_action`, commanded servo angles, and confirmed window positions are separate. Without feedback, `actual_action` window entries and confirmed window positions remain unknown.

## Verification evidence

| Check | Result |
|---|---|
| Python edge unit suite | 26 passed with `python3 -m unittest discover -s edge/tests -q` |
| Python edge compilation | Passed with `python3 -m compileall -q edge/cieq` |
| Contract and hardware JSON parse | 12 JSON files parsed successfully |
| Dart formatting | Passed for eight changed Dart files with the pinned temporary SDK |
| Flutter pub resolution/analyze/test/web/APK build | Blocked: pub.dev network access unavailable in this environment; `record` lock resolution is not verified |
| Backend install/typecheck/tests/build | Not run: npm registry access unavailable; dependency install did not complete |
| MongoDB/Firebase emulator integration | Not run |
| Pi sensor/servo/end-to-end physical tests | Not run; SSH was blocked in this environment |
| Firebase/Vercel deployment | Not run from this change |

The passing Python tests use fake sensors and mocked HTTP/outputs. They are not physical sensor readings, calibration results, inference accuracy, or proof that a servo moved.

## Remaining acceptance gates

1. Reach the supplied Pi host, record actual OS/architecture/time/power/network, verify I2C devices and read each sensor with the individual CLI commands in `PI_SETUP.md`.
2. Measure and verify the MQ-135 voltage divider and baseline/span before exposing a relative gas index.
3. Confirm the actual ALSA microphone source and sample. Calibrate only if making a sound-pressure claim; current output is dBFS.
4. Verify the external servo rail and current/undervoltage status, then measure safe endpoints with unloaded servos under direct supervision. Keep outputs disabled until then.
5. Obtain Agent 2's signed/hashed deployable model and golden vectors. Verify runtime normalization, feature/action parity, latency, and shadow proposals before requesting auto approval.
6. Restore npm/pub registry access, generate and review lockfiles, and pass full Flutter/API/CI and isolated Firebase/MongoDB tests.
7. Run end-to-end online/offline/restart/duplicate-command checks and record real logs before any deployment or physical auto mode.
