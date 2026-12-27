import { z } from "zod";
import policyFeatures from "../../contracts/v1/policy-features.json";

export const ACTION_ORDER = ["fan", "light", "window1", "window2"] as const;
export const POLICY_FEATURES = policyFeatures as string[];
const finiteNullable = z.number().finite().nullable();
const quality = z.enum(["ok", "stale", "missing", "out_of_range", "uncalibrated", "error"]);

export const ActionSchema = z.tuple([
  z.union([z.literal(0), z.literal(1)]),
  z.union([z.literal(0), z.literal(1)]),
  z.union([z.literal(0), z.literal(1)]),
  z.union([z.literal(0), z.literal(1)]),
]);

export const ActualActionSchema = z.tuple([
  z.union([z.literal(0), z.literal(1), z.null()]),
  z.union([z.literal(0), z.literal(1), z.null()]),
  z.union([z.literal(0), z.literal(1), z.null()]),
  z.union([z.literal(0), z.literal(1), z.null()]),
]);

export const NotificationPayloadSchema = z.object({
  notification_id: z.string().uuid(),
  code: z.enum(["high_temperature", "poor_air_quality", "excessive_noise", "sensor_failure", "safety_blocked"]),
  status: z.enum(["active", "resolved"]),
  severity: z.enum(["info", "warning", "critical"]),
  message: z.string().min(1).max(240),
  source_event_id: z.string().uuid(),
  details: z.record(z.string(), z.unknown()).default({}),
}).strict();

export const ObservationSchema = z.object({
  temperature_c: finiteNullable,
  humidity_pct: finiteNullable,
  pressure_hpa: finiteNullable,
  light_lux: finiteNullable,
  gas_index: finiteNullable,
  gas_adc_raw: z.number().int().min(0).max(65535).nullable().optional(),
  gas_adc_voltage_v: finiteNullable.optional(),
  gas_module_voltage_v: finiteNullable.optional(),
  noise_left_dbfs: finiteNullable,
  noise_right_dbfs: finiteNullable,
  sound_percentage: z.number().finite().min(0).max(100).nullable().optional(),
  motion_recent: z.boolean().nullable(),
  occupancy_state: z.enum(["occupied_recent_motion", "no_recent_motion", "unknown"]),
  quality: z.object({
    temperature_c: quality,
    humidity_pct: quality,
    pressure_hpa: quality,
    light_lux: quality,
    gas_index: quality,
    noise_left_dbfs: quality,
    noise_right_dbfs: quality,
    motion_recent: quality,
    sound_percentage: quality.optional(),
  }).strict(),
  sensor_metadata: z.record(z.string(), z.object({
    sampled_at: z.string().datetime({ offset: true }),
    age_ms: z.number().int().nonnegative(),
    calibration_version: z.string().max(80).nullable(),
    source: z.string().max(80).nullable(),
  }).strict()).optional(),
}).strict();

export const EventSchema = z.object({
  schema_version: z.literal("1.0"),
  device_id: z.string().min(1).max(64),
  room_id: z.string().min(1).max(64),
  event_id: z.string().uuid(),
  event_type: z.enum(["telemetry", "decision", "health", "command_ack", "notification"]),
  observed_at: z.string().datetime({ offset: true }),
  clock_synced: z.boolean(),
  source: z.enum(["physical", "simulated", "replay"]),
  session_id: z.string().uuid(),
  payload: z.record(z.string(), z.unknown()).refine((v) => Object.keys(v).length > 0, "payload must not be empty"),
}).strict().superRefine((event, ctx) => {
  if (event.event_type === "notification") {
    const parsed = NotificationPayloadSchema.safeParse(event.payload);
    if (!parsed.success) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload"], message: "invalid notification payload" });
    } else if (parsed.data.notification_id !== event.event_id) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "notification_id"], message: "notification_id must equal event_id" });
    }
    return;
  }
  if (event.event_type !== "telemetry") return;
  const observation = ObservationSchema.safeParse(event.payload.observation);
  if (!observation.success) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "observation"], message: "invalid canonical observation" });
  }
  if (event.payload.score_pct !== null && (typeof event.payload.score_pct !== "number" || !Number.isFinite(event.payload.score_pct) || event.payload.score_pct < 0 || event.payload.score_pct > 100)) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "score_pct"], message: "score_pct must be null or 0..100" });
  }
  const coverage = event.payload.score_coverage_pct;
  if (typeof coverage !== "number" || !Number.isFinite(coverage) || coverage < 0 || coverage > 100) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "score_coverage_pct"], message: "score coverage must be 0..100" });
  }
  if (event.payload.actual_action !== undefined && !ActualActionSchema.safeParse(event.payload.actual_action).success) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "actual_action"], message: "actual_action must be four binary-or-unknown values in frozen order" });
  }
  if (event.payload.dimensions_pct !== undefined) {
    const dimensions = z.object({ thermal: finiteNullable, humidity: finiteNullable, light: finiteNullable, gas: finiteNullable, noise: finiteNullable }).strict().safeParse(event.payload.dimensions_pct);
    if (!dimensions.success) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "dimensions_pct"], message: "dimensions_pct must contain bounded five-domain score values" });
    } else if (Object.values(dimensions.data).some((value) => value !== null && (value < 0 || value > 100))) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["payload", "dimensions_pct"], message: "dimensions_pct values must be from 0 to 100 or null" });
    }
  }
});

export const PolicyManifestSchema = z.object({
  schema_version: z.string().min(1).max(80),
  policy_api_version: z.string().min(1).max(80),
  model_version: z.string().min(1).max(128),
  deployable: z.boolean(),
  runtime: z.string().min(1).max(80).optional(),
  observation_order: z.array(z.string()).length(POLICY_FEATURES.length),
  action_order: z.tuple([z.literal("fan"), z.literal("light"), z.literal("window1"), z.literal("window2")]),
  sha256: z.string().regex(/^[a-f\d]{64}$/i).optional(),
  artifact_file: z.string().min(1).max(200).optional(),
  artifact_sha256: z.string().regex(/^[a-f\d]{64}$/i).optional(),
  output_encoding: z.enum(["four_binary_logits", "dqn_q_values_lsb_fan"]).optional(),
  golden_vectors_file: z.string().min(1).max(200).optional(),
  scaler: z.object({
    means: z.array(z.number().finite()).length(POLICY_FEATURES.length),
    stds: z.array(z.number().finite().positive()).length(POLICY_FEATURES.length),
    clip_min: z.array(z.number().finite()).length(POLICY_FEATURES.length),
    clip_max: z.array(z.number().finite()).length(POLICY_FEATURES.length),
    fixed_physical_range_scaling: z.boolean().optional(),
  }).strict().optional(),
}).passthrough().superRefine((manifest, ctx) => {
  if (JSON.stringify(manifest.observation_order) !== JSON.stringify(POLICY_FEATURES)) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["observation_order"], message: "policy feature order mismatch" });
  }
  if (manifest.deployable && !manifest.sha256 && !manifest.artifact_sha256) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["sha256"], message: "deployable model requires a SHA-256" });
  }
  if (manifest.deployable && manifest.runtime === "numpy_mlp_json") {
    if (!manifest.artifact_file || !manifest.golden_vectors_file || !manifest.output_encoding || !manifest.scaler) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["runtime"], message: "numpy_mlp_json releases require artifact, scaler, output decoder, and golden-vector references" });
    }
  }
});

export const FeedbackSchema = z.object({
  feedback_id: z.string().uuid(),
  event_id: z.string().uuid(),
  dimensions_pct: z.object({
    thermal: z.number().finite().min(0).max(100).optional(),
    humidity: z.number().finite().min(0).max(100).optional(),
    light: z.number().finite().min(0).max(100).optional(),
    air: z.number().finite().min(0).max(100).optional(),
    acoustic: z.number().finite().min(0).max(100).optional(),
  }).strict(),
  overall_rating_pct: z.number().finite().min(0).max(100).optional(),
  direction: z.enum(["too_cold", "comfortable", "too_hot", "too_dark", "too_bright", "too_noisy", "other"]).optional(),
  target_dimension: z.enum(["thermal", "humidity", "light", "air", "acoustic"]).optional(),
  target_value_pct: z.number().finite().min(0).max(100).optional(),
  consent: z.literal(true),
}).strict()
  .refine((value) => Object.keys(value.dimensions_pct).length > 0 || value.overall_rating_pct !== undefined, "at least one rating is required")
  .refine((value) => (value.target_dimension === undefined) === (value.target_value_pct === undefined), "target_dimension and target_value_pct must be supplied together");

export const TeacherMessageSchema = z.object({
  message_id: z.string().uuid(),
  kind: z.enum(["message", "feedback", "status_update"]),
  text: z.string().trim().min(1).max(2000),
}).strict();

export const SettingsSchema = z.object({
  temperature_c: z.number().finite().min(16).max(32),
  temperature_tolerance_c: z.number().finite().min(0.5).max(6),
  light_lux: z.number().finite().min(50).max(2000),
  light_tolerance_lux: z.number().finite().min(10).max(500),
  gas_index_max: z.number().finite().min(0).max(100),
  noise_dbfs_max: z.number().finite().min(-100).max(0),
  occupancy_grace_seconds: z.number().int().min(60).max(3600),
  occupancy_override: z.enum(["auto", "occupied", "vacant"]).default("auto"),
}).strict();

export const MobileNoiseSampleSchema = z.object({
  sample_id: z.string().uuid(),
  sampled_at: z.string().datetime({ offset: true }),
  dbfs: z.number().finite().min(-120).max(0),
  source: z.literal("mobile_microphone"),
}).strict();

export const CommandSchema = z.discriminatedUnion("type", [
  z.object({ command_id: z.string().uuid(), type: z.literal("set_mode"), mode: z.enum(["shadow", "auto", "manual", "safe"]), expires_at: z.string().datetime({ offset: true }) }).strict(),
  z.object({ command_id: z.string().uuid(), type: z.literal("manual_action"), action: ActionSchema, expires_at: z.string().datetime({ offset: true }) }).strict(),
  z.object({ command_id: z.string().uuid(), type: z.literal("sync_now"), expires_at: z.string().datetime({ offset: true }) }).strict(),
]);
