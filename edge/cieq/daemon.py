"""Local simulated edge loop; physical GPIO is intentionally not opened."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import time
from uuid import uuid4

from .contracts import validate_event
from .drivers.fake import FakeSensors
from .feature_vector import build_policy_vector
from .policy import MockPolicy
from .scoring import compute_score
from .safety import SafetySupervisor
from .storage import SQLiteStore


class EdgeRuntime:
    def __init__(self, store: SQLiteStore, sensors=None, policy=None, supervisor=None):
        self.store = store
        self.sensors = sensors or FakeSensors()
        self.policy = policy or MockPolicy()
        self.supervisor = supervisor or SafetySupervisor(mode="shadow", physical_outputs_enabled=False)
        self.session_id = str(uuid4())
        self.action = [0, 0, 0, 0]
        self.last_proposed_action = [0, 0, 0, 0]

    @staticmethod
    def _clock() -> tuple[str, bool]:
        now = datetime.now(timezone.utc)
        synced = time.time() >= 1_700_000_000
        return now.isoformat().replace("+00:00", "Z"), synced

    def sample_once(self) -> dict:
        return self.record_observation(self.sensors.sample(), control_due=True)

    def record_observation(self, observation: dict, *, control_due: bool) -> dict:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        vector = build_policy_vector(observation, self.action, hour=now.hour + now.minute / 60.0, day=now.weekday())
        if control_due:
            self.last_proposed_action = self.policy.predict(vector)
        proposed = self.last_proposed_action
        actual = [0, 0, None, None]
        decision = self.supervisor.decide(observation, proposed, actual)
        observed_at, clock_synced = self._clock()
        score = compute_score(observation, {
            "temperature_c": 24.0, "temperature_tolerance_c": 2.0, "temperature_scale_c": 4.0,
            "humidity_pct": 50.0, "humidity_tolerance_pct": 10.0, "humidity_scale_pct": 20.0,
            "light_lux": 400.0, "light_tolerance_lux": 100.0, "light_scale_lux": 200.0,
            "gas_index_max": 65.0, "noise_dbfs_max": -28.0,
        }, gas_scale=None, noise_scale_db=None)
        event = {
            "schema_version": "1.0", "device_id": os.environ.get("CIEQ_DEVICE_ID", "sim-device-001"),
            "room_id": os.environ.get("CIEQ_ROOM_ID", "sim-room-001"), "event_id": str(uuid4()),
            "event_type": "telemetry", "observed_at": observed_at, "clock_synced": clock_synced,
            "source": self.sensors.source, "session_id": self.session_id,
            "payload": {
                "observation": observation, "score_pct": score["score_pct"],
                "partial_score_pct": score["partial_score_pct"], "score_coverage_pct": score["score_coverage_pct"],
                "dimensions_pct": score["dimensions_pct"],
                "proposed_action": list(decision.proposed_action), "allowed_action": list(decision.allowed_action),
                "actual_action": list(decision.actual_action), "model_version": "dummy-rule-0.1.0",
                "target_version": 1, "mode": decision.mode, "override_reasons": list(decision.block_reasons),
            },
        }
        validate_event(event)
        self.store.enqueue_event(event)
        return event
