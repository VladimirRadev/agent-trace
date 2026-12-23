"""A plain tool-calling loop over any OpenAI-compatible endpoint, traced span by span for Sentry."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import sentry_sdk
import sentry_sdk.ai

from .telemetry import to_parts


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {"type": "function",
                "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


@dataclass
class RunResult:
    answer: str | None
    stop: str  # "answer" or "max_steps"
    steps: int
    tool_calls: int
    tool_errors: int
    input_tokens: int
    output_tokens: int
    repeated_calls: int
    messages: list[dict] = field(repr=False)


EMPTY = "Your last message was empty. Go on with a tool call, or give your final answer."

REPEAT = ("You already made this exact call: it was your tool call number {}, and the answer has not changed. Making "
          "it again cannot tell you more. Work with what you know, make a different call, or finish.")


def call_key(name: str, raw_arguments: str) -> str:
    """Same tool, same arguments, whatever the key order or spacing."""
    try:
        return f"{name} {json.dumps(json.loads(raw_arguments or '{}'), sort_keys=True)}"
    except json.JSONDecodeError:
        return f"{name} {raw_arguments}"


class Agent:
    def __init__(self, *, name: str, client: Any, model: str, provider: str, system: str,
                 tools: list[Tool], max_steps: int = 8, temperature: float = 0.0, extra_body: dict | None = None,
                 seed: int | None = None, seed_per_step: bool = False, tell_repeats: bool = False,
                 keep_thoughts: bool = False):
        self.name, self.client, self.model, self.provider = name, client, model, provider
        self.system, self.max_steps, self.temperature = system, max_steps, temperature
        self.extra_body, self.tell_repeats = extra_body, tell_repeats
        self.seed, self.seed_per_step = seed, seed_per_step
        self.keep_thoughts = keep_thoughts
        self.tools = {t.name: t for t in tools}
        self._tool_defs = json.dumps([{"name": t.name, "description": t.description} for t in tools])
        self._usage = [0, 0]
        self._tool_stats = [0, 0]
        self._seen: dict[str, int] = {}
        self.empty_messages = 0

    def _base(self, op: str) -> dict:
        return {"sentry.op": f"gen_ai.{op}", "gen_ai.operation.name": op,
                "gen_ai.agent.name": self.name, "gen_ai.provider.name": self.provider}

    def run(self, task: str, *, conversation_id: str | None = None, attributes: dict | None = None,
            grade: Callable[[], dict] | None = None) -> RunResult:
        """`grade` runs inside the agent span after the last step; what it returns becomes span attributes."""
        self._usage, self._tool_stats, self._seen = [0, 0], [0, 0], {}
        self.empty_messages = 0
        messages: list[dict] = [{"role": "system", "content": self.system}, {"role": "user", "content": task}]
        with sentry_sdk.isolation_scope():
            if conversation_id:
                sentry_sdk.ai.set_conversation_id(conversation_id)
            _, user_parts = to_parts(messages[1:])
            attrs = self._base("invoke_agent") | {
                "gen_ai.request.model": self.model,
                "gen_ai.system_instructions": self.system,
                "gen_ai.input.messages": json.dumps(user_parts),
                "gen_ai.tool.definitions": self._tool_defs,
            } | (attributes or {})
            with sentry_sdk.start_span(name=f"invoke_agent {self.name}", attributes=attrs) as span:
                answer, stop, step = None, "max_steps", 0
                for step in range(1, self.max_steps + 1):
                    msg = self._chat(messages, step)
                    messages.append(msg)
                    if not msg.get("tool_calls"):
                        if (msg.get("content") or "").strip():
                            answer, stop = msg["content"], "answer"
                            break
                        self.empty_messages += 1
                        messages.append({"role": "user", "content": EMPTY})
                        continue
                    for call in msg["tool_calls"]:
                        messages.append({"role": "tool", "tool_call_id": call["id"], "content": self._execute(call)})
                if stop == "max_steps":
                    span.status = "error"
                    span.set_attribute("error.type", "max_steps")
                span.set_attribute("agent.steps", step)
                span.set_attribute("agent.empty_messages", self.empty_messages)
                span.set_attribute("agent.tool_calls", self._tool_stats[0])
                span.set_attribute("agent.repeated_calls", self._repeated())
                for key, value in (grade() if grade else {}).items():
                    span.set_attribute(key, value)
                span.set_attribute("gen_ai.output.messages", json.dumps(
                    [{"role": "assistant", "parts": [{"type": "text", "content": answer or ""}]}]))
        return RunResult(answer, stop, step, self._tool_stats[0], self._tool_stats[1],
                         self._usage[0], self._usage[1], self._repeated(), messages)

    def _repeated(self) -> int:
        return self._tool_stats[0] - len(self._seen)

    def _seed(self, step: int) -> dict:
        # The server restarts its random numbers from the seed on every request: one seed for a whole run means that
        # every step draws the same numbers. Seed and step together stay repeatable and still differ from step to step.
        if self.seed is None:
            return {}
        return {"seed": self.seed * 1000 + step if self.seed_per_step else self.seed}

    def _chat(self, messages: list[dict], step: int) -> dict:
        system, parts = to_parts(messages)
        seed = self._seed(step)
        attrs = self._base("chat") | {
            "gen_ai.request.model": self.model,
            "gen_ai.request.temperature": self.temperature,
            "gen_ai.input.messages": json.dumps(parts),
            "gen_ai.tool.definitions": self._tool_defs,
        } | {f"gen_ai.request.{k}": v for k, v in seed.items()}
        if system:
            attrs["gen_ai.system_instructions"] = system
        with sentry_sdk.start_span(name=f"chat {self.model}", attributes=attrs) as span:
            try:
                resp = self.client.chat.completions.create(
                    model=self.model, messages=messages, temperature=self.temperature,
                    tools=[t.schema() for t in self.tools.values()] or None, extra_body=self.extra_body, **seed)
            except Exception as exc:
                span.status = "error"
                span.set_attribute("error.type", type(exc).__name__)
                raise
            choice = resp.choices[0]
            msg: dict = {"role": "assistant", "content": choice.message.content}
            if choice.message.tool_calls:
                msg["tool_calls"] = [{"id": c.id, "type": "function",
                                      "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                     for c in choice.message.tool_calls]
            extra = choice.message.model_extra or {}
            reasoning = extra.get("reasoning") or extra.get("reasoning_content")
            thoughts = {"reasoning": reasoning} if reasoning else {}
            _, out = to_parts([msg | thoughts])
            span.set_attribute("gen_ai.response.model", resp.model or self.model)
            if resp.id:
                span.set_attribute("gen_ai.response.id", resp.id)
            span.set_attribute("gen_ai.response.finish_reasons", json.dumps([choice.finish_reason]))
            span.set_attribute("gen_ai.output.messages", json.dumps(out))
            if resp.usage:
                tin, tout = resp.usage.prompt_tokens or 0, resp.usage.completion_tokens or 0
                span.set_attribute("gen_ai.usage.input_tokens", tin)
                span.set_attribute("gen_ai.usage.output_tokens", tout)
                span.set_attribute("gen_ai.usage.total_tokens", tin + tout)
                self._usage[0] += tin
                self._usage[1] += tout
        # Without its thoughts the model starts every step with the facts, but not with what it made of them.
        # Trimmed, because the chat template puts its own line breaks around them.
        return msg | {"reasoning": reasoning.strip()} if self.keep_thoughts and (reasoning or "").strip() else msg

    def _execute(self, call: dict) -> str:
        name, raw = call["function"]["name"], call["function"].get("arguments") or "{}"
        tool = self.tools.get(name)
        attrs = self._base("execute_tool") | {"gen_ai.tool.name": name, "gen_ai.tool.call.arguments": raw}
        if tool:
            attrs["gen_ai.tool.description"] = tool.description
        self._tool_stats[0] += 1
        first = self._seen.setdefault(call_key(name, raw), self._tool_stats[0])
        with sentry_sdk.start_span(name=f"execute_tool {name}", attributes=attrs) as span:
            try:
                if tool is None:
                    raise LookupError(f"unknown tool {name!r}")
                result = tool.fn(**json.loads(raw))
                if self.tell_repeats and first < self._tool_stats[0]:
                    result = {"note": REPEAT.format(first), "answer": result}
                text = result if isinstance(result, str) else json.dumps(result)
                span.set_attribute("gen_ai.tool.call.result", text)
                return text
            except Exception as exc:  # noqa: BLE001 - the model sees the error and may recover; the span keeps it visible
                self._tool_stats[1] += 1
                span.status = "error"
                span.set_attribute("error.type", type(exc).__name__)
                span.set_attribute("sentry.status.message", str(exc)[:500])
                return json.dumps({"error": f"{type(exc).__name__}: {exc}"})
