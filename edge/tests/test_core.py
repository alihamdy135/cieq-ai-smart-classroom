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
from edge.cieq.drivers.fake import FakeSensors
from edge.cieq.feature_vector import build_policy_vector
from edge.cieq.policy import MockPolicy, verify_golden_vectors
from edge.cieq.safety import SafetySupervisor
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
        result = SafetySupervisor(mode="shadow").decide(observation, [1, 1, 1, 1], [0, 0, None, None])
        self.assertFalse(result.eligible_for_driver)
        self.assertEqual((1, 1, 0, 0), result.allowed_action)
        self.assertIn("window1_position_or_limit_unverified", result.block_reasons)

    def test_auto_requires_approval_and_readiness(self):
        observation = FakeSensors().sample()
        supervisor = SafetySupervisor(mode="auto", physical_outputs_enabled=True)
        options = {"window_states": ("closed", "closed"), "limit_faults": (False, False)}
        denied = supervisor.decide(observation, [1, 0, 0, 0], [0, 0, 0, 0], model_approved=False, hardware_ready=True, **options)
        allowed = supervisor.decide(observation, [1, 0, 0, 0], [0, 0, 0, 0], model_approved=True, hardware_ready=True, **options)
        self.assertFalse(denied.eligible_for_driver)
        self.assertTrue(allowed.eligible_for_driver)

    def test_expired_manual_request_falls_back(self):
        observation = FakeSensors().sample()
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        result = SafetySupervisor(mode="manual").decide(observation, [1, 1, 0, 0], [0, 0, None, None], manual_action=[1, 1, 0, 0], manual_expires_at=now - timedelta(seconds=1), now=now)
        self.assertEqual((0, 0, 0, 0), result.allowed_action)
        self.assertIn("manual_override_missing_or_expired", result.block_reasons)


class FakeDriverTests(unittest.TestCase):
    def test_missing_sensor_is_null_and_flagged(self):
        observation = FakeSensors({"humidity_pct": None}).sample()
        self.assertIsNone(observation["humidity_pct"])
        self.assertEqual("missing", observation["quality"]["humidity_pct"])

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
            self.assertEqual([1, 0, 0, 0], first["payload"]["proposed_action"])
            self.assertEqual(first["payload"]["proposed_action"], second["payload"]["proposed_action"])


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
            with store.connect() as db:
                self.assertEqual(1, db.execute("SELECT COUNT(*) FROM outbox WHERE quarantined=1").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
