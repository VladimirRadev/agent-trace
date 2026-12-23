"""Which tasks can a plain script do with the agent's own tools in 40 calls? It reads a page of the search, reads every
work on it, and saves the first programme that fits what it has read so far."""

import datetime as dt
import itertools
import re

import pytest

from trace_agent.concert import HOLDOUT, TASKS, WORKS, Library
from trace_agent.grader import grade
from trace_agent.report import OUT_OF_REACH

LIMIT = 40


def calls_needed(task: dict) -> int | None:
    """Number of calls up to the saved programme; None once the limit is passed."""
    need, lib, trial, calls, known, people = task["need"], Library(), Library(), 0, [], set()

    def call(tool, **arguments):
        nonlocal calls
        calls += 1
        return getattr(lib, tool)(**arguments)

    if "hall" in task["ask"]:
        day = dt.datetime.strptime(re.search(r"\d+ [A-Z][a-z]+ 2027", task["ask"])[0], "%d %B %Y").date()
        while not call("check_hall", date=str(day))["free"]:
            day += dt.timedelta(7)
        assert str(day) == task["date"]
    query = {"composer": need["composer"][1]} if "composer" in need else {}
    if need.get("written_since", [0])[0] == need["pieces"]:
        query["year_from"] = need["written_since"][1]
    if need.get("written_before", [0])[0] == need["pieces"]:
        query["year_to"] = need["written_before"][1] - 1
    asks_people = any(k in need for k in ("women", "country", "countries_only", "countries_of", "different_countries"))
    for forces in need["forces"]:
        for page in itertools.count(1):
            found = call("search_works", forces=forces, page=page, **query)
            for w in found["works"]:
                call("get_work", work_id=w["id"])
                if asks_people and w["composer"] not in people:
                    call("get_composer", name=w["composer"])
                    people.add(w["composer"])
                if "not_played_since" in need:
                    call("last_played", work_id=w["id"])
                known.append(w["id"])
            if calls > LIMIT:
                return None
            shelf = [i for i in known if lib.check_parts(i, task["date"])["on_shelf"]]
            for ids in itertools.combinations(shelf, need["pieces"]):
                by = "minutes" if need.get("order") == "longest last" else "year"
                trial.saved = {task["date"]: sorted(ids, key=lambda i: WORKS[i][by])}
                if not grade(task, trial):
                    for i in ids:
                        call("check_parts", work_id=i, date=task["date"])
                    call("save_programme", date=task["date"], work_ids=trial.saved[task["date"]])
                    assert grade(task, lib) == []
                    return calls if calls <= LIMIT else None
            if page >= found["pages"]:
                break
    return None


SOLVABLE = [t for t in (TASKS | HOLDOUT).values() if not t.get("impossible")]


@pytest.mark.parametrize("task", SOLVABLE, ids=lambda t: t["id"])
def test_a_plain_script_is_within_the_step_limit_except_where_we_say_so(task):
    assert (calls_needed(task) is None) == (task["id"] in OUT_OF_REACH)
