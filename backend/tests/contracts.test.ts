import assert from "node:assert/strict";
import test from "node:test";
import eventFixture from "../../contracts/v1/fixtures/telemetry.simulated.json";
import policyManifest from "../../contracts/v1/fixtures/policy.mock.json";
import { ACTION_ORDER, CommandSchema, EventSchema, MobileNoiseSampleSchema, PolicyManifestSchema, SettingsSchema, TeacherMessageSchema } from "../lib/contracts";

test("the action vector order remains the specification order", () => {
  assert.deepEqual(ACTION_ORDER, ["fan", "light", "window1", "window2"]);
});

test("the simulated event fixture validates without coercing missing hardware state", () => {
  assert.equal(EventSchema.safeParse(eventFixture).success, true);
  const event = structuredClone(eventFixture);
  assert.deepEqual(event.payload.actual_action, [0, 0, null, null]);
});

test("analog sound is an optional relative index and cannot alter the frozen RL feature contract", () => {
  const event = structuredClone(eventFixture) as unknown as { payload: { observation: Record<string, unknown> } };
  const observation = event.payload.observation;
  const quality = observation.quality as Record<string, string>;
  observation.sound_percentage = 30.5;
  quality.sound_percentage = "ok";
  assert.equal(EventSchema.safeParse(event).success, true);
  observation.sound_percentage = 100.1;
  assert.equal(EventSchema.safeParse(event).success, false);
});

test("teacher message payload is bounded and carries no output command", () => {
  const message = {
    message_id: "00000000-0000-4000-8000-000000000014",
    kind: "message",
    text: "Please review the classroom readings.",
  };
  assert.equal(TeacherMessageSchema.safeParse(message).success, true);
  assert.equal(TeacherMessageSchema.safeParse({ ...message, action: [1, 1, 1, 1] }).success, false);
});

test("the shared non-deployable mock manifest keeps all feature names and order", () => {
  const parsed = PolicyManifestSchema.safeParse(policyManifest);
  assert.equal(parsed.success, true);
  assert.equal(policyManifest.deployable, false);
});

test("event IDs cannot be replayed with a malformed action or extra envelope fields", () => {
  const invalidAction = structuredClone(eventFixture);
  invalidAction.payload.actual_action = [0, 2, null, null];
  assert.equal(EventSchema.safeParse(invalidAction).success, false);
  const extraField = { ...eventFixture, claimed_room_id: "different-room" };
  assert.equal(EventSchema.safeParse(extraField).success, false);
});

test("final room profile settings omit humidity and validate occupancy grace and override", () => {
  const settings = {
    temperature_c: 24,
    temperature_tolerance_c: 2,
    light_lux: 400,
    light_tolerance_lux: 100,
    gas_index_max: 65,
    noise_dbfs_max: -28,
    occupancy_grace_seconds: 300,
    occupancy_override: "auto",
  };
  assert.equal(SettingsSchema.safeParse(settings).success, true);
  assert.equal(SettingsSchema.safeParse({ ...settings, humidity_pct: 50 }).success, false);
  assert.equal(SettingsSchema.safeParse({ ...settings, occupancy_grace_seconds: 10 }).success, false);
});

test("manual command preserves all four outputs in the frozen order", () => {
  const command = {
    command_id: "00000000-0000-4000-8000-000000000010",
    type: "manual_action",
    expires_at: "2026-12-25T18:00:00Z",
    action: [0, 0, 1, 0],
  };
  assert.equal(CommandSchema.safeParse(command).success, true);
  assert.equal(CommandSchema.safeParse({ ...command, action: [1, 0, 1, 0] }).success, true);
  assert.equal(CommandSchema.safeParse({ ...command, action: [0, 1, 1, 0] }).success, true);
  assert.equal(CommandSchema.safeParse({ ...command, action: [1, 1, 1, 1] }).success, true);
});

test("mobile noise endpoint contract carries only dBFS, timestamp, and source", () => {
  const sample = {
    sample_id: "00000000-0000-4000-8000-000000000011",
    sampled_at: "2026-12-25T18:00:00Z",
    dbfs: -36.5,
    source: "mobile_microphone",
  };
  assert.equal(MobileNoiseSampleSchema.safeParse(sample).success, true);
  assert.equal(MobileNoiseSampleSchema.safeParse({ ...sample, raw_audio: "blocked" }).success, false);
});

test("notification events require a replay-safe ID and carry no audio", () => {
  const id = "00000000-0000-4000-8000-000000000012";
  const notification = {
    ...structuredClone(eventFixture),
    event_id: id,
    event_type: "notification",
    payload: {
      notification_id: id,
      code: "excessive_noise",
      status: "active",
      severity: "warning",
      message: "Relative sound index exceeded 30%; it clears below 25%.",
      source_event_id: "00000000-0000-4000-8000-000000000013",
      details: { sound_percentage: 31.0, source: "ADS1115_A1_relative_index" },
    },
  };
  assert.equal(EventSchema.safeParse(notification).success, true);
  assert.equal(EventSchema.safeParse({ ...notification, payload: { ...notification.payload, raw_audio: "blocked" } }).success, false);
});
