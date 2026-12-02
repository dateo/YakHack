"""
Results of a questionnaire version, and its answers as CSV (#85, slice 3).

Results count per question: how many answered it, each option, the 1-5 scale with its
distribution and mean, and the free-text answers. They name nobody. Single answers
(with who answered) are for reviewers and above; viewers see the results only once an
editor has published them (runner/questionnaires.py, ``results_published``).

The CSV has one row per answer and one column per question, opens in spreadsheets
(UTF-8 with a byte order mark; comma, or semicolon for a German Excel), and defuses
answers that a spreadsheet would run as a formula.
"""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional, Sequence

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def results(questions: Sequence[Dict[str, Any]], answers: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Counts per question for the answers given (all of one version)."""
    out = []
    for q in questions:
        qid = q["question_id"]
        given = [a["values"][qid] for a in answers if qid in (a.get("values") or {})]
        item: Dict[str, Any] = {"question_id": qid, "text": q["text"], "kind": q["kind"], "answered": len(given)}
        if q["kind"] in ("single", "multiple"):
            counts = {o: 0 for o in q.get("options", [])}
            for value in given:
                for option in (value if isinstance(value, list) else [value]):
                    if option in counts:
                        counts[option] += 1
            item["options"] = [{"option": o, "count": n} for o, n in counts.items()]
        elif q["kind"] == "scale":
            distribution = {n: 0 for n in range(1, 6)}
            for value in given:
                if value in distribution:
                    distribution[value] += 1
            item["scale"] = [{"value": n, "count": c} for n, c in distribution.items()]
            item["mean"] = round(sum(n * c for n, c in distribution.items()) / len(given), 2) if given else None
            item["low_label"], item["high_label"] = q.get("low_label", ""), q.get("high_label", "")
        else:
            item["texts"] = [v for v in given if isinstance(v, str)]
        out.append(item)
    return {"answers": len(answers), "questions": out}


def _cell(value: Any) -> str:
    if value is None:
        return ""
    text = "; ".join(value) if isinstance(value, list) else str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def answers_csv(questionnaire: Dict[str, Any], version: int, questions: Sequence[Dict[str, Any]],
                answers: Sequence[Dict[str, Any]], episode_titles: Optional[Dict[str, str]] = None,
                delimiter: str = ",") -> str:
    """One row per answer; the question columns are headed by their text."""
    titles = episode_titles or {}
    header = ["questionnaire", "version", "answer_id", "answered_at", "respondent", "episode_id", "episode"]
    header += [f"{i}. {q['text']}" for i, q in enumerate(questions, 1)]
    out = io.StringIO()
    writer = csv.writer(out, delimiter=delimiter)
    writer.writerow([_cell(h) for h in header])
    for a in answers:
        values = a.get("values") or {}
        row = [questionnaire.get("title"), version, a.get("answer_id"), a.get("answered_at"), a.get("respondent"),
               a.get("episode_id"), titles.get(a.get("episode_id") or "", "")]
        row += [values.get(q["question_id"]) for q in questions]
        writer.writerow([_cell(v) for v in row])
    return "﻿" + out.getvalue()
