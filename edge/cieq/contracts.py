"""Strict dependency-free validation for the shared CIEQ wire contract."""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Any
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
FEATURES = tuple(json.loads((ROOT / "contracts/v1/policy-features.json").read_text()))
ACTION_ORDER = ("fan", "light", "window1", "window2")
QUALITY = {"ok", "stale", "missing", "out_of_range", "uncalibrated", "error"}
OBSERVATION_FIELDS = (
    "temperature_c", "humidity_pct", "pressure_hpa", "light_lux", "gas_index",
    "noise_left_dbfs", "noise_right_dbfs", "motion_recent", "occupancy_state", "quality",
)
QUALITY_FIELDS = (
    "temperature_c", "humidity_pct", "pressure_hpa", "light_lux", "gas_index",
    "noise_left_dbfs", "noise_right_dbfs", "motion_recent",
)


class ContractError(ValueError):
    """Raised when an event, observation, action or policy manifest is invalid."""


def _finite_number(value: Any, field: str, nullable: bool = True) -> None:
    if value is None and nullable:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ContractError(f"{field} must be a finite number" + (" or null" if nullable else ""))


def _utc_timestamp(value: Any, field: str) -> None:
    if not isinstance(value, str):
        raise ContractError(f"{field} must be a UTC ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError(f"{field} must include a UTC offset")
    if parsed.utcoffset().total_seconds() != 0:
        raise ContractError(f"{field} must use UTC")


def validate_action(action: Any, *, allow_unknown: bool = False) -> list[int | None]:
    if not isinstance(action, (list, tuple)) or len(action) != 4:
        raise ContractError("action must have 4 entries in [fan, light, window1, window2] order")
    result: list[int | None] = []
    for index, value in enumerate(action):
        if value is None and allow_unknown:
            result.append(None)
        elif isinstance(value, bool) or value not in (0, 1):
            raise ContractError(f"{ACTION_ORDER[index]} must be 0 or 1" + (" or null" if allow_unknown else ""))
        else:
            result.append(int(value))
    return result


def encode_dqn_action(action: Any) -> int:
    """Use the SYSTEM_SPEC mapping; fan is the least significant bit."""
    values = validate_action(action)
    return values[0] + (2 * values[1]) + (4 * values[2]) + (8 * values[3])  # type: ignore[operator]


def decode_dqn_action(index: int) -> list[int]:
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index <= 15:
        raise ContractError("DQN action index must be an integer from 0 through 15")
    return [(index >> shift) & 1 for shift in (0, 1, 2, 3)]


def validate_observation(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractError("observation must be an object")
    required = set(OBSERVATION_FIELDS)
    if set(value) - required - {"gas_adc_raw", "gas_adc_voltage_v", "gas_module_voltage_v", "sound_percentage", "sensor_metadata"}:
        raise ContractError("observation contains unknown fields")
    missing = required - set(value)
    if missing:
        raise ContractError(f"observation is missing fields: {', '.join(sorted(missing))}")
    for field in ("temperature_c", "humidity_pct", "pressure_hpa", "light_lux", "gas_index", "noise_left_dbfs", "noise_right_dbfs", "gas_adc_voltage_v", "gas_module_voltage_v", "gas_adc_raw", "sound_percentage"):
        if field in value:
            _finite_number(value[field], field)
    if value.get("sound_percentage") is not None and not 0.0 <= float(value["sound_percentage"]) <= 100.0:
        raise ContractError("sound_percentage must be a relative index in 0..100")
    if value["gas_index"] is not None and not 0.0 <= float(value["gas_index"]) <= 100.0:
        raise ContractError("gas_index must be the MQ-135 API relative index in 0..100, not ppm or a normalized 0..1 value")
    if value.get("gas_adc_raw") is not None and (not isinstance(value["gas_adc_raw"], int) or not 0 <= value["gas_adc_raw"] <= 65535):
        raise ContractError("gas_adc_raw must be an integer from 0 to 65535 or null")
    motion = value["motion_recent"]
    if motion is not None and not isinstance(motion, bool):
        raise ContractError("motion_recent must be boolean or null")
    if value["occupancy_state"] not in {"occupied_recent_motion", "no_recent_motion", "unknown"}:
        raise ContractError("occupancy_state is invalid")
    quality = value["quality"]
    if not isinstance(quality, dict) or not set(QUALITY_FIELDS).issubset(quality) or set(quality) - set(QUALITY_FIELDS) - {"sound_percentage"}:
        raise ContractError("quality must contain the canonical sensor fields and optional sound_percentage")
    for field, status in quality.items():
        if status not in QUALITY:
            raise ContractError(f"quality.{field} is invalid")
    metadata = value.get("sensor_metadata", {})
    if not isinstance(metadata, dict):
        raise ContractError("sensor_metadata must be an object")
    for sensor, item in metadata.items():
        if not isinstance(item, dict) or set(item) != {"sampled_at", "age_ms", "calibration_version", "source"}:
            raise ContractError(f"sensor_metadata.{sensor} has an invalid shape")
        _utc_timestamp(item["sampled_at"], f"sensor_metadata.{sensor}.sampled_at")
        if isinstance(item["age_ms"], bool) or not isinstance(item["age_ms"], int) or item["age_ms"] < 0:
            raise ContractError(f"sensor_metadata.{sensor}.age_ms must be a nonnegative integer")
    return value


def validate_manifest(value: Any, *, allow_mock: bool = True) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractError("policy manifest must be an object")
    if not isinstance(value.get("model_version"), str) or not value["model_version"]:
        raise ContractError("policy manifest needs model_version")
    if value.get("observation_order") != list(FEATURES):
        raise ContractError("policy feature order/shape does not match the frozen 41-feature contract")
    if value.get("action_order") != list(ACTION_ORDER):
        raise ContractError("policy action order must be [fan, light, window1, window2]")
    if value.get("deployable") is not True and not allow_mock:
        raise ContractError("non-deployable mock policy is not accepted in physical mode")
    digest = value.get("artifact_sha256", value.get("sha256"))
    if value.get("deployable") is True and (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in digest)
    ):
        raise ContractError("deployable policy must include a hexadecimal artifact SHA-256 checksum")
    if value.get("deployable") is True and value.get("observation_schema_version") != "1.1.0":
        raise ContractError("deployable full-control policies must declare corrected observation schema 1.1.0")
    return value


def validate_event(event: Any) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ContractError("event must be an object")
    keys = {"schema_version", "device_id", "room_id", "event_id", "event_type", "observed_at", "clock_synced", "source", "session_id", "payload"}
    if set(event) != keys:
        raise ContractError("event envelope fields do not match contract v1")
    if event["schema_version"] != "1.0":
        raise ContractError("unsupported event schema_version")
    for key in ("device_id", "room_id"):
        if not isinstance(event[key], str) or not event[key] or len(event[key]) > 64:
            raise ContractError(f"{key} must be a nonempty string of at most 64 characters")
    for key in ("event_id", "session_id"):
        try:
            UUID(event[key])
        except (TypeError, ValueError, AttributeError) as exc:
            raise ContractError(f"{key} must be a UUID") from exc
    if event["event_type"] not in {"telemetry", "decision", "health", "command_ack", "notification"}:
        raise ContractError("event_type is invalid")
    _utc_timestamp(event["observed_at"], "observed_at")
    if not isinstance(event["clock_synced"], bool):
        raise ContractError("clock_synced must be boolean")
    if event["source"] not in {"physical", "simulated", "replay"}:
        raise ContractError("source is invalid")
    if not isinstance(event["payload"], dict) or not event["payload"]:
        raise ContractError("payload must be a nonempty object")
    if event["event_type"] == "telemetry":
        p = event["payload"]
        if "observation" not in p:
            raise ContractError("telemetry payload requires observation")
        validate_observation(p["observation"])
        if p.get("score_pct") is not None:
            _finite_number(p["score_pct"], "score_pct", nullable=False)
            if not 0 <= p["score_pct"] <= 100:
                raise ContractError("score_pct must be from 0 to 100")
        coverage = p.get("score_coverage_pct")
        _finite_number(coverage, "score_coverage_pct", nullable=False)
        if not 0 <= coverage <= 100:
            raise ContractError("score_coverage_pct must be from 0 to 100")
        if "actual_action" in p:
            validate_action(p["actual_action"], allow_unknown=True)
    if event["event_type"] == "notification":
        p = event["payload"]
        if p.get("notification_id") != event["event_id"]:
            raise ContractError("notification_id must equal event_id for replay-safe delivery")
        if p.get("code") not in {"high_temperature", "poor_air_quality", "excessive_noise", "sensor_failure", "safety_blocked"}:
            raise ContractError("notification code is invalid")
        if p.get("status") not in {"active", "resolved"}:
            raise ContractError("notification status is invalid")
        if p.get("severity") not in {"info", "warning", "critical"}:
            raise ContractError("notification severity is invalid")
        if not isinstance(p.get("message"), str) or not p["message"] or len(p["message"]) > 240:
            raise ContractError("notification message must contain 1 to 240 characters")
        try:
            UUID(p.get("source_event_id"))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ContractError("notification source_event_id must be a UUID") from exc
        if not isinstance(p.get("details", {}), dict):
            raise ContractError("notification details must be an object")
    return event
