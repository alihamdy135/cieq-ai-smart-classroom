"""Central arbitration and output safety for the simplified two-window build."""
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
    mode: str
    eligible_for_driver: bool
    block_reasons: tuple[str, ...]
    decided_at: str


class EnvironmentalArbiter:
    """Resolve teacher targets, occupancy and policy proposals in one place.

    The contract vector remains [fan, light, window1, window2]. Fan and light
    are always unavailable in this hardware profile. Temperature and air quality
    have priority over natural-light requests. Noise creates alerts only.
    """

    def propose(
        self,
        observation: dict[str, Any],
        policy_action: list[int] | tuple[int, ...],
        *,
        targets: dict[str, float] | None = None,
        previous_windows: tuple[int, int] = (0, 0),
        teacher_override: list[int] | None = None,
    ) -> Arbitration:
        validate_observation(observation)
        policy = validate_action(policy_action)
        targets = {
            "temperature_c": 24.0,
            "temperature_tolerance_c": 2.0,
            "light_lux": 400.0,
            "light_tolerance_lux": 100.0,
            "gas_index_max": 65.0,
            **(targets or {}),
        }
        reasons: list[str] = ["fan_unavailable", "light_output_unavailable"]
        if teacher_override is not None:
            requested = validate_action(teacher_override)
            return Arbitration((0, 0, requested[2], requested[3]), ("teacher_manual_override", *reasons))

        occupancy = observation["occupancy_state"]
        if occupancy == "no_recent_motion":
            return Arbitration((0, 0, 0, 0), ("vacancy_confirmed_close_request", *reasons))
        if occupancy != "occupied_recent_motion":
            return Arbitration((0, 0, int(bool(previous_windows[0])), int(bool(previous_windows[1]))), ("occupancy_unknown_hold", *reasons))

        quality = observation["quality"]
        hot = quality["temperature_c"] == "ok" and observation["temperature_c"] is not None and observation["temperature_c"] > targets["temperature_c"] + targets["temperature_tolerance_c"]
        poor_air = quality["gas_index"] == "ok" and observation["gas_index"] is not None and observation["gas_index"] > targets["gas_index_max"]
        too_dark = quality["light_lux"] == "ok" and observation["light_lux"] is not None and observation["light_lux"] < targets["light_lux"] - targets["light_tolerance_lux"]
        if poor_air:
            reasons.append("air_quality_ventilation_priority")
        if hot:
            reasons.append("temperature_ventilation_priority")
        if poor_air or hot:
            return Arbitration((0, 0, 1, 1), tuple(reasons))
        if too_dark:
            reasons.append("natural_light_request")
            return Arbitration((0, 0, 1, 1), tuple(reasons))
        return Arbitration((0, 0, policy[2], policy[3]), tuple(reasons))


class SafetySupervisor:
    """Mode and hardware gate; never performs GPIO writes itself."""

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
        model_approved: bool = False,
        hardware_ready: bool = False,
        manual_action: list[int] | None = None,
        manual_expires_at: datetime | None = None,
        now: datetime | None = None,
    ) -> Decision:
        validate_observation(observation)
        proposed = validate_action(proposed_action)
        if len(actual_action) != 4 or any(value not in (0, 1, None) for value in actual_action):
            raise ValueError("actual_action must follow [fan, light, window1, window2] with unknown windows null")
        actual = [int(v) if v is not None else None for v in actual_action]
        reasons: list[str] = ["fan_unavailable", "light_output_unavailable"]
        allowed = [0, 0, proposed[2], proposed[3]]
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("safety clock must be timezone-aware")
        manual_valid = (
            self.mode == "manual"
            and manual_action is not None
            and manual_expires_at is not None
            and manual_expires_at.tzinfo is not None
            and manual_expires_at > current
        )
        if self.mode == "safe":
            allowed = [0, 0, 0, 0]
            reasons.append("safe_mode_close_request")
        elif self.mode == "manual":
            if manual_valid:
                requested = validate_action(manual_action)
                allowed = [0, 0, requested[2], requested[3]]
                reasons.append("supervised_manual_request")
            else:
                allowed = [0, 0, 0, 0]
                reasons.append("manual_override_missing_or_expired")
        elif self.mode == "auto" and not (self.physical_outputs_enabled and model_approved and hardware_ready):
            allowed = [0, 0, 0, 0]
            reasons.append("auto_prerequisites_not_met")

        if observation["occupancy_state"] == "no_recent_motion" and self.mode != "manual":
            allowed = [0, 0, 0, 0]
            reasons.append("vacancy_close_priority")
        if observation["occupancy_state"] == "unknown" and self.mode not in {"manual", "safe"}:
            allowed[2:] = [int(actual[2] or 0), int(actual[3] or 0)]
            reasons.append("occupancy_unknown_hold")

        critical_faults = [
            f"{field}:{observation['quality'][field]}"
            for field in ("temperature_c", "light_lux", "gas_index")
            if observation["quality"][field] in {"missing", "stale", "error", "out_of_range", "uncalibrated"}
        ]
        if critical_faults and self.mode == "auto":
            allowed = [0, 0, int(actual[2] or 0), int(actual[3] or 0)]
            reasons.extend(f"sensor_gate_{value}" for value in critical_faults)

        ready_mode = (
            (self.mode == "manual" and manual_valid)
            or (self.mode == "auto" and model_approved)
        )
        eligible = self.physical_outputs_enabled and hardware_ready and ready_mode and not critical_faults
        if observation["occupancy_state"] == "unknown" and self.mode != "manual":
            eligible = False
            reasons.append("unknown_occupancy_blocks_motion")
        if not hardware_ready and self.mode in {"manual", "auto"}:
            reasons.append("servo_power_or_endpoint_commissioning_incomplete")
        return Decision(
            tuple(proposed), tuple(allowed), tuple(actual), self.mode, eligible,
            tuple(reasons), current.astimezone(timezone.utc).isoformat(),
        )
