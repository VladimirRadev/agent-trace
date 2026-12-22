from conftest import FakeClient, completion

from trace_agent.concert import TASKS
from trace_agent.evaluate import run_one

RIGHT = '{"date": "2027-02-05", "work_ids": ["W001", "W028", "W031"]}'


def test_every_run_is_its_own_trace_with_its_grade(spans):
    good = run_one(FakeClient(completion(tool_calls=[("save_programme", RIGHT)]), completion("Saved.")),
                   TASKS["T01"], 1, "9.9.9", "m")
    bad = run_one(FakeClient(completion("")), TASKS["T01"], 2, "9.9.9", "m")
    assert good["problems"] == [] and bad["problems"] == ["nothing saved for this date"]
    agents = [s for s in spans() if s["attrs"]["sentry.op"] == "gen_ai.invoke_agent"]
    assert [a["trace_id"] for a in agents] == [good["trace_id"], bad["trace_id"]]
    assert good["trace_id"] != bad["trace_id"]
    assert [a["attrs"]["eval.correct"] for a in agents] == [True, False]
