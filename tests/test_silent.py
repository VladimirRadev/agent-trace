from trace_agent.silent import silent, twice_in_a_row


def run(*steps):
    return {"messages": [{"role": "assistant", "content": text, "tool_calls": [
        {"function": {"name": "get_work", "arguments": f'{{"work_id": "{w}"}}'}}]} for text, w in steps]}


def test_silent_and_repeats_in_a_row():
    assert silent(run((None, "a"), (" ", "b"))) and not silent(run((None, "a"), ("12 so far", "b")))
    assert twice_in_a_row(run((None, "a"), (None, "a")))
    assert not twice_in_a_row(run((None, "a"), (None, "b"), (None, "a")))
