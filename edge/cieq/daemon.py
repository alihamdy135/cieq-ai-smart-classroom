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
from .policy import MockPolicy, PolicyAdapter
from .scoring import compute_score
from .safety import EnvironmentalArbiter, SafetySupervisor
from .storage import SQLiteStore


class EdgeRuntime:
    def __init__(self, store: SQLiteStore, sensors=None, policy=None, supervisor=None, arbiter=None, targets=None):
        self.store = store
        self.sensors = sensors or FakeSensors()
        self.model_load_status = "injected_policy" if policy is not None else "mock_fallback_no_manifest"
        if policy is not None:
            self.policy = policy
        else:
            manifest_path = os.environ.get("CIEQ_POLICY_MANIFEST")
            if manifest_path:
                try:
                    self.policy = PolicyAdapter.load(manifest_path)
                    self.model_load_status = "manifest_loaded_shadow_only"
                except Exception as exc:
                    self.policy = MockPolicy()
                    self.model_load_status = f"rejected_mock_fallback:{type(exc).__name__}"
            else:
                self.policy = MockPolicy()
        manifest = getattr(self.policy, "manifest", None)
        self.model_version = (
            manifest.get("model_version", "policy-runtime")
            if isinstance(manifest, dict)
            else "mock-local-shadow" if isinstance(self.policy, MockPolicy) else "injected-policy"
        )
        local_mode = store.get_sync_state("controller_mode", "shadow") or "shadow"
        if local_mode == "auto":
            local_mode = "shadow"
        self.supervisor = supervisor or SafetySupervisor(mode=local_mode, physical_outputs_enabled=False)
        self.arbiter = arbiter or EnvironmentalArbiter()
        self.targets = targets or {
            "temperature_c": 24.0, "temperature_tolerance_c": 2.0,
            "light_lux": 400.0, "light_tolerance_lux": 100.0,
            "gas_index_max": 65.0, "noise_dbfs_max": -28.0,
        }
        self.room_id = os.environ.get("CIEQ_ROOM_ID", "room-001" if self.sensors.source == "physical" else "sim-room-001")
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
        settings_version, accepted_settings = self.store.get_settings(self.room_id)
        targets = {**self.targets, **{key: value for key, value in accepted_settings.items() if isinstance(value, (int, float))}}
        if self.supervisor.mode != "manual":
            synced_mode = self.store.get_sync_state("controller_mode", self.supervisor.mode)
            if synced_mode in {"shadow", "safe"}:
                self.supervisor.mode = synced_mode
        if hasattr(self.sensors, "_grace_seconds") and isinstance(accepted_settings.get("occupancy_grace_seconds"), (int, float)):
            self.sensors._grace_seconds = float(accepted_settings["occupancy_grace_seconds"])
        vector = build_policy_vector(
            observation,
            self.action,
            hour=now.hour + now.minute / 60.0,
            day=now.weekday(),
            targets={
                "temperature_c": float(targets.get("temperature_c", 24.0)),
                "temperature_tolerance_c": float(targets.get("temperature_tolerance_c", 2.0)),
                "illuminance_lux": float(targets.get("light_lux", 400.0)),
                "illuminance_tolerance_lux": float(targets.get("light_tolerance_lux", 100.0)),
                "gas_index_max": float(targets.get("gas_index_max", 65.0)),
                "noise_dbfs_max": float(targets.get("noise_dbfs_max", -28.0)),
            },
        )
        if control_due:
            self.last_proposed_action = self.policy.predict(vector)
        policy_proposal = self.last_proposed_action
        arbitration = self.arbiter.propose(
            observation, policy_proposal, targets=targets,
            previous_windows=(self.action[2], self.action[3]),
        )
        actual = [0, 0, None, None]
        decision = self.supervisor.decide(observation, list(arbitration.action), actual)
        self.action = list(decision.proposed_action)
        observed_at, clock_synced = self._clock()
        score = compute_score(observation, {
            "temperature_c": float(targets.get("temperature_c", 24.0)),
            "temperature_tolerance_c": float(targets.get("temperature_tolerance_c", 2.0)),
            "temperature_scale_c": 4.0,
            "humidity_pct": 50.0, "humidity_tolerance_pct": 10.0, "humidity_scale_pct": 20.0,
            "light_lux": float(targets.get("light_lux", 400.0)),
            "light_tolerance_lux": float(targets.get("light_tolerance_lux", 100.0)),
            "light_scale_lux": 200.0,
            "gas_index_max": float(targets.get("gas_index_max", 65.0)),
            "noise_dbfs_max": float(targets.get("noise_dbfs_max", -28.0)),
        }, gas_scale=None, noise_scale_db=None)
        event = {
            "schema_version": "1.0", "device_id": os.environ.get("CIEQ_DEVICE_ID", "pi-001" if self.sensors.source == "physical" else "sim-device-001"),
            "room_id": self.room_id, "event_id": str(uuid4()),
            "event_type": "telemetry", "observed_at": observed_at, "clock_synced": clock_synced,
            "source": self.sensors.source, "session_id": self.session_id,
            "payload": {
                "observation": observation, "score_pct": score["score_pct"],
                "partial_score_pct": score["partial_score_pct"], "score_coverage_pct": score["score_coverage_pct"],
                "dimensions_pct": score["dimensions_pct"],
                "policy_proposal": list(policy_proposal),
                "proposed_action": list(decision.proposed_action), "allowed_action": list(decision.allowed_action),
                "actual_action": list(decision.actual_action),
                "model_version": self.model_version,
                "model_load_status": self.model_load_status,
                "target_version": settings_version, "mode": decision.mode, "override_reasons": list(decision.block_reasons),
                "arbitration_reasons": list(arbitration.reasons),
                "requested_window_targets": ["open" if value else "closed" for value in decision.allowed_action[2:4]],
                "confirmed_window_positions": ["unknown", "unknown"],
                "actual_window_states": ["unknown", "unknown"],
            },
        }
        validate_event(event)
        self.store.enqueue_event(event)
        return event
