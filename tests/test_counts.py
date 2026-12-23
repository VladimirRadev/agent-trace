import json

from trace_agent.counts import CALLS, CORRECT, FIELDS, SEED, count, one_change


def span(op, start, end, status="ok", **extra):
    return dict.fromkeys(FIELDS) | {"trace": "t", "span.op": f"gen_ai.{op}", "precise.start_ts": start,
                                    "precise.finish_ts": end, "span.status": status} | extra


def tool(at, name, args, result="r", status="ok"):
    return span("execute_tool", at, at + 0.001, status, **{
        "gen_ai.tool.name": name, "gen_ai.tool.call.arguments": json.dumps(args), "gen_ai.tool.call.result": result})


def test_one_change():
    assert one_change({"forces": "strings"}, {"forces": "strings", "year_to": 1800})
    assert not one_change({"forces": "strings", "page": 1}, {"forces": "strings", "page": 2})
    assert one_change({"date": "d", "work_ids": ["a", "b"]}, {"date": "d", "work_ids": ["a", "c"]})
    assert not one_change({"date": "d", "work_ids": ["a", "b"]}, {"date": "d", "work_ids": ["c", "d"]})


def test_each_kind_of_trouble_is_counted_once():
    says = json.dumps([{"role": "assistant", "parts": [{"type": "text", "content": "Saved."}]}])
    rows = [
        span("invoke_agent", 0, 100, **{CALLS: 6.0, CORRECT: False, SEED: 1.0, "task.id": "T01",
                                        "gen_ai.output.messages": says}),
        tool(10, "search_works", {"forces": "strings"}, "list A"),
        tool(20, "search_works", {"forces": "strings", "year_to": 1800}, "list A"),  # tweaked, no news
        tool(30, "search_works", {"forces": "strings", "page": 2}, "list B"),
        tool(70, "get_work", {"work_id": "W001"}, "elgar"),  # 40 s of silence
        tool(80, "get_work", {"work_id": "W001"}, "elgar"),  # same
        tool(90, "save_programme", {"date": "2027-02-19", "work_ids": ["W001"]}, None, "error"),
    ]
    c = count(rows)
    assert (c["same"], c["tweaked"], c["no_news"], c["errors"], c["silence"]) == (1, 1, 1, 1, 40)
    assert c["stopped"] and c["says"] == "Saved." and c["did"]["saved"] == [] and c["did"]["read"] == ["W001"]
