"""Bounded HTTPS outbox sync with durable acknowledgement handling."""
from __future__ import annotations

import json
import os
import random
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .storage import SQLiteStore

MAX_EVENTS = 100
MAX_BODY_BYTES = 512 * 1024


def retry_delay(attempt: int, rng: random.Random | None = None) -> float:
    source = rng or random
    base = min(300.0, 2.0 ** min(max(attempt, 0), 8))
    return base * source.uniform(0.8, 1.2)


def sync_once(store: SQLiteStore, api_base: str | None = None, device_key: str | None = None) -> dict[str, Any]:
    base = (api_base or os.environ.get("CIEQ_API_BASE_URL", "")).rstrip("/")
    secret = device_key or os.environ.get("CIEQ_DEVICE_TOKEN", "")
    if not base.startswith("https://") and not (base.startswith("http://127.0.0.1") or base.startswith("http://localhost")):
        return {"status": "blocked", "reason": "CIEQ_API_BASE_URL must use HTTPS except for localhost tests", "pending": store.pending_count()}
    if not secret:
        return {"status": "blocked", "reason": "CIEQ_DEVICE_TOKEN is not configured", "pending": store.pending_count()}
    events = store.pending(MAX_EVENTS)
    if not events:
        pending = store.pending_count()
        return {"status": "backoff" if pending else "idle", "accepted": 0, "duplicates": 0, "rejected": 0, "pending": pending}
    body = json.dumps({"events": events}, separators=(",", ":"), allow_nan=False).encode()
    while len(body) > MAX_BODY_BYTES and len(events) > 1:
        events.pop()
        body = json.dumps({"events": events}, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > MAX_BODY_BYTES:
        store.record_attempt([events[0]["event_id"]], "event exceeds maximum batch body size", quarantine=True)
        return {"status": "quarantined", "accepted": 0, "duplicates": 0, "rejected": 1, "pending": store.pending_count()}
    request = Request(base + "/v1/device/events/batch", data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {secret}",
        "Accept": "application/json", "Content-Length": str(len(body)),
    })
    event_ids = [event["event_id"] for event in events]
    try:
        with urlopen(request, timeout=8) as response:
            parsed = json.loads(response.read(MAX_BODY_BYTES + 1))
    except HTTPError as exc:
        store.record_attempt(event_ids, f"HTTP {exc.code}", quarantine=exc.code in {400, 401, 403, 413, 422})
        return {"status": "http_error", "code": exc.code, "pending": store.pending_count()}
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        store.record_attempt(event_ids, type(exc).__name__)
        return {"status": "offline", "pending": store.pending_count()}
    if not isinstance(parsed, dict):
        store.record_attempt(event_ids, "invalid ACK body", quarantine=True)
        return {"status": "invalid_ack", "pending": store.pending_count()}
    accepted = parsed.get("accepted_ids", [])
    duplicates = parsed.get("duplicate_ids", [])
    rejected = parsed.get("rejected", [])
    if not all(isinstance(items, list) for items in (accepted, duplicates, rejected)):
        store.record_attempt(event_ids, "invalid ACK fields", quarantine=True)
        return {"status": "invalid_ack", "pending": store.pending_count()}
    known = set(event_ids)
    accepted = [item for item in accepted if isinstance(item, str) and item in known]
    duplicates = [item for item in duplicates if isinstance(item, str) and item in known]
    rejected_ids: list[str] = []
    quarantine_ids: list[str] = []
    for item in rejected:
        if not isinstance(item, dict) or item.get("event_id") not in known:
            continue
        rejected_ids.append(item["event_id"])
        if item.get("retryable") is False:
            quarantine_ids.append(item["event_id"])
    acknowledged = accepted + duplicates
    store.acknowledge(accepted, duplicates)
    store.record_attempt(rejected_ids, "server rejected event")
    store.record_attempt(quarantine_ids, "server rejected event permanently", quarantine=True)
    unanswered = known - set(acknowledged) - set(rejected_ids)
    store.record_attempt(list(unanswered), "event omitted from server ACK")
    return {"status": "ok", "accepted": len(accepted), "duplicates": len(duplicates), "rejected": len(rejected_ids), "pending": store.pending_count()}
