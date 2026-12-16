"""
CSV exports of an analysis project (#54): what a thesis or a spreadsheet takes on.

- Codings of a run: one row per coding (category, quote, speaker, episode, time) with
  its review state and reason, the codebook version, model and prompt version, and a
  citation in the project's style. Codings the AI made are listed with their review;
  categories a reviewer added appear as their own rows. Codes whose quote was not in
  the unit (no evidence) are left out, as they never counted. The model's confidence
  is its rating of itself, with its band (high ≥ 0.8, medium ≥ 0.6, low), and the
  temperature the run recorded.
- Summary statements of the corpus' episodes: one row per statement with its
  automatic check (result, the checking model's rating of itself and its band, the
  quote check, citation numbers that named no passage, passages found nearby, the
  checking model and its prompt version), its cited passages and quotes, its review
  and a citation.

Both open in spreadsheets: UTF-8 with a byte order mark, comma or semicolon (for a
German Excel) between fields.
"""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, Iterable, List, Optional, Sequence

from runner.citations import cite, clock
from runner.current_quotes import find_quote

CODING_COLUMNS = [
    "project", "run_id", "codebook_version", "unit_id", "podcast", "episode_id", "episode", "published", "start_seconds",
    "time", "speaker", "category_id", "category", "origin", "quote", "quote_current", "confidence", "confidence_band", "review", "review_reason",
    "reviewer", "reviewed_at", "counts_after_review", "model", "prompt_version", "temperature", "citation", "reference",
]
STATEMENT_COLUMNS = [
    "podcast", "episode_id", "episode", "published", "number", "statement", "check", "check_confidence",
    "check_band", "quote_check", "invented_citations", "found_nearby", "judge_model", "judge_prompt_version", "passages", "quotes", "quotes_current", "review", "review_reason", "reviewer", "reviewed_at", "review_outdated", "citation", "reference",
]


# the UI's bands for a model's rating of itself (web/src/lib/evidence.ts): not probabilities
BAND_LIMITS = (("high", 0.8), ("medium", 0.6))


def band(confidence: Optional[float]) -> str:
    if confidence is None:
        return ""
    return next((name for name, limit in BAND_LIMITS if confidence >= limit), "low")


def _csv(columns: Sequence[str], rows: Iterable[Dict[str, Any]], delimiter: str = ",") -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(columns), delimiter=delimiter, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: "" if v is None else v for k, v in row.items()})
    return "﻿" + out.getvalue()


def coding_rows(project: Dict[str, Any], run: Dict[str, Any], categories: Sequence[Dict[str, Any]],
                units: Sequence[Dict[str, Any]], reviews: Dict[str, Dict[str, Any]],
                episodes: Dict[str, Dict[str, Any]],
                transcripts: Optional[Dict[str, Sequence[Dict[str, Any]]]] = None) -> List[Dict[str, Any]]:
    """transcripts: the current segments per episode, to say whether a coded unit's words are still there."""
    names = {c["id"]: c["name"] for c in categories}
    style = project.get("citation_style") or "apa"
    rows = []
    for unit in units:
        if unit.get("status") != "coded":
            continue
        review = reviews.get(unit["unit_id"]) or {}
        decisions = {d["category_id"]: d for d in review.get("decisions", [])}
        episode = episodes.get(unit.get("episode_id")) or {"podcast_name": unit.get("podcast_name"),
                                                             "title": unit.get("episode_title")}
        citation = cite(style, episode, unit.get("start"))
        segments = (transcripts or {}).get(unit.get("episode_id"))
        base = {
            "quote_current": "" if segments is None else (
                "yes" if find_quote(unit.get("text", ""), segments, unit.get("start"), unit.get("end")) else "no"),
            "project": project.get("title"), "run_id": run["run_id"], "codebook_version": run.get("version"),
            "unit_id": unit["unit_id"], "podcast": episode.get("podcast_name"), "episode_id": unit.get("episode_id"),
            "episode": episode.get("title") or unit.get("episode_title"), "published": episode.get("published_at"),
            "start_seconds": round(float(unit.get("start") or 0), 1), "time": clock(unit.get("start")),
            "speaker": unit.get("speaker"), "model": run.get("model"), "prompt_version": run.get("prompt_version"),
            "temperature": run.get("temperature"),
            "citation": citation["in_text"], "reference": citation["reference"],
            "reviewer": review.get("reviewer"), "reviewed_at": review.get("reviewed_at"),
        }
        for code in unit.get("codes") or []:
            decision = decisions.get(code["category_id"])
            rows.append({**base, "category_id": code["category_id"], "category": names.get(code["category_id"],
                                                                                       code.get("category_name")),
                         "origin": "ai", "quote": code.get("quote"), "confidence": code.get("confidence"),
                         "confidence_band": band(code.get("confidence")),
                         "review": decision["verdict"] if decision else ("open" if not review else "not decided"),
                         "review_reason": (decision or {}).get("reason"),
                         "counts_after_review": "no" if decision and decision["verdict"] == "rejected" else "yes"})
        for cid, decision in decisions.items():
            if decision["verdict"] == "added":
                rows.append({**base, "category_id": cid, "category": names.get(cid, cid), "origin": "reviewer",
                             "quote": unit.get("text"), "confidence": None, "confidence_band": "", "review": "added",
                             "review_reason": decision.get("reason"), "counts_after_review": "yes"})
    return rows


def codings_csv(*args: Any, delimiter: str = ",") -> str:
    return _csv(CODING_COLUMNS, coding_rows(*args), delimiter)


def statement_rows(episodes: Sequence[Dict[str, Any]], style: str) -> List[Dict[str, Any]]:
    """episodes: episode details (runner/library.py) with their statements and reviews attached."""
    rows = []
    for episode in episodes:
        meta = {"podcast_name": episode.get("podcast_name"), "title": episode.get("title"),
                "published_at": episode.get("published_at")}
        judge = (episode.get("provenance") or {}).get("support_check") or {}
        for n, statement in enumerate(episode.get("summary_statements") or [], start=1):
            evidence = statement.get("evidence") or []
            support = statement.get("support") or {}
            review = statement.get("review") or {}
            first = evidence[0]["start"] if evidence else 0
            citation = cite(style, meta, first)
            rows.append({
                "podcast": meta["podcast_name"], "episode_id": episode.get("episode_id"), "episode": meta["title"],
                "published": meta["published_at"], "number": n, "statement": statement.get("text"),
                "check": statement.get("status"), "check_confidence": support.get("confidence"),
                "check_band": band(support.get("confidence")),
                "quote_check": (statement.get("quote_check") or {}).get("status"),
                "invented_citations": " ".join(f"[{n}]" for n in statement.get("invented_citations") or []),
                "found_nearby": " | ".join(clock(e.get("start")) for e in evidence if e.get("snapped")),
                "judge_model": judge.get("model") if support else None,
                "judge_prompt_version": judge.get("prompt_version") if support else None,
                "passages": " | ".join(clock(e.get("start")) for e in evidence),
                "quotes": " | ".join(str(e.get("quote") or "") for e in evidence),
                "quotes_current": "" if not evidence else ("no" if any(e.get("changed") for e in evidence) else "yes"),
                "review": review.get("verdict") or "open", "review_reason": review.get("reason"),
                "reviewer": review.get("reviewer"), "reviewed_at": review.get("reviewed_at"),
                "review_outdated": "yes" if review.get("outdated") else ("no" if review else ""),
                "citation": citation["in_text"] if evidence else "", "reference": citation["reference"],
            })
    return rows


def statements_csv(episodes: Sequence[Dict[str, Any]], style: str, delimiter: str = ",") -> str:
    return _csv(STATEMENT_COLUMNS, statement_rows(episodes, style), delimiter)
