"""Tool registry shared by both agents.

Every tool call, whether made by the LLM or by an agent's own deterministic logic, goes through
ToolRegistry.call(). That gives one trace format (short-term memory) and one error policy:
a failing tool returns {"error": ...} instead of crashing the run.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from taas_pipeline.memory.short_term_memory import SessionMemory

log = logging.getLogger(__name__)


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    func: Callable[..., Any]

    def to_api(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


def schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "required": required or [],
        "additionalProperties": False,
    }


class ToolRegistry:
    def __init__(self, tools: list[Tool], session: SessionMemory, agent_name: str) -> None:
        self.tools = {t.name: t for t in tools}
        self.session = session
        self.agent_name = agent_name
        self.last_results: dict[str, Any] = {}
        self.first_event = len(session.events)  # where this registry's calls start in the session trace

    def api_tools(self) -> list[dict[str, Any]]:
        return [t.to_api() for t in self.tools.values()]

    def call(self, name: str, args: dict[str, Any] | None = None) -> Any:
        args = args or {}
        tool = self.tools.get(name)
        start = time.perf_counter()
        if tool is None:
            result: Any = {"error": f"Unknown tool '{name}'. Available: {sorted(self.tools)}"}
            ok = False
        else:
            try:
                result = tool.func(**args)
                ok = not (isinstance(result, dict) and "error" in result)
            except Exception as exc:  # tools must not crash the agent loop
                log.exception("Tool %s failed", name)
                result, ok = {"error": f"{type(exc).__name__}: {exc}"}, False
        self.last_results[name] = result
        self.session.tool_call(self.agent_name, name, args, result, ok, (time.perf_counter() - start) * 1000)
        return result

    @staticmethod
    def as_text(result: Any) -> str:
        return result if isinstance(result, str) else json.dumps(result, default=str)
