"""Local simulated edge loop; physical GPIO is intentionally not opened."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .contracts import validate_event
from .conditions import LocalConditionController
from .drivers.fake import FakeSensors
from .feature_vector import build_agent_a_v10_policy_vector, build_policy_vector
from .policy import MockPolicy, PolicyAdapter, RLCandidatePolicy
from .scoring import compute_score
from .safety import EnvironmentalArbiter, SafetySupervisor
from .storage import SQLiteStore
from .drivers.raspberry_pi import RaspberryPiOutputs


class EdgeRuntime:
    def __init__(self, store: SQLiteStore, sensors=None, policy=None, supervisor=None, arbiter=None, targets=None):
        self.store = store
        self.sensors = sensors or FakeSensors()
        self.model_load_status = "injected_policy" if policy is not None else "mock_fallback_no_manifest"
        if policy is not None:
            self.policy = policy
        else:
            root = Path(__file__).resolve().parents[2]
            full_control_manifest = Path(os.environ.get(
                "CIEQ_POLICY_MANIFEST",
                str(root / "ml/results/rl/full_control/deployment/policy_manifest.json"),
            ))
            rl_model_path = Path(os.environ.get("CIEQ_RL_MODEL_PATH", str(root / "ml/results/rl/integration_handoff/policy.json")))
            rl_manifest_path = Path(os.environ.get("CIEQ_RL_MANIFEST_PATH", str(root / "ml/results/rl/integration_handoff/policy_manifest.json")))
            if full_control_manifest.is_file():
                try:
                    self.policy = PolicyAdapter.load(full_control_manifest)
                    self.model_load_status = "policy_manifest_loaded_shadow_only"
                except Exception as exc:
                    self.policy = MockPolicy()
                    self.model_load_status = f"full_control_manifest_rejected_mock_fallback:{type(exc).__name__}"
            elif rl_model_path.is_file() and rl_manifest_path.is_file():
                try:
                    self.policy = RLCandidatePolicy.load_shadow(rl_model_path, rl_manifest_path)
                    self.model_load_status = "agent_a_candidate_shadow_only_safety_gate_failed"
                except Exception as exc:
                    self.policy = MockPolicy()
                    self.model_load_status = f"rl_candidate_rejected_mock_fallback:{type(exc).__name__}"
            else:
                self.policy = MockPolicy()
        manifest = getattr(self.policy, "manifest", None)
        policy_version = getattr(self.policy, "model_version", None)
        if policy_version:
            self.model_version = policy_version
        elif isinstance(manifest, dict):
            self.model_version = manifest.get("model_version", "policy-runtime")
        elif isinstance(self.policy, MockPolicy):
            self.model_version = "mock-local-shadow"
        else:
            self.model_version = "injected-policy"
        local_mode = store.get_sync_state("controller_mode", "shadow") or "shadow"
        if local_mode == "auto":
            local_mode = "shadow"
        self.supervisor = supervisor or SafetySupervisor(mode=local_mode, physical_outputs_enabled=False)
        self.arbiter = arbiter or EnvironmentalArbiter()
        # The PPO candidate is retained as an independent shadow signal. Local
        # deterministic conditions are the only source of environmental action
        # requests in this profile.
        self.conditions = LocalConditionController()
        self.hardware_config_path = Path(os.environ.get("CIEQ_HARDWARE_CONFIG", str(Path(__file__).resolve().parents[1] / "config/hardware.example.json")))
        try:
            self.hardware_config = json.loads(self.hardware_config_path.read_text(encoding="utf-8"))
            self.available_action = RaspberryPiOutputs.availability_from_config(self.hardware_config)
        except Exception:
            self.hardware_config = {}
            self.available_action = [False, False, False, False]
        self.targets = targets or {
            "temperature_c": 24.0, "temperature_tolerance_c": 2.0,
            "light_lux": 400.0, "light_tolerance_lux": 100.0,
            "gas_index_max": 65.0, "noise_dbfs_max": -28.0,
        }
        self.room_id = os.environ.get("CIEQ_ROOM_ID", "room-001" if self.sensors.source == "physical" else "sim-room-001")
        self.session_id = str(uuid4())
        try:
            previous = json.loads(store.get_sync_state("requested_action") or "[0,0,0,0]")
            self.action = previous if isinstance(previous, list) and len(previous) == 4 else [0, 0, 0, 0]
        except (TypeError, ValueError, json.JSONDecodeError):
            self.action = [0, 0, 0, 0]
        self.last_proposed_action = [0, 0, 0, 0]
        self.actual_action = [None, None, None, None]
        self.last_inference_latency_ms: float | None = None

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
        dwell_steps = self._dwell_steps()
        vector_builder = build_agent_a_v10_policy_vector if isinstance(self.policy, RLCandidatePolicy) else build_policy_vector
        try:
            local_now = datetime.now(ZoneInfo(os.environ.get("CIEQ_TIMEZONE", "Africa/Cairo")))
        except ZoneInfoNotFoundError:
            local_now = datetime.now().astimezone()
        vector = vector_builder(
            observation,
            self.action,
            hour=local_now.hour + local_now.minute / 60.0,
            day=local_now.weekday(),
            targets={
                "temperature_c": float(targets.get("temperature_c", 24.0)),
                "temperature_tolerance_c": float(targets.get("temperature_tolerance_c", 2.0)),
                "illuminance_lux": float(targets.get("light_lux", 400.0)),
                "illuminance_tolerance_lux": float(targets.get("light_tolerance_lux", 100.0)),
                "gas_index_max": float(targets.get("gas_index_max", 65.0)),
                "noise_dbfs_max": float(targets.get("noise_dbfs_max", -28.0)),
            },
            available=self.available_action,
            dwell_steps=dwell_steps,
            manual_override_active=self.supervisor.mode == "manual",
            teacher_occupancy_override=accepted_settings.get("occupancy_override", "auto"),
        )
        if control_due:
            self.last_proposed_action = self.policy.predict(vector)
            self.last_inference_latency_ms = getattr(self.policy, "last_latency_ms", None)
        policy_proposal = self.last_proposed_action
        current_actual = self._load_actual_action()
        local_result = self.conditions.step(
            observation, time.monotonic(), previous_action=tuple(self.action),
        )
        rule_proposal = list(local_result.action)
        dwell_remaining = self._dwell_remaining_seconds()
        manual_action = None
        manual_expires_at = None
        if self.supervisor.mode == "manual":
            raw_manual = self.store.get_sync_state("manual_action")
            try:
                manual_state = json.loads(raw_manual) if raw_manual else None
                if isinstance(manual_state, dict):
                    manual_action = manual_state.get("action")
                    manual_expires_at = datetime.fromisoformat(
                        str(manual_state["expires_at"]).replace("Z", "+00:00")
                    )
            except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                manual_action = None
                manual_expires_at = None
        decision = self.supervisor.decide(
            observation, rule_proposal, current_actual,
            available_action=self.available_action,
            dwell_seconds_remaining=dwell_remaining,
            model_approved=False,
            hardware_ready=all(self.available_action),
            manual_action=manual_action,
            manual_expires_at=manual_expires_at,
        )
        # Feed the last safety-allowed logical request on the next cycle.
        # Physical relay and window states are reported separately below.
        self.action = list(decision.allowed_action)
        observed_at, clock_synced = self._clock()
        score = compute_score(observation, {
            "temperature_c": float(targets.get("temperature_c", 24.0)),
            "temperature_tolerance_c": float(targets.get("temperature_tolerance_c", 2.0)),
            "temperature_scale_c": 4.0,
            "light_lux": float(targets.get("light_lux", 400.0)),
            "light_tolerance_lux": float(targets.get("light_tolerance_lux", 100.0)),
            "light_scale_lux": 200.0,
            "gas_index_max": float(targets.get("gas_index_max", 65.0)),
            "noise_dbfs_max": float(targets.get("noise_dbfs_max", -28.0)),
        }, gas_scale=35.0, noise_scale_db=25.0)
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
                "rule_proposal": rule_proposal,
                "proposed_action": list(decision.proposed_action), "allowed_action": list(decision.allowed_action),
                "actual_action": list(decision.actual_action),
                "blocked_action": list(decision.blocked_action),
                "actuator_available": list(decision.available_action),
                "dwell_remaining_seconds": [round(value, 2) for value in dwell_remaining],
                "policy_logits": list(getattr(self.policy, "last_logits", [])),
                "inference_latency_ms": self.last_inference_latency_ms,
                "model_version": self.model_version,
                "model_load_status": self.model_load_status,
                "model_release_status": "blocked_until_agent_a_safety_gate_and_supervised_commissioning_pass",
                "target_version": settings_version, "mode": decision.mode, "override_reasons": list(decision.block_reasons),
                "arbitration_reasons": list(local_result.reasons),
                "policy_control_role": "shadow_only",
                "requested_actuator_targets": ["on" if value else "off" for value in decision.allowed_action[:2]] + ["open" if value else "closed" for value in decision.allowed_action[2:4]],
                "confirmed_window_positions": ["unknown", "unknown"],
                "actual_window_states": ["unknown", "unknown"],
                "relay_feedback": "unavailable_or_gpio_command_only_load_feedback_not_installed",
                "physical_outputs_enabled": self.supervisor.physical_outputs_enabled,
                "window_position_feedback_available": False,
            },
        }
        validate_event(event)
        self.store.enqueue_event(event)
        self._queue_notification_transitions(event, observation, decision, targets)
        return event

    def _queue_notification_transitions(self, telemetry_event: dict, observation: dict, decision, targets: dict) -> None:
        quality = observation["quality"]
        hot = self.conditions.temperature_latched
        poor_air = self.conditions.gas_latched
        sound = observation.get("sound_percentage")
        sound_valid = quality.get("sound_percentage") == "ok" and isinstance(sound, (int, float))
        was_loud = self.store.get_sync_state("notification_active:excessive_noise") == "1"
        loud = (float(sound) >= 25.0 if was_loud else float(sound) > 30.0) if sound_valid else was_loud
        monitored = ("temperature_c", "pressure_hpa", "light_lux", "gas_index", "motion_recent", "sound_percentage")
        sensor_fault = any(quality.get(name) in {"missing", "stale", "error", "out_of_range", "uncalibrated"} for name in monitored)
        checks = {
            "high_temperature": (hot, "warning", "Temperature rose at least 1 °C above the local baseline.", {"temperature_c": observation.get("temperature_c"), "baseline_c": self.conditions.temperature_baseline_c}),
            "poor_air_quality": (poor_air, "warning", "MQ-135 relative gas index reached the local ventilation threshold.", {"gas_index": observation.get("gas_index"), "threshold": 50.0}),
            "excessive_noise": (loud, "warning", "Relative sound index exceeded 30%; it clears below 25%.", {"sound_percentage": sound, "source": "ADS1115_A1_relative_index", "active_threshold_pct": 30.0, "reset_threshold_pct": 25.0}),
            "sensor_failure": (sensor_fault, "warning", "A required configured sensor is missing, stale, uncalibrated, or in error.", {"quality": quality}),
            "safety_blocked": (any(decision.blocked_action), "warning", "One or more actuator requests were blocked by a local safety gate.", {"requested_action": list(decision.proposed_action), "allowed_action": list(decision.allowed_action), "blocked_action": list(decision.blocked_action)}),
        }
        for code, (active, severity, message, details) in checks.items():
            state_key = f"notification_active:{code}"
            was_active = self.store.get_sync_state(state_key) == "1"
            if bool(active) == was_active:
                continue
            notification_id = str(uuid4())
            notification = {
                "schema_version": "1.0", "device_id": telemetry_event["device_id"],
                "room_id": telemetry_event["room_id"], "event_id": notification_id,
                "event_type": "notification", "observed_at": telemetry_event["observed_at"],
                "clock_synced": telemetry_event["clock_synced"], "source": telemetry_event["source"],
                "session_id": telemetry_event["session_id"],
                "payload": {
                    "notification_id": notification_id, "code": code,
                    "status": "active" if active else "resolved", "severity": severity,
                    "message": message, "source_event_id": telemetry_event["event_id"],
                    "details": details,
                },
            }
            validate_event(notification)
            self.store.enqueue_event(notification)
            self.store.set_sync_state(state_key, "1" if active else "0")

    def _load_actual_action(self) -> list[int | None]:
        value = self.store.get_sync_state("actual_action")
        if value:
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list) and len(parsed) == 4 and all(v in (0, 1, None) for v in parsed):
                    return parsed
            except (ValueError, TypeError):
                pass
        return [None, None, None, None]

    def _dwell_steps(self) -> list[float]:
        remaining = self._dwell_remaining_seconds()
        return [max(0.0, min(10.0, value / 60.0)) for value in remaining]

    def _dwell_remaining_seconds(self) -> list[float]:
        raw = self.store.get_sync_state("actuator_last_change")
        try:
            changed = json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            changed = {}
        dwell = [
            float(self.hardware_config.get("relay_min_dwell_seconds", {}).get("fan", 30)),
            float(self.hardware_config.get("relay_min_dwell_seconds", {}).get("light", 10)),
            float(self.hardware_config.get("servo_min_dwell_seconds", 120)),
            float(self.hardware_config.get("servo_min_dwell_seconds", 120)),
        ]
        now = time.time()
        return [max(0.0, dwell[index] - max(0.0, now - float(changed.get(str(index), 0)))) if str(index) in changed else 0.0 for index in range(4)]
