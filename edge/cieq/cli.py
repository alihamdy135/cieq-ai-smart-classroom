"""`cieq` local diagnostics and explicit physical-action gate."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

from .daemon import EdgeRuntime
from .drivers.raspberry_pi import DriverUnavailable, RaspberryPiSensors
from .drivers.fake import FakeSensors
from .storage import SQLiteStore
from .sync import sync_once

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.environ.get("CIEQ_DB_PATH", str(ROOT / ".local/cieq.sqlite3")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cieq")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("diagnose")
    sensor = sub.add_parser("test-sensor")
    sensor.add_argument("name", choices=["bmp280", "dht11", "bh1750", "ads1115", "mq135", "pir", "i2s-left", "i2s-stereo", "oled"])
    actuator = sub.add_parser("test-actuator")
    actuator.add_argument("name", choices=["limits", "window1", "window2", "relay", "fan", "light", "buzzer1", "buzzer2", "buzzer3", "buzzer4"])
    actuator.add_argument("--confirm-physical", action="store_true")
    sub.add_parser("sample")
    run = sub.add_parser("run", help="run the local shadow collector continuously")
    run.add_argument("--sample-interval", "--interval", type=float, default=5.0, help="seconds between sensor acquisitions")
    run.add_argument("--log-interval", type=float, default=10.0, help="seconds between durable telemetry events")
    run.add_argument("--control-interval", type=float, default=60.0, help="seconds between policy proposal updates")
    run.add_argument("--sync-interval", type=float, default=45.0, help="seconds between bounded HTTPS sync attempts")
    sub.add_parser("sync").add_argument("--once", action="store_true")
    set_mode = sub.add_parser("set-mode")
    set_mode.add_argument("mode", choices=["shadow", "auto", "manual", "safe"])
    args = parser.parse_args(argv)
    store = SQLiteStore(DB_PATH)
    mode = os.environ.get("CIEQ_MODE", "mock")
    if args.command == "status":
        print(json.dumps({"mode": mode, "source": "simulated" if mode == "mock" else "physical_unverified", "pending": store.pending_count(), "sqlite": store.integrity_check(), "hardware_opened": False}, indent=2))
        return 0
    if args.command == "diagnose":
        print(json.dumps({"status": "mock_ready", "mode": mode, "physical_hardware": "not_connected_or_not_verified", "outputs_enabled": False, "sqlite": store.integrity_check(), "pending": store.pending_count()}, indent=2))
        return 0
    if args.command == "test-sensor":
        observation = FakeSensors().sample()
        values = {
            "bmp280": {"temperature_c": observation["temperature_c"], "pressure_hpa": observation["pressure_hpa"]},
            "dht11": {"temperature_c": observation["temperature_c"], "humidity_pct": observation["humidity_pct"]},
            "bh1750": {"light_lux": observation["light_lux"]},
            "ads1115": {"gas_adc_voltage_v": observation["gas_adc_voltage_v"]},
            "mq135": {"gas_index": observation["gas_index"], "quality": observation["quality"]["gas_index"]},
            "pir": {"motion_recent": observation["motion_recent"], "occupancy_state": observation["occupancy_state"]},
            "i2s-left": {"noise_left_dbfs": observation["noise_left_dbfs"]},
            "i2s-stereo": {"noise_left_dbfs": observation["noise_left_dbfs"], "noise_right_dbfs": observation["noise_right_dbfs"]},
            "oled": {"available": False, "reason": "display driver is not commissioned"},
        }
        print(json.dumps({"sensor": args.name, "status": "simulated", "reading": values[args.name], "hardware_opened": False}, indent=2))
        return 0
    if args.command == "test-actuator":
        if not args.confirm_physical:
            print("BLOCKED: actuator test requires --confirm-physical and supervised commissioning.", file=sys.stderr)
            return 2
        if os.environ.get("CIEQ_PHYSICAL_OUTPUTS") != "1":
            print("BLOCKED: CIEQ_PHYSICAL_OUTPUTS is not 1; no physical output was opened.", file=sys.stderr)
            return 2
        print("BLOCKED: real actuator backend is not commissioned in this worktree; no output was changed.", file=sys.stderr)
        return 2
    if args.command == "sample":
        event = EdgeRuntime(store).sample_once()
        print(json.dumps({"event_id": event["event_id"], "source": event["source"], "pending": store.pending_count()}))
        return 0
    if args.command == "run":
        if min(args.sample_interval, args.log_interval, args.control_interval) < 1 or args.sync_interval < 5:
            parser.error("run sample/log/control intervals must be at least 1s and sync at least 5s")
        sensors = FakeSensors()
        if mode == "physical":
            if os.environ.get("CIEQ_PHYSICAL_SENSORS") != "1":
                print("BLOCKED: set CIEQ_PHYSICAL_SENSORS=1 only after read-only sensor wiring is checked.", file=sys.stderr)
                return 2
            try:
                config = os.environ.get("CIEQ_HARDWARE_CONFIG", "/etc/cieq/hardware.json")
                sensors = RaspberryPiSensors(config, physical_enable=True)
            except (DriverUnavailable, OSError, ValueError) as exc:
                print(f"BLOCKED: physical sensor startup failed: {exc}", file=sys.stderr)
                return 2
        runtime = EdgeRuntime(store, sensors=sensors)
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
                    print(json.dumps({"sync": sync_once(store)}), flush=True)
                    next_sync = now + args.sync_interval
                time.sleep(min(0.25, args.sample_interval))
        except KeyboardInterrupt:
            return 0
        finally:
            close = getattr(sensors, "close", None)
            if close:
                close()
    if args.command == "sync":
        result = sync_once(store)
        print(json.dumps(result))
        return 0 if result["status"] in {"ok", "idle"} else 2
    if args.command == "set-mode":
        if args.mode == "auto":
            print("BLOCKED: auto mode needs a deployable approved policy and supervised physical commissioning.", file=sys.stderr)
            return 2
        with store.transaction() as db:
            db.execute("INSERT INTO settings(room_id,version,payload_json,updated_at) VALUES(?,?,?,datetime('now')) ON CONFLICT(room_id) DO UPDATE SET version=settings.version+1,payload_json=excluded.payload_json,updated_at=excluded.updated_at", (os.environ.get("CIEQ_ROOM_ID", "sim-room-001"), 1, json.dumps({"mode": args.mode})))
        print(json.dumps({"mode": args.mode, "persisted": True}))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
