"""Raspberry Pi 3B+ sensor/actuator drivers with explicit hardware gates."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import struct
import subprocess
import time
from typing import Any, Callable

LOG = logging.getLogger("cieq.drivers.pi")


class DriverUnavailable(RuntimeError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _quality(value: Any, error: BaseException | None = None) -> str:
    if error is not None:
        return "error"
    return "missing" if value is None else "ok"


class RaspberryPiSensors:
    """Acquires readings, never records or sends microphone PCM."""

    def __init__(self, config_path: str | Path, *, physical_enable: bool = False):
        if not physical_enable:
            raise DriverUnavailable("physical sensor driver requires CIEQ_PHYSICAL_SENSORS=1")
        self.config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        self.source = "physical"
        import board
        import adafruit_bmp280
        import adafruit_dht
        import adafruit_bh1750
        import adafruit_ads1x15.ads1115 as ADS
        from adafruit_ads1x15.analog_in import AnalogIn
        from gpiozero import MotionSensor

        self.i2c = board.I2C()
        self.bmp = self._open_bmp(adafruit_bmp280)
        self.dht = adafruit_dht.DHT11(board.D4, use_pulseio=False)
        self.light = adafruit_bh1750.BH1750(self.i2c, address=int(self.config.get("bh1750_address", "0x23"), 0))
        self.ads = ADS.ADS1115(self.i2c, address=int(self.config.get("ads1115_address", "0x48"), 0))
        self.ads.gain = 1
        self.gas_channel = AnalogIn(self.ads, ADS.P0)
        self.pir = MotionSensor(17)
        self.last_motion = time.monotonic() if self.pir.is_active else None
        self.capture_device = self.config.get("alsa_capture_device", "default")
        self.noise_duration_seconds = float(self.config.get("noise_duration_seconds", 1.0))
        self.gas_baseline_v = self.config.get("gas_baseline_v")
        self.gas_span_v = self.config.get("gas_span_v")
        self.gas_calibration_version = self.config.get("gas_calibration_version")
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="cieq-sensor")

    def _open_bmp(self, module):
        for address in (int(self.config.get("bmp280_address", "0x76"), 0), 0x77):
            try:
                return module.Adafruit_BMP280_I2C(self.i2c, address=address)
            except Exception:
                continue
        LOG.error("BMP280 unavailable at 0x76 and 0x77")
        return None

    @staticmethod
    def _safe_read(reader: Callable[[], Any]) -> tuple[Any, BaseException | None, str]:
        sampled_at = _utc_now()
        try:
            return reader(), None, sampled_at
        except Exception as exc:
            return None, exc, sampled_at

    def _read_noise_dbfs(self) -> tuple[float, float]:
        command = ["arecord", "-D", self.capture_device, "-q", "-f", "S16_LE", "-r", "16000", "-c", "2", "-d", str(max(1, math.ceil(self.noise_duration_seconds))), "-t", "raw"]
        raw = subprocess.check_output(command, stderr=subprocess.DEVNULL, timeout=max(3.0, self.noise_duration_seconds + 2.0))
        frame_bytes = 4
        frame_count = len(raw) // frame_bytes
        if frame_count < 32:
            raise DriverUnavailable("I2S stereo capture returned too few frames")
        sum_left = sum_right = 0.0
        for (left, right) in struct.iter_unpack("<hh", raw[:frame_count * frame_bytes]):
            sum_left += float(left * left)
            sum_right += float(right * right)
        rms_left = math.sqrt(sum_left / frame_count) / 32768.0
        rms_right = math.sqrt(sum_right / frame_count) / 32768.0
        return (20.0 * math.log10(max(rms_left, 1.0 / 32768.0)), 20.0 * math.log10(max(rms_right, 1.0 / 32768.0)))

    def sample(self) -> dict[str, Any]:
        futures = {
            "bmp_temp": self._executor.submit(self._safe_read, lambda: float(self.bmp.temperature) if self.bmp else None),
            "pressure": self._executor.submit(self._safe_read, lambda: float(self.bmp.pressure) if self.bmp else None),
            "dht": self._executor.submit(self._safe_read, lambda: (self.dht.temperature, self.dht.humidity)),
            "light": self._executor.submit(self._safe_read, lambda: float(self.light.lux)),
            "gas": self._executor.submit(self._safe_read, lambda: (int(self.gas_channel.value), float(self.gas_channel.voltage))),
            "noise": self._executor.submit(self._safe_read, self._read_noise_dbfs),
            "pir": self._executor.submit(self._safe_read, lambda: bool(self.pir.is_active)),
        }
        results: dict[str, tuple[Any, BaseException | None, str]] = {}
        for name, future in futures.items():
            try:
                results[name] = future.result(timeout=3.5)
            except FutureTimeout as exc:
                results[name] = (None, exc, _utc_now())
            except Exception as exc:
                results[name] = (None, exc, _utc_now())
        bmp_temp, bmp_error, bmp_at = results["bmp_temp"]
        pressure, pressure_error, pressure_at = results["pressure"]
        dht_result, dht_error, dht_at = results["dht"]
        if dht_result is None:
            dht_temp = humidity = None
        else:
            dht_temp, humidity = dht_result
        temp = bmp_temp if bmp_temp is not None else dht_temp
        temp_source = "bmp280" if bmp_temp is not None else "dht11" if dht_temp is not None else None
        temp_quality = "ok" if bmp_temp is not None else "uncalibrated" if dht_temp is not None else _quality(None, bmp_error or dht_error)
        light, light_error, light_at = results["light"]
        gas_result, gas_error, gas_at = results["gas"]
        gas_raw, gas_v = gas_result if gas_result is not None else (None, None)
        gas_index = None
        gas_quality = "missing"
        if gas_v is not None and self.gas_baseline_v is not None and self.gas_span_v:
            gas_index = max(0.0, min(100.0, (gas_v - float(self.gas_baseline_v)) / float(self.gas_span_v) * 100.0))
            gas_quality = "ok"
        elif gas_v is not None:
            gas_quality = "uncalibrated"
        elif gas_error:
            gas_quality = "error"
        noise_result, noise_error, noise_at = results["noise"]
        noise_left, noise_right = noise_result if noise_result is not None else (None, None)
        motion_result, motion_error, motion_at = results["pir"]
        now = time.monotonic()
        if motion_result:
            self.last_motion = now
        recent = None if motion_error else (self.last_motion is not None and now - self.last_motion <= float(self.config.get("motion_recent_seconds", 300)))
        return {
            "temperature_c": round(float(temp), 2) if temp is not None else None,
            "humidity_pct": round(float(humidity), 1) if humidity is not None else None,
            "pressure_hpa": round(float(pressure), 2) if pressure is not None else None,
            "light_lux": round(float(light), 1) if light is not None else None,
            "gas_index": round(float(gas_index), 3) if gas_index is not None else None,
            "gas_adc_voltage_v": round(float(gas_v), 4) if gas_v is not None else None,
            "noise_left_dbfs": round(float(noise_left), 2) if noise_left is not None else None,
            "noise_right_dbfs": round(float(noise_right), 2) if noise_right is not None else None,
            "motion_recent": recent,
            "occupancy_state": "unknown" if recent is None else "occupied_recent_motion" if recent else "no_recent_motion",
            "quality": {
                "temperature_c": temp_quality, "humidity_pct": _quality(humidity, dht_error),
                "pressure_hpa": _quality(pressure, pressure_error), "light_lux": _quality(light, light_error),
                "gas_index": gas_quality, "noise_left_dbfs": _quality(noise_left, noise_error),
                "noise_right_dbfs": _quality(noise_right, noise_error), "motion_recent": _quality(recent, motion_error),
            },
            "sensor_metadata": {
                "bmp280": {"sampled_at": bmp_at, "age_ms": 0, "calibration_version": None, "source": "bmp280"},
                "dht11": {"sampled_at": dht_at, "age_ms": 0, "calibration_version": None, "source": "dht11"},
                "bh1750": {"sampled_at": light_at, "age_ms": 0, "calibration_version": None, "source": "bh1750"},
                "mq135_ads1115": {"sampled_at": gas_at, "age_ms": 0, "calibration_version": self.gas_calibration_version, "source": "ads1115_a0"},
                "i2s_stereo": {"sampled_at": noise_at, "age_ms": 0, "calibration_version": self.config.get("noise_calibration_version"), "source": self.capture_device},
                "pir": {"sampled_at": motion_at, "age_ms": 0, "calibration_version": None, "source": "gpio17"},
                "selected_temperature": {"sampled_at": bmp_at if temp_source == "bmp280" else dht_at, "age_ms": 0, "calibration_version": None, "source": temp_source},
            },
        }

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        for device in (self.dht, self.pir):
            try:
                device.close()
            except Exception:
                pass


class RaspberryPiOutputs:
    """Actuator constructor requires commissioning and supervised gates."""

    FAN_PIN = 27
    LIGHT_PIN = 26
    BUZZER_PINS = (22, 23, 24, 25)
    LIMIT_PINS = {"window1_closed": 5, "window1_open": 6, "window2_closed": 13, "window2_open": 16}

    def __init__(self, hardware_config: dict[str, Any], *, physical_enable: bool, supervised_confirmation: str):
        if not physical_enable or os.environ.get("CIEQ_PHYSICAL_OUTPUTS") != "1":
            raise DriverUnavailable("physical outputs require CIEQ_PHYSICAL_OUTPUTS=1")
        if supervised_confirmation != "SUPERVISED_HARDWARE_READY":
            raise DriverUnavailable("supervised commissioning confirmation was not supplied")
        self.hardware_config = hardware_config
        self.fan = self.light = None
        self.buzzers = []
        self.switches = {}
        self.pca = None
        self.servos = []
        self._moving: dict[int, bool] = {0: False, 1: False}
        self.i2c = None
        if hardware_config.get("relay_interface_verified") and hardware_config.get("relay_active_low") in (True, False):
            from gpiozero import OutputDevice
            active_low = bool(hardware_config["relay_active_low"])
            # Initial OFF is only applied after explicit physical and supervisor gates.
            self.fan = OutputDevice(self.FAN_PIN, active_high=not active_low, initial_value=False)
            self.light = OutputDevice(self.LIGHT_PIN, active_high=not active_low, initial_value=False)
        else:
            LOG.warning("Relay path disabled: interface/polarity verification is incomplete")
        if hardware_config.get("buzzer_npn_count", 0) >= 4:
            from gpiozero import OutputDevice
            self.buzzers = [OutputDevice(pin, active_high=True, initial_value=False) for pin in self.BUZZER_PINS]
        else:
            LOG.warning("Buzzer path disabled: fewer than four verified NPN driver stages")
        present = hardware_config.get("limit_switches_present", {})
        if isinstance(present, dict) and present:
            from gpiozero import Button
            self.switches = {name: Button(pin, pull_up=True, bounce_time=0.03) for name, pin in self.LIMIT_PINS.items() if present.get(name) is True}
        pulse_min = hardware_config.get("servo_min_pulse_us")
        pulse_max = hardware_config.get("servo_max_pulse_us")
        all_switches = len(self.switches) == 4
        if all_switches and hardware_config.get("pca_output_enable_safe") is True and isinstance(pulse_min, (int, float)) and isinstance(pulse_max, (int, float)) and pulse_min < pulse_max:
            import board
            from adafruit_pca9685 import PCA9685
            from adafruit_motor import servo
            self.i2c = board.I2C()
            self.pca = PCA9685(self.i2c, address=int(hardware_config.get("pca9685_address", "0x40"), 0))
            self.pca.frequency = 50
            self.servos = [servo.Servo(self.pca.channels[index], min_pulse=float(pulse_min), max_pulse=float(pulse_max)) for index in (0, 1)]
        else:
            LOG.warning("Window motion disabled: switches, PCA OE, and measured pulse bounds must all be verified")

    def limit_snapshot(self, window: int) -> dict[str, Any]:
        if window not in (1, 2):
            raise ValueError("window must be 1 or 2")
        required = (f"window{window}_closed", f"window{window}_open")
        if any(name not in self.switches for name in required):
            return {"state": "fault", "closed_limit": None, "open_limit": None}
        closed = not self.switches[required[0]].is_pressed
        opened = not self.switches[required[1]].is_pressed
        if closed and opened:
            return {"state": "fault", "closed_limit": True, "open_limit": True}
        state = "closed" if closed else "open" if opened else "unknown"
        return {"state": state, "closed_limit": closed, "open_limit": opened}

    def move_window(self, window: int, target: str, timeout_seconds: float = 8.0) -> dict[str, Any]:
        if window not in (1, 2) or target not in {"open", "closed"}:
            raise ValueError("invalid window target")
        if len(self.servos) != 2 or self.pca is None:
            raise DriverUnavailable("window path is disabled by commissioning configuration")
        snapshot = self.limit_snapshot(window)
        if snapshot["state"] in {"unknown", "fault"}:
            raise DriverUnavailable("window position is unknown or faulted; homing is not automatic")
        if snapshot["state"] == target:
            return {"status": "already_at_target", "actual_state": target}
        if any(self._moving.values()):
            raise DriverUnavailable("window travel is serialized")
        index = window - 1
        self._moving[index] = True
        try:
            self.servos[index].angle = 0.0 if target == "closed" else 180.0
            deadline = time.monotonic() + min(max(timeout_seconds, 0.2), 15.0)
            while time.monotonic() < deadline:
                current = self.limit_snapshot(window)
                if current["state"] == "fault":
                    raise DriverUnavailable("opposing limit switches triggered; window stopped")
                if current["state"] == target:
                    self.servos[index].angle = None
                    return {"status": "applied", "actual_state": target}
                time.sleep(0.02)
            self.servos[index].angle = None
            raise DriverUnavailable("window travel timed out; servo pulse stopped")
        finally:
            self._moving[index] = False

    def apply_binary(self, *, fan: int | None = None, light: int | None = None) -> dict[str, int]:
        if fan is not None:
            if self.fan is None:
                raise DriverUnavailable("fan relay path is not commissioned")
            self.fan.value = bool(fan)
        if light is not None:
            if self.light is None:
                raise DriverUnavailable("light relay path is not commissioned")
            self.light.value = bool(light)
        return {"fan": int(self.fan.value) if self.fan is not None else 0, "light": int(self.light.value) if self.light is not None else 0}

    def close(self) -> None:
        devices = [device for device in (self.fan, self.light) if device is not None] + self.buzzers + list(self.switches.values())
        for device in devices:
            try:
                device.close()
            except Exception:
                pass
        if self.pca is not None:
            for channel in self.pca.channels:
                channel.duty_cycle = 0
            self.pca.deinit()
