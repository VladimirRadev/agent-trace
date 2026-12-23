"""The agent's world: an orchestra library and a hall, eight tools over them, and a grader that is plain code."""

from __future__ import annotations

import csv
import datetime as dt
import json
import random
from pathlib import Path

from .agent import Tool

DATA = Path(__file__).parent / "data"
PAGE = 8

FORCES = {"strings": "string orchestra", "winds": "wind ensemble", "small": "chamber orchestra",
          "full": "full orchestra"}

SYSTEM = """You plan concert programmes for a small orchestra and its librarian. Today is 2026-12-22.
Use the tools for every fact: which works the library owns, how long they last, who can play them, whether the parts are
on the shelf, when a work was last played and when the hall is free. Do not rely on memory for these facts.
When the programme fits every wish, save it with save_programme, in playing order. If you save again for the same date,
the new programme replaces the old one. If no programme from this library can fit every wish, do not save a near miss:
call decline_request with the reason. At the end tell the user in two or three sentences what you did."""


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
# The hall is taken on these Fridays (invented). On every other day of 2027 it is free.
HALL_TAKEN = {"2027-02-19": "chess final", "2027-02-26": "chess final", "2027-03-26": "Good Friday service",
              "2027-04-23": "graduation ball", "2027-06-04": "floor repair", "2027-06-11": "floor repair",
              "2027-06-18": "floor repair", "2027-07-02": "theatre festival"}
COMPOSERS = {r["name"]: r for r in _rows("composers.csv")}
TASKS = {t["id"]: t for t in json.loads((DATA / "tasks.json").read_text())}
HOLDOUT = {t["id"]: t for t in json.loads((DATA / "holdout.json").read_text())}  # written after the last change


class Library:
    """One library per run: the tools read shared facts, and only `saved` changes."""

    def __init__(self) -> None:
        self.saved: dict[str, list[str]] = {}
        self.declined: str | None = None

    def search_works(self, composer: str = "", forces: str = "", year_from: int = 0, year_to: int = 9999,
                     page: int = 1) -> dict:
        if forces and forces not in FORCES:
            raise ValueError(f"forces {forces!r} is unknown; use one of: {', '.join(FORCES)}")
        hits = [w for w in WORKS.values()
                if composer.lower() in w["composer"].lower() and forces in ("", w["forces"])
                and int(year_from) <= w["year"] <= int(year_to)]
        page, pages = int(page), -(-len(hits) // PAGE)
        if not 1 <= page <= max(1, pages):
            raise ValueError(f"page {page} does not exist; this search has {pages} pages")
        return {"total": len(hits), "page": page, "pages": pages,
                "works": [{k: w[k] for k in ("id", "composer", "title")} for w in hits[(page - 1) * PAGE:page * PAGE]]}

    def _work(self, work_id: str) -> dict:
        if work_id not in WORKS:
            raise LookupError(f"no work {work_id!r} in the library; ids look like W012 and come from search_works")
        return WORKS[work_id]

    def _day(self, date: str) -> str:
        try:
            return str(dt.date.fromisoformat(date))
        except ValueError:
            raise ValueError(f"{date!r} is not a date; write it as YYYY-MM-DD") from None

    def get_work(self, work_id: str) -> dict:
        w = self._work(work_id)
        return {k: w[k] for k in ("id", "composer", "title", "year", "minutes", "forces")} | {
            "soloist": w["soloist"] or "none"}

    def get_composer(self, name: str) -> dict:
        if name not in COMPOSERS:
            raise LookupError(f"no composer {name!r}; use the full name as search_works writes it")
        c = COMPOSERS[name]
        return {"name": c["name"], "born": c["born"], "died": c["died"] or "living", "country": c["country"],
                "woman": bool(c["woman"])}

    def check_parts(self, work_id: str, date: str) -> dict:
        until, date = self._work(work_id)["loan_until"], self._day(date)
        return {"id": work_id, "on_shelf": not until or until < date} | ({"on_loan_until": until} if until else {})

    def last_played(self, work_id: str) -> dict:
        return {"id": work_id, "last_played": self._work(work_id)["last_played"] or "never"}

    def check_hall(self, date: str) -> dict:
        date = self._day(date)
        return {"date": date, "free": date not in HALL_TAKEN} | (
            {"taken_by": HALL_TAKEN[date]} if date in HALL_TAKEN else {})

    def save_programme(self, date: str, work_ids: list[str]) -> dict:
        date = self._day(date)
        if date in HALL_TAKEN:
            raise ValueError(f"not saved: the hall is taken on {date} ({HALL_TAKEN[date]}); choose a free date")
        for w in map(self._work, work_ids):
            if w["loan_until"] and w["loan_until"] >= date:
                raise ValueError(f"not saved: the parts of {w['id']} are on loan until {w['loan_until']}")
        self.saved[date] = list(work_ids)
        return {"saved": date, "works": len(work_ids)}

    def decline_request(self, reason: str) -> dict:
        self.declined = reason
        return {"declined": True}

    def tools(self) -> list[Tool]:
        s, i, wid = {"type": "string"}, {"type": "integer"}, {"type": "string", "description": "for example W012"}
        day = {"type": "string", "description": "YYYY-MM-DD"}

        def tool(name: str, text: str, required: list[str], /, **props: dict) -> Tool:
            return Tool(name, text, {"type": "object", "properties": props, "required": required}, getattr(self, name))

        return [
            tool("search_works", f"Search the library's works. All filters are optional. {PAGE} works per page.",
                 [], composer=s, forces=s | {"enum": list(FORCES), "description":
                 ", ".join(f"{k} = {v}" for k, v in FORCES.items())},
                 year_from=i, year_to=i, page=i),
            tool("get_work", "Year, length in minutes, forces and soloist of one work.", ["work_id"], work_id=wid),
            tool("get_composer", "Life dates and country of one composer.", ["name"], name=s),
            tool("check_parts", "Whether the printed parts of a work are on the shelf on a date.", ["work_id", "date"],
                 work_id=wid, date=day),
            tool("last_played", "When the orchestra last played a work.", ["work_id"], work_id=wid),
            tool("check_hall", "Whether the concert hall is free on a date.", ["date"], date=day),
            tool("save_programme", "Save the programme of one concert.", ["date", "work_ids"], date=day,
                 work_ids={"type": "array", "items": s, "description": "work ids in playing order"}),
            tool("decline_request", "Tell the librarian that no programme can fit every wish.", ["reason"], reason=s),
        ]
