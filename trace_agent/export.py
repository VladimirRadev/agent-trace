"""Read finished runs back from Sentry's API and write the few fields the page needs.

    SENTRY_TOKEN=... SENTRY_ORG=... python -m trace_agent.export --out web/traces.js ID ...
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

FIELDS = ["span_id", "parent_span", "span.op", "precise.start_ts", "precise.finish_ts", "span.status", "release",
          "gen_ai.tool.name", "gen_ai.tool.call.arguments", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
          "task.id", "eval.problems", *(TYPED := {
              # Without a type Sentry reads an attribute as text: a number or a true/false then comes back as null.
              "run.seed": "tags[run.seed,number]", "eval.correct": "tags[eval.correct,boolean]",
              "agent.tool_calls": "tags[agent.tool_calls,number]",
              "agent.steps": "tags[agent.steps,number]"}).values()]
PER_PAGE = 100


def api(path: str, **query: object) -> dict:
    host = os.environ.get("SENTRY_HOST", "https://de.sentry.io")
    url = f"{host}/api/0/organizations/{os.environ['SENTRY_ORG']}/{path}?" + urllib.parse.urlencode(query, doseq=True)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ['SENTRY_TOKEN']}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def spans(query: str, fields: list[str] = FIELDS, period: str = "14d") -> list[dict]:
    rows: list[dict] = []
    while True:
        page = api("events/", dataset="spans", field=fields, query=query, statsPeriod=period, per_page=PER_PAGE,
                   sort="precise.start_ts", sampling="HIGHEST_ACCURACY", cursor=f"0:{len(rows)}:0")["data"]
        rows += page
        if len(page) < PER_PAGE:
            return rows


def trace(trace_id: str) -> dict:
    rows = spans(f"trace:{trace_id} span.op:gen_ai.*")
    [agent] = [r for r in rows if r["span.op"] == "gen_ai.invoke_agent"]
    # Spans arrive over about a minute; a half-arrived trace would play as a shorter tune.
    for op, name in (("execute_tool", "agent.tool_calls"), ("chat", "agent.steps")):
        found, expected = sum(r["span.op"] == f"gen_ai.{op}" for r in rows), agent[TYPED[name]]
        if found != expected:
            raise RuntimeError(f"trace {trace_id}: {found} {op} spans, the agent made {expected}")
    return {
        "trace_id": trace_id, "release": agent["release"],
        "task": agent["task.id"],
        "seed": int(agent[TYPED["run.seed"]]), "correct": agent[TYPED["eval.correct"]],
        "problems": agent["eval.problems"] or "",
        "spans": [{"op": r["span.op"].removeprefix("gen_ai."), "start": r["precise.start_ts"],
                   "end": r["precise.finish_ts"], "status": r["span.status"]}
                  | ({"tool": r["gen_ai.tool.name"], "args": r["gen_ai.tool.call.arguments"]}
                     if r["span.op"] == "gen_ai.execute_tool" else {})
                  | ({"input_tokens": r["gen_ai.usage.input_tokens"], "output_tokens": r["gen_ai.usage.output_tokens"]}
                     if r["span.op"] == "gen_ai.chat" else {}) for r in rows],
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("trace_ids", nargs="+")
    a = p.parse_args()
    a.out.write_text("window.TRACES = " + json.dumps([trace(t) for t in a.trace_ids], indent=0) + "\n")
    print(f"{len(a.trace_ids)} traces -> {a.out}")


if __name__ == "__main__":
    main()
