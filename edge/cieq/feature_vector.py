"""Raspberry Pi implementation of Agent A's frozen v1.1 input contract.

This edge copy is checked against the exported golden vectors. It does not
import training code, which is not required on the Pi or in the API branch.
"""
from __future__ import annotations

import math
from typing import Any


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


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
    """Build the exact 41-value vector specified by Agent A's v1.1 export."""
    if not isinstance(observation, dict) or not isinstance(observation.get("quality"), dict):
        raise ValueError("version 1.1 observation must include a quality object")
    targets = {
        "temperature_c": 24.0, "temperature_tolerance_c": 2.0,
        "humidity_pct": 50.0, "humidity_tolerance_pct": 10.0,
        "illuminance_lux": 400.0, "illuminance_tolerance_lux": 100.0,
        "gas_index_max": 65.0, "noise_dbfs_max": -28.0,
        **(targets or {}),
    }
    dwell_steps = list(dwell_steps or [0] * 4)
    available = list(available if available is not None else [False] * 4)
    previous_action = list(previous_action)
    if any(len(values) != 4 for values in (previous_action, available, dwell_steps)):
        raise ValueError("action, availability and dwell vectors must each contain four entries")

    quality = observation["quality"]
    raw = {
        "temperature_c": observation.get("temperature_c"),
        "pressure_hpa": observation.get("pressure_hpa"),
        "humidity_pct": None,
        "light_lux": observation.get("light_lux"),
        "gas_index": observation.get("gas_index"),
        "noise_left_dbfs": observation.get("noise_left_dbfs"),
        "noise_right_dbfs": observation.get("noise_right_dbfs"),
    }
    valid = {
        "temperature_c": quality.get("temperature_c") == "ok" and raw["temperature_c"] is not None,
        "pressure_hpa": quality.get("pressure_hpa") == "ok" and raw["pressure_hpa"] is not None,
        "humidity_pct": False,
        "light_lux": quality.get("light_lux") == "ok" and raw["light_lux"] is not None,
        "gas_index": quality.get("gas_index") == "ok" and raw["gas_index"] is not None,
        "noise_left_dbfs": quality.get("noise_left_dbfs") == "ok" and raw["noise_left_dbfs"] is not None,
        "noise_right_dbfs": quality.get("noise_right_dbfs") == "ok" and raw["noise_right_dbfs"] is not None,
        "motion_recent": quality.get("motion_recent") == "ok" and observation.get("motion_recent") is not None,
    }
    if valid["gas_index"] and not 0.0 <= float(raw["gas_index"]) <= 100.0:
        raise ValueError("gas_index must be API relative index in 0..100")
    motion = observation.get("pir_history")
    if motion is None:
        motion = 1.0 if observation.get("motion_recent") is True else 0.0
    if not valid["motion_recent"]:
        motion = 0.5
    if teacher_occupancy_override == "occupied":
        motion, valid["motion_recent"] = 1.0, True
    elif teacher_occupancy_override in ("empty", "vacant"):
        motion, valid["motion_recent"] = 0.0, True
    if not 0.0 <= float(motion) <= 1.0:
        raise ValueError("pir_history must be in 0..1")

    def value(key: str, fallback: float) -> float:
        return float(raw[key]) if valid.get(key, False) else float(fallback)

    temperature = value("temperature_c", targets["temperature_c"])
    pressure = value("pressure_hpa", 1013.25)
    humidity = targets["humidity_pct"]
    illuminance = value("light_lux", targets["illuminance_lux"])
    gas = value("gas_index", targets["gas_index_max"])
    noise_left = value("noise_left_dbfs", targets["noise_dbfs_max"])
    noise_right = value("noise_right_dbfs", targets["noise_dbfs_max"])
    hour, day = float(hour) % 24.0, float(day) % 7.0
    vector = [
        _clip((temperature + 10.0) / 70.0), _clip((pressure - 800.0) / 300.0),
        _clip(humidity / 100.0), _clip(illuminance / 2000.0), _clip(gas / 100.0),
        _clip((noise_left + 100.0) / 100.0), _clip((noise_right + 100.0) / 100.0), _clip(float(motion)),
        math.sin(2 * math.pi * hour / 24.0), math.cos(2 * math.pi * hour / 24.0),
        math.sin(2 * math.pi * day / 7.0), math.cos(2 * math.pi * day / 7.0),
        _clip((targets["temperature_c"] + 10.0) / 70.0), _clip(targets["temperature_tolerance_c"] / 10.0),
        _clip(targets["humidity_pct"] / 100.0), _clip(targets["humidity_tolerance_pct"] / 50.0),
        _clip(targets["illuminance_lux"] / 2000.0), _clip(targets["illuminance_tolerance_lux"] / 500.0),
        _clip(targets["gas_index_max"] / 100.0), _clip((targets["noise_dbfs_max"] + 100.0) / 100.0),
        *[float(bool(item)) for item in previous_action],
        *[float(valid[name]) for name in (
            "temperature_c", "pressure_hpa", "humidity_pct", "light_lux", "gas_index",
            "noise_left_dbfs", "noise_right_dbfs", "motion_recent")],
        *[float(bool(item)) for item in available],
        *[_clip(float(item) / 10.0) for item in dwell_steps],
        float(bool(manual_override_active)),
    ]
    if len(vector) != 41 or not all(math.isfinite(item) for item in vector):
        raise RuntimeError("version 1.1 preprocessing did not produce 41 finite values")
    return vector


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

