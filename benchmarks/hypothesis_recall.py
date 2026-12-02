"""
How many relevant passages does a hypothesis check find? (#54: at least 80 %)

Compares a list of passages people marked as relevant to a hypothesis (made from the
transcripts before running the check) with the passages the check returned:

- found by the search: the check returned a passage of that episode starting within
  --tolerance seconds of the listed time (the #54 target);
- judged relevant: that passage was also judged supports, contradicts or neutral.

The list is a CSV with the columns episode_id and time ("12:34", "1:02:05" or seconds).
Only episodes on the list count, so the people can mark a few episodes thoroughly.

    venv/bin/python benchmarks/hypothesis_recall.py --project p… --hypothesis h… --list relevant.csv
    YAKHACK_E2E_TOKEN=… venv/bin/python benchmarks/hypothesis_recall.py --api https://yakhack.example/api …

The API runs with sign-in off, or YAKHACK_E2E_TOKEN holds an access token.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

COUNTED = ("supports", "contradicts", "neutral")


def seconds(value: str) -> float:
    """"12:34" -> 754, "1:02:05" -> 3725, "754.5" -> 754.5."""
    parts = [float(p) for p in str(value).strip().split(":")]
    total = 0.0
    for part in parts:
        total = total * 60 + part
    return total


def read_list(path: Path) -> List[Tuple[str, float]]:
    with path.open(encoding="utf-8-sig") as fh:
        sample = fh.read(2048)
        fh.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample else csv.excel
        rows = list(csv.DictReader(fh, dialect=dialect))
    if not rows or not {"episode_id", "time"} <= set(rows[0]):
        raise SystemExit(f"{path} needs the columns episode_id and time.")
    return [(r["episode_id"].strip(), seconds(r["time"])) for r in rows if r.get("episode_id", "").strip()]


def recall(listed: Sequence[Tuple[str, float]], passages: Sequence[Dict], tolerance: float) -> Dict:
    """Per listed passage: found by the search, and judged relevant."""
    found = judged = 0
    missed = []
    for episode_id, start in listed:
        near = [p for p in passages if p.get("episode_id") == episode_id
                and abs(float(p.get("start") or 0) - start) <= tolerance]
        if near:
            found += 1
            judged += any(p.get("judgement", {}).get("verdict") in COUNTED for p in near)
        else:
            missed.append((episode_id, start))
    n = len(listed)
    return {"listed": n, "found": found, "judged": judged, "recall": found / n if n else None,
            "judged_recall": judged / n if n else None, "missed": missed}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default=os.getenv("YAKHACK_E2E_API", "http://127.0.0.1:8000"))
    parser.add_argument("--project", required=True)
    parser.add_argument("--hypothesis", required=True)
    parser.add_argument("--list", required=True, type=Path)
    parser.add_argument("--tolerance", type=float, default=5.0, help="seconds between a listed time and a passage's start")
    args = parser.parse_args()

    import httpx

    token = os.getenv("YAKHACK_E2E_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    check = httpx.get(f"{args.api.rstrip('/')}/analysis/projects/{args.project}/hypotheses/{args.hypothesis}",
                      headers=headers, timeout=60).raise_for_status().json()
    if check.get("status") != "done":
        print(f"The check is {check.get('status')}; wait until it is done.")
        return 1
    listed = read_list(args.list)
    result = recall(listed, check.get("passages") or [], args.tolerance)
    print(f"Statement: {check['statement']}")
    print(f"Listed relevant passages: {result['listed']} in {len({e for e, _ in listed})} episodes")
    if result["recall"] is None:
        return 1
    print(f"Found by the search: {result['found']} ({result['recall']:.0%}); target at least 80 %: "
          f"{'met' if result['recall'] >= 0.8 else 'missed'}")
    print(f"Also judged relevant: {result['judged']} ({result['judged_recall']:.0%})")
    for episode_id, start in result["missed"]:
        minutes, secs = divmod(int(start), 60)
        print(f"  missed: {episode_id} {minutes}:{secs:02d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
