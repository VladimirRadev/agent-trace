"""Sentry setup plus the span shapes Sentry Agent Tracing reads (invoke_agent, chat, execute_tool).

Spec: https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/
"""

from __future__ import annotations

import json
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.httpx2 import Httpx2Integration
from sentry_sdk.integrations.openai import OpenAIIntegration
from sentry_sdk.integrations.stdlib import StdlibIntegration


def init(dsn: str | None, *, release: str | None = None, environment: str = "dev", transport: Any = None) -> None:
    sentry_sdk.init(
        dsn=dsn,
        release=release,
        environment=environment,
        server_name="trace-agent",  # not the laptop's host name
        traces_sample_rate=1.0,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        # The auto integration labels every endpoint "openai" and leaves out the agent name,
        # so chat spans are written by hand in agent.py for OpenRouter and local servers.
        # The stdlib one records helper processes of the openai package, with local paths; the httpx2 one doubles every chat span.
        disabled_integrations=[OpenAIIntegration(), StdlibIntegration(), Httpx2Integration()],
        transport=transport,
    )


def _arguments(raw: str | None) -> Any:
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return raw  # keep what the model sent; a broken call is exactly what the trace should show


def to_parts(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """OpenAI chat messages -> (system instructions, Sentry {role, parts} messages)."""
    system: list[str] = []
    out: list[dict] = []
    tool_names: dict[str, str] = {}
    for m in messages:
        role = m["role"]
        if role == "system":
            system.append(m["content"])
            continue
        parts: list[dict] = []
        if role == "tool":
            cid = m.get("tool_call_id")
            parts.append({"type": "tool_call_response", "id": cid, "name": tool_names.get(cid, ""),
                          "content": m.get("content") or ""})
        else:
            if m.get("reasoning"):
                parts.append({"type": "reasoning", "content": m["reasoning"]})
            if m.get("content"):
                parts.append({"type": "text", "content": m["content"]})
            for c in m.get("tool_calls") or []:
                tool_names[c["id"]] = c["function"]["name"]
                parts.append({"type": "tool_call", "id": c["id"], "name": c["function"]["name"],
                              "arguments": _arguments(c["function"].get("arguments"))})
        out.append({"role": role, "parts": parts})
    return ("\n\n".join(system) or None), out
