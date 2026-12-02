"""Claude client running a manual tool-use loop over the agent's ToolRegistry.

A manual loop (not the beta tool runner) is used so every tool call goes through the same
registry, trace and error handling as offline mode. Any API failure raises LLMError and the
agent falls back to its deterministic logic, so a demo never dies on a network problem.
"""

from __future__ import annotations

import logging
from typing import Any

import anthropic

from taas_pipeline.config import Settings
from taas_pipeline.tools.registry import ToolRegistry

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None, max_retries=3, timeout=300)

    def run_tool_loop(self, system: str, prompt: str, registry: ToolRegistry, max_turns: int = 16,
                      stop_after_tool: str | None = None) -> str:
        """Let Claude call the registry's tools until it finishes. Returns the final text.

        stop_after_tool: end the loop as soon as this tool has been called successfully
        (used for a "submit" tool that carries the agent's structured answer).
        """
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        final_text = ""
        for turn in range(max_turns):
            try:
                response = self.client.beta.messages.create(
                    model=self.settings.taas_model,
                    max_tokens=16000,
                    system=system,
                    tools=registry.api_tools(),
                    messages=messages,
                    output_config={"effort": self.settings.taas_effort},
                    # If the model declines a request, the server retries on a fallback model.
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
            except anthropic.AuthenticationError as exc:
                raise LLMError(f"Authentication failed - check ANTHROPIC_API_KEY ({exc.status_code})") from exc
            except anthropic.RateLimitError as exc:
                raise LLMError("Rate limited by the Claude API after retries") from exc
            except anthropic.APIStatusError as exc:
                raise LLMError(f"Claude API error {exc.status_code}: {exc.message}") from exc
            except anthropic.APIConnectionError as exc:
                raise LLMError(f"Could not reach the Claude API: {exc}") from exc
            except TypeError as exc:  # SDK older than the request parameters used here
                raise LLMError(f"Installed anthropic SDK is too old ({exc}); run: pip install -U anthropic") from exc

            if response.stop_reason == "refusal":
                category = response.stop_details.category if response.stop_details else None
                raise LLMError(f"Model declined the request (category={category})")

            messages.append({"role": "assistant", "content": response.content})
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            if text:
                final_text = text
                registry.session.log(registry.agent_name, "llm says", text=text[:500], turn=turn)

            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                return final_text

            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                output = registry.call(block.name, dict(block.input or {}))
                is_error = isinstance(output, dict) and "error" in output
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": ToolRegistry.as_text(output)[:20000],
                    "is_error": is_error,
                })
            messages.append({"role": "user", "content": results})
            if stop_after_tool and stop_after_tool in registry.last_results and not (
                isinstance(registry.last_results[stop_after_tool], dict)
                and "error" in registry.last_results[stop_after_tool]
            ):
                return final_text
        log.warning("Tool loop hit max_turns=%s", max_turns)
        return final_text
