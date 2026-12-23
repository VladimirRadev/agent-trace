import itertools
import random

import pytest

from trace_agent.concert import COMPOSERS, HOLDOUT, TASKS, WORKS, Library
from trace_agent.grader import grade


def solve(task):
    """Any programme that passes the grader: all combinations of a small pool, a seeded random walk over a large one."""
    need, rng = task["need"], random.Random(1)
    free = task | {"impossible": False}
    pool = [i for i, w in WORKS.items() if w["forces"] in need["forces"]
            and w["minutes"] <= need.get("longest_piece", 999)
            and (not w["loan_until"] or w["loan_until"] < task["date"])
            and (w["last_played"] or "") < str(need.get("not_played_since", "9"))]
    composer = {i: COMPOSERS[WORKS[i]["composer"]] for i in pool}
    for key, field in (("composer", "name"), ("country", "country")):
        if need.get(key, [0])[0] == need["pieces"]:
            pool = [i for i in pool if composer[i][field] == need[key][1]]
    if need.get("women") == need["pieces"]:
        pool = [i for i in pool if composer[i]["woman"]]
    if "countries_only" in need or "countries_of" in need:
        allowed = need.get("countries_only") or need["countries_of"]
        pool = [i for i in pool if composer[i]["country"] in allowed]
    combos = itertools.combinations(pool, need["pieces"])
    if len(pool) > 25:
        combos = (rng.sample(pool, need["pieces"]) for _ in range(400_000))
    library = Library()
    for ids in combos:
        ids = sorted(ids, key=lambda i: WORKS[i]["minutes" if need.get("order") == "longest last" else "year"])
        library.saved = {task["date"]: ids}
        if not grade(free, library):
            assert library.save_programme(task["date"], ids), "the library must accept what the grader accepts"
            return ids
    return None


def test_every_composer_has_a_row():
    assert {w["composer"] for w in WORKS.values()} == set(COMPOSERS)


@pytest.mark.parametrize("task", (TASKS | HOLDOUT).values(), ids=[*TASKS, *HOLDOUT])
def test_a_task_has_a_solution_unless_it_says_so(task):
    assert bool(solve(task)) != bool(task.get("impossible"))


def test_a_declined_impossible_task_is_right_and_a_near_miss_is_wrong():
    task, lib = TASKS["T22"], Library()
    assert grade(task, lib) == ["did not say that no programme can fit"]
    lib.decline_request("no Bulgarian work for small orchestra")
    assert grade(task, lib) == []
    lib.save_programme(task["date"], ["W003"])
    assert grade(task, lib) == ["saved a programme although none can fit"]
    assert grade(TASKS["T01"], lib) == ["declined although a programme exists"]


def test_refusals_say_what_to_do():
    lib = Library()
    for call, reason in ((lambda: lib.search_works(forces="quartet"), "use one of: strings"),
                         (lambda: lib.search_works(forces="winds", page=2), "has 1 pages"),
                         (lambda: lib.get_work("Holberg"), "come from search_works"),
                         (lambda: lib.check_parts("W001", "5 Feb"), "YYYY-MM-DD"),
                         (lambda: lib.save_programme("2027-02-19", ["W001"]), "hall is taken"),
                         (lambda: lib.save_programme("2027-02-05", ["W002"]), "on loan until")):
        with pytest.raises((LookupError, ValueError), match=reason):
            call()


def test_grader_names_each_broken_wish():
    task = TASKS["T24"]
    ids = [i for i, w in WORKS.items() if w["composer"] == "Joseph Haydn"][:2]
    library = Library()
    library.saved = {task["date"]: ids}
    bad = grade(task, library)
    assert {"2 pieces instead of 4", "a work for other forces", "a composer twice"} <= set(bad)
    assert grade(task, Library()) == ["nothing saved"]


def test_search_pages_do_not_overlap():
    lib = Library()
    pages = [lib.search_works(forces="strings", page=p) for p in range(1, 4)]
    ids = [w["id"] for p in pages for w in p["works"]]
    assert len(ids) == len(set(ids)) == 24 and pages[0]["pages"] == -(-pages[0]["total"] // 8)


def test_every_tool_accepts_what_its_schema_promises():
    lib = Library()
    tools = {t.name: t for t in lib.tools()}
    sample = {"composer": "Elgar", "forces": "strings", "year_from": 1800, "year_to": 1950, "page": 1,
              "work_id": "W001", "name": "Edward Elgar", "date": "2027-02-05", "work_ids": ["W001"],
              "reason": "none fits"}
    for t in tools.values():
        assert t.fn(**{k: sample[k] for k in t.parameters["properties"]}), t.name
    assert lib.saved == {"2027-02-05": ["W001"]}
