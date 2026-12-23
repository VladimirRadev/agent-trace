import pytest

from trace_agent import export


def row(op, **extra):
    return dict.fromkeys(export.FIELDS) | {"span.op": f"gen_ai.{op}", "precise.start_ts": 1.0, "precise.finish_ts": 2.0,
                                           "span.status": "ok"} | extra


def test_trace_keeps_only_what_the_page_needs(monkeypatch):
    agent = row("invoke_agent", release="a@1", **{"task.id": "T01", "tags[run.seed,number]": 2.0,
                                                  "tags[eval.correct,boolean]": True,
                                                  "tags[agent.tool_calls,number]": 1.0,
                                                  "tags[agent.steps,number]": 0.0})
    tool = row("execute_tool", **{"gen_ai.tool.name": "get_work", "gen_ai.tool.call.arguments": "{}"})
    monkeypatch.setattr(export, "api", lambda path, **q: {"data": [agent, tool]})
    t = export.trace("abc")
    assert (t["correct"], t["seed"], t["problems"]) == (True, 2, "")
    assert t["spans"][1] == {"op": "execute_tool", "start": 1.0, "end": 2.0, "status": "ok", "tool": "get_work",
                             "args": "{}"}


def test_a_run_without_a_grade_is_not_called_wrong(monkeypatch):
    monkeypatch.setattr(export, "api", lambda path, **q: {
        "data": [row("invoke_agent", **{"tags[agent.tool_calls,number]": 0.0,
                                                        "tags[agent.steps,number]": 0.0})]})
    with pytest.raises(TypeError):
        export.trace("abc")


def test_a_half_arrived_trace_is_refused(monkeypatch):
    agent = row("invoke_agent", **{"tags[agent.tool_calls,number]": 3.0})
    monkeypatch.setattr(export, "api", lambda path, **q: {"data": [agent, row("execute_tool")]})
    with pytest.raises(RuntimeError, match="1 execute_tool spans, the agent made 3"):
        export.trace("abc")


def test_long_traces_are_read_page_by_page(monkeypatch):
    rows = [row("chat", span_id=str(i)) for i in range(250)]
    monkeypatch.setattr(export, "api", lambda path, cursor, per_page, **q: {
        "data": rows[int(cursor.split(":")[1]):][:per_page]})
    assert [r["span_id"] for r in export.spans("x")] == [str(i) for i in range(250)]
