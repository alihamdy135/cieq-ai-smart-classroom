# API and data contract

The Next.js App Router API is in `backend/`. It uses Firebase ID tokens and MongoDB for teacher/admin routes, plus a separately scoped device credential for Pi requests. Public classroom read is limited to room-001. It has no public actuator command route.

## Dashboard endpoints

| Method/path | Authentication | Use |
|---|---|---|
| `GET /api/v1/health` | Public | API liveness |
| `GET /api/v1/public/rooms/{roomId}/overview` | Public, configured room only | Sanitized latest sensor values, bounded history, notifications, heartbeat freshness, and device output reports |
| `GET /api/v1/public/rooms/{roomId}/live` | Public, configured room only | Lightweight latest physical sample plus incremental telemetry and Pi notification cursors; poll at 2 seconds or slower |
| `GET /api/v1/public/rooms/{roomId}/history` | Public, configured room only | Separate bounded historical request with a 1m–7d window, raw cursor pages, or timestamp-preserving downsampling |
| `GET /api/v1/rooms` | Firebase teacher/admin | List assigned rooms |
| `GET /api/v1/rooms/{roomId}/latest` | Firebase teacher/admin + room ACL | Latest event and stale flag |
| `GET /api/v1/rooms/{roomId}/history` | Firebase teacher/admin + room ACL | Bounded history with date filters |
| `GET /api/v1/rooms/{roomId}/status` | Firebase teacher/admin + room ACL | Device heartbeat and acknowledged state |
| `GET /api/v1/rooms/{roomId}/notifications` | Firebase teacher/admin + room ACL | Recent Pi notification events |
| `GET /api/v1/rooms/{roomId}/messages` | Firebase teacher/admin + room ACL | Teacher message history |
| `POST /api/v1/rooms/{roomId}/messages` | Firebase teacher/admin + room ACL | Store a teacher message in MongoDB; no device command or setting side effect |

Existing authenticated preference, command, feedback, model and device routes remain in `backend/app/api/v1/`. The public Flutter view does not call teacher preference or command endpoints. The API contract and schemas are versioned in `contracts/v1/openapi.json` and `backend/lib/contracts.ts`.

## Public overview response

The Flutter web build calls `GET https://cieq-ai-backend.vercel.app/api/v1/public/rooms/room-001/overview`. It sends no device credential. The server limits access to `CIEQ_PUBLIC_ROOM_ID` (default `room-001`) and returns sanitized records:

The high-frequency dashboard uses `GET /api/v1/public/rooms/room-001/live` every 2 seconds. It sends only cursor timestamps and IDs after the first response, limits each delta to 100 records, and deduplicates by event/notification ID. This request remains read-only and only projects `CIEQ_DEVICE_ID` (default `cieq-pi-001`) with `source: physical`. History loads separately from `/history`, with up to 100 raw rows per page or up to 1,200 downsample buckets over a maximum seven-day interval. Downsampling selects real stored events; it does not synthesize values.

Each returned physical sample can include the server `received_at` time, `clock_synced`, and `server_delivery_latency_ms`. The browser measures observed-to-app age only when the Pi says its UTC clock is synchronized. This is an observed delivery-age measure, not a guarantee of sensor-to-browser latency. The UI shows a rolling median and P95 from values actually received in the open app session.

```json
{
  "room_id": "room-001",
  "latest": {
    "item": {
      "event_id": "00000000-0000-4000-8000-000000000001",
      "room_id": "room-001",
      "observed_at": "2026-12-27T12:00:00Z",
      "source": "physical",
      "payload": {
        "observation": {
          "temperature_c": null,
          "pressure_hpa": null,
          "light_lux": null,
          "gas_index": null,
          "sound_percentage": null,
          "motion_recent": null,
          "occupancy_state": "unknown",
          "quality": {"temperature_c": "missing", "sound_percentage": "missing"}
        },
        "actual_action": [null, null, null, null],
        "actual_window_states": ["unknown", "unknown"]
      }
    },
    "stale": true
  },
  "items": [],
  "notifications": [],
  "device": {"online": false, "last_contact_at": null, "actual_action": null}
}
```

Values shown as null above are schema examples, not a claimed physical sample. The app keeps the last valid API snapshot in local preferences and marks cached readings stale/offline when either API or Pi cannot be reached. No local demo values are substituted in live mode.

## Device event contract

The Pi batches event envelopes to `POST /api/v1/device/events/batch` using `Authorization: Bearer <device-token>` and JSON. The server hashes/validates the scoped credential, derives its room/device identity, and rejects a mismatched event scope. Each batch contains 1–100 events. Event UUID plus payload fingerprint supports idempotent replay and rejects ID reuse with a different payload.

The frozen policy action order remains `[fan, light, window1, window2]`; observation feature order is not changed. The app does not expose raw action proposals. Sensor telemetry is separate from output state and from actual acknowledgements. Fan/LED are GPIO command reports, not load feedback; window angle is a command and position is `unknown` without position sensors.

The final hardware profile reports BMP280 temperature/pressure, BH1750 lux, MQ-135 A0 voltage and relative 0–100 gas index, analog sound A1 relative 0–100 index, and PIR motion/occupancy. Humidity and dBFS are null/missing in this profile. No CO2/ppm or dBA claim is made and no raw audio is accepted or sent.

## Notifications and messages

The edge records transition events in SQLite/outbox and syncs them with device authentication. Relative sound becomes active above 30% and resolves below 25%. Poor relative air quality follows the local MQ index threshold of 50. Sensor fault status comes from configured sensor quality. Public overview includes sanitized notification text/code/status. Offline Pi status is derived from heartbeat age and displayed as a current connection warning; it is not represented as a notification received from an offline device.

Teacher messages require Firebase email/password sign-in with an assigned teacher/admin account. The API checks the Firebase token and room ACL, applies message size/rate limits, uses a pseudonymous teacher identifier, and stores the text in `teacher_messages`. Message submission is unavailable offline, not queued, and never changes a Pi output.

## CORS and secrets

Browser origins are an exact server-side allowlist (`APP_ORIGINS`/`APP_ORIGIN`). Public GET does not require a token; teacher message APIs require a Firebase token. Device credentials are never placed in Flutter. Keep `MONGODB_URI`, Firebase Admin credentials, and raw Pi token in protected server/Pi environment files only.

## Deployment status

This code change has not yet verified the running Vercel production routes or MongoDB writes. Confirm the production deployment contains these API route implementations before relying on live display or teacher messaging. Firebase Hosting is also not deployed by this change; see [DEPLOYMENT.md](DEPLOYMENT.md).
