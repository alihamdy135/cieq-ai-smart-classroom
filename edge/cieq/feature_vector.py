"""Edge entry point for the versioned v1.1 model preprocessor.

Training, Raspberry Pi inference, and golden-vector generation all call the
same implementation in ml.rl.full_control_spec.
"""
from __future__ import annotations

from typing import Any

from ml.rl.full_control_spec import build_policy_vector as _build_v11


def build_policy_vector(
    observation: dict[str, Any],
    previous_action: list[int],
    *,
    hour: float,
    day: float,
    dwell_steps: list[float] | None = None,
    available: list[bool] | None = None,
    manual_override_active: bool = False,
    targets: dict[str, float] | None = None,
    teacher_occupancy_override: str | None = None,
) -> list[float]:
    """Build the exact 41-value vector used by seed-42 full-control training.

    The default availability is all false: the edge cannot claim that hardware
    is ready when commissioning state was not supplied.
    """
    return _build_v11(
        observation,
        previous_action,
        hour=hour,
        day=day,
        dwell_steps=dwell_steps or [0, 0, 0, 0],
        available=available if available is not None else [False] * 4,
        manual_override_active=manual_override_active,
        targets=targets,
        teacher_occupancy_override=(
            "empty" if teacher_occupancy_override == "vacant"
            else teacher_occupancy_override
        ),
    )


def build_agent_a_v10_policy_vector(*args: Any, **kwargs: Any) -> list[float]:
    """Build the exact historical v1.0 PPO input layout from Agent A's export.

    The 41 feature names and action order stay frozen. Agent A's v1.0 training
    path appended validity as temperature, humidity, pressure, while the named
    contract places pressure before humidity. Preserve that known serialized
    checkpoint behavior and original missing-motion imputation (no recent
    motion) only for this v1.0 artifact; v1.1 callers continue to use the
    corrected named ordering above. This is compatibility, not a model or
    action-space rewrite.
    """
    vector = build_policy_vector(*args, **kwargs)
    observation = args[0] if args else kwargs.get("observation", {})
    targets = kwargs.get("targets") or {}
    if not args and isinstance(kwargs.get("observation"), dict):
        observation = kwargs["observation"]
    if isinstance(observation, dict):
        quality = observation.get("quality", {})
        humidity = observation.get("humidity_pct")
        if isinstance(quality, dict) and quality.get("humidity_pct") == "ok" and humidity is not None:
            vector[2] = max(0.0, min(1.0, float(humidity) / 100.0))
            vector[26] = 1.0
        else:
            target_humidity = float(targets.get("humidity_pct", 50.0)) if isinstance(targets, dict) else 50.0
            vector[2] = max(0.0, min(1.0, target_humidity / 100.0))
            vector[26] = 0.0
    vector[25], vector[26] = vector[26], vector[25]
    quality = observation.get("quality", {}) if isinstance(observation, dict) else {}
    if not isinstance(quality, dict) or quality.get("motion_recent") != "ok":
        vector[7] = 0.0
    return vector

