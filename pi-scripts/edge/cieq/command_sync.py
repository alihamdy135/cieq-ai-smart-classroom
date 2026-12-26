"""Bounded device config/command polling with durable, idempotent acknowledgements."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from .drivers.raspberry_pi import DriverUnavailable, RaspberryPiOutputs
from .storage import EventConflict, SQLiteStore
from .sync import sync_once


def _local_manual_armed() -> bool:
    return (
        os.environ.get("CIEQ_LOCAL_MANUAL_ARMED") == "1"
        and os.environ.get("CIEQ_PHYSICAL_OUTPUTS") == "1"
        and os.environ.get("CIEQ_SUPERVISED_CONFIRMATION") == "SUPERVISED_HARDWARE_READY"
    )


def _load_hardware_config() -> dict[str, Any]:
    path = Path(os.environ.get("CIEQ_HARDWARE_CONFIG", "/etc/cieq/hardware.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def _http_json(url: str, token: str, *, method: str = "GET", body: dict[str, Any] | None = None) -> dict[str, Any]:
    encoded = json.dumps(body, separators=(",", ":"), allow_nan=False).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if encoded is not None:
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = str(len(encoded))
    request = Request(url, data=encoded, headers=headers, method=method)
    with urlopen(request, timeout=8) as response:
        parsed = json.loads(response.read(128 * 1024))
    if not isinstance(parsed, dict):
        raise ValueError("device API returned a non-object response")
    return parsed


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _expired(value: Any, now: datetime) -> bool:
    if not isinstance(value, str):
        return True
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return True
    return parsed.tzinfo is None or parsed <= now


class CommandSync:
    """Poll config and device commands; physical motion requires local manual arming."""

    def __init__(
        self,
        store: SQLiteStore,
        *,
        api_base: str | None = None,
        device_token: str | None = None,
        output_factory: Callable[..., Any] = RaspberryPiOutputs,
        sync_events: Callable[[SQLiteStore], dict[str, Any]] = sync_once,
    ):
        self.store = store
        self.base = (api_base or os.environ.get("CIEQ_API_BASE_URL", "")).rstrip("/")
        self.token = device_token or os.environ.get("CIEQ_DEVICE_TOKEN", "")
        self.output_factory = output_factory
        self.sync_events = sync_events
        self.room_id = os.environ.get("CIEQ_ROOM_ID", "room-001")
        self._outputs: Any | None = None

    def once(self) -> dict[str, Any]:
        if not self.base.startswith("https://") and not (self.base.startswith("http://127.0.0.1") or self.base.startswith("http://localhost")):
            return {"status": "blocked", "reason": "device API must use HTTPS", "commands": 0}
        if not self.token:
            return {"status": "blocked", "reason": "CIEQ_DEVICE_TOKEN is not configured", "commands": 0}
        if time.time() < 1_700_000_000:
            return {"status": "blocked", "reason": "system UTC time is not synchronized", "commands": 0}
        try:
            config = self._sync_config()
            for command_id, ack in self.store.pending_command_acks():
                self._post_ack(command_id, ack)
            response = _http_json(self.base + "/v1/device/commands", self.token)
            commands = response.get("commands", [])
            if not isinstance(commands, list):
                raise ValueError("commands response is invalid")
            results = [self._handle(command, config) for command in commands if isinstance(command, dict)]
            return {"status": "ok", "commands": len(results), "results": results, "settings_version": config.get("version", 0)}
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            return {"status": "offline_or_invalid", "error": type(exc).__name__, "commands": 0}

    def _sync_config(self) -> dict[str, Any]:
        version, _ = self.store.get_settings(self.room_id)
        config = _http_json(f"{self.base}/v1/device/config?version={version}", self.token)
        if isinstance(config.get("settings"), dict):
            settings = {key: value for key, value in config["settings"].items() if key in {
                "temperature_c", "temperature_tolerance_c", "light_lux", "light_tolerance_lux",
                "gas_index_max", "noise_dbfs_max", "occupancy_grace_seconds",
                "occupancy_override",
            }}
            self.store.store_settings(self.room_id, int(config.get("version", version)), settings)
        remote_mode = config.get("mode", "shadow")
        if remote_mode not in {"shadow", "manual", "safe"}:
            remote_mode = "shadow"
        if remote_mode == "manual" and not _local_manual_armed():
            remote_mode = "shadow"
        self.store.set_sync_state("controller_mode", remote_mode)
        return config

    def _handle(self, command: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        command_id = command.get("command_id")
        try:
            UUID(command_id)
        except (TypeError, ValueError, AttributeError):
            return {"status": "ignored_invalid_id"}
        try:
            prior = self.store.remember_command(command, self.room_id)
        except (EventConflict, KeyError, TypeError, ValueError):
            return {"command_id": command_id, "status": "local_id_conflict"}
        if prior == "acked":
            return {"command_id": command_id, "status": "already_acked"}
        if prior == "ack_pending":
            return {"command_id": command_id, "status": "ack_retry", "delivered": self._post_ack(command_id, self._stored_ack(command_id))}
        if prior == "applying":
            ack = {"status": "fault", "note": "Pi restarted during a previous actuator operation; output/window state is uncertain and the action was not repeated.", "actual_action": [None, None, None, None], "actual_window_states": ["unknown", "unknown"]}
            self.store.set_command_status(command_id, "ack_pending", ack)
            return {"command_id": command_id, "status": "fault_after_restart", "delivered": self._post_ack(command_id, ack)}
        self.store.set_command_status(command_id, "applying")
        ack = self._execute(command, config)
        self.store.set_command_status(command_id, "ack_pending", ack)
        delivered = self._post_ack(command_id, ack)
        return {"command_id": command_id, "status": ack["status"], "delivered": delivered}

    def _stored_ack(self, command_id: str) -> dict[str, Any]:
        with self.store.connection() as db:
            row = db.execute("SELECT ack_json FROM commands WHERE command_id=?", (command_id,)).fetchone()
        return json.loads(row["ack_json"]) if row and row["ack_json"] else {"status": "fault", "note": "local acknowledgement is missing"}

    def _execute(self, command: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        if _expired(command.get("expires_at"), _now()):
            return {"status": "expired", "note": "command expired before edge processing"}
        kind = command.get("type")
        if kind == "sync_now":
            result = self.sync_events(self.store)
            status = "applied" if result.get("status") in {"ok", "idle"} else "rejected"
            return {"status": status, "note": f"outbox sync result: {result.get('status', 'unknown')}"}
        if kind == "set_mode":
            requested = command.get("mode")
            if requested == "auto":
                return {"status": "rejected", "actual_mode": self._mode(), "note": "automatic mode stays locked until approved policy and supervised commissioning"}
            if requested not in {"shadow", "manual", "safe"}:
                return {"status": "rejected", "actual_mode": self._mode(), "note": "unsupported mode"}
            if requested == "manual" and not _local_manual_armed():
                return {"status": "rejected", "actual_mode": self._mode(), "note": "manual mode is not locally armed after supervised commissioning"}
            self.store.set_sync_state("controller_mode", requested)
            return {"status": "applied", "actual_mode": requested, "note": "mode recorded locally"}
        if kind != "manual_action":
            return {"status": "rejected", "note": "unsupported command type"}
        action = command.get("action")
        if not isinstance(action, list) or len(action) != 4 or any(value not in (0, 1) for value in action):
            return {"status": "rejected", "note": "invalid action vector"}
        if self._mode() != "manual" or not _local_manual_armed():
            return {"status": "rejected", "note": "four-output requests require locally armed supervised manual mode"}
        try:
            if self._outputs is None:
                hardware = _load_hardware_config()
                self._outputs = self.output_factory(
                    hardware,
                    physical_enable=True,
                    supervised_confirmation=os.environ.get("CIEQ_SUPERVISED_CONFIRMATION", ""),
                )
            outputs = self._outputs
        except (DriverUnavailable, OSError, ValueError, KeyError) as exc:
            return {"status": "rejected", "note": f"actuator safety gate: {exc}", "actual_action": [None, None, None, None], "actual_window_states": ["unknown", "unknown"]}
        try:
            result = outputs.command_action(action)
        except Exception as exc:
            self.close()
            return {"status": "fault", "note": f"actuator command stopped: {type(exc).__name__}; physical load/window state may be unknown", "actual_action": [None, None, None, None], "actual_window_states": ["unknown", "unknown"]}
        status = "applied" if not result.get("blocked_actions") else "rejected" if result.get("actual_action") == [None, None, None, None] else "fault"
        blocked = result.get("blocked_actions", [])
        self.store.set_sync_state("actual_action", json.dumps(result.get("actual_action", [None, None, None, None])))
        if not blocked:
            self.store.set_sync_state(
                "manual_action",
                json.dumps({"action": list(action), "expires_at": command["expires_at"]}),
            )
        previous_requested_raw = self.store.get_sync_state("requested_action")
        try:
            previous_requested = json.loads(previous_requested_raw) if previous_requested_raw else [None, None, None, None]
        except (TypeError, ValueError):
            previous_requested = [None, None, None, None]
        blocked_names = {item.get("actuator") for item in blocked if isinstance(item, dict)}
        accepted_requested = list(previous_requested)
        changed = {}
        for index, name in enumerate(("fan", "light", "window1", "window2")):
            if name not in blocked_names:
                accepted_requested[index] = action[index]
                if previous_requested[index] != action[index]:
                    changed[str(index)] = time.time()
        self.store.set_sync_state("requested_action", json.dumps(accepted_requested))
        previous_changes_raw = self.store.get_sync_state("actuator_last_change")
        try:
            previous_changes = json.loads(previous_changes_raw) if previous_changes_raw else {}
        except (TypeError, ValueError):
            previous_changes = {}
        previous_changes.update(changed)
        self.store.set_sync_state("actuator_last_change", json.dumps(previous_changes))
        note = "GPIO relay command state is acknowledged; fan/light load operation has no feedback. Servo positions remain unknown."
        if blocked:
            note += " Blocked: " + ", ".join(str(item.get("actuator")) for item in blocked if isinstance(item, dict))
        return {
            "status": status,
            "actual_action": result.get("actual_action", [None, None, None, None]),
            "actual_window_states": ["unknown", "unknown"],
            "servo_commanded_angles_deg": result.get("servo_commanded_angles_deg", [None, None]),
            "blocked_actions": blocked,
            "actuator_availability": result.get("availability"),
            "relay_feedback": result.get("relay_feedback"),
            "note": note,
        }

    def _mode(self) -> str:
        return self.store.get_sync_state("controller_mode", "shadow") or "shadow"

    def close(self) -> None:
        if self._outputs is not None:
            try:
                self._outputs.close()
            finally:
                self._outputs = None

    def _post_ack(self, command_id: str, ack: dict[str, Any]) -> bool:
        try:
            _http_json(self.base + f"/v1/device/commands/{command_id}/ack", self.token, method="POST", body=ack)
            self.store.set_command_status(command_id, "acked", ack)
            return True
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return False

