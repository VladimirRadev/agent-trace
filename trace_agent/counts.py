"""What can go wrong in a run, counted by code from its spans in Sentry. Definitions fixed before the first batch.

    SENTRY_TOKEN=... SENTRY_ORG=... python -m trace_agent.counts 1.0.0 > counts.jsonl

same      calls with the same tool and arguments as an earlier call of the run
tweaked   a search or a save that differs from the previous one in one value only (another page is not a tweak)
no news   calls with new arguments that return exactly what an earlier call of that tool returned
errors    calls the library refused
silence   the longest time without the start of a tool call, in seconds
stopped   the run ended without saving and without declining
"""

from __future__ import annotations

import itertools
import json
import sys

from .concert import WORKS
from .export import spans

CORRECT, CALLS, SEED = ("tags[eval.correct,boolean]", "tags[agent.tool_calls,number]", "tags[run.seed,number]")
FIELDS = ["trace", "span_id", "span.op", "span.status", "precise.start_ts", "precise.finish_ts", "gen_ai.tool.name",
          "gen_ai.tool.call.arguments", "gen_ai.tool.call.result", "gen_ai.output.messages", "task.id",
          "eval.problems", CORRECT, CALLS, SEED]


def one_change(a: dict, b: dict) -> bool:
    keys = [k for k in a.keys() | b.keys() if a.get(k) != b.get(k)]
    if len(keys) != 1 or keys == ["page"]:
        return False
    x, y = a.get(keys[0]), b.get(keys[0])
    return not (isinstance(x, list) and isinstance(y, list)) or (
        len(x) == len(y) and sum(i != j for i, j in zip(x, y, strict=True)) == 1)


def count(rows: list[dict]) -> dict:
    rows = sorted(rows, key=lambda r: r["precise.start_ts"])
    [agent] = [r for r in rows if r["span.op"] == "gen_ai.invoke_agent"]
    calls = [(r["gen_ai.tool.name"], json.loads(r["gen_ai.tool.call.arguments"] or "{}"),
              r["gen_ai.tool.call.result"], r) for r in rows if r["span.op"] == "gen_ai.execute_tool"]
    if len(calls) != agent[CALLS]:
        raise RuntimeError(f"trace {agent['trace']}: {len(calls)} tool spans, the agent made {agent[CALLS]}")
    same = tweaked = no_news = 0
    seen, results, last = set(), set(), {}
    for name, args, result, _ in calls:
        key = (name, json.dumps(args, sort_keys=True))
        if key in seen:
            same += 1
        else:
            no_news += result is not None and (name, result) in results
            tweaked += name in ("search_works", "save_programme") and name in last and one_change(last[name], args)
        seen.add(key)
        results.add((name, result))
        last[name] = args
    ticks = [agent["precise.start_ts"], *(r["precise.start_ts"] for *_, r in calls), agent["precise.finish_ts"]]
    ok = [(n, a) for n, a, _, r in calls if r["span.status"] != "error"]
    saves = [a for n, a in ok if n == "save_programme"]
    declined = [a for n, a in ok if n == "decline_request"]

    def looked(tool: str, field: str) -> list[str]:
        return sorted({str(a.get(field)) for n, a in ok if n == tool})

    return {
        "trace": agent["trace"], "task": agent["task.id"], "seed": int(agent[SEED]), "right": agent[CORRECT],
        "problems": agent["eval.problems"], "calls": len(calls), "same": same, "tweaked": tweaked, "no_news": no_news,
        "errors": sum(r["span.status"] == "error" for *_, r in calls),
        "silence": round(max(b - a for a, b in itertools.pairwise(ticks)), 1),
        "seconds": round(ticks[-1] - ticks[0], 1), "stopped": not saves and not declined,
        "no_answer": agent["span.status"] == "error",
        # what the agent says it did, next to what the trace says it did
        "says": json.loads(agent["gen_ai.output.messages"] or "[{}]")[0].get("parts", [{}])[0].get("content", ""),
        "did": {"saved": [{**a, "minutes": sum(WORKS[i]["minutes"] for i in a["work_ids"])} for a in saves],
                "declined": declined, "read": looked("get_work", "work_id"),
                "parts": looked("check_parts", "work_id"),
                "last_played": looked("last_played", "work_id"), "composers": looked("get_composer", "name"),
                "hall": looked("check_hall", "date")},
    }


def release(version: str) -> list[dict]:
    runs: dict[str, list[dict]] = {}
    for r in spans(f"release:concert-agent@{version} environment:eval span.op:[gen_ai.invoke_agent,gen_ai.execute_tool]",
                   FIELDS):
        runs.setdefault(r["trace"], []).append(r)
    return [count(rows) for rows in runs.values()]


if __name__ == "__main__":
    for row in release(sys.argv[1]):
        print(json.dumps(row))
