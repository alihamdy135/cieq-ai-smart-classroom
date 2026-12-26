import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, enforceRateLimit } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const PUBLIC_DIMENSIONS = new Set(["thermal", "humidity", "light", "gas", "noise"]);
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
  const rawDimensions = record(payload.dimensions_pct);
  const dimensions: Record<string, number | null> = {};
  for (const dimension of PUBLIC_DIMENSIONS) {
    dimensions[dimension] = numberOrNull(rawDimensions[dimension]);
  }

  const publicObservation: Record<string, unknown> = { quality };
  for (const field of PUBLIC_SENSOR_FIELDS) {
    publicObservation[field] = numberOrNull(observation[field]);
  }

  return {
    room_id: typeof event.room_id === "string" ? event.room_id : "unknown",
    observed_at: typeof event.observed_at === "string" ? event.observed_at : null,
    source: typeof event.source === "string" ? event.source : "unknown",
    payload: {
      observation: publicObservation,
      score_pct: numberOrNull(payload.score_pct),
      score_coverage_pct: numberOrNull(payload.score_coverage_pct) ?? 0,
      dimensions_pct: dimensions,
      allowed_action: Array.isArray(payload.allowed_action) ? payload.allowed_action : null,
      policy_proposal: Array.isArray(payload.policy_proposal) ? payload.policy_proposal : null,
      actual_action: Array.isArray(payload.actual_action) ? payload.actual_action : null,
      actual_window_states: Array.isArray(payload.actual_window_states) ? payload.actual_window_states : null,
      mode: typeof payload.mode === "string" ? payload.mode : "unknown",
      inference_latency_ms: numberOrNull(payload.inference_latency_ms),
      model_version: typeof payload.model_version === "string" ? payload.model_version : null,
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
    const latestEvent = await events.find({ room_id: roomId, event_type: "telemetry" })
      .sort({ observed_at: -1, event_id: -1 }).limit(1).next();
    const historyFloor = new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString();
    const recentEvents = await events.find({
      room_id: roomId,
      event_type: "telemetry",
      observed_at: { $gte: historyFloor },
    }).sort({ observed_at: -1, event_id: -1 }).limit(24).toArray();

    const latest = latestEvent ? publicEvent(latestEvent) : null;
    const observed = latest?.observed_at ? Date.parse(latest.observed_at) : Number.NaN;
    const items = recentEvents.map(publicEvent);
    if (latest && !items.some((item) => item.observed_at === latest.observed_at)) {
      items.unshift(latest);
    }
    const device = await db.collection("devices").findOne(
      { room_id: roomId, revoked: { $ne: true } },
      { projection: { device_id: 1, last_seen_at: 1, last_ack_at: 1, last_command_status: 1, last_command_note: 1 } },
    );
    const state = device?.device_id
      ? await db.collection("device_state").findOne(
          { device_id: device.device_id },
          { projection: { mode: 1, actual_action: 1, actual_window_states: 1, servo_commanded_angles_deg: 1 } },
        )
      : null;
    const lastSeen = device?.last_seen_at ? new Date(device.last_seen_at) : null;
    return apiResponse({
      room_id: roomId,
      latest: latest ? { item: latest, stale: !Number.isFinite(observed) || Date.now() - observed > 90_000 } : null,
      items: items.slice(0, 24),
      device: {
        online: lastSeen !== null && Date.now() - lastSeen.getTime() <= 90_000,
        last_contact_at: lastSeen?.toISOString() || null,
        last_ack_at: device?.last_ack_at ? new Date(device.last_ack_at).toISOString() : null,
        mode: state?.mode || latest?.payload.mode || "shadow",
        actual_action: state?.actual_action || latest?.payload.actual_action || null,
        actual_window_states: state?.actual_window_states || latest?.payload.actual_window_states || null,
        servo_commanded_angles_deg: state?.servo_commanded_angles_deg || null,
        last_command_status: device?.last_command_status || null,
        last_command_note: device?.last_command_note || null,
      },
    }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
