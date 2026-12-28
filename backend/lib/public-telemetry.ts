import type { Document } from "mongodb";

const SENSOR_FIELDS = [
  "temperature_c", "humidity_pct", "pressure_hpa", "light_lux", "gas_index",
  "gas_adc_voltage_v", "gas_adc_raw", "noise_left_dbfs", "noise_right_dbfs",
  "sound_percentage", "motion_recent", "occupancy_state",
] as const;

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
}

export function publicTelemetry(value: Document) {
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
  return {
    event_id: typeof value.event_id === "string" ? value.event_id : "",
    room_id: typeof value.room_id === "string" ? value.room_id : "unknown",
    observed_at: observedAt,
    received_at: receivedAt && Number.isFinite(receivedAt.getTime()) ? receivedAt.toISOString() : null,
    clock_synced: value.clock_synced === true,
    server_delivery_latency_ms: value.clock_synced === true && receivedAt && Number.isFinite(observedMs)
      ? Math.max(0, receivedAt.getTime() - observedMs) : null,
    source: typeof value.source === "string" ? value.source : "unknown",
    payload: {
      observation: publicObservation,
      actual_action: Array.isArray(payload.actual_action) ? payload.actual_action : null,
      virtual_action: payload.virtual_action_semantics === "software_only_no_physical_feedback" && Array.isArray(payload.virtual_action) && payload.virtual_action.length === 4
        ? payload.virtual_action.map((value: unknown) => value === 0 || value === 1 ? value : null)
        : null,
      virtual_windows_enabled: payload.virtual_windows_enabled === true,
      virtual_window_rule_available: typeof payload.virtual_window_rule_available === "boolean" ? payload.virtual_window_rule_available : null,
      virtual_action_semantics: payload.virtual_action_semantics === "software_only_no_physical_feedback" ? "software_only_no_physical_feedback" : null,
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
