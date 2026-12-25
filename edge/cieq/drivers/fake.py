"""Deterministic simulated readings for tests and local demos."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class FakeSensors:
    source = "simulated"

    def __init__(self, readings: dict[str, Any] | None = None):
        self.readings = {
            "temperature_c": 24.2, "humidity_pct": None, "pressure_hpa": 1012.0,
            "light_lux": 410.0, "gas_index": None, "gas_adc_raw": None, "gas_adc_voltage_v": None,
            "noise_left_dbfs": -36.0, "noise_right_dbfs": -39.0, "motion_recent": True,
            **(readings or {}),
        }

    def sample(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        # Preserve the frozen eight-field quality contract. Raw ADC diagnostics
        # are optional observation values and do not introduce quality keys.
        quality_fields = (
            "temperature_c", "humidity_pct", "pressure_hpa", "light_lux",
            "gas_index", "noise_left_dbfs", "noise_right_dbfs", "motion_recent",
        )
        quality = {
            key: "ok" if self.readings.get(key) is not None else "missing"
            for key in quality_fields
        }
        if self.readings.get("gas_index") is None:
            quality["gas_index"] = "uncalibrated"
        metadata = {key: {"sampled_at": now, "age_ms": 0, "calibration_version": None, "source": "deterministic_test_fixture"} for key in quality}
        motion = self.readings["motion_recent"]
        return {
            **self.readings,
            "occupancy_state": "unknown" if motion is None else "occupied_recent_motion" if motion else "no_recent_motion",
            "quality": quality,
            "sensor_metadata": metadata,
        }
