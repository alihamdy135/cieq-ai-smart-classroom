from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from edge.cieq.contracts import ContractError, decode_dqn_action, encode_dqn_action, validate_event, validate_manifest
from edge.cieq.daemon import EdgeRuntime
from edge.cieq.command_sync import CommandSync
from edge.cieq.drivers.fake import FakeSensors
from edge.cieq.drivers.raspberry_pi import DriverUnavailable, RaspberryPiOutputs, RaspberryPiSensors
from edge.cieq.feature_vector import build_policy_vector
from edge.cieq.policy import MockPolicy, PolicyAdapter, verify_golden_vectors
from edge.cieq.safety import EnvironmentalArbiter, SafetySupervisor
from edge.cieq.storage import EventConflict, SQLiteStore
from edge.cieq.sync import sync_once

ROOT = Path(__file__).resolve().parents[2]


def fixture_event():
    value = json.loads((ROOT / "contracts/v1/fixtures/telemetry.simulated.json").read_text())
    value["event_id"] = str(uuid4())
    value["session_id"] = str(uuid4())
    return value


class ContractTests(unittest.TestCase):
    def test_fixture_and_action_contract(self):
        event = fixture_event()
        self.assertEqual("simulated", validate_event(event)["source"])
        for index in range(16):
            self.assertEqual(index, encode_dqn_action(decode_dqn_action(index)))
        self.assertEqual(1, encode_dqn_action([1, 0, 0, 0]))
        self.assertEqual(8, encode_dqn_action([0, 0, 0, 1]))

    def test_nonfinite_and_wrong_action_rejected(self):
        value = fixture_event()
        value["payload"]["observation"]["temperature_c"] = float("nan")
        with self.assertRaises(ContractError):
            validate_event(value)
        with self.assertRaises(ContractError):
            encode_dqn_action([0, 2, 0, 0])

    def test_existing_mock_manifest_matches_frozen_contract(self):
        manifest = json.loads((ROOT / "contracts/v1/fixtures/policy.mock.json").read_text())
        validate_manifest(manifest)
        failures = verify_golden_vectors(manifest, ROOT / "contracts/v1/fixtures/policy.golden.json")
        self.assertEqual([], failures)

    def test_manifest_adapter_keeps_feature_and_action_order(self):
        manifest = json.loads((ROOT / "contracts/v1/fixtures/policy.mock.json").read_text())

        class CapturePolicy:
            received = None

            def predict(self, observation, missing_mask=None):
                self.received = observation
                return [0, 1, 0, 1]

        predictor = CapturePolicy()
        adapter = PolicyAdapter(manifest, predictor)
        action = adapter.predict([0.25] * 41)
        self.assertEqual([0, 1, 0, 1], action)
        self.assertEqual([0.25] * 41, predictor.received)


class StorageTests(unittest.TestCase):
    def test_atomic_outbox_and_duplicate_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            event = fixture_event()
            self.assertTrue(store.enqueue_event(event))
            self.assertFalse(store.enqueue_event(event))
            self.assertEqual(1, store.pending_count())
            altered = json.loads(json.dumps(event))
            altered["payload"]["score_coverage_pct"] = 10
            with self.assertRaises(EventConflict):
                store.enqueue_event(altered)
            store.acknowledge([], [event["event_id"]])
            self.assertEqual(0, store.pending_count())
            self.assertEqual("ok", store.integrity_check())

    def test_command_payload_is_durable_and_conflicts_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            command = {
                "command_id": str(uuid4()), "type": "manual_action",
                "action": [0, 0, 1, 0], "expires_at": "2026-12-25T18:00:00Z",
            }
            self.assertEqual("received", store.remember_command(command, "room-001"))
            self.assertEqual("received", store.remember_command(command, "room-001"))
            altered = {**command, "action": [0, 0, 0, 1]}
            with self.assertRaises(EventConflict):
                store.remember_command(altered, "room-001")

    def test_restart_preserves_pending_events(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "edge.sqlite3"
            SQLiteStore(path).enqueue_event(fixture_event())
            self.assertEqual(1, SQLiteStore(path).pending_count())

    def test_retry_attempt_is_persisted_and_delayed(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            event = fixture_event()
            store.enqueue_event(event)
            store.record_attempt([event["event_id"]], "network unavailable")
            self.assertEqual(1, store.pending_count())
            self.assertEqual([], store.pending())
            with store.transaction() as db:
                db.execute("UPDATE outbox SET next_attempt_at='2000-01-01T00:00:00Z' WHERE event_id=?", (event["event_id"],))
            self.assertEqual([event["event_id"]], [item["event_id"] for item in store.pending()])


class SafetyTests(unittest.TestCase):
    def test_shadow_proposal_is_not_driver_eligible(self):
        observation = FakeSensors().sample()
        result = SafetySupervisor(mode="shadow").decide(
            observation, [1, 1, 1, 1], [0, 0, None, None], available_action=[True] * 4
        )
        self.assertFalse(result.eligible_for_driver)
        self.assertEqual((1, 1, 1, 1), result.allowed_action)
        self.assertEqual((0, 0, None, None), result.actual_action)
        self.assertEqual((0, 0, None, None), result.actual_action)

    def test_auto_requires_approval_and_readiness(self):
        observation = FakeSensors({"gas_index": 20.0}).sample()
        observation["quality"]["gas_index"] = "ok"
        supervisor = SafetySupervisor(mode="auto", physical_outputs_enabled=True)
        denied = supervisor.decide(observation, [0, 0, 1, 0], [0, 0, None, None], available_action=[True] * 4, model_approved=False, hardware_ready=True)
        allowed = supervisor.decide(observation, [0, 0, 1, 0], [0, 0, None, None], available_action=[True] * 4, model_approved=True, hardware_ready=True)
        self.assertFalse(denied.eligible_for_driver)
        self.assertTrue(allowed.eligible_for_driver)

    def test_expired_manual_request_falls_back(self):
        observation = FakeSensors().sample()
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        result = SafetySupervisor(mode="manual").decide(observation, [1, 1, 0, 0], [0, 0, None, None], manual_action=[1, 1, 0, 0], manual_expires_at=now - timedelta(seconds=1), now=now)
        self.assertEqual((0, 0, 0, 0), result.allowed_action)
        self.assertIn("manual_override_missing_or_expired", result.block_reasons)

    def test_unknown_occupancy_holds_prior_requested_windows(self):
        observation = FakeSensors({"motion_recent": None}).sample()
        result = EnvironmentalArbiter().propose(observation, [0, 0, 1, 1], previous_action=(0, 0, 1, 0))
        self.assertEqual((0, 0, 1, 0), tuple(result.action))
        self.assertIn("occupancy_unknown_hold", result.reasons)

    def test_confirmed_vacancy_requests_safe_closure(self):
        observation = FakeSensors({"motion_recent": False}).sample()
        result = EnvironmentalArbiter().propose(observation, [0, 0, 1, 1])
        self.assertEqual((0, 0, 0, 0), result.action)
        self.assertIn("vacancy_confirmed_safe_close_request", result.reasons)

    def test_ventilation_has_priority_over_low_light(self):
        observation = FakeSensors({"temperature_c": 29.0, "light_lux": 50.0, "gas_index": 90.0}).sample()
        observation["quality"]["gas_index"] = "ok"
        result = EnvironmentalArbiter().propose(observation, [0, 0, 0, 0])
        self.assertEqual((1, 1, 1, 1), result.action)
        self.assertIn("air_quality_ventilation_priority", result.reasons)
        self.assertIn("temperature_ventilation_priority", result.reasons)


class FakeDriverTests(unittest.TestCase):
    def test_missing_sensor_is_null_and_flagged(self):
        observation = FakeSensors({"humidity_pct": None}).sample()
        self.assertIsNone(observation["humidity_pct"])
        self.assertEqual("missing", observation["quality"]["humidity_pct"])

    def test_final_profile_does_not_fill_humidity_or_unavailable_gas(self):
        observation = FakeSensors().sample()
        self.assertIsNone(observation["humidity_pct"])
        self.assertEqual("missing", observation["quality"]["humidity_pct"])
        self.assertIsNone(observation["gas_index"])
        self.assertEqual("uncalibrated", observation["quality"]["gas_index"])

    def test_feature_vector_has_frozen_shape_and_finite_values(self):
        vector = build_policy_vector(FakeSensors().sample(), [0, 0, 0, 0], hour=8.5, day=1)
        self.assertEqual(41, len(vector))
        self.assertTrue(all(isinstance(value, float) for value in vector))

    def test_control_updates_can_be_slower_than_telemetry(self):
        class CountingPolicy:
            calls = 0

            def predict(self, _):
                self.calls += 1
                return [1, 0, 0, 0]

        with tempfile.TemporaryDirectory() as directory:
            policy = CountingPolicy()
            runtime = EdgeRuntime(SQLiteStore(Path(directory) / "edge.sqlite3"), policy=policy)
            observation = FakeSensors().sample()
            first = runtime.record_observation(observation, control_due=True)
            second = runtime.record_observation(observation, control_due=False)
            self.assertEqual(1, policy.calls)
            self.assertEqual([1, 0, 0, 0], first["payload"]["policy_proposal"])
            self.assertEqual([0, 0, 0, 0], first["payload"]["rule_proposal"])
            self.assertEqual(first["payload"]["proposed_action"], second["payload"]["proposed_action"])
            self.assertEqual(0, first["payload"]["allowed_action"][0])
            self.assertEqual([None, None, None, None], first["payload"]["actual_action"])

    def test_runtime_loads_mock_manifest_as_shadow_only(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            with patch.dict(os.environ, {"CIEQ_POLICY_MANIFEST": str(ROOT / "contracts/v1/fixtures/policy.mock.json")}):
                runtime = EdgeRuntime(store, sensors=FakeSensors())
            event = runtime.sample_once()
            self.assertEqual("dummy-rule-1.0", event["payload"]["model_version"])
            self.assertEqual("policy_manifest_loaded_shadow_only", event["payload"]["model_load_status"])

    def test_alert_transitions_are_durable_events_and_do_not_repeat_each_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            runtime = EdgeRuntime(store, sensors=FakeSensors({
                "gas_index": 82.0, "sound_percentage": 31.0,
            }))
            event = runtime.sample_once()
            notifications = [item for item in store.pending() if item["event_type"] == "notification"]
            codes = {item["payload"]["code"] for item in notifications}
            self.assertIn("poor_air_quality", codes)
            self.assertIn("excessive_noise", codes)
            self.assertTrue(all(item["payload"]["notification_id"] == item["event_id"] for item in notifications))
            runtime.record_observation(FakeSensors({"gas_index": 82.0, "sound_percentage": 31.0}).sample(), control_due=False)
            self.assertEqual(len(notifications), len([item for item in store.pending() if item["event_type"] == "notification"]))
            self.assertEqual("telemetry", event["event_type"])


class PhysicalDriverGateTests(unittest.TestCase):
    def test_servo_driver_refuses_to_open_without_physical_enable(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(DriverUnavailable):
                RaspberryPiOutputs({}, physical_enable=False, supervised_confirmation="")

    def test_active_undervoltage_blocks_servo_initialization(self):
        hardware = {
            "fan_relay_gpio_bcm": 22,
            "light_relay_gpio_bcm": 27,
            "external_servo_power_verified": True,
            "servo_endpoints_measured": True,
            "servo1_gpio_bcm": 12,
            "servo2_gpio_bcm": 16,
        }
        with patch.dict(os.environ, {"CIEQ_PHYSICAL_OUTPUTS": "1"}, clear=True):
            with patch("edge.cieq.drivers.raspberry_pi.subprocess.run", return_value=MagicMock(stdout="throttled=0x1")):
                with self.assertRaisesRegex(DriverUnavailable, "undervoltage"):
                    RaspberryPiOutputs(hardware, physical_enable=True, supervised_confirmation="SUPERVISED_HARDWARE_READY")

    def test_analog_sound_requires_verified_divider_and_reports_relative_index(self):
        driver = object.__new__(RaspberryPiSensors)
        driver.sound_channel = MagicMock(voltage=0.5)
        driver.sound_divider_ratio = 0.5
        driver.sound_divider_verified = True
        driver.sound_min_voltage_v = 0.14
        driver.sound_max_voltage_v = 3.8
        driver.config = {"ads1115_input_max_v": 3.3}
        value = driver._read_sound_percentage()
        self.assertGreater(value, 23.0)
        self.assertLess(value, 24.0)
        driver.sound_divider_verified = False
        with self.assertRaisesRegex(DriverUnavailable, "divider"):
            driver._read_sound_percentage()


class SyncTests(unittest.TestCase):
    def test_local_sync_handles_partial_ack_and_quarantines_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            events = [fixture_event() for _ in range(3)]
            for event in events:
                store.enqueue_event(event)
            response = MagicMock()
            response.__enter__.return_value = response

            def reply(request, timeout):
                self.assertEqual(8, timeout)
                self.assertEqual("/api/v1/device/events/batch", urlsplit(request.full_url).path)
                body = json.loads(request.data)
                ids = [item["event_id"] for item in body["events"]]
                response.read.return_value = json.dumps({
                    "accepted_ids": ids[:1],
                    "duplicate_ids": ids[1:2],
                    "rejected": [{"event_id": ids[2], "code": "event_id_payload_conflict", "retryable": False}],
                }).encode()
                return response

            with patch.dict(os.environ, {"CIEQ_API_BASE_URL": "http://127.0.0.1:3000/api", "CIEQ_DEVICE_TOKEN": "x" * 40}), patch("edge.cieq.sync.urlopen", side_effect=reply):
                result = sync_once(store)
            self.assertEqual({"accepted": 1, "duplicates": 1, "rejected": 1}, {key: result[key] for key in ("accepted", "duplicates", "rejected")})
            self.assertEqual(0, store.pending_count())
            with store.transaction() as db:
                self.assertEqual(1, db.execute("SELECT COUNT(*) FROM outbox WHERE quarantined=1").fetchone()[0])


class CommandTests(unittest.TestCase):
    def test_auto_mode_and_unarmed_manual_actions_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            runner = CommandSync(store, api_base="https://example.invalid/api", device_token="x" * 40)
            future = "2099-12-25T18:00:00Z"
            auto = runner._execute({"type": "set_mode", "mode": "auto", "expires_at": future}, {})
            self.assertEqual("rejected", auto["status"])
            store.set_sync_state("controller_mode", "manual")
            action = runner._execute({"type": "manual_action", "action": [0, 0, 1, 0], "expires_at": future}, {})
            self.assertEqual("rejected", action["status"])
            self.assertIn("locally armed", action["note"])

    def test_armed_manual_uses_fake_output_and_keeps_position_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "hardware.json"
            config_path.write_text("{}")
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            store.set_sync_state("controller_mode", "manual")
            from edge.cieq.drivers.fake import FakeOutputs
            runner = CommandSync(store, output_factory=FakeOutputs)
            command = {"type": "manual_action", "action": [0, 0, 1, 0], "expires_at": "2099-12-25T18:00:00Z"}
            with patch.dict(os.environ, {
                "CIEQ_LOCAL_MANUAL_ARMED": "1",
                "CIEQ_PHYSICAL_OUTPUTS": "1",
                "CIEQ_SUPERVISED_CONFIRMATION": "SUPERVISED_HARDWARE_READY",
                "CIEQ_HARDWARE_CONFIG": str(config_path),
            }):
                result = runner._execute(command, {})
            self.assertEqual("applied", result["status"])
            self.assertEqual([0, 0, None, None], result["actual_action"])
            self.assertEqual(["unknown", "unknown"], result["actual_window_states"])
            self.assertEqual([140.0, 25.0], result["servo_commanded_angles_deg"])

    def test_expired_command_does_not_open_output_driver(self):
        class NeverOutputs:
            def __init__(self, *_args, **_kwargs):
                raise AssertionError("expired command must not open GPIO")

        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "edge.sqlite3")
            store.set_sync_state("controller_mode", "manual")
            runner = CommandSync(store, output_factory=NeverOutputs)
            with patch.dict(os.environ, {
                "CIEQ_LOCAL_MANUAL_ARMED": "1",
                "CIEQ_PHYSICAL_OUTPUTS": "1",
                "CIEQ_SUPERVISED_CONFIRMATION": "SUPERVISED_HARDWARE_READY",
            }):
                result = runner._execute({"type": "manual_action", "action": [0, 0, 1, 0], "expires_at": "2000-01-01T00:00:00Z"}, {})
            self.assertEqual("expired", result["status"])


if __name__ == "__main__":
    unittest.main()
