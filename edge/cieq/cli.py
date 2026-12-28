"""CIEQ local diagnostics; physical sensor reads are opt-in and outputs are gated."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from .daemon import EdgeRuntime
from .command_sync import CommandSync
from .drivers.raspberry_pi import DriverUnavailable, RaspberryPiOutputs, RaspberryPiSensors
from .drivers.fake import FakeSensors
from .storage import SQLiteStore
from .sync import sync_once

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.environ.get("CIEQ_DB_PATH", str(ROOT / "edge/.local/cieq.sqlite3")))
HARDWARE_CONFIG = Path(os.environ.get("CIEQ_HARDWARE_CONFIG", str(ROOT / "edge/config/hardware.example.json")))


def _physical_sensors() -> RaspberryPiSensors:
    return RaspberryPiSensors(HARDWARE_CONFIG, physical_enable=True)


def _power_check() -> dict[str, object]:
    try:
        completed = subprocess.run(["vcgencmd", "get_throttled"], check=True, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError) as exc:
        raise DriverUnavailable(f"Pi power status is unavailable: {exc}") from exc
    match = re.search(r"0x([0-9a-fA-F]+)", completed.stdout)
    if not match:
        raise DriverUnavailable("vcgencmd returned an unrecognized power status")
    flags = int(match.group(1), 16)
    if flags & 0xF:
        raise DriverUnavailable(f"active undervoltage/throttling state detected (get_throttled=0x{flags:x})")
    return {"get_throttled": f"0x{flags:x}", "active_fault": False, "historical_fault": bool(flags & 0xF0000)}


def _sensor_reading(name: str, observation: dict) -> dict:
    mapping = {
        "bmp280": ("temperature_c", "pressure_hpa"),
        "bh1750": ("light_lux",),
        "ads1115": ("gas_adc_raw", "gas_adc_voltage_v"),
        "mq135": ("gas_adc_raw", "gas_adc_voltage_v", "gas_index"),
        "pir": ("motion_recent", "occupancy_state"),
        "sound": ("sound_percentage",),
        "microphone": ("sound_percentage",),
    }
    if name not in mapping:
        raise ValueError(f"unsupported sensor: {name}")
    values = {key: observation[key] for key in mapping[name]}
    quality_keys = {
        "temperature_c", "pressure_hpa", "light_lux", "gas_index",
        "noise_left_dbfs", "noise_right_dbfs", "sound_percentage", "motion_recent",
    }
    return {
        "values": values,
        "quality": {key: observation["quality"][key] for key in quality_keys if key in values},
        "sensor_metadata": observation.get("sensor_metadata", {}),
    }


def _sensor_checks(name: str, result: dict, driver=None) -> list[dict[str, object]]:
    values = result["values"]
    quality = result["quality"]
    if name == "bmp280":
        return [
            {"name": field, "passed": quality.get(field) == "ok", "value": values.get(field), "quality": quality.get(field)}
            for field in ("temperature_c", "pressure_hpa")
        ]
    if name == "bh1750":
        return [{"name": "illuminance", "passed": quality.get("light_lux") == "ok", "value": values.get("light_lux"), "quality": quality.get("light_lux")}]
    if name in {"sound", "microphone"}:
        return [{"name": "sound_relative_index", "passed": quality.get("sound_percentage") == "ok", "value": values.get("sound_percentage"), "unit": "relative_percent_not_dba", "quality": quality.get("sound_percentage")}]
    if name in {"ads1115", "mq135"}:
        acquired = values.get("gas_adc_raw") is not None and values.get("gas_adc_voltage_v") is not None
        checks: list[dict[str, object]] = [{"name": "analog_acquisition", "passed": acquired, "raw": values.get("gas_adc_raw"), "voltage_v": values.get("gas_adc_voltage_v")}]
        if name == "mq135":
            calibrated = quality.get("gas_index") == "ok" and values.get("gas_index") is not None
            checks.append({"name": "relative_index_calibrated", "passed": calibrated, "value": values.get("gas_index"), "quality": quality.get("gas_index"), "note": "Relative index requires a verified divider and baseline/span calibration."})
        return checks
    if name == "pir":
        sensor = getattr(driver, "pir", None) if driver is not None else None
        try:
            active = bool(sensor.is_active) if sensor is not None else None
            error = None
        except Exception as exc:
            active, error = None, type(exc).__name__
        return [{"name": "pir_input", "passed": sensor is not None and error is None, "instantaneous_motion_input": active, "occupancy_state": values.get("occupancy_state"), "note": "Instantaneous inactivity does not mean the room is vacant."}]
    return [{"name": "noise_feature", "passed": values.get("noise_left_dbfs") is not None, "dbfs": values.get("noise_left_dbfs"), "quality": quality.get("noise_left_dbfs"), "note": "Derived PCM level only; raw audio is not stored."}]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cieq")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("diagnose")
    sub.add_parser("test-i2c", help="scan the configured I2C bus without changing hardware")
    sensor = sub.add_parser("test-sensor", help="read one sensor; simulated unless --physical is supplied")
    sensor.add_argument("name", choices=["bmp280", "bh1750", "ads1115", "mq135", "pir", "sound", "microphone"])
    sensor.add_argument("--physical", action="store_true", help="open physical sensors in read-only mode")
    actuator = sub.add_parser("test-actuator", help="supervised output test; never run remotely")
    actuator.add_argument("name", choices=["fan", "light", "window1", "window2", "both-windows", "all"])
    actuator.add_argument("--target", choices=["on", "off", "open", "closed"])
    actuator.add_argument("--unloaded", action="store_true", help="confirm servo horn/linkage is unloaded")
    actuator.add_argument("--confirm-physical", action="store_true", help="require interactive supervised confirmation")
    system_test = sub.add_parser("test-system", help="combined sensor and four-output test; supervised only")
    system_test.add_argument("--confirm-physical", action="store_true")
    sub.add_parser("sample")
    run = sub.add_parser("run", help="run the local shadow collector continuously")
    run.add_argument("--sample-interval", "--interval", type=float, default=5.0)
    run.add_argument("--log-interval", type=float, default=10.0)
    run.add_argument("--control-interval", type=float, default=60.0)
    run.add_argument("--sync-interval", type=float, default=45.0)
    sub.add_parser("sync").add_argument("--once", action="store_true")
    set_mode = sub.add_parser("set-mode")
    set_mode.add_argument("mode", choices=["shadow", "auto", "manual", "safe"])
    args = parser.parse_args(argv)
    store = SQLiteStore(DB_PATH)
    mode = os.environ.get("CIEQ_MODE", "mock")

    if args.command == "status":
        print(json.dumps({"mode": mode, "controller_mode": store.get_sync_state("controller_mode", "shadow"), "source": "simulated" if mode == "mock" else mode, "pending": store.pending_count(), "sqlite": store.integrity_check(), "hardware_opened": False}, indent=2))
        return 0
    if args.command == "diagnose":
        result: dict[str, object] = {"mode": mode, "physical_sensors_enabled": os.environ.get("CIEQ_PHYSICAL_SENSORS") == "1", "physical_outputs_enabled": False, "sqlite": store.integrity_check(), "pending": store.pending_count(), "hardware_opened": False}
        try:
            scan = subprocess.run(["i2cdetect", "-y", str(json.loads(HARDWARE_CONFIG.read_text()).get("i2c_bus", 1))], check=True, capture_output=True, text=True, timeout=5)
            result["i2c"] = {"status": "read_only_scan_completed", "output": scan.stdout.strip()}
        except Exception as exc:
            result["i2c"] = {"status": "not_available", "error": str(exc)}
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "test-i2c":
        try:
            config = json.loads(HARDWARE_CONFIG.read_text(encoding="utf-8"))
            completed = subprocess.run(["i2cdetect", "-y", str(config.get("i2c_bus", 1))], check=True, capture_output=True, text=True, timeout=5)
            expected = {name: int(config[key], 0) for name, key in {
                "bmp280": "bmp280_address", "bh1750": "bh1750_address",
                "ads1115": "ads1115_address",
            }.items()}
            tokens = {int(token, 16) for token in re.findall(r"(?<![0-9a-fA-F])[0-9a-fA-F]{2}(?![0-9a-fA-F])", completed.stdout)}
            found = {name: address in tokens for name, address in expected.items()}
            missing = [name for name, present in found.items() if not present]
            print(json.dumps({"status": "passed" if not missing else "failed", "bus": config.get("i2c_bus", 1), "expected": {name: f"0x{address:02x}" for name, address in expected.items()}, "found": found, "missing": missing, "scan": completed.stdout}, indent=2))
            return 0 if not missing else 1
        except Exception as exc:
            print(json.dumps({"status": "blocked", "error": str(exc)}), file=sys.stderr)
            return 2
    if args.command == "test-sensor":
        driver = None
        try:
            if args.physical:
                driver = _physical_sensors()
                observation = driver.sample()
                state = "physical_read"
                errors = driver.errors
            else:
                observation = FakeSensors().sample()
                state = "simulated"
                errors = {}
            result = _sensor_reading(args.name, observation)
            checks = _sensor_checks(args.name, result, driver if args.physical else None)
            passed = all(check["passed"] for check in checks)
            # MQ-135 analog acquisition can pass while its relative index stays
            # uncalibrated. The output states that limitation explicitly.
            status = state if not args.physical else "passed" if passed else "failed"
            print(json.dumps({"sensor": args.name, "status": status, "checks": checks, "hardware_opened": bool(args.physical), "result": result, "driver_errors": errors}, indent=2))
            return 0 if not args.physical or passed else 1
        except (DriverUnavailable, OSError, ValueError, KeyError) as exc:
            print(json.dumps({"sensor": args.name, "status": "blocked", "hardware_opened": bool(args.physical), "error": str(exc)}), file=sys.stderr)
            return 2
        finally:
            if driver is not None:
                driver.close()
    if args.command == "test-actuator":
        servo_test = args.name in {"window1", "window2", "both-windows", "all"}
        if not args.confirm_physical or (servo_test and not args.unloaded):
            print("BLOCKED: requires --confirm-physical and (for servo paths) --unloaded; no physical output was opened.", file=sys.stderr)
            return 2
        if not sys.stdin.isatty():
            print("BLOCKED: supervised actuator test requires an interactive terminal.", file=sys.stderr)
            return 2
        try:
            power = _power_check()
            if args.target is None and args.name != "all":
                parser.error("test-actuator requires --target on/off for relays or open/closed for windows")
            if args.name in {"fan", "light"} and args.target not in {"on", "off"}:
                parser.error("fan and light targets must be on or off")
            if args.name in {"window1", "window2", "both-windows"} and args.target not in {"open", "closed"}:
                parser.error("window targets must be open or closed")
            expected = f"TEST {args.name.upper()} {(args.target or 'ON_THEN_OFF').upper()}"
            confirmation = input(f"Confirm external power and unloaded servo. Type {expected!r} to move: ").strip()
            if confirmation != expected:
                print("Cancelled; no output was opened.", file=sys.stderr)
                return 2
            config = json.loads(HARDWARE_CONFIG.read_text(encoding="utf-8"))
            driver = RaspberryPiOutputs(config, physical_enable=True, supervised_confirmation="SUPERVISED_HARDWARE_READY")
            try:
                if args.name == "all":
                    if not all(driver.availability):
                        raise DriverUnavailable("combined test requires all four output paths to be commissioned")
                    active = driver.command_action([1, 1, 1, 1])
                    time.sleep(1.0)
                    safe_off = driver.command_action([0, 0, 0, 0], force_safe_off=True)
                    result = {"activation": active, "safe_off": safe_off}
                elif args.name in {"fan", "light"}:
                    index = 0 if args.name == "fan" else 1
                    if not driver.availability[index]:
                        raise DriverUnavailable(f"requested path is not commissioned; availability={driver.availability}")
                    result = driver.command_relay(args.name, args.target)
                elif args.name in {"window1", "window2"}:
                    window = int(args.name[-1])
                    index = window + 1
                    if not driver.availability[index]:
                        raise DriverUnavailable(f"requested path is not commissioned; availability={driver.availability}")
                    result = driver.command_window(window, args.target, force=args.target == "closed")
                else:
                    if not all(driver.availability[2:]):
                        raise DriverUnavailable(f"both servo paths must be commissioned; availability={driver.availability}")
                    result = driver.command_windows(args.target, force=args.target == "closed")
            finally:
                driver.close()
            print(json.dumps({"power": power, "servo_result": result, "hardware_opened": True}, indent=2))
            return 0
        except (DriverUnavailable, OSError, ValueError, KeyError) as exc:
            print(f"BLOCKED: {exc}", file=sys.stderr)
            return 2
    if args.command == "test-system":
        if not args.confirm_physical:
            print("BLOCKED: add --confirm-physical; no physical output was opened.", file=sys.stderr)
            return 2
        if not sys.stdin.isatty():
            print("BLOCKED: combined hardware test requires an interactive supervised terminal.", file=sys.stderr)
            return 2
        try:
            power = _power_check()
            confirmation = input("This will sample sensors, briefly request all four outputs ON, then force them OFF. Type 'RUN FOUR OUTPUT SYSTEM TEST': ").strip()
            if confirmation != "RUN FOUR OUTPUT SYSTEM TEST":
                print("Cancelled; no output was opened.", file=sys.stderr)
                return 2
            sensors = _physical_sensors()
            try:
                observation = sensors.sample()
            finally:
                sensors.close()
            config = json.loads(HARDWARE_CONFIG.read_text(encoding="utf-8"))
            outputs = RaspberryPiOutputs(config, physical_enable=True, supervised_confirmation="SUPERVISED_HARDWARE_READY")
            try:
                if not all(outputs.availability):
                    raise DriverUnavailable(f"combined test requires all four output paths; availability={outputs.availability}")
                active = outputs.command_action([1, 1, 1, 1])
                time.sleep(1.0)
                safe_off = outputs.command_action([0, 0, 0, 0], force_safe_off=True)
            finally:
                outputs.close()
            print(json.dumps({"status": "completed_supervised_test", "power": power, "sensor_observation": observation, "activation": active, "safe_off": safe_off, "hardware_opened": True}, indent=2))
            return 0
        except (DriverUnavailable, OSError, ValueError, KeyError) as exc:
            print(f"BLOCKED: {exc}", file=sys.stderr)
            return 2
    if args.command == "sample":
        sensors = FakeSensors()
        if mode == "physical":
            try:
                sensors = _physical_sensors()
            except (DriverUnavailable, OSError, ValueError) as exc:
                print(f"BLOCKED: {exc}", file=sys.stderr)
                return 2
        try:
            event = EdgeRuntime(store, sensors=sensors).sample_once()
            print(json.dumps({"event_id": event["event_id"], "source": event["source"], "pending": store.pending_count()}))
            return 0
        finally:
            close = getattr(sensors, "close", None)
            if close:
                close()
    if args.command == "run":
        if min(args.sample_interval, args.log_interval, args.control_interval) < 1 or args.sync_interval < 5:
            parser.error("run sample/log/control intervals must be at least 1s and sync at least 5s")
        sensors = FakeSensors()
        if mode == "physical":
            try:
                sensors = _physical_sensors()
            except (DriverUnavailable, OSError, ValueError) as exc:
                print(f"BLOCKED: {exc}", file=sys.stderr)
                return 2
        runtime = EdgeRuntime(store, sensors=sensors)
        command_sync = CommandSync(store)
        started = time.monotonic()
        next_sample = started
        next_log = started
        next_control = started
        next_sync = started + args.sync_interval
        latest_observation = None
        try:
            while True:
                now = time.monotonic()
                if now >= next_sample:
                    latest_observation = sensors.sample()
                    next_sample = now + args.sample_interval
                if latest_observation is not None and now >= next_log:
                    control_due = now >= next_control
                    event = runtime.record_observation(latest_observation, control_due=control_due)
                    print(json.dumps({"event_id": event["event_id"], "source": event["source"], "policy_updated": control_due, "pending": store.pending_count()}), flush=True)
                    next_log = now + args.log_interval
                    if control_due:
                        next_control = now + args.control_interval
                now = time.monotonic()
                if now >= next_sync:
                    print(json.dumps({"sync": sync_once(store), "commands": command_sync.once()}), flush=True)
                    next_sync = now + args.sync_interval
                time.sleep(min(0.25, args.sample_interval))
        except KeyboardInterrupt:
            return 0
        finally:
            close = getattr(sensors, "close", None)
            if close:
                close()
            command_sync.close()
    if args.command == "sync":
        events = sync_once(store)
        command_sync = CommandSync(store)
        try:
            commands = command_sync.once()
        finally:
            command_sync.close()
        print(json.dumps({"events": events, "commands": commands}))
        return 0 if events["status"] in {"ok", "idle"} and commands["status"] in {"ok", "blocked"} else 2
    if args.command == "set-mode":
        if args.mode in {"auto", "manual"}:
            print("BLOCKED: cloud command execution and supervised servo commissioning are not enabled in this runtime.", file=sys.stderr)
            return 2
        store.set_sync_state("controller_mode", args.mode)
        print(json.dumps({"mode": args.mode, "persisted": True}))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
