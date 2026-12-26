# API and data contract

The API is a Next.js App Router application in `backend/`. Route handlers use the Node.js runtime for Firebase token verification and MongoDB access. The shared source of truth is `contracts/v1/` and runtime validation is in `backend/lib/contracts.ts`.

## Authentication and authorization

- Teacher and admin requests send a Firebase ID token in `Authorization: Bearer ...`. The backend verifies its issuer, audience, expiry and RS256 signature, then checks the server-side user record and room ACL. Admin-only model actions require the admin role.
- The public app may call `GET /api/v1/public/rooms/{roomId}/overview` without a Firebase token. It is limited to the room configured by `CIEQ_PUBLIC_ROOM_ID` (default `room-001`) and returns sanitized telemetry, recent history, heartbeat freshness, and acknowledged output state. The Flutter app caches this snapshot locally so the dashboard remains visible offline; cached values are labelled read-only and commands are disabled.
- The public app may call `POST /api/v1/public/rooms/{roomId}/commands` for the configured public room only. It accepts expiring `manual_action` and non-automatic mode requests, rejects automatic mode, requires a device heartbeat within 90 seconds, and rate limits by client IP. This public route is explicitly room-scoped. The Pi still requires local supervised manual arming, verified actuator readiness, dwell/interlock checks, and a current command expiry before any output can execute. Preview deployment protection remains separate from this route contract.
- Device requests use a separate bearer token. The server hashes it with SHA-256 and matches a scoped/revocable credential. `CIEQ_DEVICE_TOKEN_SHA256` is an optional single-device local/test hash; otherwise credentials are looked up in MongoDB. The raw token belongs only on the Pi.
- The browser CORS allowlist is exact and comes from `APP_ORIGINS` or `APP_ORIGIN`. Do not use wildcard origins for credentialed application traffic.
- No MongoDB URI, Firebase admin private key, or device token belongs in Flutter source or Git.

## Implemented route groups

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /api/v1/health` | Public liveness | API process is alive |
| `GET /api/v1/health?detailed=1` | Device or admin | Authenticated Mongo ping and readiness |
| `GET /api/v1/public/rooms/{roomId}/overview` | Public, read-only | Sanitized latest telemetry and bounded recent sensor history for the configured public room |
| `POST /api/v1/public/rooms/{roomId}/commands` | Public, room-001 only | Create an online-only, expiring manual/safe/shadow command; automatic mode is rejected and Pi-side gates remain required |
| `GET /api/v1/rooms` | Teacher/admin | Rooms assigned to the signed-in user |
| `GET /api/v1/rooms/{roomId}/latest` | Room ACL | Latest event with stale indicator |
| `GET /api/v1/rooms/{roomId}/history` | Room ACL | Bounded time-filtered event page |
| `GET, PUT /api/v1/rooms/{roomId}/settings` | Room ACL | Read or version-check room preferences |
| `GET /api/v1/rooms/{roomId}/status` | Room ACL | Device heartbeat and acknowledged state |
| `GET /api/v1/rooms/{roomId}/notifications` | Room ACL | Bounded, recent synced alert transitions from the Pi |
| `GET /api/v1/rooms/{roomId}/model` | Room ACL | Latest approved model metadata, or explicit empty state |
| `POST /api/v1/rooms/{roomId}/feedback` | Room ACL | Consent-bound teacher feedback linked to an event |
| `POST /api/v1/rooms/{roomId}/microphone` | Room ACL | Mobile microphone dBFS feature only; raw audio rejected/not accepted |
| `POST /api/v1/rooms/{roomId}/commands` | Room ACL | Create expiring mode, manual-action or sync proposal |
| `GET /api/v1/rooms/{roomId}/commands/{commandId}` | Room ACL | Read command status and actual acknowledgement |
| `POST /api/v1/device/events/batch` | Device scope | Validate and idempotently ingest up to 100 telemetry, decision, health, command-ack, and notification events |
| `GET /api/v1/device/config` | Device scope | Read accepted settings and version |
| `GET /api/v1/device/commands` | Device scope | Poll bounded unexpired commands |
| `POST /api/v1/device/commands/{commandId}/ack` | Device scope | Record execution status and actual state returned by edge |
| `GET /api/v1/device/model/manifest` | Device scope | Fetch approved metadata for edge validation |
| `POST /api/v1/admin/models` | Admin | Stage a signed/hashed release with parity record |
| `POST /api/v1/admin/models/{modelVersion}/approve` | Admin | Approve staged metadata |
| `GET /api/v1/admin/training-export` | Admin | Bounded, anonymized export for offline training |

Routes and exact validation schemas should be checked against `backend/app/api/v1/` and `contracts/v1/openapi.json` when changing this list.

## Event and policy semantics

Events have a UUID `event_id`, a UTC `observed_at`, source, room/device identity, and schema version. The server derives room/device scope from the authenticated credential rather than trusting a supplied room. A unique `(device_id,event_id)` index protects replay. Identical replay is acknowledged as a duplicate; a different payload under the same ID is rejected as a conflict.

The frozen action order is `[fan, light, window1, window2]`. Each action may be `0`, `1`, or `null` in `actual_action`; `null` means the Pi cannot confirm an output state. `policy_proposal`, `proposed_action`, `allowed_action`, `blocked_action`, and `actual_action` are distinct fields. Relay acknowledgements report the GPIO command state, not load feedback; servo acknowledgements record commanded angles while physical window positions remain `unknown`. A four-output command is preflighted as a whole so an unavailable channel or active dwell gate rejects it without partially applying the other outputs. The edge refuses automatic mode and remains shadow-only until model approval and supervised commissioning. Model staging/approval does not itself activate a policy on hardware.

The mobile microphone request contains a sample UUID, UTC sample timestamp, dBFS level and `mobile_microphone` source. It is rate limited, room-authorized and idempotent by `(room_id, sample_id)`. The route does not accept PCM/audio bytes. Mobile measurement is device-relative dBFS and must not be displayed as calibrated dBA.

The Pi raises notification events only on state transitions for high temperature, poor relative air quality, excessive dBFS noise, required sensor faults, or safety-blocked actions. Events have a UUID notification ID equal to the envelope event ID and carry only the alert code, severity, message, source telemetry ID and bounded details. MongoDB stores them in `notifications` with a unique `(device_id, notification_id)` index. `GET /api/v1/rooms/{roomId}/notifications?limit=20&status=active` returns the recent room-scoped event page. Pi-offline warnings are derived by the app from the device heartbeat because the disconnected Pi cannot send an alert.

## Local setup and database

`backend/.env.example` documents local names. Use a separate local/test MongoDB database and Firebase Auth Emulator project. Start MongoDB with `docker compose up -d mongo`, then from `backend/` run `npm install`, `npm run db:migrate`, `npm run dev`. The current database migration creates collections/indexes; isolated DB integration has not been run in this laptop environment.

The API uses bounded request bodies and result pages, connection caching for serverless, unique event identity, command expiry and rate limits. Retention/consent policy still needs owner review before real student or classroom observations are collected. No student identity or audio is part of the current observation contract.
