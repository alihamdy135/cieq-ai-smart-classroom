"""Proposal arbitration. It calculates decisions but never writes GPIO itself."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .contracts import ACTION_ORDER, validate_action, validate_observation


@dataclass(frozen=True)
class Decision:
    proposed_action: tuple[int, int, int, int]
    allowed_action: tuple[int, int, int, int]
    actual_action: tuple[int | None, int | None, int | None, int | None]
    mode: str
    eligible_for_driver: bool
    block_reasons: tuple[str, ...]
    decided_at: str


class SafetySupervisor:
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
        window_states: tuple[str, str] = ("unknown", "unknown"),
        limit_faults: tuple[bool, bool] = (True, True),
        manual_action: list[int] | None = None,
        manual_expires_at: datetime | None = None,
        now: datetime | None = None,
    ) -> Decision:
        validate_observation(observation)
        proposed = validate_action(proposed_action)
        actual = validate_action(actual_action, allow_unknown=True)
        reasons: list[str] = []
        allowed = list(proposed)
        time_now = now or datetime.now(timezone.utc)
        if time_now.tzinfo is None:
            raise ValueError("safety clock must be timezone-aware")
        manual_valid = False
        if self.mode == "safe":
            allowed = [0, 0, actual[2] or 0, actual[3] or 0]
            reasons.append("safe_mode")
        elif self.mode == "manual":
            if manual_action is None or manual_expires_at is None or manual_expires_at.tzinfo is None or manual_expires_at <= time_now:
                reasons.append("manual_override_missing_or_expired")
                allowed = [0, 0, actual[2] or 0, actual[3] or 0]
            else:
                allowed = validate_action(manual_action)
                manual_valid = True
        if self.mode == "auto" and not (self.physical_outputs_enabled and model_approved and hardware_ready):
            reasons.append("auto_prerequisites_not_met")
        for field in ("temperature_c", "light_lux"):
            if observation["quality"][field] in {"missing", "stale", "error", "out_of_range"}:
                reasons.append(f"critical_sensor_{field}_{observation['quality'][field]}")
                if field == "temperature_c":
                    allowed[0] = actual[0] or 0
                if field == "light_lux":
                    allowed[1] = actual[1] or 0
        for i, name in ((2, "window1"), (3, "window2")):
            state = window_states[i - 2]
            if limit_faults[i - 2] or state in {"unknown", "fault", "moving"}:
                allowed[i] = actual[i] if actual[i] is not None else 0
                reasons.append(f"{name}_position_or_limit_unverified")
        if allowed[2] == 1 and allowed[3] == 1:
            allowed[3] = actual[3] if actual[3] is not None else 0
            reasons.append("sequential_window_travel")
        execution_ready = self.physical_outputs_enabled and hardware_ready and (
            (self.mode == "auto" and model_approved) or (self.mode == "manual" and manual_valid)
        )
        eligible = execution_ready and not reasons
        return Decision(tuple(proposed), tuple(allowed), tuple(actual), self.mode, eligible, tuple(reasons), time_now.astimezone(timezone.utc).isoformat())
