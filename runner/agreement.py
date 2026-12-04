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
which a category applies at all, kappa is unstable; the counts are reported with it,
and so is a 95 % interval (accuracy plan, slice 4): a percentile bootstrap over the
units (BOOTSTRAP draws, fixed seed, so the same codings give the same interval).
Krippendorff's alpha (nominal, two coders) is given next to kappa: it is what
several journals ask for, and it treats both coders' "applies" as one pool.

Pure functions here; storage and API in runner/coding.py and api_server.py.
"""

from __future__ import annotations

import csv
import io
import random
from itertools import combinations
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20261204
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


def _kappa(both, only_a, only_b, neither):
    """Kappa from the four counts; arrays work too (the bootstrap). NaN where undefined."""
    import numpy as np

    both, only_a, only_b, neither = (np.asarray(x, dtype=float) for x in (both, only_a, only_b, neither))
    n = both + only_a + only_b + neither
    with np.errstate(divide="ignore", invalid="ignore"):
        observed = (both + neither) / n
        pa, pb = (both + only_a) / n, (both + only_b) / n
        expected = pa * pb + (1 - pa) * (1 - pb)
        return np.where(expected < 1 - 1e-12, (observed - expected) / (1 - expected), np.nan)


def kappa_interval(both: int, only_a: int, only_b: int, neither: int, draws: int = BOOTSTRAP,
                   seed: int = BOOTSTRAP_SEED) -> Optional[Tuple[float, float]]:
    """
    95 % percentile bootstrap interval of kappa over the units: the units are drawn
    again with replacement, which for yes/no codings means drawing the four cell
    counts from a multinomial. Draws where kappa is undefined (one coder all yes or
    all no) are left out; with more than a tenth of them undefined, so few units
    carry the category that the interval would mislead, there is none (None).
    """
    import numpy as np

    n = both + only_a + only_b + neither
    if n < 2:
        return None
    cells = np.random.default_rng(seed).multinomial(n, np.array([both, only_a, only_b, neither]) / n, size=draws)
    values = _kappa(cells[:, 0], cells[:, 1], cells[:, 2], cells[:, 3])
    values = values[~np.isnan(values)]
    if len(values) < 0.9 * draws:
        return None
    low, high = np.percentile(values, [2.5, 97.5])
    return round(float(low), 3), round(float(high), 3)


def krippendorff_alpha(both: int, only_a: int, only_b: int, neither: int) -> Optional[float]:
    """
    Krippendorff's alpha for two coders, nominal yes/no, no missing values:
    1 - (n - 1) * o_yn / (n_y * n_n) over the 2N pairable values. None when
    every value is the same (no variation to agree on).
    """
    n = 2 * (both + only_a + only_b + neither)
    disagree = only_a + only_b  # each such unit adds one (yes, no) and one (no, yes) pair
    n_yes = 2 * both + disagree
    n_no = 2 * neither + disagree
    if n < 2 or n_yes == 0 or n_no == 0:
        return None
    return round(1 - (n - 1) * disagree / (n_yes * n_no), 3)


def cohens_kappa(a: Sequence[bool], b: Sequence[bool]) -> Dict[str, Any]:
    """Kappa of two yes/no codings of the same units, with the counts behind it, its 95 % interval and alpha."""
    if len(a) != len(b):
        raise ValueError("both codings must cover the same units")
    n = len(a)
    both = sum(x and y for x, y in zip(a, b))
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    neither = n - both - only_a - only_b
    if n == 0:
        return {"n": 0, "kappa": None, "kappa_low": None, "kappa_high": None, "alpha": None, "observed": None,
                "both": 0, "only_a": 0, "only_b": 0, "neither": 0}
    observed = (both + neither) / n
    value = float(_kappa(both, only_a, only_b, neither))
    kappa = None if value != value else value  # NaN: undefined
    interval = kappa_interval(both, only_a, only_b, neither) if kappa is not None else None
    return {"n": n, "kappa": None if kappa is None else round(kappa, 3),
            "kappa_low": interval[0] if interval else None, "kappa_high": interval[1] if interval else None,
            "alpha": krippendorff_alpha(both, only_a, only_b, neither), "observed": round(observed, 3),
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


# --- targets and run comparison (#53) -----------------------------------------------

AGREEMENT_TARGET = 0.7  # kappa per category against people (#53 "done when")
STABILITY_TARGET = 0.8  # kappa per category between two runs with unchanged settings
MAX_CHANGED = 200


def flag_low(result: Dict[str, Any], target: float = AGREEMENT_TARGET) -> Dict[str, Any]:
    """
    Mark categories whose kappa against the AI is below the target for any person:
    their definition or coding rule likely needs sharpening. Undefined kappas are not
    flagged (nothing to judge), but stay visible as such.
    """
    for category in result["categories"]:
        low = [r for r in category["comparisons"]
               if r["a"] == "AI" and r["kappa"] is not None and r["kappa"] < target]
        category["below_target"] = bool(low)
        category["note"] = (f"Kappa against {', '.join(r['b'] for r in low)} below {target}: sharpen the definition "
                            "or the coding rule, or add examples.") if low else ""
    result["target"] = target
    return result


SETTINGS = ("version", "model", "prompt_version", "unit", "context_unit")


def compare_runs(run_a: Dict[str, Any], run_b: Dict[str, Any], categories_a: Sequence[Dict[str, Any]],
                 categories_b: Sequence[Dict[str, Any]], units_a: Sequence[Dict[str, Any]],
                 units_b: Sequence[Dict[str, Any]], target: float = STABILITY_TARGET) -> Dict[str, Any]:
    """
    Two coding runs of the same project side by side: their settings, kappa per
    category over the units both coded (categories matched by id, so ones added or
    removed between versions appear on one side only), the share of units coded
    identically, and the units whose codes changed.
    """
    a = {u["unit_id"]: u for u in units_a if u.get("status") == "coded"}
    b = {u["unit_id"]: u for u in units_b if u.get("status") == "coded"}
    common = [u for u in a if u in b]
    ids_a = {c["id"]: c["name"] for c in categories_a}
    ids_b = {c["id"]: c["name"] for c in categories_b}
    categories = []
    for cid in list(dict.fromkeys([*ids_a, *ids_b])):
        name = ids_b.get(cid) or ids_a[cid]
        if cid not in ids_a or cid not in ids_b:
            categories.append({"category_id": cid, "name": name, "in": "b" if cid in ids_b else "a"})
            continue
        k = cohens_kappa([cid in (a[u].get("category_ids") or []) for u in common],
                         [cid in (b[u].get("category_ids") or []) for u in common])
        categories.append({"category_id": cid, "name": name, "in": "both", **k, "strength": strength(k["kappa"]),
                           "below_target": k["kappa"] is not None and k["kappa"] < target})
    names = {**ids_a, **ids_b}
    changed = []
    for u in common:
        before, after = set(a[u].get("category_ids") or []), set(b[u].get("category_ids") or [])
        if before != after:
            unit = b[u]
            changed.append({"unit_id": u, "episode_id": unit.get("episode_id"), "episode_title": unit.get("episode_title"),
                            "start": unit.get("start"), "speaker": unit.get("speaker"), "text": unit.get("text"),
                            "a": sorted(names.get(c, c) for c in before), "b": sorted(names.get(c, c) for c in after)})
    return {
        "a": {k: run_a.get(k) for k in ("run_id", *SETTINGS)},
        "b": {k: run_b.get(k) for k in ("run_id", *SETTINGS)},
        "settings_changed": [k for k in SETTINGS if run_a.get(k) != run_b.get(k)],
        "common_units": len(common), "only_a": len(set(a) - set(b)), "only_b": len(set(b) - set(a)),
        "identical": round(1 - len(changed) / len(common), 3) if common else None,
        "categories": categories, "target": target,
        "changed": changed[:MAX_CHANGED], "changed_total": len(changed),
    }
