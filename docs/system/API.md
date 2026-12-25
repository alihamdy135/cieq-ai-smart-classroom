# API and data contract

The API is a Next.js App Router application in `backend/`. Route handlers use the Node.js runtime for Firebase token verification and MongoDB access. The shared source of truth is `contracts/v1/` and runtime validation is in `backend/lib/contracts.ts`.

## Authentication and authorization

- Teacher and admin requests send a Firebase ID token in `Authorization: Bearer ...`. The backend verifies its issuer, audience, expiry and RS256 signature, then checks the server-side user record and room ACL. Admin-only model actions require the admin role.
- The public guest app can call room endpoints without Firebase only for `room-001`; requests for every other room still require Firebase authentication and room ACL. It can read bounded sensor history, device status and approved model metadata, save versioned room settings, submit consent-bound feedback as an anonymous public-room actor, and request short-lived sync/shadow/safe-mode proposals. Anonymous manual fan/light/window requests are accepted only as proposal-only records and are excluded from the device poll, so they cannot actuate outputs. A signed-in teacher command still requires local Pi safety checks and supervised hardware commissioning. Admin and device routes remain separately authenticated. Public guest requests are rate-limited by a hash of the request address; the raw address is not stored.
- Device requests use a separate bearer token. The server hashes it with SHA-256 and matches a scoped/revocable credential. `CIEQ_DEVICE_TOKEN_SHA256` is an optional single-device local/test hash; otherwise credentials are looked up in MongoDB. The raw token belongs only on the Pi.
- The browser CORS allowlist is exact and comes from `APP_ORIGINS` or `APP_ORIGIN`. Do not use wildcard origins for credentialed application traffic.
- No MongoDB URI, Firebase admin private key, or device token belongs in Flutter source or Git.

## Implemented route groups

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /api/v1/health` | Public liveness | API process is alive |
| `GET /api/v1/health?detailed=1` | Device or admin | Authenticated Mongo ping and readiness |
| `GET /api/v1/public/rooms/{roomId}/overview` | Public, read-only | Sanitized latest telemetry and bounded recent sensor history for the configured public room |
| `GET /api/v1/rooms` | Teacher/admin | Rooms assigned to the signed-in user |
| `GET /api/v1/rooms/{roomId}/latest` | Room ACL or room-001 guest | Latest event with stale indicator |
| `GET /api/v1/rooms/{roomId}/history` | Room ACL or room-001 guest | Bounded time-filtered event page |
| `GET, PUT /api/v1/rooms/{roomId}/settings` | Room ACL or room-001 guest | Read or version-check room preferences |
| `GET /api/v1/rooms/{roomId}/status` | Room ACL or room-001 guest | Device heartbeat and acknowledged state |
| `GET /api/v1/rooms/{roomId}/model` | Room ACL or room-001 guest | Latest approved model metadata, or explicit empty state |
| `POST /api/v1/rooms/{roomId}/feedback` | Room ACL or room-001 guest | Consent-bound anonymous room feedback linked to an event for guests |
| `POST /api/v1/rooms/{roomId}/commands` | Room ACL or room-001 guest | Guest mode/sync requests are limited to shadow/safe; manual outputs are saved proposal-only and never polled by the device |
| `GET /api/v1/rooms/{roomId}/commands/{commandId}` | Room ACL or room-001 guest | Read command status and actual acknowledgement |
| `POST /api/v1/device/events/batch` | Device scope | Validate and idempotently ingest up to 100 events |
| `GET /api/v1/device/config` | Device scope | Read accepted settings and version |
| `GET /api/v1/device/commands` | Device scope | Poll bounded unexpired commands |
| `POST /api/v1/device/commands/{commandId}/ack` | Device scope | Record execution status and actual state returned by edge |
| `GET /api/v1/device/model/manifest` | Device scope | Fetch approved metadata for edge validation |
| `POST /api/v1/admin/models` | Admin | Stage a signed/hashed release with parity record |
| `POST /api/v1/admin/models/{modelVersion}/approve` | Admin | Approve staged metadata |
| `GET /api/v1/admin/training-export` | Admin | Bounded, anonymized export for offline training |

Routes and exact validation schemas should be checked against `backend/app/api/v1/` and `contracts/v1/openapi.json` when changing this list.

## Event and policy semantics

Events have a UUID `event_id`, a UTC `observed_at`, source, room/device identity, and schema version. Device event routes derive room/device scope from the authenticated device credential rather than trusting a supplied room. Room routes enforce a teacher/admin ACL or the fixed public `room-001` scope. A unique `(device_id,event_id)` index protects replay. Identical replay is acknowledged as a duplicate; a different payload under the same ID is rejected as a conflict.

The `actual_action` vector is distinct from `proposed_action` and `allowed_action`; window values can be null when position is unknown. A command is not “applied” until the Pi reports an actual acknowledgement. Model staging/approval does not itself activate a policy on hardware.

## Local setup and database

`backend/.env.example` documents local names. Use a separate local/test MongoDB database and Firebase Auth Emulator project. Start MongoDB with `docker compose up -d mongo`, then from `backend/` run `npm install`, `npm run db:migrate`, `npm run dev`. The current database migration creates collections/indexes; isolated DB integration has not been run in this laptop environment.

The API uses bounded request bodies and result pages, connection caching for serverless, unique event identity, command expiry and rate limits. Retention/consent policy still needs owner review before real student or classroom observations are collected. No student identity or audio is part of the current observation contract.
