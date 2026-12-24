import { z } from "zod";
import { EventSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit, parseOrThrow, readJson, requireDevice, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const BatchSchema = z.object({ events: z.array(EventSchema).min(1).max(100) }).strict();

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
    for (const event of body.events) {
      if (event.device_id !== device.deviceId || event.room_id !== device.roomId) {
        rejected.push({ event_id: event.event_id, code: "device_room_scope_mismatch", retryable: false });
        continue;
      }
      const fingerprint = stableFingerprint(event);
      const existing = await db.collection("events").findOne({ device_id: device.deviceId, event_id: event.event_id }, { projection: { payload_sha256: 1 } });
      if (existing) {
        if (existing.payload_sha256 === fingerprint) duplicate_ids.push(event.event_id);
        else rejected.push({ event_id: event.event_id, code: "event_id_payload_conflict", retryable: false });
        continue;
      }
      try {
        await db.collection("events").insertOne({
          ...event,
          payload_sha256: fingerprint,
          received_at: new Date(),
        });
        accepted_ids.push(event.event_id);
      } catch (error) {
        if (error && typeof error === "object" && "code" in error && error.code === 11000) {
          const raced = await db.collection("events").findOne({ device_id: device.deviceId, event_id: event.event_id }, { projection: { payload_sha256: 1 } });
          if (raced?.payload_sha256 === fingerprint) duplicate_ids.push(event.event_id);
          else rejected.push({ event_id: event.event_id, code: "event_id_payload_conflict", retryable: false });
        } else {
          rejected.push({ event_id: event.event_id, code: "storage_unavailable", retryable: true });
        }
      }
    }
    await db.collection("devices").updateOne({ device_id: device.deviceId }, { $set: { last_seen_at: new Date(), last_event_at: new Date(), last_source: body.events.at(-1)?.source || null } });
    return apiResponse({ accepted_ids, duplicate_ids, rejected }, 200, request);
  } catch (error) {
    if (error instanceof ApiError) return errorResponse(request, error);
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
