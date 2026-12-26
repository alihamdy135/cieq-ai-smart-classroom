"""Central environmental arbitration and per-output safety gates."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .contracts import validate_action, validate_observation


@dataclass(frozen=True)
class Arbitration:
    action: tuple[int, int, int, int]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    proposed_action: tuple[int, int, int, int]
    allowed_action: tuple[int, int, int, int]
    actual_action: tuple[int | None, int | None, int | None, int | None]
    available_action: tuple[bool, bool, bool, bool]
    blocked_action: tuple[int, int, int, int]
    mode: str
    eligible_for_driver: bool
    block_reasons: tuple[str, ...]
    decided_at: str


class EnvironmentalArbiter:
    """Resolve policy output, environmental priorities, PIR and teacher override.

    Action order remains [fan, light, window1, window2]. The learned model is
    only a proposal source. Heat and poor air take ventilation priority; low
    illuminance requests both the strip and natural light; noise is notification
    only. Confirmed vacancy turns off unnecessary fan/light and requests window
    closure unless heat/air requires ventilation. Unknown occupancy holds.
    """

    def propose(
        self,
        observation: dict[str, Any],
        policy_action: list[int] | tuple[int, ...],
        *,
        targets: dict[str, float] | None = None,
        previous_action: tuple[int, int, int, int] = (0, 0, 0, 0),
        teacher_override: list[int] | None = None,
        occupancy_override: str = "auto",
    ) -> Arbitration:
        validate_observation(observation)
        policy = validate_action(policy_action)
        previous = validate_action(previous_action)
        targets = {
            "temperature_c": 24.0,
            "temperature_tolerance_c": 2.0,
            "light_lux": 400.0,
            "light_tolerance_lux": 100.0,
            "gas_index_max": 65.0,
            **(targets or {}),
        }
        if occupancy_override not in {"auto", "occupied", "vacant"}:
            raise ValueError("occupancy_override must be auto, occupied, or vacant")
        if teacher_override is not None:
            requested = validate_action(teacher_override)
            return Arbitration(tuple(requested), ("teacher_manual_override",))

        quality = observation["quality"]
        hot = quality["temperature_c"] == "ok" and observation["temperature_c"] is not None and observation["temperature_c"] > targets["temperature_c"] + targets["temperature_tolerance_c"]
        poor_air = quality["gas_index"] == "ok" and observation["gas_index"] is not None and observation["gas_index"] > targets["gas_index_max"]
        dark = quality["light_lux"] == "ok" and observation["light_lux"] is not None and observation["light_lux"] < targets["light_lux"] - targets["light_tolerance_lux"]
        bright = quality["light_lux"] == "ok" and observation["light_lux"] is not None and observation["light_lux"] > targets["light_lux"] + targets["light_tolerance_lux"]
        occupancy = observation["occupancy_state"]
        if occupancy_override == "occupied":
            occupancy = "occupied_recent_motion"
        elif occupancy_override == "vacant":
            occupancy = "no_recent_motion"

        reasons: list[str] = []
        ventilation = hot or poor_air
        if hot:
            reasons.append("temperature_ventilation_priority")
        if poor_air:
            reasons.append("air_quality_ventilation_priority")
        if occupancy_override != "auto":
            reasons.append(f"teacher_occupancy_override_{occupancy_override}")

        if ventilation:
            # Ventilation safety overrides vacancy closure. A light sensor can
            # still control the strip independently when its value is valid.
            light = int(dark) if quality["light_lux"] == "ok" else policy[1]
            return Arbitration((1, light, 1, 1), tuple(reasons))
        if occupancy == "no_recent_motion":
            return Arbitration((0, 0, 0, 0), tuple([*reasons, "vacancy_confirmed_safe_close_request"]))
        if occupancy == "unknown":
            return Arbitration(tuple(previous), tuple([*reasons, "occupancy_unknown_hold"]))
        if dark:
            return Arbitration((policy[0], 1, 1, 1), tuple([*reasons, "low_illuminance_strip_and_natural_light_request"]))
        if bright and policy[1]:
            return Arbitration((policy[0], 0, policy[2], policy[3]), tuple([*reasons, "excessive_illumination_strip_off"]))
        if quality["light_lux"] != "ok":
            reasons.append("light_sensor_unavailable_policy_only")
        # Noise is deliberately absent from action selection.
        if quality["noise_left_dbfs"] == "ok" or quality["noise_right_dbfs"] == "ok":
            if any(observation[key] is not None and observation[key] > targets.get("noise_dbfs_max", -28.0)
                   for key in ("noise_left_dbfs", "noise_right_dbfs")):
                reasons.append("noise_notification_only")
        return Arbitration(tuple(policy), tuple(reasons))


class SafetySupervisor:
    """Mode, hardware availability, sensor, occupancy and dwell output gates."""

    def __init__(self, *, mode: str = "shadow", physical_outputs_enabled: bool = False):
        if mode not in {"shadow", "auto", "manual", "safe"}:
            raise ValueError("mode must be shadow, auto, manual, or safe")
        self.mode = mode
        self.physical_outputs_enabled = physical_outputs_enabled

    def decide(
        self,
        observation: dict[str, Any],
        proposed_action: list[int] | tuple[int, ...],
        actual_action: list[int | None] | tuple[int | None, ...],
        *,
        available_action: list[bool] | tuple[bool, ...] = (False, False, False, False),
        dwell_seconds_remaining: list[float] | tuple[float, ...] = (0.0, 0.0, 0.0, 0.0),
        model_approved: bool = False,
        hardware_ready: bool = False,
        manual_action: list[int] | None = None,
        manual_expires_at: datetime | None = None,
        now: datetime | None = None,
    ) -> Decision:
        validate_observation(observation)
        proposed = validate_action(proposed_action)
        if len(actual_action) != 4 or any(value not in (0, 1, None) for value in actual_action):
            raise ValueError("actual_action must contain four binary or unknown values in frozen order")
        if len(available_action) != 4 or any(not isinstance(value, bool) for value in available_action):
            raise ValueError("available_action must contain four booleans")
        if len(dwell_seconds_remaining) != 4 or any(not isinstance(value, (int, float)) or value < 0 for value in dwell_seconds_remaining):
            raise ValueError("dwell_seconds_remaining must contain four nonnegative seconds values")
        actual = tuple(int(value) if value is not None else None for value in actual_action)
        available = tuple(bool(value) for value in available_action)
        reasons: list[str] = []
        allowed = list(proposed)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("safety clock must be timezone-aware")
        manual_valid = (
            self.mode == "manual" and manual_action is not None
            and manual_expires_at is not None and manual_expires_at.tzinfo is not None
            and manual_expires_at > current
        )

        if self.mode == "safe":
            allowed = [0, 0, 0, 0]
            reasons.append("safe_mode")
        elif self.mode == "manual":
            if manual_valid:
                allowed = validate_action(manual_action)
                reasons.append("supervised_manual_request")
            else:
                allowed = [0, 0, 0, 0]
                reasons.append("manual_override_missing_or_expired")
        elif self.mode == "auto" and not (self.physical_outputs_enabled and model_approved and hardware_ready):
            allowed = [state if state is not None else 0 for state in actual]
            reasons.append("auto_prerequisites_not_met")

        if self.mode in {"auto", "shadow"}:
            critical_faults = [
                f"{field}:{observation['quality'][field]}"
                for field in ("temperature_c", "light_lux", "gas_index")
                if observation["quality"][field] in {"missing", "stale", "error", "out_of_range", "uncalibrated"}
            ]
            if critical_faults and self.mode == "auto":
                allowed = [state if state is not None else 0 for state in actual]
                reasons.extend(f"sensor_gate_{fault}" for fault in critical_faults)
            if observation["occupancy_state"] == "unknown":
                allowed = [state if state is not None else 0 for state in actual]
                reasons.append("unknown_occupancy_blocks_output_changes")

        for index, name in enumerate(("fan", "light", "window1", "window2")):
            current_state = actual[index]
            if not available[index]:
                allowed[index] = current_state if current_state is not None else 0
                if proposed[index] != allowed[index] or current_state is None:
                    reasons.append(f"{name}_unavailable")
                continue
            if float(dwell_seconds_remaining[index]) > 0 and current_state is not None and allowed[index] != current_state:
                allowed[index] = current_state
                reasons.append(f"{name}_minimum_dwell")

        blocked = tuple(int(proposed[i] != allowed[i]) for i in range(4))
        ready_mode = (self.mode == "manual" and manual_valid) or (self.mode == "auto" and model_approved)
        eligible = self.physical_outputs_enabled and hardware_ready and ready_mode and all(available)
        if any(blocked):
            eligible = False
        return Decision(
            tuple(proposed), tuple(allowed), actual, available, blocked, self.mode,
            eligible, tuple(reasons), current.astimezone(timezone.utc).isoformat(),
        )
