"""The frozen Agent A policy input order and its versioned normalization."""
from __future__ import annotations

import math
from typing import Any

from .contracts import FEATURES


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
) -> list[float]:
    targets = {
        "temperature_c": 24.0, "temperature_tolerance_c": 2.0,
        "humidity_pct": 50.0, "humidity_tolerance_pct": 10.0,
        "illuminance_lux": 400.0, "illuminance_tolerance_lux": 100.0,
        "gas_index_max": 65.0, "noise_dbfs_max": -28.0,
        **(targets or {}),
    }
    dwell = dwell_steps or [0.0] * 4
    available = available or [True] * 4
    if len(previous_action) != 4 or len(dwell) != 4 or len(available) != 4:
        raise ValueError("action, dwell and availability values must each contain four entries")
    q = observation["quality"]
    valid = [q[field] not in {"missing", "stale", "error", "out_of_range", "uncalibrated"} for field in (
        "temperature_c", "pressure_hpa", "humidity_pct", "light_lux", "gas_index",
        "noise_left_dbfs", "noise_right_dbfs", "motion_recent",
    )]
    temperature = observation["temperature_c"] if observation["temperature_c"] is not None else 0.0
    pressure = observation["pressure_hpa"] if observation["pressure_hpa"] is not None else 800.0
    humidity = observation["humidity_pct"] if observation["humidity_pct"] is not None else 0.0
    lux = observation["light_lux"] if observation["light_lux"] is not None else 0.0
    gas = observation["gas_index"] if observation["gas_index"] is not None else 0.0
    left = observation["noise_left_dbfs"] if observation["noise_left_dbfs"] is not None else -100.0
    right = observation["noise_right_dbfs"] if observation["noise_right_dbfs"] is not None else -100.0
    motion = 1.0 if observation["motion_recent"] else 0.0
    vector = [
        _clip((temperature + 10.0) / 70.0), _clip((pressure - 800.0) / 300.0),
        _clip(humidity / 100.0), _clip(lux / 2000.0), _clip(gas / 100.0),
        _clip((left + 100.0) / 100.0), _clip((right + 100.0) / 100.0), _clip(motion),
        math.sin(2 * math.pi * (hour % 24.0) / 24.0), math.cos(2 * math.pi * (hour % 24.0) / 24.0),
        math.sin(2 * math.pi * (day % 7.0) / 7.0), math.cos(2 * math.pi * (day % 7.0) / 7.0),
        _clip((targets["temperature_c"] + 10.0) / 70.0), _clip(targets["temperature_tolerance_c"] / 10.0),
        _clip(targets["humidity_pct"] / 100.0), _clip(targets["humidity_tolerance_pct"] / 50.0),
        _clip(targets["illuminance_lux"] / 2000.0), _clip(targets["illuminance_tolerance_lux"] / 500.0),
        _clip(targets["gas_index_max"] / 100.0), _clip((targets["noise_dbfs_max"] + 100.0) / 100.0),
        *[float(int(value)) for value in previous_action],
        *[float(int(value)) for value in valid],
        *[float(bool(value)) for value in available],
        *[_clip(steps / 10.0) for steps in dwell], float(bool(manual_override_active)),
    ]
    if len(vector) != len(FEATURES) or any(not math.isfinite(value) for value in vector):
        raise RuntimeError("generated policy vector does not match the frozen feature contract")
    return vector
