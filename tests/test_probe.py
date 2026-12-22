import json

from trace_agent.probe import key, stuck_at, with_note


def history(*works):
    out = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    for w in works:
        call = {"name": "get_work", "arguments": json.dumps({"work_id": w})}
        out.append({"role": "assistant", "content": None, "tool_calls": [{"id": "x", "function": call}]})
        out.append({"role": "tool", "tool_call_id": "x", "content": json.dumps({"id": w})})
    return out


def test_the_cut_is_right_after_the_first_repeat():
    messages = history("a", "b", "b", "a", *"cccccc", "d")
    cut = stuck_at(messages)
    calls = [json.loads(m["tool_calls"][0]["function"]["arguments"])["work_id"]
             for m in messages[:cut] if m["role"] == "assistant"]
    assert calls == ["a", "b", "b", "a", "c", "c"] and messages[cut - 1]["role"] == "tool"
    assert key(messages[cut - 2]) == key(messages[cut])  # the run itself repeated it once more
    assert stuck_at(history(*"abcabcabcabcbb")) is None


def test_the_note_names_the_call_before():
    noted = with_note(history("a", "b", "b"))
    assert "tool call number 2" in json.loads(noted[-1]["content"])["note"]
