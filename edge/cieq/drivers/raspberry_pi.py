"""Read-only CIEQ sensor drivers and supervised, open-loop servo outputs.

No microphone PCM is written to disk or sent over the network. Window angles are
commands only: without position feedback the driver cannot confirm window state.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from collections import deque
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable

LOG = logging.getLogger("cieq.drivers.pi")


class DriverUnavailable(RuntimeError):
    """Raised when a physical device or safety precondition is unavailable."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _quality(value: Any, error: BaseException | None = None) -> str:
    if error is not None:
        return "error"
    return "missing" if value is None else "ok"


class RaspberryPiSensors:
    """BMP280, BH1750, ADS1115 gas/sound channels, and PIR acquisition."""

    def __init__(self, config_path: str | Path, *, physical_enable: bool = False):
        if not physical_enable or os.environ.get("CIEQ_PHYSICAL_SENSORS") != "1":
            raise DriverUnavailable("physical sensors require CIEQ_PHYSICAL_SENSORS=1")
        self.config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        self.source = "physical"
        self.errors: dict[str, str] = {}
        self.i2c = None
        self.bmp = self.light = self.ads = self.gas_channel = self.sound_channel = self.pir = None
        self._executor = ThreadPoolExecutor(max_workers=5, thread_name_prefix="cieq-sensor")
        self._started = time.monotonic()
        self._last_motion: float | None = None
        self._grace_seconds = max(60.0, float(self.config.get("occupancy_grace_seconds", 300)))
        self.gas_baseline_v = self.config.get("gas_baseline_v")
        self.gas_span_v = self.config.get("gas_span_v")
        self.gas_calibration_version = self.config.get("gas_calibration_version")
        self.gas_min_voltage_v = float(self.config.get("mq135_min_voltage_v", 0.250))
        self.gas_max_voltage_v = float(self.config.get("mq135_max_voltage_v", 0.600))
        self.gas_direction_verified = self.config.get("mq135_direction_verified") is True
        self.gas_median_count = int(self.config.get("mq135_median_samples", 10))
        self.sound_min_voltage_v = float(self.config.get("sound_min_voltage_v", 0.14))
        self.sound_max_voltage_v = float(self.config.get("sound_max_voltage_v", 3.8))
        self.sound_divider_ratio = self.config.get("sound_divider_ratio")
        self.sound_divider_verified = self.config.get("sound_divider_verified") is True
        self.sound_calibration_version = self.config.get("noise_calibration_version")
        if not 0.0 <= self.gas_min_voltage_v < self.gas_max_voltage_v or self.gas_median_count != 10:
            raise DriverUnavailable("MQ-135 calibration must use an increasing range and exactly 10 median samples")
        if not 0.0 <= self.sound_min_voltage_v < self.sound_max_voltage_v:
            raise DriverUnavailable("sound calibration must use an increasing voltage range")
        self._gas_module_voltages: deque[float] = deque(maxlen=10)
        try:
            import board
            self.i2c = board.I2C()
        except Exception as exc:
            self.errors["i2c"] = str(exc)
            LOG.exception("I2C bus initialization failed")
        if self.i2c is not None:
            self._open_i2c_sensors()
        self._open_pir()

    def _open_i2c_sensors(self) -> None:
        try:
            import adafruit_bmp280
            address = int(self.config.get("bmp280_address", "0x76"), 0)
            self.bmp = adafruit_bmp280.Adafruit_BMP280_I2C(self.i2c, address=address)
        except Exception as exc:
            self.errors["bmp280"] = str(exc)
        try:
            import adafruit_bh1750
            self.light = adafruit_bh1750.BH1750(
                self.i2c, address=int(self.config.get("bh1750_address", "0x23"), 0)
            )
        except Exception as exc:
            self.errors["bh1750"] = str(exc)
        try:
            import adafruit_ads1x15.ads1115 as ADS
            from adafruit_ads1x15.analog_in import AnalogIn
            self.ads = ADS.ADS1115(
                self.i2c, address=int(self.config.get("ads1115_address", "0x48"), 0)
            )
            self.ads.gain = 1
            self.gas_channel = AnalogIn(self.ads, ADS.P0)
            self.sound_channel = AnalogIn(self.ads, ADS.P1)
        except Exception as exc:
            self.errors["ads1115"] = str(exc)

    def _open_pir(self) -> None:
        try:
            from gpiozero import MotionSensor
            self.pir = MotionSensor(int(self.config.get("pir_gpio_bcm", 17)))
        except Exception as exc:
            self.errors["pir"] = str(exc)

    @staticmethod
    def _safe_read(reader: Callable[[], Any]) -> tuple[Any, BaseException | None, str]:
        sampled_at = _utc_now()
        try:
            return reader(), None, sampled_at
        except Exception as exc:
            return None, exc, sampled_at

    def _read_sound_percentage(self) -> float:
        """Read ADS1115 A1 and report a relative sensor index, never dBA."""
        if self.sound_channel is None:
            raise DriverUnavailable("ADS1115 A1 sound channel is unavailable")
        ratio = self.sound_divider_ratio
        if not self.sound_divider_verified or not isinstance(ratio, (int, float)) or not 0.0 < float(ratio) <= 1.0:
            raise DriverUnavailable("sound input divider and voltage scaling are not verified")
        adc_voltage = float(self.sound_channel.voltage)
        if not math.isfinite(adc_voltage) or adc_voltage < 0.0 or adc_voltage > float(self.config.get("ads1115_input_max_v", 3.3)):
            raise DriverUnavailable("ADS1115 A1 voltage is outside the configured safe input range")
        module_voltage = adc_voltage / float(ratio)
        if not math.isfinite(module_voltage) or module_voltage > self.sound_max_voltage_v + 0.25:
            raise DriverUnavailable("sound sensor output is outside the calibrated module range")
        return max(0.0, min(100.0, (module_voltage - self.sound_min_voltage_v) / (self.sound_max_voltage_v - self.sound_min_voltage_v) * 100.0))

    def sample(self) -> dict[str, Any]:
        tasks: dict[str, Callable[[], Any]] = {
            "temperature": lambda: float(self.bmp.temperature) if self.bmp else None,
            "pressure": lambda: float(self.bmp.pressure) if self.bmp else None,
            "light": lambda: float(self.light.lux) if self.light else None,
            "gas": lambda: (int(self.gas_channel.value), float(self.gas_channel.voltage)) if self.gas_channel else None,
            "sound": self._read_sound_percentage,
            "pir": lambda: bool(self.pir.is_active) if self.pir else None,
        }
        futures = {name: self._executor.submit(self._safe_read, read) for name, read in tasks.items()}
        results: dict[str, tuple[Any, BaseException | None, str]] = {}
        for name, future in futures.items():
            try:
                results[name] = future.result(timeout=3.5)
            except FutureTimeout as exc:
                results[name] = (None, exc, _utc_now())
            except Exception as exc:
                results[name] = (None, exc, _utc_now())

        temp, temp_error, temp_at = results["temperature"]
        pressure, pressure_error, pressure_at = results["pressure"]
        light, light_error, light_at = results["light"]
        gas_result, gas_error, gas_at = results["gas"]
        gas_raw, gas_v = gas_result if gas_result is not None else (None, None)
        gas_index = None
        gas_module_v = None
        divider = self.config.get("mq135_divider_ratio")
        divider_verified = self.config.get("mq135_divider_verified") is True and isinstance(divider, (int, float)) and 0 < float(divider) <= 1
        input_max = float(self.config.get("ads1115_input_max_v", 3.3))
        if gas_v is not None and gas_v > input_max:
            gas_error = DriverUnavailable("ADS1115 A0 reading exceeds the configured safe input ceiling")
            gas_v = None
        if gas_v is not None and divider_verified:
            gas_module_v = float(gas_v) / float(divider)
            if math.isfinite(gas_module_v) and 0.0 <= gas_module_v <= 5.5:
                self._gas_module_voltages.append(gas_module_v)
                if len(self._gas_module_voltages) == self.gas_median_count:
                    ordered = sorted(self._gas_module_voltages)
                    median_v = (ordered[4] + ordered[5]) / 2.0
                    gas_index = max(0.0, min(100.0, (median_v - self.gas_min_voltage_v) / (self.gas_max_voltage_v - self.gas_min_voltage_v) * 100.0))
            else:
                gas_error = DriverUnavailable("MQ-135 module voltage is outside the configured safe measurement range")
        gas_quality = (
            "ok" if gas_index is not None and self.gas_direction_verified
            else "uncalibrated" if gas_v is not None and gas_error is None
            else _quality(None, gas_error)
        )
        sound_result, sound_error, sound_at = results["sound"]
        motion_result, motion_error, motion_at = results["pir"]
        now = time.monotonic()
        if motion_result is True:
            self._last_motion = now
        if motion_error is not None or motion_result is None:
            motion_recent = None
            occupancy = "unknown"
        elif self._last_motion is not None:
            motion_recent = now - self._last_motion < self._grace_seconds
            occupancy = "occupied_recent_motion" if motion_recent else "no_recent_motion"
        elif now - self._started < self._grace_seconds:
            motion_recent = None
            occupancy = "unknown"
        else:
            motion_recent = False
            occupancy = "no_recent_motion"

        quality = {
            "temperature_c": _quality(temp, temp_error),
            "humidity_pct": "missing",
            "pressure_hpa": _quality(pressure, pressure_error),
            "light_lux": _quality(light, light_error),
            "gas_index": gas_quality,
            "noise_left_dbfs": "missing",
            "noise_right_dbfs": "missing",
            "sound_percentage": _quality(sound_result, sound_error),
            # The PIR input can be valid while occupancy remains unknown during
            # its grace period. Quality describes input acquisition, not the
            # derived occupied/vacant conclusion.
            "motion_recent": _quality(motion_result, motion_error),
        }
        metadata = {
            "bmp280": {"sampled_at": temp_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x76"},
            "pressure": {"sampled_at": pressure_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x76"},
            "bh1750": {"sampled_at": light_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x23"},
            "mq135_ads1115": {"sampled_at": gas_at, "age_ms": 0, "calibration_version": self.config.get("mq135_calibration_version", self.gas_calibration_version), "source": "i2c:0x48/A0", "median_samples": len(self._gas_module_voltages), "direction_verified": self.gas_direction_verified},
            "sound_sensor": {"sampled_at": sound_at, "age_ms": 0, "calibration_version": self.sound_calibration_version, "source": "i2c:0x48/A1"},
            "pir": {"sampled_at": motion_at, "age_ms": 0, "calibration_version": None, "source": f"gpio:{self.config.get('pir_gpio_bcm', 17)}"},
        }
        return {
            "temperature_c": round(float(temp), 2) if temp is not None else None,
            "humidity_pct": None,
            "pressure_hpa": round(float(pressure), 2) if pressure is not None else None,
            "light_lux": round(float(light), 1) if light is not None else None,
            "gas_index": round(float(gas_index), 3) if gas_index is not None else None,
            "gas_adc_raw": int(gas_raw) if gas_raw is not None else None,
            "gas_adc_voltage_v": round(float(gas_v), 4) if gas_v is not None else None,
            "gas_module_voltage_v": round(float(gas_module_v), 4) if gas_module_v is not None else None,
            "noise_left_dbfs": None,
            "noise_right_dbfs": None,
            "sound_percentage": round(float(sound_result), 2) if sound_result is not None else None,
            "motion_recent": motion_recent,
            "occupancy_state": occupancy,
            "quality": quality,
            "sensor_metadata": metadata,
        }

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        if self.pir is not None:
            try:
                self.pir.close()
            except Exception:
                pass
        if self.i2c is not None:
            try:
                self.i2c.deinit()
            except Exception:
                pass


class RaspberryPiOutputs:
    """Fail-safe GPIO relay and open-loop servo outputs.

    Relays are set to their configured inactive level before a load can be
    commanded. The driver reports GPIO command state only; it cannot confirm
    fan rotation, strip illumination, or physical window position.
    """

    ACTION_NAMES = ("fan", "light", "window1", "window2")

    @staticmethod
    def _require_clear_power() -> dict[str, Any]:
        try:
            result = subprocess.run(
                ["vcgencmd", "get_throttled"], check=True, capture_output=True,
                text=True, timeout=3,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise DriverUnavailable(f"cannot verify Pi power health before output initialization: {exc}") from exc
        match = re.search(r"0x([0-9a-fA-F]+)", result.stdout)
        if not match:
            raise DriverUnavailable("vcgencmd returned an unrecognized power status")
        flags = int(match.group(1), 16)
        if flags & 0xF:
            raise DriverUnavailable(f"active undervoltage/throttling blocks output initialization (get_throttled=0x{flags:x})")
        return {"get_throttled": f"0x{flags:x}", "active_fault": False, "historical_fault": bool(flags & 0xF0000)}

    @classmethod
    def availability_from_config(cls, config: dict[str, Any]) -> list[bool]:
        relay_common = config.get("relay_interface_3v3_compatible") is True
        def relay_ready(name: str) -> bool:
            try:
                pin = int(config[f"{name}_relay_gpio_bcm"])
                return bool(
                    relay_common
                    and config.get(f"{name}_relay_polarity_verified") is True
                    and isinstance(config.get(f"{name}_relay_active_high"), bool)
                    and config.get(f"external_{name}_supply_verified") is True
                    and 0 <= pin <= 27
                )
            except (TypeError, ValueError):
                return False
        fan = relay_ready("fan")
        light = relay_ready("light")
        servo_common = config.get("external_servo_power_verified") is True and config.get("servo_endpoints_measured") is True
        servos = []
        for window in (1, 2):
            try:
                pin = int(config[f"servo{window}_gpio_bcm"])
                closed = float(config[f"window{window}_closed_angle_deg"])
                opened = float(config[f"window{window}_open_angle_deg"])
                pulse_min = float(config["servo_min_pulse_us"])
                pulse_max = float(config["servo_max_pulse_us"])
                valid = servo_common and 0 <= pin <= 27 and 0 <= closed <= 180 and 0 <= opened <= 180 and closed != opened and 500 <= pulse_min < pulse_max <= 3000
            except (KeyError, TypeError, ValueError):
                valid = False
            servos.append(bool(valid))
        return [bool(fan), bool(light), *servos]

    def __init__(self, hardware_config: dict[str, Any], *, physical_enable: bool, supervised_confirmation: str):
        if not physical_enable or os.environ.get("CIEQ_PHYSICAL_OUTPUTS") != "1":
            raise DriverUnavailable("physical outputs require CIEQ_PHYSICAL_OUTPUTS=1")
        if supervised_confirmation != "SUPERVISED_HARDWARE_READY":
            raise DriverUnavailable("supervised commissioning confirmation was not supplied")
        self.config = hardware_config
        try:
            self.relay_pins = {
                0: int(hardware_config["fan_relay_gpio_bcm"]),
                1: int(hardware_config["light_relay_gpio_bcm"]),
            }
            self.servo_pins = {
                2: int(hardware_config["servo1_gpio_bcm"]),
                3: int(hardware_config["servo2_gpio_bcm"]),
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise DriverUnavailable("all output GPIOs must be configured as BCM integers") from exc
        pins = [*self.relay_pins.values(), *self.servo_pins.values()]
        if any(pin < 0 or pin > 27 for pin in pins) or len(set(pins)) != len(pins):
            raise DriverUnavailable("output GPIOs must be unique BCM pins from 0 through 27")
        self.power_status = self._require_clear_power()
        self.availability = self.availability_from_config(hardware_config)
        self.relays: dict[int, Any] = {}
        self.servos: dict[int, Any] = {}
        self._relay_state: dict[int, int | None] = {0: None, 1: None}
        self._servo_target: dict[int, int | None] = {2: None, 3: None}
        self._last_change: dict[int, float] = {}
        self._closed = False
        try:
            from gpiozero import OutputDevice
            for index, pin in self.relay_pins.items():
                if not self.availability[index]:
                    continue
                field = "fan" if index == 0 else "light"
                active_high = bool(hardware_config[f"{field}_relay_active_high"])
                device = OutputDevice(pin, active_high=active_high, initial_value=False)
                device.off()
                self.relays[index] = device
                self._relay_state[index] = 0
            if any(self.availability[2:]):
                from gpiozero import AngularServo
                min_pulse = float(hardware_config["servo_min_pulse_us"]) / 1_000_000.0
                max_pulse = float(hardware_config["servo_max_pulse_us"]) / 1_000_000.0
                for index, pin in self.servo_pins.items():
                    if not self.availability[index]:
                        continue
                    self.servos[index] = AngularServo(
                        pin, min_angle=0, max_angle=180,
                        min_pulse_width=min_pulse, max_pulse_width=max_pulse,
                        initial_angle=None,
                    )
        except Exception:
            self.close()
            raise
        if not any(self.availability):
            self.close()
            raise DriverUnavailable("no output is ready; verify relay interface/polarity/supplies or servo endpoints/power")

    def command_window(self, window: int, target: str, *, settle_seconds: float = 0.8, force: bool = False) -> dict[str, Any]:
        index = window + 1
        if window not in (1, 2) or target not in {"open", "closed"}:
            raise ValueError("window must be 1 or 2 and target must be open or closed")
        if index not in self.servos:
            raise DriverUnavailable(f"window {window} output is unavailable or uncommissioned")
        target_bit = int(target == "open")
        dwell = float(self.config.get("servo_min_dwell_seconds", 120))
        elapsed = time.monotonic() - self._last_change.get(index, float("-inf"))
        if not force and self._servo_target[index] is not None and target_bit != self._servo_target[index] and elapsed < dwell:
            raise DriverUnavailable(f"window {window} dwell gate has {dwell - elapsed:.1f}s remaining")
        angle_key = f"window{window}_{target}_angle_deg"
        angle = float(self.config[angle_key])
        self.servos[index].angle = angle
        time.sleep(min(max(settle_seconds, 0.1), 2.0))
        self.servos[index].angle = None
        if self._servo_target[index] != target_bit:
            self._last_change[index] = time.monotonic()
        self._servo_target[index] = target_bit
        return {
            "status": "commanded",
            "window": window,
            "target": target,
            "commanded_angle_deg": angle,
            "position_confirmed": False,
            "actual_window_state": "unknown",
        }

    def command_relay(self, relay: str, target: str) -> dict[str, Any]:
        if relay not in {"fan", "light"} or target not in {"on", "off"}:
            raise ValueError("relay must be fan or light and target must be on or off")
        index = 0 if relay == "fan" else 1
        if not self.availability[index] or index not in self.relays:
            raise DriverUnavailable(f"{relay} relay is unavailable or uncommissioned")
        self.power_status = self._require_clear_power()
        requested = int(target == "on")
        previous = self._relay_state[index]
        if previous != requested:
            dwell = float(self.config.get("relay_min_dwell_seconds", {}).get(relay, 0))
            elapsed = time.monotonic() - self._last_change.get(index, float("-inf"))
            if previous is not None and elapsed < dwell:
                raise DriverUnavailable(f"{relay} relay dwell gate has {dwell - elapsed:.1f}s remaining")
            device = self.relays[index]
            device.on() if requested else device.off()
            self._relay_state[index] = requested
            self._last_change[index] = time.monotonic()
        return {
            "status": "commanded", "actuator": relay, "requested": requested,
            "relay_gpio_state": self._relay_state[index],
            "load_feedback": "unavailable",
        }

    def command_windows(self, target: str, *, settle_seconds: float = 0.8, force: bool = False) -> dict[str, Any]:
        if target not in {"open", "closed"}:
            raise ValueError("window target must be open or closed")
        requested = int(target == "open")
        self.power_status = self._require_clear_power()
        now = time.monotonic()
        for index, window in ((2, 1), (3, 2)):
            if not self.availability[index] or index not in self.servos:
                raise DriverUnavailable(f"both windows are required; window {window} is unavailable")
            previous = self._servo_target[index]
            dwell = float(self.config.get("servo_min_dwell_seconds", 120))
            elapsed = now - self._last_change.get(index, float("-inf"))
            if previous is not None and previous != requested and elapsed < dwell and not (force and requested == 0):
                raise DriverUnavailable(f"window {window} dwell gate has {dwell - elapsed:.1f}s remaining")
        angles = [float(self.config[f"window{window}_{target}_angle_deg"]) for window in (1, 2)]
        try:
            for index, angle in ((2, angles[0]), (3, angles[1])):
                if self._servo_target[index] != requested:
                    self.servos[index].angle = angle
            time.sleep(min(max(settle_seconds, 0.1), 2.0))
        finally:
            for index in (2, 3):
                self.servos[index].angle = None
        for index in (2, 3):
            if self._servo_target[index] != requested:
                self._last_change[index] = time.monotonic()
            self._servo_target[index] = requested
        return {
            "status": "commanded", "requested": requested,
            "servo_commanded_angles_deg": angles,
            "actual_window_states": ["unknown", "unknown"],
        }

    def command_action(self, action: list[int] | tuple[int, ...], *, settle_seconds: float = 0.8, force_safe_off: bool = False) -> dict[str, Any]:
        from ..contracts import validate_action
        requested = validate_action(action)
        try:
            self.power_status = self._require_clear_power()
        except DriverUnavailable:
            self.close()
            raise
        blocked: list[dict[str, Any]] = []
        angles: list[float | None] = [None, None]
        now = time.monotonic()
        # Validate the complete vector before changing any output. A command
        # with one unavailable channel must not partially energize other loads.
        for index, target in enumerate(requested):
            if not self.availability[index]:
                blocked.append({"actuator": self.ACTION_NAMES[index], "requested": target, "reason": "hardware_not_commissioned_or_unavailable"})
                continue
            if index < 2:
                state = self._relay_state[index]
                if state != target:
                    field = "fan" if index == 0 else "light"
                    dwell = float(self.config.get("relay_min_dwell_seconds", {}).get(field, 0))
                    elapsed = now - self._last_change.get(index, float("-inf"))
                    if state is not None and elapsed < dwell and not (force_safe_off and target == 0):
                        blocked.append({"actuator": self.ACTION_NAMES[index], "requested": target, "reason": "minimum_dwell", "remaining_seconds": round(dwell - elapsed, 2)})
            else:
                previous = self._servo_target[index]
                if previous != target:
                    dwell = float(self.config.get("servo_min_dwell_seconds", 120))
                    elapsed = now - self._last_change.get(index, float("-inf"))
                    if previous is not None and elapsed < dwell and not (force_safe_off and target == 0):
                        blocked.append({"actuator": self.ACTION_NAMES[index], "requested": target, "reason": "minimum_dwell", "remaining_seconds": round(dwell - elapsed, 2)})
        if blocked:
            return {
                "status": "rejected", "requested_action": list(requested),
                "actual_action": [self._relay_state[0], self._relay_state[1], None, None],
                "actual_window_states": ["unknown", "unknown"],
                "servo_commanded_angles_deg": angles, "availability": list(self.availability),
                "blocked_actions": blocked, "relay_feedback": "gpio_command_only_load_feedback_unavailable",
            }
        for index, target in enumerate(requested):
            if index < 2:
                device = self.relays[index]
                if self._relay_state[index] != target:
                    device.on() if target else device.off()
                    self._relay_state[index] = target
                    self._last_change[index] = time.monotonic()
            elif self._servo_target[index] != target:
                window = index - 1
                result = self.command_window(window, "open" if target else "closed", settle_seconds=settle_seconds, force=force_safe_off and target == 0)
                angles[window - 1] = float(result["commanded_angle_deg"])
        actual = [self._relay_state[0], self._relay_state[1], None, None]
        return {
            "status": "applied" if not blocked else "partial" if any(value is not None for value in actual) else "rejected",
            "requested_action": list(requested),
            "actual_action": actual,
            "actual_window_states": ["unknown", "unknown"],
            "servo_commanded_angles_deg": angles,
            "availability": list(self.availability),
            "blocked_actions": blocked,
            "relay_feedback": "gpio_command_only_load_feedback_unavailable",
        }

    def last_commanded_angles(self) -> dict[str, float | None]:
        return {
            "1": float(self.config[f"window1_{'open' if self._servo_target[2] else 'closed'}_angle_deg"]) if self._servo_target[2] is not None else None,
            "2": float(self.config[f"window2_{'open' if self._servo_target[3] else 'closed'}_angle_deg"]) if self._servo_target[3] is not None else None,
        }

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for device in getattr(self, "relays", {}).values():
            try:
                device.off()
                device.close()
            except Exception:
                pass
        for servo in getattr(self, "servos", {}).values():
            try:
                servo.detach()
                servo.close()
            except Exception:
                pass
