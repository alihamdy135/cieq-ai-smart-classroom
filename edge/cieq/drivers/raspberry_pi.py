"""Read-only CIEQ sensor drivers and supervised, open-loop servo outputs.

No microphone PCM is written to disk or sent over the network. Window angles are
commands only: without position feedback the driver cannot confirm window state.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import struct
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
    """BMP280, BH1750, ADS1115/MQ-135, PIR and ALSA microphone acquisition."""

    def __init__(self, config_path: str | Path, *, physical_enable: bool = False):
        if not physical_enable or os.environ.get("CIEQ_PHYSICAL_SENSORS") != "1":
            raise DriverUnavailable("physical sensors require CIEQ_PHYSICAL_SENSORS=1")
        self.config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        self.source = "physical"
        self.errors: dict[str, str] = {}
        self.i2c = None
        self.bmp = self.light = self.ads = self.gas_channel = self.pir = None
        self._executor = ThreadPoolExecutor(max_workers=5, thread_name_prefix="cieq-sensor")
        self._started = time.monotonic()
        self._last_motion: float | None = None
        self._grace_seconds = max(60.0, float(self.config.get("occupancy_grace_seconds", 300)))
        self.capture_device = str(self.config.get("alsa_capture_device", "default"))
        self.microphone_source = str(self.config.get("microphone_source", "alsa"))
        self.microphone_channels = int(self.config.get("microphone_channels", 1))
        self.noise_duration_seconds = float(self.config.get("noise_duration_seconds", 1.0))
        self.gas_baseline_v = self.config.get("gas_baseline_v")
        self.gas_span_v = self.config.get("gas_span_v")
        self.gas_calibration_version = self.config.get("gas_calibration_version")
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

    def _read_noise_dbfs(self) -> tuple[float | None, float | None]:
        if self.microphone_source not in {"alsa", "alsa_i2s", "alsa_usb"}:
            raise DriverUnavailable(
                "Pi microphone source is not ALSA; enable the mobile microphone in the app or configure an ALSA capture device"
            )
        if self.microphone_channels not in (1, 2):
            raise DriverUnavailable("microphone_channels must be 1 or 2")
        command = [
            "arecord", "-D", self.capture_device, "-q", "-f", "S16_LE",
            "-r", str(int(getattr(self, "config", {}).get("microphone_sample_rate_hz", 16000))),
            "-c", str(self.microphone_channels), "-d",
            str(max(1, math.ceil(self.noise_duration_seconds))), "-t", "raw",
        ]
        raw = subprocess.check_output(
            command, stderr=subprocess.DEVNULL,
            timeout=max(3.0, self.noise_duration_seconds + 2.0),
        )
        channels = self.microphone_channels
        frame_bytes = channels * 2
        frame_count = len(raw) // frame_bytes
        if frame_count < 32:
            raise DriverUnavailable("microphone capture returned too few PCM frames")
        squares = [0.0] * channels
        sample_count = 0
        for sample_tuple in struct.iter_unpack("<" + "h" * channels, raw[:frame_count * frame_bytes]):
            for index, sample in enumerate(sample_tuple):
                squares[index] += float(sample * sample)
            sample_count += 1
        dbfs = [20.0 * math.log10(max(math.sqrt(value / sample_count) / 32768.0, 1.0 / 32768.0)) for value in squares]
        return (dbfs[0], dbfs[1] if channels == 2 else None)

    def sample(self) -> dict[str, Any]:
        tasks: dict[str, Callable[[], Any]] = {
            "temperature": lambda: float(self.bmp.temperature) if self.bmp else None,
            "pressure": lambda: float(self.bmp.pressure) if self.bmp else None,
            "light": lambda: float(self.light.lux) if self.light else None,
            "gas": lambda: (int(self.gas_channel.value), float(self.gas_channel.voltage)) if self.gas_channel else None,
            "noise": self._read_noise_dbfs,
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
        divider = self.config.get("mq135_divider_ratio")
        divider_verified = self.config.get("mq135_divider_verified") is True and isinstance(divider, (int, float)) and 0 < float(divider) <= 1
        input_max = float(self.config.get("ads1115_input_max_v", 3.3))
        if gas_v is not None and gas_v > input_max:
            gas_error = DriverUnavailable("ADS1115 A0 reading exceeds the configured safe input ceiling")
            gas_v = None
        if gas_v is not None and divider_verified and self.gas_baseline_v is not None and self.gas_span_v not in (None, 0):
            gas_index = max(0.0, min(100.0, (gas_v - float(self.gas_baseline_v)) / float(self.gas_span_v) * 100.0))
        gas_quality = "ok" if gas_index is not None else "uncalibrated" if gas_v is not None else _quality(None, gas_error)
        noise_result, noise_error, noise_at = results["noise"]
        noise_left, noise_right = noise_result if noise_result is not None else (None, None)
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
            "noise_left_dbfs": _quality(noise_left, noise_error),
            "noise_right_dbfs": _quality(noise_right, noise_error),
            # The PIR input can be valid while occupancy remains unknown during
            # its grace period. Quality describes input acquisition, not the
            # derived occupied/vacant conclusion.
            "motion_recent": _quality(motion_result, motion_error),
        }
        metadata = {
            "bmp280": {"sampled_at": temp_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x76"},
            "pressure": {"sampled_at": pressure_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x76"},
            "bh1750": {"sampled_at": light_at, "age_ms": 0, "calibration_version": None, "source": "i2c:0x23"},
            "mq135_ads1115": {"sampled_at": gas_at, "age_ms": 0, "calibration_version": self.gas_calibration_version, "source": "i2c:0x48/A0"},
            "microphone": {"sampled_at": noise_at, "age_ms": 0, "calibration_version": self.config.get("noise_calibration_version"), "source": self.capture_device if noise_left is not None else self.microphone_source},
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
            "noise_left_dbfs": round(float(noise_left), 2) if noise_left is not None else None,
            "noise_right_dbfs": round(float(noise_right), 2) if noise_right is not None else None,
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
    """Two open-loop servo outputs. Actual window position is never asserted."""

    SERVO_PINS = {1: 13, 2: 26}

    @staticmethod
    def _require_clear_power() -> None:
        try:
            result = subprocess.run(
                ["vcgencmd", "get_throttled"], check=True, capture_output=True,
                text=True, timeout=3,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise DriverUnavailable(f"cannot verify Pi power health before servo output: {exc}") from exc
        match = re.search(r"0x([0-9a-fA-F]+)", result.stdout)
        if not match:
            raise DriverUnavailable("vcgencmd returned an unrecognized power status")
        flags = int(match.group(1), 16)
        if flags & 0xF:
            raise DriverUnavailable(f"active undervoltage/throttling blocks servo output (get_throttled=0x{flags:x})")

    def __init__(self, hardware_config: dict[str, Any], *, physical_enable: bool, supervised_confirmation: str):
        if not physical_enable or os.environ.get("CIEQ_PHYSICAL_OUTPUTS") != "1":
            raise DriverUnavailable("physical outputs require CIEQ_PHYSICAL_OUTPUTS=1")
        if supervised_confirmation != "SUPERVISED_HARDWARE_READY":
            raise DriverUnavailable("supervised commissioning confirmation was not supplied")
        if hardware_config.get("external_servo_power_verified") is not True:
            raise DriverUnavailable("separate servo power and common ground must be verified")
        if hardware_config.get("servo_endpoints_measured") is not True:
            raise DriverUnavailable("both servo angle endpoints must be measured and clamped")
        try:
            servo1_pin = int(hardware_config.get("servo1_gpio_bcm", 13))
            servo2_pin = int(hardware_config.get("servo2_gpio_bcm", 26))
        except (TypeError, ValueError) as exc:
            raise DriverUnavailable("servo pins must be integer BCM numbers") from exc
        if servo1_pin != 13 or servo2_pin != 26:
            raise DriverUnavailable("servo pin map must remain window 1=BCM 13 and window 2=BCM 26")
        self._require_clear_power()
        self.config = hardware_config
        self.servos: dict[int, Any] = {}
        self._last_commanded_angles: dict[int, float | None] = {1: None, 2: None}
        try:
            from gpiozero import AngularServo
            try:
                min_pulse = float(hardware_config["servo_min_pulse_us"]) / 1_000_000.0
                max_pulse = float(hardware_config["servo_max_pulse_us"]) / 1_000_000.0
            except (TypeError, ValueError) as exc:
                raise DriverUnavailable("measured servo pulse widths are required") from exc
            if not 0.0005 <= min_pulse < max_pulse <= 0.0030:
                raise DriverUnavailable("servo pulse limits must be measured and within 500–3000 μs")
            for window, pin in self.SERVO_PINS.items():
                try:
                    closed = float(hardware_config[f"window{window}_closed_angle_deg"])
                    opened = float(hardware_config[f"window{window}_open_angle_deg"])
                except (TypeError, ValueError) as exc:
                    raise DriverUnavailable(f"window {window} measured endpoint angles are required") from exc
                if not 0.0 <= closed <= 180.0 or not 0.0 <= opened <= 180.0 or closed == opened:
                    raise DriverUnavailable(f"window {window} endpoints must be distinct angles from 0 to 180")
                self.servos[window] = AngularServo(
                    pin, min_angle=0, max_angle=180,
                    min_pulse_width=min_pulse, max_pulse_width=max_pulse,
                    initial_angle=None,
                )
        except Exception:
            self.close()
            raise

    def command_window(self, window: int, target: str, *, settle_seconds: float = 0.8) -> dict[str, Any]:
        if window not in self.servos or target not in {"open", "closed"}:
            raise ValueError("window must be 1 or 2 and target must be open or closed")
        key = f"window{window}_{target}_angle_deg"
        angle = float(self.config[key])
        servo = self.servos[window]
        servo.angle = angle
        time.sleep(min(max(settle_seconds, 0.1), 2.0))
        servo.angle = None
        self._last_commanded_angles[window] = angle
        return {
            "status": "commanded",
            "window": window,
            "target": target,
            "commanded_angle_deg": angle,
            "position_confirmed": False,
            "actual_window_state": "unknown",
        }

    def last_commanded_angles(self) -> dict[str, float | None]:
        return {str(window): angle for window, angle in self._last_commanded_angles.items()}

    def close(self) -> None:
        for servo in getattr(self, "servos", {}).values():
            try:
                servo.detach()
                servo.close()
            except Exception:
                pass
