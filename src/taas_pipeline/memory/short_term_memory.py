"""Short-term (session) memory: everything that happens inside one pipeline run.

Holds the tool-call trace, the agent-to-agent handoffs and scratch values. It is saved to
data/sessions/run_<id>_trace.json at the end of the run and shown in the UI "Trace" tab.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _short(value: Any, limit: int = 600) -> Any:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + f"... (+{len(text) - limit} chars)"


class SessionMemory:
    def __init__(self, run_id: int, on_event: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.run_id = run_id
        self.started_at = _now()
        self.events: list[dict[str, Any]] = []
        self.handoffs: list[dict[str, Any]] = []
        self.scratch: dict[str, Any] = {}
        self._on_event = on_event

    def _emit(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        if self._on_event:
            with contextlib.suppress(Exception):  # a UI callback must never break the pipeline
                self._on_event(event)

    def log(self, agent: str, message: str, **data: Any) -> None:
        self._emit({"ts": _now(), "type": "log", "agent": agent, "message": message, **data})

    def tool_call(self, agent: str, tool: str, args: dict[str, Any], result: Any, ok: bool, ms: float) -> None:
        self._emit({
            "ts": _now(), "type": "tool_call", "agent": agent, "tool": tool,
            "args": _short(args, 300), "result": _short(result), "ok": ok, "ms": round(ms, 1),
        })

    def handoff(self, from_agent: str, to_agent: str, payload: dict[str, Any]) -> None:
        entry = {"ts": _now(), "type": "handoff", "from": from_agent, "to": to_agent, "payload": payload}
        self.handoffs.append(entry)
        self._emit({**entry, "payload": _short(payload, 800)})

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "events": self.events,
            "handoffs": self.handoffs,
        }

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, default=str), encoding="utf-8")
        return path
