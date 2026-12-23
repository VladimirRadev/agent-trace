"""Right or wrong, decided by code alone. Frozen before the first batch: see docs/frozen.sha256."""

from __future__ import annotations

from .concert import COMPOSERS, WORKS, Library


def grade(task: dict, library: Library) -> list[str]:
    """The wishes that the outcome breaks, in words; an empty list means correct."""
    if task.get("impossible"):
        return (["saved a programme although none can fit"] if library.saved else []) + (
            [] if library.declined else ["did not say that no programme can fit"])
    ids = library.saved.get(task["date"])
    if not ids:
        return ["declined although a programme exists" if library.declined else
                "saved for another date" if library.saved else "nothing saved"]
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
    if need.get("order") == "oldest first" and [w["year"] for w in works] != sorted(w["year"] for w in works):
        bad.append("not in order of age")
    if need.get("order") == "longest last" and works[-1]["minutes"] != max(w["minutes"] for w in works):
        bad.append("the longest piece is not last")
    return bad
