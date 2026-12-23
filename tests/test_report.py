from trace_agent.report import CALLS, CORRECT, REPEATED, summary


def agent(trace, correct, repeated, seconds, status="ok"):
    return {"trace": trace, CORRECT: correct, REPEATED: repeated, CALLS: 10, "span.status": status,
            "precise.start_ts": 0.0, "precise.finish_ts": seconds}


def test_summary_counts_runs_repeats_and_tokens():
    chats = [{"trace": t, "gen_ai.usage.input_tokens": i, "gen_ai.usage.output_tokens": 10}
             for t, i in (("a", 90), ("a", 190), ("b", 690))]
    s = summary([agent("a", True, 0, 10), agent("b", False, 7, 30, "error"), agent("c", True, 1, 20)], chats)
    assert (s["runs"], s["right"], s["no answer"], s["repeated calls"], s["runs with 5+ repeats"]) == (3, 2, 1, 8, 1)
    assert (s["median s"], s["slowest s"], s["tokens per run"], s["tokens per right answer"]) == (20, 30, 333, 500)
