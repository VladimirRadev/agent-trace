import itertools
import random

import pytest

from trace_agent.concert import COMPOSERS, TASKS, WORKS, Library, grade


def solve(task):
    """Any programme that passes the grader, found by a seeded random walk over the works that fit one by one."""
    need, rng = task["need"], random.Random(1)
    pool = [i for i, w in WORKS.items() if w["forces"] in need["forces"]
            and w["minutes"] <= need.get("longest_piece", 999)
            and (not need.get("parts_on_shelf") or not w["loan_until"] or w["loan_until"] < task["date"])
            and (w["last_played"] or "") < str(need.get("not_played_since", "9"))]
    if need.get("composer", [0])[0] == need["pieces"]:
        pool = [i for i in pool if WORKS[i]["composer"] == need["composer"][1]]
    combos = itertools.combinations(pool, need["pieces"])
    if len(pool) > 25:
        combos = (rng.sample(pool, need["pieces"]) for _ in range(400_000))
    for ids in combos:
        ids = sorted(ids, key=lambda i: WORKS[i]["minutes" if need.get("order") == "longest last" else "year"])
        if not grade(task, {task["date"]: ids}):
            return ids
    return None


def test_every_composer_has_a_row():
    assert {w["composer"] for w in WORKS.values()} == set(COMPOSERS)


@pytest.mark.parametrize("task", TASKS.values(), ids=list(TASKS))
def test_every_task_has_a_solution(task):
    assert solve(task)


def test_grader_names_each_broken_wish():
    task = TASKS["T24"]
    ids = [i for i, w in WORKS.items() if w["composer"] == "Joseph Haydn"][:2]
    bad = grade(task, {task["date"]: ids})
    assert {"2 pieces instead of 4", "a work for other forces", "a composer twice"} <= set(bad)
    assert grade(task, {}) == ["nothing saved for this date"]


def test_search_pages_do_not_overlap():
    lib = Library()
    pages = [lib.search_works(forces="strings", page=p) for p in range(1, 4)]
    ids = [w["id"] for p in pages for w in p["works"]]
    assert len(ids) == len(set(ids)) == 24 and pages[0]["pages"] == -(-pages[0]["total"] // 8)


def test_every_tool_accepts_what_its_schema_promises():
    lib = Library()
    tools = {t.name: t for t in lib.tools()}
    sample = {"composer": "Elgar", "forces": "strings", "year_from": 1800, "year_to": 1950, "page": 1,
              "work_id": "W001", "name": "Edward Elgar", "date": "2027-02-05", "work_ids": ["W001"]}
    for t in tools.values():
        assert t.fn(**{k: sample[k] for k in t.parameters["properties"]}), t.name
    assert lib.saved == {"2027-02-05": ["W001"]}
