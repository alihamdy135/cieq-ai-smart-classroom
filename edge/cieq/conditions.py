"""Pure local condition controller for the CIEQ classroom demonstration.

This module computes requests only. GPIO execution remains behind the separate
edge hardware commissioning and safety gates. Action order is frozen as
``[fan, light, window1, window2]``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ConditionResult:
    action: tuple[int, int, int, int]
    reasons: tuple[str, ...]
    notifications: tuple[dict[str, str], ...]


class LocalConditionController:
    """Evaluate the five documented local conditions without cloud access."""

    def __init__(self) -> None:
        self.temperature_baseline_c: float | None = None
        self.temperature_latched = False
        self.fan_until = 0.0
        self.light_latched = False
        self.light_until = 0.0
        self.gas_latched = False
        self.windows_until = 0.0
        self.noise_alert_active = False

    @staticmethod
    def _valid(observation: dict[str, Any], key: str) -> bool:
        quality = observation.get("quality")
        value = observation.get(key)
        return (
            isinstance(quality, dict)
            and quality.get(key) == "ok"
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        )

    def step(
        self,
        observation: dict[str, Any],
        now: float,
        previous_action: tuple[int, int, int, int] = (0, 0, 0, 0),
    ) -> ConditionResult:
        """Return an action proposal and notification transitions.

        ``now`` is monotonic seconds, so wall-clock adjustments do not extend
        timed outputs. Missing/invalid sensors do not create an active request.
        """
        reasons: list[str] = []
        notifications: list[dict[str, str]] = []

        fan = int(previous_action[0]) if now < self.fan_until else 0
        if self._valid(observation, "temperature_c"):
            temperature = float(observation["temperature_c"])
            if self.temperature_baseline_c is None:
                self.temperature_baseline_c = temperature
            delta = temperature - self.temperature_baseline_c
            if delta >= 1.0 and not self.temperature_latched:
                self.fan_until = now + 10.0
                self.temperature_latched = True
                reasons.append("temperature_fan_started")
            elif delta < 0.5:
                self.temperature_latched = False
                self.temperature_baseline_c = temperature
            if now < self.fan_until:
                fan = 1
                reasons.append("temperature_fan_hold")

        light = int(previous_action[1]) if now < self.light_until else 0
        motion = observation.get("motion_recent")
        if self._valid(observation, "light_lux"):
            lux = float(observation["light_lux"])
            if lux > 10.0:
                self.light_latched = False
            elif motion is True and not self.light_latched:
                self.light_until = now + 10.0
                self.light_latched = True
                reasons.append("low_light_strip_started")
            if motion is True and now < self.light_until:
                light = 1
                reasons.append("low_light_strip_hold")
        if motion is False:
            light = 0
            reasons.append("pir_no_motion_light_off_priority")

        windows = (
            (int(previous_action[2]), int(previous_action[3]))
            if not self._valid(observation, "gas_index")
            else (0, 0)
        )
        if self._valid(observation, "gas_index"):
            gas = float(observation["gas_index"])
            if gas < 50.0:
                self.gas_latched = False
            elif not self.gas_latched:
                self.windows_until = now + 3.0
                self.gas_latched = True
                reasons.append("relative_air_quality_window_request")
            if now < self.windows_until:
                windows = (1, 1)

        if self._valid(observation, "sound_percentage"):
            sound = float(observation["sound_percentage"])
            if sound > 30.0 and not self.noise_alert_active:
                notifications.append({"code": "excessive_noise", "status": "active"})
                self.noise_alert_active = True
            elif sound < 25.0 and self.noise_alert_active:
                notifications.append({"code": "excessive_noise", "status": "resolved"})
                self.noise_alert_active = False

        return ConditionResult((fan, light, windows[0], windows[1]), tuple(reasons), tuple(notifications))
