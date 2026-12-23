"""Run the agent over the task set against a local OpenAI-compatible server, one Sentry trace per run.

    python -m trace_agent.evaluate --base-url http://127.0.0.1:18480/v1 --version 1.0.0 --out runs/v1.jsonl --minutes 20
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import openai
import sentry_sdk
import sentry_sdk.traces

from . import telemetry
from .agent import Agent
from .concert import HOLDOUT, SYSTEM, TASKS, Library
from .grader import grade

MODEL = "gemma-4-26B-A4B-it-qat-4bit"  # the name on the spans; the local server has one model loaded
MAX_STEPS = 40
# What each release does differently. Older releases stay runnable from the newest code.
RELEASES = {
    "1.0.0": {},  # one seed for all steps of a run
    "1.0.1": {"tell_repeats": True},  # the cheap remedy: only tell the agent that it repeats itself
    "1.1.0": {"seed_per_step": True},  # every step gets its own random numbers
    # 1.2.0 was a pilot, stopped in its first run: it doubled the blank lines around the thoughts
    "1.2.1": {"seed_per_step": True, "think": True},  # it may think, but the loop drops its thoughts after each step
    "1.3.0": {"seed_per_step": True, "think": True, "keep_thoughts": True},  # its thoughts stay in the history
}


def run_one(client: openai.OpenAI, task: dict, seed: int, version: str, model: str = MODEL,
            temperature: float = 0.6) -> dict:
    library, does = Library(), dict(RELEASES.get(version, {}))
    think = does.pop("think", False)
    agent = Agent(name="Concert Planner", client=client, model=model, provider="mlx-local", system=SYSTEM,
                  tools=library.tools(), max_steps=MAX_STEPS, temperature=temperature,
                  seed=seed, **does,
                  extra_body={"max_tokens": 4000, "chat_template_kwargs": {"enable_thinking": think}})
    row = {"task": task["id"], "seed": seed, "version": version, "model": model, "problems": None}

    def score() -> dict:
        row["problems"] = grade(task, library)
        row["trace_id"] = sentry_sdk.get_current_span().trace_id
        return {"eval.correct": not row["problems"], "eval.problems": "; ".join(row["problems"])}

    sentry_sdk.traces.new_trace()  # without this every run of the process lands in one trace
    start = time.time()
    try:
        r = agent.run(task["ask"], conversation_id=f"{task['id']}-s{seed}-v{version}", grade=score,
                      attributes={"task.id": task["id"], "run.seed": seed})
        row |= {"answer": r.answer, "stop": r.stop, "steps": r.steps, "tool_calls": r.tool_calls,
                "tool_errors": r.tool_errors, "repeated_calls": r.repeated_calls,
                "empty_messages": agent.empty_messages, "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens, "messages": r.messages}
    except openai.OpenAIError as exc:  # the server failed, not the agent; reported apart, never graded
        row["error"] = repr(exc)[:300]
    row |= {"seconds": round(time.time() - start, 1), "started": round(start, 1), "saved": library.saved,
            "declined": library.declined}
    sentry_sdk.flush(10)
    return row


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True)
    p.add_argument("--version", required=True, choices=RELEASES)
    p.add_argument("--model", default=MODEL)
    p.add_argument("--holdout", action="store_true", help="run the holdout tasks instead of the 24")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--minutes", type=float, default=20, help="start no new run after this many minutes")
    a = p.parse_args()
    telemetry.init(os.environ.get("SENTRY_DSN"), release=f"concert-agent@{a.version}", environment="eval")
    client = openai.OpenAI(api_key="none", base_url=a.base_url, max_retries=0, timeout=300)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["task"], r["seed"]) for r in map(json.loads, a.out.open())} if a.out.exists() else set()
    t0 = time.time()
    for seed in range(1, a.seeds + 1):
        for task in (HOLDOUT if a.holdout else TASKS).values():
            if (task["id"], seed) in done:
                continue
            if time.time() - t0 > a.minutes * 60:
                print("time used, stopping cleanly")
                return
            row = run_one(client, task, seed, a.version, a.model)
            with a.out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            verdict = "ok" if row["problems"] == [] else row.get("error") or row["problems"]
            print(row["task"], seed, verdict, row.get("stop"), row.get("steps"), "steps", row.get("tool_calls"),
                  "calls", row.get("repeated_calls"), "repeated", row["seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
