"""Two counts from the run logs: runs without a word between two calls, and stuck runs without a call twice in a row.

    python -m trace_agent.silent results/1.0.0.jsonl results/1.1.0.jsonl
"""

from __future__ import annotations

import json
import sys
from itertools import pairwise

from .agent import call_key

STUCK = 5


def silent(run: dict) -> bool:
    return not any(m.get("tool_calls") and (m.get("content") or "").strip() for m in run["messages"])


def twice_in_a_row(run: dict) -> bool:
    calls = [call_key(c["function"]["name"], c["function"]["arguments"])
             for m in run["messages"] for c in m.get("tool_calls") or []]
    return any(a == b for a, b in pairwise(calls))


def main() -> None:
    runs = [json.loads(line) for path in sys.argv[1:] for line in open(path)]
    quiet = [r for r in runs if silent(r)]
    stuck = [r for r in runs if r["repeated_calls"] >= STUCK]
    print(f"{len(runs)} runs, {len(quiet)} never wrote between two calls, {sum(not r['problems'] for r in quiet)} of "
          f"those right; {len(stuck)} stuck, {sum(not twice_in_a_row(r) for r in stuck)} without a call twice in a row")


if __name__ == "__main__":
    main()
