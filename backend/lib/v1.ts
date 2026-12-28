import { createHash, randomUUID, timingSafeEqual } from "node:crypto";
import { z } from "zod";
import { getDb } from "@/lib/mongodb";
import { requireFirebaseUser } from "@/lib/auth";
import { apiResponse } from "@/lib/http";
import type { Db } from "mongodb";

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) { super(message); }
}

export type DeviceIdentity = { deviceId: string; roomId: string };
export type UserIdentity = { uid: string; role: "teacher" | "admin"; roomIds: string[]; publicGuest: false };

export function errorResponse(request: Request, error: unknown) {
  const requestId = randomUUID();
  if (error instanceof ApiError) {
    return apiResponse({ error: { code: error.code, message: error.message, request_id: requestId } }, error.status, request);
  }
  console.error(JSON.stringify({ level: "error", request_id: requestId, message: error instanceof Error ? error.name : "UnknownError" }));
  return apiResponse({ error: { code: "service_unavailable", message: "The request could not be completed.", request_id: requestId } }, 503, request);
}

export async function readJson(request: Request, maxBytes = 512 * 1024): Promise<unknown> {
  const length = Number(request.headers.get("content-length") || 0);
  if (Number.isFinite(length) && length > maxBytes) throw new ApiError(413, "payload_too_large", "Request body exceeds the allowed size.");
  const text = await request.text();
  if (Buffer.byteLength(text, "utf8") > maxBytes) throw new ApiError(413, "payload_too_large", "Request body exceeds the allowed size.");
  try { return JSON.parse(text); } catch { throw new ApiError(400, "malformed_json", "Request body must be valid JSON."); }
}

const buckets = new Map<string, { count: number; expires: number }>();
export function enforceRateLimit(key: string, max: number, windowMs = 60_000) {
  const now = Date.now();
  const old = buckets.get(key);
  const current = !old || old.expires <= now ? { count: 0, expires: now + windowMs } : old;
  current.count += 1;
  buckets.set(key, current);
  if (buckets.size > 10_000) for (const [item, value] of buckets) if (value.expires <= now) buckets.delete(item);
  if (current.count > max) throw new ApiError(429, "rate_limited", "Too many requests.");
}

export async function requireDevice(request: Request): Promise<DeviceIdentity> {
  const token = request.headers.get("authorization")?.replace(/^Bearer\s+/i, "");
  if (!token || token.length < 32 || token.length > 512) throw new ApiError(401, "unauthorized_device", "A valid device token is required.");
  const digest = createHash("sha256").update(token).digest("hex");
  const configuredHash = process.env.CIEQ_DEVICE_TOKEN_SHA256;
  if (configuredHash && /^[a-f\d]{64}$/i.test(configuredHash)) {
    const a = Buffer.from(digest, "hex");
    const b = Buffer.from(configuredHash, "hex");
    if (timingSafeEqual(a, b)) {
      const identity = {
        deviceId: process.env.CIEQ_DEVICE_ID || "pi-001",
        roomId: process.env.CIEQ_ROOM_ID || "room-001",
      };
      // The environment hash remains the credential. If a device record exists,
      // it can still revoke that credential or bind it to a different room.
      const db = await getDb();
      const registered = await db.collection("devices").findOne(
        { device_id: identity.deviceId },
        { projection: { room_id: 1, token_sha256: 1, revoked: 1 } },
      );
      if (registered && (
        registered.revoked === true
        || (typeof registered.room_id === "string" && registered.room_id !== identity.roomId)
        || (typeof registered.token_sha256 === "string" && registered.token_sha256 !== digest)
      )) {
        throw new ApiError(401, "unauthorized_device", "The device credential is invalid or revoked.");
      }
      return identity;
    }
  }
  const db = await getDb();
  await ensureIndexes(db);
  const credential = await db.collection("devices").findOne({ token_sha256: digest, revoked: { $ne: true } });
  if (!credential || typeof credential.device_id !== "string" || typeof credential.room_id !== "string") {
    throw new ApiError(401, "unauthorized_device", "The device credential is invalid or revoked.");
  }
  return { deviceId: credential.device_id, roomId: credential.room_id };
}

export async function requireRoomUser(request: Request, roomId: string, allowedRoles: Array<"teacher" | "admin"> = ["teacher", "admin"]): Promise<UserIdentity> {
  const user = await requireFirebaseUser(request);
  if (!user) throw new ApiError(401, "unauthenticated", "A valid Firebase ID token is required.");
  const db = await getDb();
  await ensureIndexes(db);
  const record = await db.collection("users").findOne({ uid: user.uid, disabled: { $ne: true } });
  const role = record?.role;
  const rooms = Array.isArray(record?.room_ids) ? record.room_ids.filter((v): v is string => typeof v === "string") : [];
  if ((role !== "teacher" && role !== "admin") || !allowedRoles.includes(role)) throw new ApiError(403, "forbidden", "The account role does not allow this operation.");
  if (role !== "admin" && !rooms.includes(roomId)) throw new ApiError(403, "room_forbidden", "The account is not assigned to this room.");
  // Room writes require a verified Firebase identity and room ACL. Anonymous
  // public access is restricted to the separate read-only overview route.
  return { uid: user.uid, role, roomIds: rooms, publicGuest: false };
}

export function parseOrThrow<T>(schema: z.ZodType<T>, value: unknown, message = "Request validation failed."): T {
  const parsed = schema.safeParse(value);
  if (!parsed.success) throw new ApiError(422, "invalid_request", message);
  return parsed.data;
}

export function parseDate(value: string | null, field: string): Date | undefined {
  if (!value) return undefined;
  const millis = Date.parse(value);
  if (!Number.isFinite(millis)) throw new ApiError(422, "invalid_date", `${field} must be an ISO-8601 timestamp.`);
  return new Date(millis);
}

export async function ensureIndexes(db: Db) {
  const globalState = globalThis as typeof globalThis & { __cieqContractIndexes?: Promise<void> };
  if (!globalState.__cieqContractIndexes) {
    globalState.__cieqContractIndexes = Promise.all([
      db.collection("events").createIndex({ device_id: 1, event_id: 1 }, { unique: true, name: "device_event_unique" }),
      db.collection("events").createIndex({ room_id: 1, observed_at: -1, event_id: -1 }, { name: "room_event_time" }),
      db.collection("events").createIndex({ device_id: 1, event_type: 1, source: 1, observed_at: 1, event_id: 1 }, { name: "device_physical_telemetry_time" }),
      db.collection("users").createIndex({ uid: 1 }, { unique: true, name: "user_uid_unique" }),
      db.collection("rooms").createIndex({ room_id: 1 }, { unique: true, sparse: true, name: "room_id_unique" }),
      db.collection("devices").createIndex({ device_id: 1 }, { unique: true, name: "device_id_unique" }),
      db.collection("devices").createIndex({ token_sha256: 1 }, { unique: true, sparse: true, name: "device_token_hash_unique" }),
      db.collection("commands").createIndex({ device_id: 1, status: 1, expires_at: 1 }, { name: "device_commands_status_expiry" }),
      db.collection("commands").createIndex({ command_id: 1 }, { unique: true, name: "command_id_unique" }),
      db.collection("feedback").createIndex({ room_id: 1, feedback_id: 1 }, { unique: true, name: "room_feedback_id_unique" }),
      db.collection("teacher_messages").createIndex({ room_id: 1, message_id: 1 }, { unique: true, name: "room_teacher_message_unique" }),
      db.collection("teacher_messages").createIndex({ room_id: 1, submitted_at: -1, message_id: -1 }, { name: "room_teacher_message_time" }),
      db.collection("microphone_samples").createIndex({ room_id: 1, sample_id: 1 }, { unique: true, name: "room_microphone_sample_unique" }),
      db.collection("microphone_samples").createIndex({ room_id: 1, sampled_at: -1 }, { name: "room_microphone_sample_time" }),
      db.collection("settings").createIndex({ room_id: 1, version: -1 }, { unique: true, name: "room_settings_version_unique" }),
      db.collection("device_state").createIndex({ device_id: 1 }, { unique: true, name: "device_state_unique" }),
      db.collection("notifications").createIndex({ device_id: 1, notification_id: 1 }, { unique: true, name: "device_notification_unique" }),
      db.collection("notifications").createIndex({ room_id: 1, observed_at: -1, notification_id: -1 }, { name: "room_notification_time" }),
      db.collection("model_releases").createIndex({ model_version: 1 }, { unique: true, name: "model_version_unique" }),
    ]).then(() => undefined);
  }
  return globalState.__cieqContractIndexes;
}

export function stableFingerprint(value: unknown): string {
  function stable(input: unknown): unknown {
    if (Array.isArray(input)) return input.map(stable);
    if (input && typeof input === "object") return Object.fromEntries(Object.entries(input).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => [key, stable(item)]));
    return input;
  }
  return createHash("sha256").update(JSON.stringify(stable(value))).digest("hex");
}
