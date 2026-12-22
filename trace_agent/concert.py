"""The agent's world: an orchestra library, six tools over it, and a grader that is plain code."""

from __future__ import annotations

import csv
import datetime as dt
import json
import random
from pathlib import Path

from .agent import Tool

DATA = Path(__file__).parent / "data"
PAGE = 8

SYSTEM = """You plan concert programmes for a small orchestra and its librarian. Today is 2026-12-22.
Use the tools for every fact: which works the library owns, how long they last, who can play them, whether the parts are
on the shelf and when a work was last played. Do not rely on memory for these facts.
When the programme fits every wish, save it with save_programme, in playing order. Then tell the user in two sentences
what you saved. If you save again for the same date, the new programme replaces the old one."""


def _rows(name: str) -> list[dict]:
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f, delimiter="|"))


def _day(rng: random.Random, start: str, spread: int) -> str:
    return str(dt.date.fromisoformat(start) + dt.timedelta(days=rng.randrange(spread)))


def load_works() -> dict[str, dict]:
    """Real works with rounded typical timings. Loans and past concerts are invented, from one fixed seed."""
    rng = random.Random(20261222)
    works = {}
    for i, r in enumerate(_rows("works.csv"), 1):
        w = {"id": f"W{i:03d}", **r, "year": int(r["year"]), "minutes": int(r["minutes"])}
        w["loan_until"] = _day(rng, "2027-01-01", 300) if rng.random() < 0.25 else None
        w["last_played"] = _day(rng, "2017-01-01", 3600) if rng.random() < 0.4 else None
        works[w["id"]] = w
    return works


WORKS = load_works()
COMPOSERS = {r["name"]: r for r in _rows("composers.csv")}
TASKS = {t["id"]: t for t in json.loads((DATA / "tasks.json").read_text())}


class Library:
    """One library per run: the tools read shared facts, and only `saved` changes."""

    def __init__(self) -> None:
        self.saved: dict[str, list[str]] = {}

    def search_works(self, composer: str = "", forces: str = "", year_from: int = 0, year_to: int = 9999,
                     page: int = 1) -> dict:
        hits = [w for w in WORKS.values()
                if composer.lower() in w["composer"].lower() and forces in ("", w["forces"])
                and int(year_from) <= w["year"] <= int(year_to)]
        page = int(page)
        return {"total": len(hits), "page": page, "pages": -(-len(hits) // PAGE),
                "works": [{k: w[k] for k in ("id", "composer", "title")} for w in hits[(page - 1) * PAGE:page * PAGE]]}

    def get_work(self, work_id: str) -> dict:
        w = WORKS[work_id]
        return {k: w[k] for k in ("id", "composer", "title", "year", "minutes", "forces")} | {
            "soloist": w["soloist"] or "none"}

    def get_composer(self, name: str) -> dict:
        c = COMPOSERS[name]
        return {"name": c["name"], "born": c["born"], "died": c["died"] or "living", "country": c["country"],
                "woman": bool(c["woman"])}

    def check_parts(self, work_id: str, date: str) -> dict:
        until = WORKS[work_id]["loan_until"]
        dt.date.fromisoformat(date)
        return {"id": work_id, "on_shelf": not until or until < date} | ({"on_loan_until": until} if until else {})

    def last_played(self, work_id: str) -> dict:
        return {"id": work_id, "last_played": WORKS[work_id]["last_played"] or "never"}

    def save_programme(self, date: str, work_ids: list[str]) -> dict:
        missing = [i for i in work_ids if i not in WORKS]
        if missing:
            raise LookupError(f"no such work: {', '.join(missing)}")
        self.saved[date] = list(work_ids)
        return {"saved": date, "works": len(work_ids)}

    def tools(self) -> list[Tool]:
        s, i, wid = {"type": "string"}, {"type": "integer"}, {"type": "string", "description": "for example W012"}
        day = {"type": "string", "description": "YYYY-MM-DD"}

        def tool(name: str, text: str, required: list[str], /, **props: dict) -> Tool:
            return Tool(name, text, {"type": "object", "properties": props, "required": required}, getattr(self, name))

        return [
            tool("search_works", f"Search the library's works. All filters are optional. {PAGE} works per page.",
                 [], composer=s, forces=s | {"enum": ["strings", "winds", "small", "full"], "description":
                 "strings = string orchestra, winds = wind ensemble, small = chamber orchestra, full = full orchestra"},
                 year_from=i, year_to=i, page=i),
            tool("get_work", "Year, length in minutes, forces and soloist of one work.", ["work_id"], work_id=wid),
            tool("get_composer", "Life dates and country of one composer.", ["name"], name=s),
            tool("check_parts", "Whether the printed parts of a work are on the shelf on a date.", ["work_id", "date"],
                 work_id=wid, date=day),
            tool("last_played", "When the orchestra last played a work.", ["work_id"], work_id=wid),
            tool("save_programme", "Save the programme of one concert.", ["date", "work_ids"], date=day,
                 work_ids={"type": "array", "items": s, "description": "work ids in playing order"}),
        ]


def grade(task: dict, saved: dict[str, list[str]]) -> list[str]:
    """The wishes the saved programme breaks, in words; an empty list means correct."""
    ids = saved.get(task["date"])
    if not ids:
        return ["nothing saved for this date"]
    works, need, bad = [WORKS[i] for i in ids], task["need"], []
    total = sum(w["minutes"] for w in works)
    if len(set(ids)) != len(ids):
        bad.append("the same work twice")
    if "pieces" in need and len(works) != need["pieces"]:
        bad.append(f"{len(works)} pieces instead of {need['pieces']}")
    lo, hi = need["minutes"]
    if not lo <= total <= hi:
        bad.append(f"{total} minutes instead of {lo} to {hi}")
    if any(w["forces"] not in need["forces"] for w in works):
        bad.append("a work for other forces")
    if need.get("different_composers") and len({w["composer"] for w in works}) != len(works):
        bad.append("a composer twice")
    counts = {
        "women": lambda w, _: bool(COMPOSERS[w["composer"]]["woman"]),
        "written_since": lambda w, y: w["year"] >= y,
        "written_before": lambda w, y: w["year"] < y,
        "country": lambda w, c: COMPOSERS[w["composer"]]["country"] == c,
        "composer": lambda w, c: w["composer"] == c,
    }
    for key, test in counts.items():
        if key in need:
            n, arg = need[key] if isinstance(need[key], list) else (need[key], None)
            if sum(test(w, arg) for w in works) < n:
                bad.append(f"fewer than {n} of: {key.replace('_', ' ')} {arg or ''}".strip())
    countries = [COMPOSERS[w["composer"]]["country"] for w in works]
    if "countries_only" in need and not set(countries) <= set(need["countries_only"]):
        bad.append("a composer from another country")
    if "countries_of" in need and len(set(countries) & set(need["countries_of"])) != len(works):
        bad.append("not one composer from each of four northern countries")
    if need.get("different_countries") and len(set(countries)) != len(works):
        bad.append("a country twice")
    if "soloists" in need and sum(bool(w["soloist"]) for w in works) != need["soloists"]:
        bad.append(f"works with a soloist: not {need['soloists']}")
    if "longest_piece" in need and any(w["minutes"] > need["longest_piece"] for w in works):
        bad.append(f"a piece over {need['longest_piece']} minutes")
    if "not_played_since" in need and any((w["last_played"] or "") >= str(need["not_played_since"]) for w in works):
        bad.append(f"a work played since {need['not_played_since']}")
    if need.get("parts_on_shelf") and any(w["loan_until"] and w["loan_until"] >= task["date"] for w in works):
        bad.append("parts not on the shelf")
    if need.get("order") == "oldest first" and [w["year"] for w in works] != sorted(w["year"] for w in works):
        bad.append("not in order of age")
    if need.get("order") == "longest last" and works[-1]["minutes"] != max(w["minutes"] for w in works):
        bad.append("the longest piece is not last")
    return bad
