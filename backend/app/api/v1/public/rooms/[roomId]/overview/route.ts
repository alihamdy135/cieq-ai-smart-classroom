import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, enforceRateLimit } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const PUBLIC_SENSOR_FIELDS = [
  "temperature_c",
  "humidity_pct",
  "pressure_hpa",
  "light_lux",
  "gas_index",
  "gas_adc_voltage_v",
  "gas_adc_raw",
  "noise_left_dbfs",
  "noise_right_dbfs",
  "sound_percentage",
  "motion_recent",
  "occupancy_state",
] as const;

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function publicEvent(event: Record<string, unknown>) {
  const payload = record(event.payload);
  const observation = record(payload.observation);
  const rawQuality = record(observation.quality);
  const quality: Record<string, string> = {};
  for (const field of PUBLIC_SENSOR_FIELDS) {
    const value = rawQuality[field];
    if (typeof value === "string") quality[field] = value;
  }
  const publicObservation: Record<string, unknown> = { quality };
  for (const field of PUBLIC_SENSOR_FIELDS) {
    if (field === "motion_recent") {
      publicObservation[field] = typeof observation[field] === "boolean" ? observation[field] : null;
    } else if (field === "occupancy_state") {
      publicObservation[field] = ["occupied_recent_motion", "no_recent_motion", "unknown"].includes(String(observation[field]))
        ? observation[field]
        : "unknown";
    } else {
      publicObservation[field] = numberOrNull(observation[field]);
    }
  }

  return {
    event_id: typeof event.event_id === "string" ? event.event_id : "",
    room_id: typeof event.room_id === "string" ? event.room_id : "unknown",
    observed_at: typeof event.observed_at === "string" ? event.observed_at : null,
    received_at: event.received_at instanceof Date ? event.received_at.toISOString() : typeof event.received_at === "string" ? event.received_at : null,
    clock_synced: event.clock_synced === true,
    source: typeof event.source === "string" ? event.source : "unknown",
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

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const publicRoomId = process.env.CIEQ_PUBLIC_ROOM_ID || "room-001";
    if (roomId !== publicRoomId) throw new ApiError(404, "not_found", "Public classroom data is not enabled for this room.");

    const forwardedFor = request.headers.get("x-vercel-forwarded-for")
      || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim()
      || "unknown";
    enforceRateLimit(`public-overview:${forwardedFor}`, 60);

    const db = await getDb();
    const events = db.collection("events");
    const deviceId = process.env.CIEQ_DEVICE_ID || "cieq-pi-001";
    const latestEvent = await events.find({ room_id: roomId, device_id: deviceId, event_type: "telemetry", source: "physical" })
      .sort({ observed_at: -1, event_id: -1 }).limit(1).next();
    const url = new URL(request.url);
    const requestedFrom = url.searchParams.get("from");
    const requestedTo = url.searchParams.get("to");
    const parsedFrom = requestedFrom ? Date.parse(requestedFrom) : Date.now() - 24 * 60 * 60 * 1000;
    const parsedTo = requestedTo ? Date.parse(requestedTo) : Date.now();
    if (!Number.isFinite(parsedFrom) || !Number.isFinite(parsedTo) || parsedFrom > parsedTo) {
      throw new ApiError(422, "invalid_range", "from and to must be an ordered ISO-8601 time range.");
    }
    if (parsedTo - parsedFrom > 7 * 24 * 60 * 60 * 1000) {
      throw new ApiError(422, "range_too_large", "Public history is limited to seven days per request.");
    }
    const recentEvents = await events.find({
      room_id: roomId,
      device_id: deviceId,
      event_type: "telemetry",
      source: "physical",
      observed_at: { $gte: new Date(parsedFrom).toISOString(), $lte: new Date(parsedTo).toISOString() },
    }).sort({ observed_at: -1, event_id: -1 }).limit(100).toArray();

    const latest = latestEvent ? publicEvent(latestEvent) : null;
    const observed = latest?.observed_at ? Date.parse(latest.observed_at) : Number.NaN;
    const items = recentEvents.map(publicEvent);
    if (latest && !items.some((item) => item.observed_at === latest.observed_at)) {
      items.unshift(latest);
    }
    const device = await db.collection("devices").findOne(
      { device_id: deviceId, room_id: roomId, revoked: { $ne: true } },
      { projection: { device_id: 1, last_seen_at: 1, last_ack_at: 1, last_command_status: 1, last_command_note: 1 } },
    );
    const notificationEvents = await db.collection("notifications")
      .find({ room_id: roomId, device_id: deviceId, source: "physical" })
      .sort({ observed_at: -1, notification_id: -1 })
      .limit(50)
      .project({ _id: 0, notification_id: 1, code: 1, status: 1, severity: 1, message: 1, observed_at: 1 })
      .toArray();
    const lastSeen = device?.last_seen_at ? new Date(device.last_seen_at) : null;
    return apiResponse({
      room_id: roomId,
      latest: latest ? { item: latest, stale: !Number.isFinite(observed) || Date.now() - observed > 90_000 } : null,
      items: items.slice(0, 100),
      notifications: notificationEvents,
      device: {
        online: lastSeen !== null && Date.now() - lastSeen.getTime() <= 90_000,
        last_contact_at: lastSeen?.toISOString() || null,
        last_ack_at: device?.last_ack_at ? new Date(device.last_ack_at).toISOString() : null,
        actual_action: latest?.payload.actual_action || null,
        actual_window_states: latest?.payload.actual_window_states || null,
        servo_commanded_angles_deg: latest?.payload.servo_commanded_angles_deg || null,
        actuator_available: latest?.payload.actuator_available || null,
        physical_outputs_enabled: latest?.payload.physical_outputs_enabled ?? null,
        controller_running: latest?.payload.controller_running ?? null,
        last_command_status: device?.last_command_status || null,
        last_command_note: device?.last_command_note || null,
      },
    }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
