"""Why does a run get stuck? Go back to the moment of its first immediate repeat and ask the model again.

    python -m trace_agent.probe --base-url http://127.0.0.1:18480/v1 --runs runs/v1.jsonl --out runs/probe.jsonl

Everything stays as it was in the run (messages, tools, temperature); only the seed changes. For every stuck run the
file gets how many of the next answers repeat the call once more: with the seed of the run, with 20 other seeds, at
temperature 0, and with 20 other seeds after the note of release 1.0.1.
"""

from __future__ import annotations

import argparse
import json
from itertools import pairwise
from pathlib import Path

import openai

from .agent import REPEAT, call_key
from .concert import Library
from .evaluate import MODEL

IN_A_ROW = 5
SEEDS = range(1001, 1021)


def key(message: dict) -> str | None:
    calls = message.get("tool_calls") or []
    return call_key(calls[0]["function"]["name"], calls[0]["function"]["arguments"]) if len(calls) == 1 else None


def stuck_at(messages: list[dict]) -> int | None:
    """Index just after the answer to the first repeat of a call that was then made at least IN_A_ROW times in a row."""
    said = [(i, key(m)) for i, m in enumerate(messages) if m["role"] == "assistant"]
    streak = 1
    for (_, a), (_, b) in pairwise(said):
        streak = streak + 1 if a and a == b else 1
        if streak == IN_A_ROW:
            start = next(n for n, (_, k) in enumerate(said) if k == b and all(
                k2 == b for _, k2 in said[n:n + IN_A_ROW]) and len(said[n:]) >= IN_A_ROW)
            return said[start + 1][0] + 2
    return None


def with_note(messages: list[dict]) -> list[dict]:
    last, first = messages[-1], sum(m["role"] == "tool" for m in messages) - 1
    note = {"note": REPEAT.format(first), "answer": json.loads(last["content"])}
    return [*messages[:-1], last | {"content": json.dumps(note)}]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    client = openai.OpenAI(api_key="none", base_url=a.base_url, max_retries=0, timeout=120)
    tools = [t.schema() for t in Library().tools()]

    def again(messages: list[dict], call: str, seed: int, temperature: float = 0.6) -> bool:
        r = client.chat.completions.create(
            model=MODEL, messages=messages, tools=tools, temperature=temperature, seed=seed,
            extra_body={"max_tokens": 4000, "chat_template_kwargs": {"enable_thinking": False}})
        return key(r.choices[0].message.model_dump()) == call

    done = {json.loads(line)["trace_id"] for line in a.out.open()} if a.out.exists() else set()
    for run in map(json.loads, a.runs.open()):
        cut = stuck_at(run.get("messages") or [])
        if cut is None or run["trace_id"] in done:
            continue
        before, call = run["messages"][:cut], key(run["messages"][cut - 2])
        row = {"task": run["task"], "seed": run["seed"], "trace_id": run["trace_id"], "call": call,
               "same_seed": sum(again(before, call, run["seed"]) for _ in range(3)), "of_same": 3,
               "other_seeds": sum(again(before, call, s) for s in SEEDS), "of_other": len(SEEDS),
               "temperature_0": again(before, call, 1, 0.0),
               "with_note_same_seed": again(with_note(before), call, run["seed"]),
               "with_note": sum(again(with_note(before), call, s) for s in SEEDS)}
        with a.out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(row, flush=True)


if __name__ == "__main__":
    main()
