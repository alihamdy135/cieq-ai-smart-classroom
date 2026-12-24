"""Deterministic simulated readings for tests and local demos."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class FakeSensors:
    source = "simulated"

    def __init__(self, readings: dict[str, Any] | None = None):
        self.readings = {
            "temperature_c": 24.2, "humidity_pct": 49.0, "pressure_hpa": 1012.0,
            "light_lux": 410.0, "gas_index": None, "gas_adc_voltage_v": None,
            "noise_left_dbfs": -36.0, "noise_right_dbfs": -39.0, "motion_recent": True,
            **(readings or {}),
        }

    def sample(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        quality = {key: "ok" if value is not None else "missing" for key, value in self.readings.items() if key != "gas_adc_voltage_v"}
        if self.readings.get("gas_index") is None:
            quality["gas_index"] = "uncalibrated"
        quality["motion_recent"] = "ok" if self.readings["motion_recent"] is not None else "missing"
        metadata = {key: {"sampled_at": now, "age_ms": 0, "calibration_version": None, "source": "deterministic_test_fixture"} for key in quality}
        motion = self.readings["motion_recent"]
        return {
            **self.readings,
            "occupancy_state": "unknown" if motion is None else "occupied_recent_motion" if motion else "no_recent_motion",
            "quality": quality,
            "sensor_metadata": metadata,
        }
