"""
Is a self-rating of 0.9 right 90 % of the time? The calibration study (accuracy plan, slice 6).

Language models rate their own results: the support check gives each verdict a
"confidence", AI coding each code. YakHack shows these as bands (high, medium,
low) and never as a probability, because nobody has measured whether they are
calibrated. This script measures it. It collects pairs of (self-rating, was the
result right) from three sources:

    --target     planted statements of the negative control (judge_control.py),
                 run through the support check now: needs a judge
    --reports    earlier negative-control reports in benchmarks/results/,
                 read without a model
    --statements a project's statements CSV with people's reviews: a check is
    --codings    right when the person accepted a supported statement or rejected
                 a flagged one; an AI code is right when accepted, wrong when
                 rejected (open and corrected rows are left out)

and reports per model a reliability table (n, mean rating, share right with its
95 % Wilson interval per rating bin), the Brier score and the expected
calibration error (ECE). The gate: a rating may be shown as a probability only
when, on at least 100 pairs, ECE is at most 0.05 and every bin with 20 or more
pairs has its mean rating inside its interval.

    venv/bin/python benchmarks/calibration.py --reports benchmarks/results/*judge-control*.md
    venv/bin/python benchmarks/calibration.py --target npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b \\
        --target ollama-gemma3-12b=http://localhost:11434/v1,gemma3:12b
    venv/bin/python benchmarks/calibration.py --statements ~/Downloads/statements-<project>.csv \\
        --codings ~/Downloads/codings-<run>.csv

Report: benchmarks/results/<date>-calibration.md
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import math
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# lower edges of the rating bins; the last bin holds 0.9 to 1.0
EDGES = (0.0, 0.5, 0.6, 0.7, 0.8, 0.9)
MIN_PAIRS = 100
MIN_BIN = 20
MAX_ECE = 0.05
Z = 1.959964

Pair = Tuple[float, bool]


def wilson(right: int, n: int, z: float = Z) -> Tuple[Optional[float], Optional[float]]:
    """95 % Wilson score interval of a share; (None, None) without pairs."""
    if n <= 0:
        return None, None
    p = right / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def _bin(rating: float) -> int:
    return max(i for i, edge in enumerate(EDGES) if rating >= edge)


def bin_label(index: int) -> str:
    if index == 0:
        return f"below {EDGES[1]:.1f}"
    upper = EDGES[index + 1] if index + 1 < len(EDGES) else 1.0
    return f"{EDGES[index]:.1f}–{upper:.1f}"


def reliability(pairs: Sequence[Pair]) -> List[Dict]:
    """One row per rating bin that has pairs: n, mean rating, share right and its Wilson interval."""
    groups: Dict[int, List[Pair]] = defaultdict(list)
    for rating, right in pairs:
        groups[_bin(rating)].append((rating, right))
    rows = []
    for index in sorted(groups):
        group = groups[index]
        n, hits = len(group), sum(r for _, r in group)
        low, high = wilson(hits, n)
        mean = sum(c for c, _ in group) / n
        rows.append({"bin": bin_label(index), "n": n, "mean": mean, "right": hits, "share": hits / n,
                     "low": low, "high": high, "covered": low <= mean <= high})
    return rows


def brier(pairs: Sequence[Pair]) -> Optional[float]:
    """Mean squared distance between rating and outcome (0 is perfect, 0.25 is always saying 0.5)."""
    return sum((c - r) ** 2 for c, r in pairs) / len(pairs) if pairs else None


def ece(pairs: Sequence[Pair]) -> Optional[float]:
    """Expected calibration error: the gap between mean rating and share right, weighted by bin size."""
    if not pairs:
        return None
    return sum(row["n"] * abs(row["mean"] - row["share"]) for row in reliability(pairs)) / len(pairs)


def gate(pairs: Sequence[Pair]) -> str:
    """'calibrated', 'not calibrated' (with the reason) or 'too few pairs'."""
    if len(pairs) < MIN_PAIRS:
        return f"too few pairs ({len(pairs)} of {MIN_PAIRS})"
    reasons = []
    error = ece(pairs)
    if error > MAX_ECE:
        reasons.append(f"ECE {error:.3f} above {MAX_ECE}")
    off = [row["bin"] for row in reliability(pairs) if row["n"] >= MIN_BIN and not row["covered"]]
    if off:
        reasons.append("mean rating outside the interval in " + ", ".join(off))
    return "not calibrated: " + "; ".join(reasons) if reasons else "calibrated"


# --- sources -----------------------------------------------------------------

REPORT_LINE = re.compile(r"^- (right|\*\*wrong\*\*) · [^·]+ · [a-z ]+? (\d(?:\.\d+)?) · ")


def pairs_from_report(text: str) -> Dict[str, List[Pair]]:
    """Pairs per judge from a judge_control.py report; sections are headed '## <case> · <judge>'."""
    found: Dict[str, List[Pair]] = defaultdict(list)
    judge = None
    for line in text.splitlines():
        if line.startswith("## "):
            judge = line[3:].rpartition(" · ")[2].strip() or None
            continue
        match = REPORT_LINE.match(line)
        if judge and match:
            found[judge].append((float(match.group(2)), match.group(1) == "right"))
    return dict(found)


def _rating(value: str) -> Optional[float]:
    try:
        rating = float(str(value).strip().replace(",", "."))  # "0,9" after a German spreadsheet
    except (TypeError, ValueError):
        return None
    return rating if 0.0 <= rating <= 1.0 else None


def pairs_from_statements(rows: Iterable[Dict[str, str]]) -> Dict[str, List[Pair]]:
    """Pairs per judge model from a statements CSV: the check is right when the person's review agrees."""
    found: Dict[str, List[Pair]] = defaultdict(list)
    for row in rows:
        rating = _rating(row.get("check_confidence"))
        check, review = row.get("check"), row.get("review")
        if rating is None or review not in ("accepted", "rejected"):
            continue
        if check == "supported":
            right = review == "accepted"
        elif check in ("unsupported", "contradicted"):
            right = review == "rejected"
        else:
            continue
        found[row.get("judge_model") or "unknown judge"].append((rating, right))
    return dict(found)


def pairs_from_codings(rows: Iterable[Dict[str, str]]) -> Dict[str, List[Pair]]:
    """Pairs per coding model from a codings CSV: an AI code is right when accepted, wrong when rejected."""
    found: Dict[str, List[Pair]] = defaultdict(list)
    for row in rows:
        rating = _rating(row.get("confidence"))
        if rating is None or row.get("review") not in ("accepted", "rejected"):
            continue
        found[row.get("model") or "unknown model"].append((rating, row["review"] == "accepted"))
    return dict(found)


def read_csv(text: str) -> List[Dict[str, str]]:
    """Rows of a YakHack CSV export, comma or semicolon separated (the export offers both)."""
    text = text.lstrip("\ufeff")
    header = text.split("\n", 1)[0]
    delimiter = ";" if header.count(";") > header.count(",") else ","
    return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter))


def _read_csv(path: Path) -> List[Dict[str, str]]:
    return read_csv(path.read_text(encoding="utf-8-sig"))


def free_path(path: Path) -> Path:
    """The path, or with -2, -3 … before the suffix when a report of that name exists already."""
    n = 2
    candidate = path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    return candidate


def pairs_from_controls(spec: str, only: Optional[Sequence[str]], timeout: float) -> Optional[List[Pair]]:
    """Run the negative control with one judge now; None when it cannot be reached."""
    spec_ = importlib.util.spec_from_file_location("yakhack_judge_control", ROOT / "benchmarks" / "judge_control.py")
    jc = importlib.util.module_from_spec(spec_)
    sys.modules[spec_.name] = jc
    spec_.loader.exec_module(jc)
    compare = jc._llm_compare()
    from runner import statements as st

    label, _, rest = spec.partition("=")
    base_url, _, model = rest.rpartition(",")
    if "error" in compare.ask(base_url, model, "Antworte mit OK.", timeout):
        print(f"{label}: not reachable (skipped)")
        return None
    client = compare.TargetClient(base_url, model, timeout)

    def ask(prompt: str) -> str:
        return client.complete(prompt, max_tokens=st.SUPPORT_MAX_TOKENS, temperature=0)

    pairs = []
    for case in compare.cases():
        if case["name"] not in jc.CONTROLS or (only and case["name"] not in only):
            continue
        print(f"{label} · {case['name']} …", flush=True)
        for control in jc.CONTROLS[case["name"]]:
            result = jc.run_control(control, case["segments"], ask, st.embedding_similarity)
            rating = ((result.get("statement") or {}).get("support") or {}).get("confidence")
            if result["right"] is not None and rating is not None:
                pairs.append((float(rating), bool(result["right"])))
    return pairs


# --- report ------------------------------------------------------------------

def _share(value: Optional[float]) -> str:
    return "–" if value is None else f"{100 * value:.0f} %"


def section(title: str, pairs: Sequence[Pair], note: str = "") -> List[str]:
    lines = [f"## {title}", ""]
    if note:
        lines += [note, ""]
    if not pairs:
        return lines + ["No pairs.", ""]
    rows = reliability(pairs)
    top = sum(1 for c, _ in pairs if c >= EDGES[-1]) / len(pairs)
    lines += [f"**{gate(pairs)}.** {len(pairs)} pairs, {sum(r for _, r in pairs)} right; "
              f"Brier {brier(pairs):.3f}, ECE {ece(pairs):.3f}; {_share(top)} of ratings are 0.9 or higher.", "",
              "| Self-rating | n | Mean rating | Right | Share right (95 % CI) | Mean inside CI |",
              "|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['bin']} | {row['n']} | {row['mean']:.2f} | {row['right']} | "
                     f"{_share(row['share'])} ({_share(row['low'])}–{_share(row['high'])}) | "
                     f"{'yes' if row['covered'] else '**no**'} |")
    return lines + [""]


def write(out: Path, sources: List[str], sections: List[List[str]]) -> None:
    lines = [f"# Calibration of model self-ratings, {date.today()}", "",
             "`benchmarks/calibration.py`: pairs of (self-rating, was the result right). A rating may be shown as a "
             f"probability only when, on at least {MIN_PAIRS} pairs, ECE is at most {MAX_ECE} and every bin with "
             f"{MIN_BIN} or more pairs has its mean rating inside the 95 % Wilson interval of its share right.", "",
             "Sources: " + "; ".join(sources) + ".", "",
             "Limits: planted statements are not real ones, and reviewed rows are not a random sample (people review "
             "the lowest self-ratings first). A result holds for the model, prompt and material it was measured on.", ""]
    for body in sections:
        lines += body
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", action="append", default=[], help="label=base_url,model (repeatable): a judge to run")
    parser.add_argument("--only", nargs="+", help="negative-control case names")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--reports", nargs="+", type=Path, default=[], help="judge_control.py reports")
    parser.add_argument("--statements", type=Path,
                        help="a project's statements CSV with reviews (Analysis → project → \"Summary statements as CSV\")")
    parser.add_argument("--codings", type=Path,
                        help="a run's codings CSV with reviews (Analysis → project → run → \"Codings as CSV\")")
    parser.add_argument("--out", type=Path, help="report file (default: benchmarks/results/<date>-calibration.md, "
                                                 "never overwriting an earlier report)")
    args = parser.parse_args()
    if not (args.target or args.reports or args.statements or args.codings):
        parser.error("give at least one of --target, --reports, --statements, --codings")
    missing = [str(p) for p in [*args.reports, args.statements, args.codings] if p is not None and not p.is_file()]
    if missing:
        parser.error("file not found: " + ", ".join(missing))
    args.out = args.out or free_path(ROOT / "benchmarks" / "results" / f"{date.today()}-calibration.md")

    sources, sections = [], []
    if args.reports:
        merged: Dict[str, List[Pair]] = defaultdict(list)
        for path in args.reports:
            for judge, pairs in pairs_from_report(path.read_text(encoding="utf-8")).items():
                merged[judge] += pairs
        sources.append("negative-control reports " + ", ".join(p.name for p in args.reports))
        sections += [section(f"Support check · {judge} · earlier reports", pairs) for judge, pairs in sorted(merged.items())]
    for spec in args.target:
        pairs = pairs_from_controls(spec, args.only, args.timeout)
        label = spec.partition("=")[0]
        sources.append(f"negative control run now with {label}")
        sections.append(section(f"Support check · {label} · planted statements", pairs or [],
                                "" if pairs is not None else "Not reachable."))
    selected = "Only reviewed rows: people tend to review the lowest self-ratings first."
    if args.statements:
        sources.append(f"statement reviews in {args.statements.name}")
        sections += [section(f"Support check · {judge} · people's reviews", pairs, selected)
                     for judge, pairs in sorted(pairs_from_statements(_read_csv(args.statements)).items())]
    if args.codings:
        sources.append(f"coding reviews in {args.codings.name}")
        sections += [section(f"AI coding · {model} · people's reviews", pairs, selected)
                     for model, pairs in sorted(pairs_from_codings(_read_csv(args.codings)).items())]

    write(args.out, sources, sections)
    for body in sections:
        print(body[0], "·", next((l for l in body if l.startswith("**")), "no pairs"))
    print(f"\nReport: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
