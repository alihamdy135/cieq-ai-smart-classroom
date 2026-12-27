import { z } from "zod";
import { EventSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit, parseOrThrow, readJson, requireDevice, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const BatchSchema = z.object({ events: z.array(EventSchema).min(1).max(100) }).strict();

async function persistNotification(db: Awaited<ReturnType<typeof getDb>>, event: z.infer<typeof EventSchema>) {
  if (event.event_type !== "notification") return;
  const payload = event.payload as Record<string, unknown>;
  await db.collection("notifications").updateOne(
    { device_id: event.device_id, notification_id: payload.notification_id },
    { $setOnInsert: {
      notification_id: payload.notification_id, event_id: event.event_id,
      source_event_id: payload.source_event_id, device_id: event.device_id,
      room_id: event.room_id, code: payload.code, status: payload.status,
      severity: payload.severity, message: payload.message, details: payload.details || {},
      observed_at: new Date(event.observed_at), received_at: new Date(), source: event.source,
    } },
    { upsert: true },
  );
}

async function persistDeviceHeartbeat(
  db: Awaited<ReturnType<typeof getDb>>,
  device: { deviceId: string; roomId: string },
  source: string,
) {
  const devices = db.collection("devices");
  const prior = await devices.findOne(
    { device_id: device.deviceId },
    { projection: { room_id: 1, revoked: 1 } },
  );
  if (prior && (prior.revoked === true || (typeof prior.room_id === "string" && prior.room_id !== device.roomId))) {
    throw new ApiError(401, "unauthorized_device", "The device credential is invalid or revoked.");
  }

  const now = new Date();
  const filter = {
    device_id: device.deviceId,
    revoked: { $ne: true },
    $or: [{ room_id: device.roomId }, { room_id: null }],
  };
  const update = {
    $set: { room_id: device.roomId, last_seen_at: now, last_event_at: now, last_source: source },
    $setOnInsert: { device_id: device.deviceId, registered_at: now },
  };
  try {
    await devices.updateOne(filter, update, { upsert: true });
  } catch (error) {
    // Concurrent first uploads can race on the unique device_id index. Re-read
    // and update only if the record still has the authenticated binding.
    if (!error || typeof error !== "object" || !("code" in error) || error.code !== 11000) throw error;
    const current = await devices.findOne(
      { device_id: device.deviceId },
      { projection: { room_id: 1, revoked: 1 } },
    );
    if (!current || current.revoked === true || (typeof current.room_id === "string" && current.room_id !== device.roomId)) {
      throw new ApiError(401, "unauthorized_device", "The device credential is invalid or revoked.");
    }
    await devices.updateOne(
      { device_id: device.deviceId, revoked: { $ne: true }, $or: [{ room_id: device.roomId }, { room_id: null }] },
      { $set: { room_id: device.roomId, last_seen_at: now, last_event_at: now, last_source: source } },
    );
  }
}

export async function POST(request: Request) {
  try {
    const device = await requireDevice(request);
    enforceRateLimit(`device:${device.deviceId}:batch`, 60);
    const body = parseOrThrow(BatchSchema, await readJson(request));
    const db = await getDb();
    await ensureIndexes(db);
    const accepted_ids: string[] = [];
    const duplicate_ids: string[] = [];
    const rejected: Array<{ event_id: string; code: string; retryable: boolean }> = [];
    let heartbeatSource: string | null = null;
    for (const event of body.events) {
      if (event.device_id !== device.deviceId || event.room_id !== device.roomId) {
        rejected.push({ event_id: event.event_id, code: "device_room_scope_mismatch", retryable: false });
        continue;
      }
      const fingerprint = stableFingerprint(event);
      const existing = await db.collection("events").findOne({ device_id: device.deviceId, event_id: event.event_id }, { projection: { payload_sha256: 1 } });
      if (existing) {
        if (existing.payload_sha256 === fingerprint) {
          await persistNotification(db, event);
          duplicate_ids.push(event.event_id);
          heartbeatSource = event.source;
        }
        else rejected.push({ event_id: event.event_id, code: "event_id_payload_conflict", retryable: false });
        continue;
      }
      try {
        await db.collection("events").insertOne({
          ...event,
          payload_sha256: fingerprint,
          received_at: new Date(),
        });
        await persistNotification(db, event);
        accepted_ids.push(event.event_id);
        heartbeatSource = event.source;
      } catch (error) {
        if (error && typeof error === "object" && "code" in error && error.code === 11000) {
          const raced = await db.collection("events").findOne({ device_id: device.deviceId, event_id: event.event_id }, { projection: { payload_sha256: 1 } });
          if (raced?.payload_sha256 === fingerprint) {
            await persistNotification(db, event);
            duplicate_ids.push(event.event_id);
            heartbeatSource = event.source;
          }
          else rejected.push({ event_id: event.event_id, code: "event_id_payload_conflict", retryable: false });
        } else {
          rejected.push({ event_id: event.event_id, code: "storage_unavailable", retryable: true });
        }
      }
    }
    if (heartbeatSource !== null) await persistDeviceHeartbeat(db, device, heartbeatSource);
    return apiResponse({ accepted_ids, duplicate_ids, rejected }, 200, request);
  } catch (error) {
    if (error instanceof ApiError) return errorResponse(request, error);
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
