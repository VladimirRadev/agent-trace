from conftest import FakeClient, completion

from trace_agent.concert import TASKS
from trace_agent.evaluate import RELEASES, run_one

RIGHT = '{"date": "2027-02-05", "work_ids": ["W001", "W028", "W031"]}'


def test_every_run_is_its_own_trace_with_its_grade(spans):
    good = run_one(FakeClient(completion(tool_calls=[("save_programme", RIGHT)]), completion("Saved.")),
                   TASKS["T01"], 1, "9.9.9", "m")
    bad = run_one(FakeClient(completion("All done!")), TASKS["T01"], 2, "9.9.9", "m")
    assert good["problems"] == [] and bad["problems"] == ["nothing saved"]
    agents = [s for s in spans() if s["attrs"]["sentry.op"] == "gen_ai.invoke_agent"]
    assert [a["trace_id"] for a in agents] == [good["trace_id"], bad["trace_id"]]
    assert good["trace_id"] != bad["trace_id"]
    assert [a["attrs"]["eval.correct"] for a in agents] == [True, False]


def test_releases_differ_only_where_they_say():
    def request(version):
        client = FakeClient(completion("done"))
        run_one(client, TASKS["T01"], 3, version, "m")
        r = client.requests[0]
        thinks = r["extra_body"]["chat_template_kwargs"]["enable_thinking"]
        return r["seed"], thinks, "Before every" in r["messages"][0]["content"]

    assert [request(v) for v in RELEASES] == [
        (3, False, False), (3, False, False), (3001, False, False), (3001, True, False), (3001, False, True)]
