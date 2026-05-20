from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_trace(state: dict[str, Any], event: str, payload: dict[str, Any] | None = None) -> None:
    state.setdefault("trace", []).append(
        {
            "ts": now_iso(),
            "event": event,
            "payload": payload or {},
        }
    )


def compact_payload(value: Any, max_len: int = 2000) -> Any:
    text = repr(value)
    if len(text) <= max_len:
        return value
    return text[:max_len] + "...<truncated>"

