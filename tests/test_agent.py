import json
import subprocess

import pytest
from conftest import FakeClient, completion

from trace_agent.agent import Agent, Tool
from trace_agent.telemetry import to_parts

ADD = Tool("add", "Add two integers", {"type": "object", "properties": {"a": {"type": "integer"},
                                                                       "b": {"type": "integer"}}},
           lambda a, b: {"sum": a + b})


def make(client, **kw):
    return Agent(name="Test Agent", client=client, model="test-model", provider="openrouter",
                 system="be brief", tools=[ADD], **kw)


def by_op(spans, op):
    return [s for s in spans if s["attrs"].get("sentry.op") == op]


def test_tool_then_answer_builds_the_span_tree(spans):
    client = FakeClient(completion(tool_calls=[("add", '{"a": 2, "b": 3}')], tokens=(20, 7)),
                        completion("5", tokens=(30, 2)))
    r = make(client).run("2+3?", conversation_id="conv_1")

    assert (r.answer, r.stop, r.steps, r.tool_calls, r.tool_errors) == ("5", "answer", 2, 1, 0)
    assert (r.input_tokens, r.output_tokens) == (50, 9)
    assert r.messages[3] == {"role": "tool", "tool_call_id": "call_0", "content": '{"sum": 5}'}

    got = spans()
    [agent] = by_op(got, "gen_ai.invoke_agent")
    chats, tools = by_op(got, "gen_ai.chat"), by_op(got, "gen_ai.execute_tool")
    assert agent["is_segment"] and agent["name"] == "invoke_agent Test Agent"
    assert [c["parent_span_id"] for c in chats + tools] == [agent["span_id"]] * 3
    assert [c["attrs"]["gen_ai.usage.input_tokens"] for c in chats] == [20, 30]
    assert all(s["attrs"]["gen_ai.agent.name"] == "Test Agent" for s in chats + tools)
    assert all(s["attrs"]["gen_ai.provider.name"] == "openrouter" for s in chats)
    assert chats[0]["attrs"]["gen_ai.system_instructions"] == "be brief"
    assert tools[0]["attrs"]["gen_ai.tool.call.result"] == '{"sum": 5}'
    assert tools[0]["status"] == "ok"
    assert all(s["attrs"].get("gen_ai.conversation.id") == "conv_1" for s in chats + tools + [agent])
    out = json.loads(chats[0]["attrs"]["gen_ai.output.messages"])
    assert out[0]["parts"][0] == {"type": "tool_call", "id": "call_0", "name": "add", "arguments": {"a": 2, "b": 3}}


def test_tool_failures_are_error_spans_and_reach_the_model(spans):
    client = FakeClient(completion(tool_calls=[("add", '{"a": 1}'), ("nope", "{}"), ("add", "{bad json")]),
                        completion("sorry"))
    r = make(client).run("x")
    assert (r.tool_calls, r.tool_errors) == (3, 3)
    tools = by_op(spans(), "gen_ai.execute_tool")
    assert [t["status"] for t in tools] == ["error"] * 3
    assert [t["attrs"]["error.type"] for t in tools] == ["TypeError", "LookupError", "JSONDecodeError"]
    fed_back = [m["content"] for m in client.requests[1]["messages"] if m["role"] == "tool"]
    assert all(json.loads(c)["error"] for c in fed_back)


def test_step_budget_marks_the_agent_span_failed(spans):
    client = FakeClient(*[completion(tool_calls=[("add", '{"a": 1, "b": 1}')]) for _ in range(3)])
    r = make(client, max_steps=3).run("loop")
    assert (r.answer, r.stop, r.steps) == (None, "max_steps", 3)
    [agent] = by_op(spans(), "gen_ai.invoke_agent")
    assert agent["status"] == "error" and agent["attrs"]["error.type"] == "max_steps"


def test_model_error_marks_chat_span_and_propagates(spans):
    client = FakeClient(RuntimeError("429 rate limited"))
    with pytest.raises(RuntimeError):
        make(client).run("x")
    [chat] = by_op(spans(), "gen_ai.chat")
    assert chat["status"] == "error" and chat["attrs"]["error.type"] == "RuntimeError"


def test_reasoning_goes_to_its_own_part(spans):
    client = FakeClient(completion("thinking aloud", tool_calls=[("add", '{"a": 6, "b": 7}')], reasoning="6+7"),
                        completion("13"))
    make(client).run("q")
    chat = by_op(spans(), "gen_ai.chat")[0]
    parts = json.loads(chat["attrs"]["gen_ai.output.messages"])[0]["parts"]
    assert [p["type"] for p in parts] == ["reasoning", "text", "tool_call"]
    assert parts[0]["content"] == "6+7"
    sent_back = client.requests[1]["messages"][2]
    assert sent_back["role"] == "assistant" and "reasoning" not in sent_back


def test_to_parts_names_tool_responses_and_keeps_bad_arguments_raw():
    system, parts = to_parts([
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "c1", "function": {"name": "t", "arguments": "{oops"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "r"},
    ])
    assert system == "s"
    assert parts[1]["parts"] == [{"type": "tool_call", "id": "c1", "name": "t", "arguments": "{oops"}]
    assert parts[2]["parts"] == [{"type": "tool_call_response", "id": "c1", "name": "t", "content": "r"}]


def test_repeats_and_the_grade_land_on_the_agent_span(spans):
    same = [("add", '{"a": 1, "b": 2}'), ("add", '{"b":2,"a":1}'), ("add", '{"a": 9, "b": 2}')]
    client = FakeClient(completion(tool_calls=same), completion("done"))
    r = make(client).run("x", attributes={"task.id": "T01"}, grade=lambda: {"eval.correct": False})
    assert r.repeated_calls == 1
    [agent] = by_op(spans(), "gen_ai.invoke_agent")
    a = agent["attrs"]
    assert (a["agent.repeated_calls"], a["agent.tool_calls"], a["eval.correct"], a["task.id"]) == (1, 3, False, "T01")


def test_only_agent_spans_are_sent(spans):
    make(FakeClient(completion(tool_calls=[("sh", "{}")]), completion("x"))).run("x", grade=lambda: subprocess.run(
        ["true"], check=True) and {})
    assert {s["attrs"]["sentry.op"].split(".")[0] for s in spans()} == {"gen_ai"}


def test_an_empty_message_is_not_an_answer(spans):
    client = FakeClient(completion(None, finish="length"), completion("5"))
    r = make(client).run("2+3?")
    assert (r.answer, r.stop, r.steps) == ("5", "answer", 2)
    assert "empty" in client.requests[1]["messages"][3]["content"]
    [agent] = by_op(spans(), "gen_ai.invoke_agent")
    assert agent["attrs"]["agent.empty_messages"] == 1

    r = make(FakeClient(completion(""), completion(" ")), max_steps=2).run("x")
    assert (r.answer, r.stop) == (None, "max_steps")


def test_a_repeat_is_told_so_only_when_the_release_does_that(spans):
    def answers(**kw):
        same = completion(tool_calls=[("add", '{"a": 1, "b": 2}')])
        client = FakeClient(same, same, completion("3"))
        make(client, **kw).run("1+2?")
        return [m["content"] for m in client.requests[0]["messages"] if m["role"] == "tool"]

    assert answers() == ['{"sum": 3}'] * 2
    first, second = answers(tell_repeats=True)
    assert first == '{"sum": 3}'
    assert json.loads(second)["answer"] == {"sum": 3} and "tool call number 1" in json.loads(second)["note"]


def test_seed_is_the_same_or_its_own_at_every_step(spans):
    def seeds(**kw):
        client = FakeClient(completion(tool_calls=[("add", '{"a": 1, "b": 2}')]), completion("3"))
        make(client, seed=2, **kw).run("1+2?")
        return [r["seed"] for r in client.requests]

    assert (seeds(), seeds(seed_per_step=True)) == ([2, 2], [2001, 2002])
    assert [s["attrs"]["gen_ai.request.seed"] for s in by_op(spans(), "gen_ai.chat")] == [2, 2, 2001, 2002]


def test_thoughts_stay_in_the_history_only_when_the_release_does_that(spans):
    def sent_back(**kw):
        call = [("add", '{"a": 6, "b": 7}')]
        client = FakeClient(completion(None, tool_calls=call, reasoning="\n6+7\n"), completion("13"))
        make(client, **kw).run("q")
        return client.requests[1]["messages"][2].get("reasoning")

    assert (sent_back(), sent_back(keep_thoughts=True)) == (None, "6+7")
