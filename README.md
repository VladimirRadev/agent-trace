# Play the trace

Runs of an AI agent, read back from [Sentry](https://sentry.io) and played as music. A new tool call plays the next note of a tune. The same call
again plays the same note again. An entry for the DEV Sentry Agent Tracing Challenge.

![The stuck run on the page, drawn on a staff](docs/page.png)

- **Listen:** open `web/index.html` in a browser. No build, no server, nothing is sent anywhere.
- **The rules of the sound:** [docs/sound-rules.md](docs/sound-rules.md), written before the first run. The code is `web/score.js`.
- **The agent:** `trace_agent/agent.py`, a plain tool-calling loop with hand-written Sentry spans. It plans concert programmes with the eight tools in
  `concert.py`; `grader.py` decides right or wrong. The library lists real works with rounded playing times; loans, past concerts and the hall calendar
  are invented.
- **What each release changes:** `RELEASES` in `trace_agent/evaluate.py`. All of them run from the newest code.

## Run it

You need [uv](https://docs.astral.sh/uv/), a Sentry project, and an OpenAI-compatible server with a model that can call tools.

```bash
uv sync
uv run pytest -q && node --test web/score.test.js
shasum -a 256 -c docs/frozen.sha256        # tasks, grader and score as they were before the batches

export SENTRY_DSN=...
uv run python -m trace_agent.evaluate --base-url http://127.0.0.1:8080/v1 --model my-model --version 1.3.0 --out runs/1.3.0.jsonl

export SENTRY_TOKEN=... SENTRY_ORG=... SENTRY_HOST=https://sentry.io   # a token that may only read
uv run python -m trace_agent.report --seed 1 1.0.0 1.3.0                 # right answers, stuck runs, time, tokens per release
uv run python -m trace_agent.export --out web/traces.js TRACE_ID ...     # the page then plays these runs
```

The runs behind the post are in `results/`, one line per run with its whole message history. `python -m trace_agent.silent results/1.0.0.jsonl ...`
counts what comes from these logs and not from Sentry: runs that never wrote a word between two calls, and stuck runs that repeat a whole group.

`trace_agent/counts.py` lists for every run what it repeated and what it says it did, and `trace_agent/probe.py` goes back to the moment a run got
stuck and asks the model again with other seeds.

## Licence

Code: MIT. The font Old Standard TT: SIL Open Font License, see `web/fonts/OFL.txt`. The melody is from Edvard Grieg's "Morning Mood" (1875), public domain.
