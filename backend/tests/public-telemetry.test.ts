import assert from "node:assert/strict";
import test from "node:test";
import { publicTelemetry } from "../lib/public-telemetry";

test("public physical telemetry preserves missing outputs and adds millisecond receipt metadata", () => {
  const projected = publicTelemetry({
    event_id: "event-1",
    room_id: "room-001",
    device_id: "cieq-pi-001",
    observed_at: "2026-12-27T22:58:25.318Z",
    received_at: new Date("2026-12-27T22:58:27.267Z"),
    clock_synced: true,
    source: "physical",
    payload: {
      observation: {
        temperature_c: 21.25,
        humidity_pct: null,
        sound_percentage: null,
        quality: { temperature_c: "ok", humidity_pct: "missing", sound_percentage: "missing" },
      },
      actual_action: [null, null, null, null],
      actual_window_states: ["unknown", "unknown"],
      physical_outputs_enabled: false,
      raw_audio: "must never be projected",
    },
  });

  assert.equal(projected.observed_at, "2026-12-27T22:58:25.318Z");
  assert.equal(projected.received_at, "2026-12-27T22:58:27.267Z");
  assert.equal(projected.server_delivery_latency_ms, 1949);
  assert.equal(projected.payload.observation.temperature_c, 21.25);
  assert.equal(projected.payload.observation.humidity_pct, null);
  assert.equal(projected.payload.observation.sound_percentage, null);
  assert.deepEqual(projected.payload.actual_action, [null, null, null, null]);
  assert.equal(projected.payload.physical_outputs_enabled, false);
  assert.equal("raw_audio" in projected.payload, false);
});

test("unsynchronized Pi clocks do not produce a misleading delivery latency", () => {
  const projected = publicTelemetry({
    event_id: "event-2",
    room_id: "room-001",
    observed_at: "2026-12-27T22:58:25.318Z",
    received_at: new Date("2026-12-27T22:58:27.267Z"),
    clock_synced: false,
    source: "physical",
    payload: { observation: {} },
  });
  assert.equal(projected.server_delivery_latency_ms, null);
});
