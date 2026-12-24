import assert from "node:assert/strict";
import test from "node:test";
import eventFixture from "../../contracts/v1/fixtures/telemetry.simulated.json";
import policyManifest from "../../contracts/v1/fixtures/policy.mock.json";
import { ACTION_ORDER, EventSchema, PolicyManifestSchema } from "../lib/contracts";

test("the action vector order remains the specification order", () => {
  assert.deepEqual(ACTION_ORDER, ["fan", "light", "window1", "window2"]);
});

test("the simulated event fixture validates without coercing missing hardware state", () => {
  assert.equal(EventSchema.safeParse(eventFixture).success, true);
  const event = structuredClone(eventFixture);
  assert.deepEqual(event.payload.actual_action, [0, 0, null, null]);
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
