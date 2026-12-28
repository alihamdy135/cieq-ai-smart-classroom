"""Transparent CIEQ score implementation from the shared specification."""
from __future__ import annotations

from typing import Any

WEIGHTS = {"thermal": 0.30, "humidity": 0.15, "light": 0.20, "gas": 0.20, "noise": 0.15}


def _score(value: float, target: float, tolerance: float, scale: float) -> float:
    exceedance = max(0.0, abs(value - target) - tolerance)
    return 100.0 * max(0.0, min(1.0, 1.0 - exceedance / scale))


def compute_score(observation: dict[str, Any], targets: dict[str, float], *, gas_scale: float | None, noise_scale_db: float | None) -> dict[str, Any]:
    q = observation["quality"]
    dimensions: dict[str, float | None] = {name: None for name in WEIGHTS}
    if observation["temperature_c"] is not None and q["temperature_c"] == "ok":
        dimensions["thermal"] = _score(observation["temperature_c"], targets["temperature_c"], targets["temperature_tolerance_c"], targets["temperature_scale_c"])
    if observation["humidity_pct"] is not None and q["humidity_pct"] == "ok":
        dimensions["humidity"] = _score(observation["humidity_pct"], targets["humidity_pct"], targets["humidity_tolerance_pct"], targets["humidity_scale_pct"])
    if observation["light_lux"] is not None and q["light_lux"] == "ok":
        dimensions["light"] = _score(observation["light_lux"], targets["light_lux"], targets["light_tolerance_lux"], targets["light_scale_lux"])
    gas = observation["gas_index"]
    if gas is not None and q["gas_index"] == "ok" and gas_scale is not None and gas_scale > 0:
        dimensions["gas"] = max(0.0, 100.0 * (1.0 - max(0.0, gas - targets["gas_index_max"]) / gas_scale))
    noise_values = [observation[name] for name in ("noise_left_dbfs", "noise_right_dbfs") if observation[name] is not None and q[name] == "ok"]
    if noise_values and noise_scale_db is not None and noise_scale_db > 0:
        exceedance = max(0.0, max(noise_values) - targets["noise_dbfs_max"])
        dimensions["noise"] = max(0.0, 100.0 * (1.0 - exceedance / noise_scale_db))
    valid_weight = sum(WEIGHTS[name] for name, value in dimensions.items() if value is not None)
    score = sum(WEIGHTS[name] * value for name, value in dimensions.items() if value is not None) / valid_weight if valid_weight else None
    return {"score_pct": None if valid_weight < 0.8 else round(score, 2), "partial_score_pct": round(score, 2) if score is not None else None, "score_coverage_pct": round(valid_weight * 100, 2), "dimensions_pct": dimensions}
