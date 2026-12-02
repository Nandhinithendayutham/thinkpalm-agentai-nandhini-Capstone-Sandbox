"""Shared plumbing for agents."""

from __future__ import annotations

import logging

from taas_pipeline.config import Settings
from taas_pipeline.llm import LLMClient
from taas_pipeline.memory import LongTermMemory, SessionMemory
from taas_pipeline.tools.registry import Tool, ToolRegistry


class BaseAgent:
    name = "BaseAgent"

    def __init__(self, settings: Settings, session: SessionMemory, memory: LongTermMemory,
                 llm: LLMClient | None = None) -> None:
        self.settings = settings
        self.session = session
        self.memory = memory
        self.llm = llm
        self.log = logging.getLogger(self.name)

    @property
    def mode(self) -> str:
        return "llm" if self.llm else "offline"

    def registry(self, tools: list[Tool]) -> ToolRegistry:
        return ToolRegistry(tools, self.session, self.name)

    def note(self, message: str, **data) -> None:
        self.log.info(message)
        self.session.log(self.name, message, **data)
