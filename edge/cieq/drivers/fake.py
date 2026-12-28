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
            "noise_left_dbfs": -36.0, "noise_right_dbfs": -39.0, "sound_percentage": 20.0, "motion_recent": True,
            **(readings or {}),
        }

    def sample(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        # The frozen RL fields remain intact; the physical analog sound index is
        # an optional application field and is not substituted for dBFS.
        quality_fields = (
            "temperature_c", "humidity_pct", "pressure_hpa", "light_lux",
            "gas_index", "noise_left_dbfs", "noise_right_dbfs", "motion_recent",
        )
        quality = {
            key: "ok" if self.readings.get(key) is not None else "missing"
            for key in quality_fields
        }
        quality["sound_percentage"] = "ok" if self.readings.get("sound_percentage") is not None else "missing"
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


class FakeOutputs:
    """In-memory four-actuator driver. It never opens GPIO or powers a load."""

    def __init__(self, *_args, **_kwargs):
        self.availability = [True, True, True, True]
        self.state: list[int | None] = [0, 0, None, None]
        self.calls: list[list[int]] = []
        self.angles = {1: None, 2: None}

    def command_action(self, action, **_kwargs):
        requested = [int(value) for value in action]
        self.state = [requested[0], requested[1], None, None]
        for window, value in ((1, requested[2]), (2, requested[3])):
            self.angles[window] = 140.0 if value else 25.0
        self.calls.append(requested)
        return {
            "status": "applied",
            "requested_action": requested,
            "actual_action": list(self.state),
            "actual_window_states": ["unknown", "unknown"],
            "servo_commanded_angles_deg": [self.angles[1], self.angles[2]],
            "availability": list(self.availability),
            "blocked_actions": [],
            "relay_feedback": "simulated_driver_only_no_gpio",
        }

    def command_window(self, window, target):
        requested = [*self.state[:2], int(window == 1 and target == "open"), int(window == 2 and target == "open")]
        return self.command_action(requested)

    def close(self):
        return None
