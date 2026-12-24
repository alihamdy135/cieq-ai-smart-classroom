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
  z.union([z.literal(0), z.literal(1)]),
  z.union([z.literal(0), z.literal(1)]),
  z.union([z.literal(0), z.literal(1), z.null()]),
  z.union([z.literal(0), z.literal(1), z.null()]),
]);

export const ObservationSchema = z.object({
  temperature_c: finiteNullable,
  humidity_pct: finiteNullable,
  pressure_hpa: finiteNullable,
  light_lux: finiteNullable,
  gas_index: finiteNullable,
  gas_adc_voltage_v: finiteNullable.optional(),
  noise_left_dbfs: finiteNullable,
  noise_right_dbfs: finiteNullable,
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
  }).strict(),
  sensor_metadata: z.record(z.object({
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
  event_type: z.enum(["telemetry", "decision", "health", "command_ack"]),
  observed_at: z.string().datetime({ offset: true }),
  clock_synced: z.boolean(),
  source: z.enum(["physical", "simulated", "replay"]),
  session_id: z.string().uuid(),
  payload: z.record(z.unknown()).refine((v) => Object.keys(v).length > 0, "payload must not be empty"),
}).strict().superRefine((event, ctx) => {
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
  observation_order: z.array(z.string()).length(POLICY_FEATURES.length),
  action_order: z.tuple([z.literal("fan"), z.literal("light"), z.literal("window1"), z.literal("window2")]),
  sha256: z.string().regex(/^[a-f\d]{64}$/i).optional(),
}).passthrough().superRefine((manifest, ctx) => {
  if (JSON.stringify(manifest.observation_order) !== JSON.stringify(POLICY_FEATURES)) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["observation_order"], message: "policy feature order mismatch" });
  }
  if (manifest.deployable && !manifest.sha256) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ["sha256"], message: "deployable model requires a SHA-256" });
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

export const SettingsSchema = z.object({
  temperature_c: z.number().finite().min(16).max(32),
  temperature_tolerance_c: z.number().finite().min(0.5).max(6),
  humidity_pct: z.number().finite().min(20).max(80),
  humidity_tolerance_pct: z.number().finite().min(2).max(30),
  light_lux: z.number().finite().min(50).max(2000),
  light_tolerance_lux: z.number().finite().min(10).max(500),
  gas_index_max: z.number().finite().min(0).max(100),
  noise_dbfs_max: z.number().finite().min(-100).max(0),
}).strict();

export const CommandSchema = z.discriminatedUnion("type", [
  z.object({ command_id: z.string().uuid(), type: z.literal("set_mode"), mode: z.enum(["shadow", "auto", "manual", "safe"]), expires_at: z.string().datetime({ offset: true }) }).strict(),
  z.object({ command_id: z.string().uuid(), type: z.literal("manual_action"), action: ActionSchema, expires_at: z.string().datetime({ offset: true }) }).strict(),
  z.object({ command_id: z.string().uuid(), type: z.literal("sync_now"), expires_at: z.string().datetime({ offset: true }) }).strict(),
]);
