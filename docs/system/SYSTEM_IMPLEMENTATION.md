# CIEQ-AI system implementation

Status: software implementation for the final classroom-monitoring profile, 2026-12-27. This report separates code and mock evidence from Pi, cloud, and deployment evidence. The Pi and production services were not available for verification in this session.

## Behavior built

- The public room-001 Flutter view shows the last reported temperature, pressure, illuminance, relative MQ-135 index, relative sound index, motion state, fan/LED GPIO command states, window command states, history, notifications, Pi status, and teacher messages.
- When the API or Pi is offline, the app retains the last cached readings and marks them stale/offline. Cached state is never presented as current. Viewing is read-only; only an assigned Firebase teacher/admin can list or submit a message, and a message does not create a command or change output state.
- The public overview route is room-scoped to `CIEQ_PUBLIC_ROOM_ID` (default `room-001`) and returns sanitized measurements, motion/occupancy, recent history, notifications, heartbeat freshness, and output reports. It does not expose the public command route.
- Teacher messages are stored in MongoDB `teacher_messages`, require Firebase ID-token verification plus room ACL, and are not sent to the Pi as settings or commands.
- The Pi driver supports BMP280 at I2C `0x76`; BH1750 at `0x23`; ADS1115 at `0x48` A0 for MQ-135 and A1 for an analog sound module; PIR BCM17; fan relay BCM22; LED relay BCM27; and servos BCM12/BCM16. These pin assignments are from the attached brief and are not confirmed against the physical wiring.
- Missing physical readings remain null with quality flags. No humidity or raw audio is created or stored. Sound is a relative analog index, not dBA. The MQ value is a relative index, not ppm or measured CO2.
- Deterministic local logic produces proposals: temperature baseline +1 °C requests fan for 10 seconds; MQ index >=50 requests both windows open for 3 seconds; lux <=10 requests the LED strip for 10 seconds while recent motion is true; PIR no-motion immediately requests LED off; sound >30% creates a notification and it resolves below 25%. These are software proposals only in this environment.
- PPO remains an independent shadow signal. Its 41-feature order and `[fan, light, window1, window2]` action order are unchanged. Learned actions are logged separately and do not control the deterministic proposal or physical outputs.
- SQLite WAL/outbox and authenticated HTTPS batching remain in the edge runtime. Local storage/sync code exists; no live Pi-to-MongoDB sync was executed here.

## Safety and state meaning

The checked-in example config leaves MQ/sound divider verification, relay 3.3 V compatibility and polarity, external load supplies, servo power and servo endpoints unverified. Therefore physical action availability is false. The runtime does not automatically open the physical output driver. Relay state is a reported GPIO command, not evidence the fan or LED turned on. Servo angle is a command; physical window position remains unknown without a sensor.

## Verification evidence

| Area | Evidence in this session |
|---|---|
| Edge unit tests | Passed: 34 tests (`python3 -m unittest discover -s edge/tests -q`) |
| Sensor/driver behavior | Deterministic mock and unit tests only; no physical I2C or GPIO test |
| Flutter | Dart analyzer completed with informational lints only. Release web build passed using Flutter 3.50.0. Widget tests could not bind a localhost test socket under this execution sandbox |
| Next.js API | Source updated; local dependency availability must be checked before claiming typecheck/tests/build |
| MongoDB/Vercel | Not connected or tested from this session |
| Firebase Hosting | Local build output exists; not deployed by this change |
| Pi | SSH and physical components not accessed; no measured readings or actuator results claimed |
| RL | Retained as shadow inference. Training metrics and simulated evaluation remain separate from real sensor data |

## Remaining physical and release work

On the Pi, verify the actual BCM pin mapping, `vcgencmd get_throttled`, relay input interface/polarity with loads disconnected, relay and external supply ratings, servo power and measured endpoints, I2C devices, ADC divider ratios, sound calibration, and individual sensor samples. Keep outputs disabled until a person supervises each test. Verify the public Vercel API against this branch and deploy the built Flutter web app only after the desired Hosting release is reviewed.
