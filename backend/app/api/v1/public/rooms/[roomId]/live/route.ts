import type { Document } from "mongodb";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const SENSOR_FIELDS = [
  "temperature_c", "humidity_pct", "pressure_hpa", "light_lux", "gas_index",
  "gas_adc_voltage_v", "gas_adc_raw", "noise_left_dbfs", "noise_right_dbfs",
  "sound_percentage", "motion_recent", "occupancy_state",
] as const;

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
}

function publicEvent(value: Document) {
  const payload = record(value.payload);
  const observation = record(payload.observation);
  const rawQuality = record(observation.quality);
  const quality: Record<string, string> = {};
  const publicObservation: Record<string, unknown> = {};
  for (const field of SENSOR_FIELDS) {
    if (typeof rawQuality[field] === "string") quality[field] = rawQuality[field] as string;
    const fieldValue = observation[field];
    publicObservation[field] = field === "occupancy_state"
      ? (["occupied_recent_motion", "no_recent_motion", "unknown"].includes(String(fieldValue)) ? fieldValue : "unknown")
      : field === "motion_recent"
        ? (typeof fieldValue === "boolean" ? fieldValue : null)
        : (typeof fieldValue === "number" && Number.isFinite(fieldValue) ? fieldValue : null);
  }
  publicObservation.quality = quality;
  const receivedAt = value.received_at instanceof Date
    ? value.received_at
    : typeof value.received_at === "string" ? new Date(value.received_at) : null;
  const observedAt = typeof value.observed_at === "string" ? value.observed_at : null;
  const observedMs = observedAt ? Date.parse(observedAt) : Number.NaN;
  const serverLatency = value.clock_synced === true && receivedAt && Number.isFinite(observedMs)
    ? Math.max(0, receivedAt.getTime() - observedMs) : null;
  return {
    event_id: typeof value.event_id === "string" ? value.event_id : "",
    room_id: typeof value.room_id === "string" ? value.room_id : "room-001",
    observed_at: observedAt,
    received_at: receivedAt && Number.isFinite(receivedAt.getTime()) ? receivedAt.toISOString() : null,
    clock_synced: value.clock_synced === true,
    server_delivery_latency_ms: serverLatency,
    source: typeof value.source === "string" ? value.source : "unknown",
    payload: {
      observation: publicObservation,
      actual_action: Array.isArray(payload.actual_action) ? payload.actual_action : null,
      actual_window_states: Array.isArray(payload.actual_window_states) ? payload.actual_window_states : null,
      servo_commanded_angles_deg: Array.isArray(payload.servo_commanded_angles_deg) ? payload.servo_commanded_angles_deg : null,
      actuator_available: Array.isArray(payload.actuator_available)
        ? payload.actuator_available.slice(0, 4).map((value: unknown) => typeof value === "boolean" ? value : null)
        : null,
      physical_outputs_enabled: typeof payload.physical_outputs_enabled === "boolean" ? payload.physical_outputs_enabled : null,
      controller_running: typeof payload.controller_running === "boolean" ? payload.controller_running : null,
      motion_semantics: typeof payload.motion_semantics === "string" ? payload.motion_semantics : null,
    },
  };
}

function validCursor(at: string | null, id: string | null, name: string) {
  if (at === null && id === null) return null;
  if (!at || !id || !Number.isFinite(Date.parse(at)) || id.length > 128) {
    throw new ApiError(422, "invalid_cursor", `${name} cursor requires a valid timestamp and ID.`);
  }
  return { at, id };
}

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const publicRoomId = process.env.CIEQ_PUBLIC_ROOM_ID || "room-001";
    if (roomId !== publicRoomId) throw new ApiError(404, "not_found", "Public classroom data is not enabled for this room.");
    const forwardedFor = request.headers.get("x-vercel-forwarded-for")
      || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "unknown";
    enforceRateLimit(`public-live:${forwardedFor}`, 60);

    const url = new URL(request.url);
    const eventCursor = validCursor(url.searchParams.get("after_at"), url.searchParams.get("after_id"), "Event");
    const notificationCursor = validCursor(url.searchParams.get("notifications_after_at"), url.searchParams.get("notifications_after_id"), "Notification");
    const deviceId = process.env.CIEQ_DEVICE_ID || "cieq-pi-001";
    const db = await getDb();
    await ensureIndexes(db);
    const events = db.collection("events");
    const eventScope: Document = { room_id: roomId, device_id: deviceId, event_type: "telemetry", source: "physical" };
    const latestRaw = await events.find(eventScope).sort({ observed_at: -1, event_id: -1 }).limit(1).next();

    let samples: Document[] = [];
    let samplesHasMore = false;
    if (eventCursor) {
      const query: Document = { ...eventScope, $or: [
        { observed_at: { $gt: eventCursor.at } },
        { observed_at: eventCursor.at, event_id: { $gt: eventCursor.id } },
      ] };
      const page = await events.find(query).sort({ observed_at: 1, event_id: 1 }).limit(101).toArray();
      samplesHasMore = page.length > 100;
      samples = samplesHasMore ? page.slice(0, 100) : page;
    }

    const notificationsCollection = db.collection("notifications");
    const notificationScope = { room_id: roomId, device_id: deviceId, source: "physical" };
    let notificationItems: Document[];
    let notificationsHasMore = false;
    if (notificationCursor) {
      const page = await notificationsCollection.find({ ...notificationScope, $or: [
        { observed_at: { $gt: new Date(notificationCursor.at) } },
        { observed_at: new Date(notificationCursor.at), notification_id: { $gt: notificationCursor.id } },
      ] }).sort({ observed_at: 1, notification_id: 1 }).limit(101).toArray();
      notificationsHasMore = page.length > 100;
      notificationItems = notificationsHasMore ? page.slice(0, 100) : page;
    } else {
      notificationItems = (await notificationsCollection.find(notificationScope)
        .sort({ observed_at: -1, notification_id: -1 }).limit(50).toArray()).reverse();
    }

    const device = await db.collection("devices").findOne(
      { device_id: deviceId, room_id: roomId, revoked: { $ne: true } },
      { projection: { last_seen_at: 1 } },
    );
    const lastSeen = device?.last_seen_at ? new Date(device.last_seen_at) : null;
    const latest = latestRaw ? publicEvent(latestRaw) : null;
    const latestAt = latest?.observed_at ? Date.parse(latest.observed_at) : Number.NaN;
    return apiResponse({
      room_id: roomId,
      server_time: new Date().toISOString(),
      latest: latest ? { item: latest, stale: !Number.isFinite(latestAt) || Date.now() - latestAt > 90_000 } : null,
      samples: samples.map(publicEvent),
      samples_has_more: samplesHasMore,
      notifications: notificationItems.map((item) => ({
        notification_id: item.notification_id,
        event_id: item.event_id,
        code: item.code,
        status: item.status,
        severity: item.severity,
        message: item.message,
        observed_at: item.observed_at instanceof Date ? item.observed_at.toISOString() : item.observed_at,
      })),
      notifications_has_more: notificationsHasMore,
      device: {
        device_id: deviceId,
        online: lastSeen !== null && Number.isFinite(lastSeen.getTime()) && Date.now() - lastSeen.getTime() <= 90_000,
        last_contact_at: lastSeen && Number.isFinite(lastSeen.getTime()) ? lastSeen.toISOString() : null,
        actual_action: latest?.payload.actual_action ?? null,
        actual_window_states: latest?.payload.actual_window_states ?? null,
        servo_commanded_angles_deg: latest?.payload.servo_commanded_angles_deg ?? null,
        actuator_available: latest?.payload.actuator_available ?? null,
        physical_outputs_enabled: latest?.payload.physical_outputs_enabled ?? null,
        controller_running: latest?.payload.controller_running ?? null,
      },
    }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
