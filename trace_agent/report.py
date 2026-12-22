"""One line per release, counted from the spans in Sentry: right answers, repeated calls, time, tokens.

    SENTRY_TOKEN=... SENTRY_ORG=... python -m trace_agent.report 1.0.0 1.1.0
"""

from __future__ import annotations

import statistics
import sys
from collections import Counter

from .export import spans

CORRECT, REPEATED, CALLS = ("tags[eval.correct,boolean]", "tags[agent.repeated_calls,number]",
                            "tags[agent.tool_calls,number]")


def summary(agents: list[dict], chats: list[dict]) -> dict:
    tokens: Counter[str] = Counter()
    for c in chats:
        tokens[c["trace"]] += (c["gen_ai.usage.input_tokens"] or 0) + (c["gen_ai.usage.output_tokens"] or 0)
    seconds = sorted(a["precise.finish_ts"] - a["precise.start_ts"] for a in agents)
    right = [a for a in agents if a[CORRECT]]
    return {
        "runs": len(agents), "right": len(right),
        "no answer": sum(a["span.status"] == "error" for a in agents),
        "tool calls": int(sum(a[CALLS] or 0 for a in agents)),
        "repeated calls": int(sum(a[REPEATED] or 0 for a in agents)),
        "runs with 5+ repeats": sum((a[REPEATED] or 0) >= 5 for a in agents),
        "median s": round(statistics.median(seconds), 1), "slowest s": round(seconds[-1], 1),
        "tokens per run": round(sum(tokens[a["trace"]] for a in agents) / len(agents)),
        "tokens per right answer": round(sum(tokens[a["trace"]] for a in agents) / len(right)) if right else None,
    }


def release(version: str, extra: str = "") -> dict:
    base = f"release:concert-agent@{version} environment:eval {extra}"
    agents = spans(base + " span.op:gen_ai.invoke_agent",
                   ["trace", "span.status", "precise.start_ts", "precise.finish_ts", "task.id", "eval.problems",
                    CORRECT, REPEATED, CALLS])
    chats = spans(base + " span.op:gen_ai.chat",
                  ["trace", "span_id", "precise.start_ts", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens"])
    return summary(agents, chats)


def main() -> None:
    for version in sys.argv[1:]:
        print(version, release(version))


if __name__ == "__main__":
    main()
