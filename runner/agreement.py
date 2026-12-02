"""
Agreement between people and the AI coding (#52, slice 5).

People code a random sample of a run's units against the same codebook version,
without seeing the AI's codes (blind), either in the web app or by filling in a
CSV file. Per category, YakHack then compares two codings unit by unit as
"applies / does not apply" (several categories may apply to a unit, so each
category is its own yes/no decision) and computes Cohen's kappa:

    kappa = (observed agreement - expected agreement) / (1 - expected agreement)

with the expected agreement from each coder's share of "applies". It compares each
person with the AI and, with several people, the people with each other (the
reference for what the AI can be expected to reach). Kappa is undefined when both
codings say the same thing for every unit (expected agreement 1, e.g. a category
nobody applied): then only the observed agreement is reported. With few units in
which a category applies at all, kappa is unstable; the counts are reported with it.

Pure functions here; storage and API in runner/coding.py and api_server.py.
"""

from __future__ import annotations

import csv
import io
import random
from itertools import combinations
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

DEFAULT_SAMPLE = 50
MAX_SAMPLE = 1000
MARKS = {"1", "x", "ja", "yes", "y", "true", "wahr", "✓", "✔"}
NO_MARKS = {"", "0", "-", "no", "n", "nein", "false", "falsch"}
BASE_COLUMNS = ["unit_id", "episode", "time", "speaker", "text"]


# --- sample --------------------------------------------------------------------------


def draw_sample(unit_ids: Sequence[str], size: int, seed: int) -> List[str]:
    """A simple random sample in transcript order; the same seed gives the same sample."""
    size = max(1, min(int(size), MAX_SAMPLE, len(unit_ids)))
    chosen = set(random.Random(seed).sample(list(unit_ids), size))
    return [u for u in unit_ids if u in chosen]


# --- kappa ---------------------------------------------------------------------------


def cohens_kappa(a: Sequence[bool], b: Sequence[bool]) -> Dict[str, Any]:
    """Kappa of two yes/no codings of the same units, with the counts behind it."""
    if len(a) != len(b):
        raise ValueError("both codings must cover the same units")
    n = len(a)
    both = sum(x and y for x, y in zip(a, b))
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    neither = n - both - only_a - only_b
    if n == 0:
        return {"n": 0, "kappa": None, "observed": None, "both": 0, "only_a": 0, "only_b": 0, "neither": 0}
    observed = (both + neither) / n
    pa, pb = (both + only_a) / n, (both + only_b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    kappa = None if expected >= 1 else (observed - expected) / (1 - expected)
    return {"n": n, "kappa": None if kappa is None else round(kappa, 3), "observed": round(observed, 3),
            "both": both, "only_a": only_a, "only_b": only_b, "neither": neither}


def strength(kappa: Optional[float]) -> str:
    """Landis & Koch (1977), the usual words for kappa."""
    if kappa is None:
        return "not defined"
    for limit, word in ((0.0, "poor"), (0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")):
        if kappa <= limit:
            return word
    return "almost perfect"


def agreement(categories: Sequence[Dict[str, Any]], unit_ids: Sequence[str], ai: Dict[str, Set[str]],
              people: Dict[str, Dict[str, Set[str]]]) -> Dict[str, Any]:
    """
    Per category: each person against the AI, and the people pairwise. Only units a
    person has coded count for that person (a sample can be coded in parts); units
    the AI could not code (failed) are left out of every comparison with the AI.
    ai and people map unit id -> the set of category ids that apply.
    """
    result = []
    for c in categories:
        cid = c["id"]
        rows = []
        for person, coded in sorted(people.items()):
            units = [u for u in unit_ids if u in coded and u in ai]
            k = cohens_kappa([cid in ai[u] for u in units], [cid in coded[u] for u in units])
            rows.append({"a": "AI", "b": person, **k, "strength": strength(k["kappa"])})
        for (p, cp), (q, cq) in combinations(sorted(people.items()), 2):
            units = [u for u in unit_ids if u in cp and u in cq]
            k = cohens_kappa([cid in cp[u] for u in units], [cid in cq[u] for u in units])
            rows.append({"a": p, "b": q, **k, "strength": strength(k["kappa"])})
        result.append({"category_id": cid, "name": c["name"], "comparisons": rows})
    coded_by = {person: sum(u in coded for u in unit_ids) for person, coded in people.items()}
    return {"units": len(unit_ids), "coded_by": coded_by, "categories": result}


# --- CSV -----------------------------------------------------------------------------


def _clock(seconds: Any) -> str:
    total = int(float(seconds or 0))
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def export_csv(categories: Sequence[Dict[str, Any]], units: Sequence[Dict[str, Any]],
               coded: Optional[Dict[str, Set[str]]] = None) -> str:
    """
    The sample to fill in: one row per unit, one column per category (its name),
    with "1" where it applies. Prefilled with `coded` (a person's own earlier codings),
    never with the AI's.
    """
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(BASE_COLUMNS + [c["name"] for c in categories])
    for u in units:
        mine = (coded or {}).get(u["unit_id"], set())
        writer.writerow([u["unit_id"], u.get("episode_title") or u.get("episode_id"), _clock(u.get("start")),
                         u.get("speaker") or "", u.get("text") or ""]
                        + ["1" if c["id"] in mine else "" for c in categories])
    return out.getvalue()


class CsvError(ValueError):
    pass


def import_csv(text: str, categories: Sequence[Dict[str, Any]], unit_ids: Iterable[str]) -> Dict[str, Set[str]]:
    """
    Codings from a filled-in CSV (comma or semicolon, as spreadsheets save it): unit
    id -> categories marked with 1, x, ja/yes. Category columns are matched by name;
    rows of units outside the sample, unknown columns or unclear marks are errors,
    so nothing is imported half right.
    """
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0] if text else ",", delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if not rows or "unit_id" not in [h.strip() for h in rows[0]]:
        raise CsvError("The file needs a header row with a unit_id column, as exported.")
    header = [h.strip() for h in rows[0]]
    by_name = {c["name"].casefold(): c["id"] for c in categories}
    columns: List[Tuple[int, str]] = []
    unknown = []
    for i, name in enumerate(header):
        if name in BASE_COLUMNS or not name:
            continue
        if name.casefold() in by_name:
            columns.append((i, by_name[name.casefold()]))
        else:
            unknown.append(name)
    if unknown:
        raise CsvError(f"Columns that are no category of this codebook version: {', '.join(unknown)}.")
    if not columns:
        raise CsvError("The file has no category columns.")
    known = set(unit_ids)
    id_col = header.index("unit_id")
    out: Dict[str, Set[str]] = {}
    for line, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        unit = row[id_col].strip() if id_col < len(row) else ""
        if unit not in known:
            raise CsvError(f"Line {line}: {unit or 'an empty unit_id'} is not in this sample.")
        marked = set()
        for i, category_id in columns:
            cell = (row[i] if i < len(row) else "").strip().lower()
            if cell in MARKS:
                marked.add(category_id)
            elif cell not in NO_MARKS:
                raise CsvError(f"Line {line}: '{row[i]}' is neither a mark (1, x, ja) nor empty.")
        out[unit] = marked
    if not out:
        raise CsvError("The file has no coded rows.")
    return out
