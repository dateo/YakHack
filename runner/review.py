"""
Review queue for AI codings (#53, slice 2): the AI proposes, people decide.

A reviewer goes through a run's coded units and decides per category:

    accepted   the AI's code is right
    rejected   the AI's code is wrong (with a reason: why it does not fit)
    added      the AI missed a category that applies (a reason helps)

A correction ("another category") is one rejection plus one addition in the same
decision. Each decision is stored with who made it and when; a later decision on
the same unit replaces it, and the earlier one is kept in the unit's review history.
The final categories of a reviewed unit are the AI's minus the rejected plus the
added ones. Accepted codes and rejections with their reasons feed the next codebook
version as examples and counter-examples (slice 3).

Filters: category, episode, review state (open, reviewed, accepted, corrected,
rejected), and confidence at most a value, so the least certain codes come first.

Storage: index yakhack-codings, doc_type "review", one document per run and unit.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence

VERDICTS = ("accepted", "rejected", "added")
STATES = ("open", "reviewed", "accepted", "corrected", "rejected")


class ReviewError(ValueError):
    pass


def validate_decisions(decisions: Any, unit: Dict[str, Any], category_ids: Iterable[str]) -> List[Dict[str, Any]]:
    """
    Decisions for one unit: accepted or rejected only for categories the AI coded, added
    only for categories it did not, each category once, from the run's codebook version.
    A rejection needs a reason.
    """
    if not isinstance(decisions, list) or not decisions:
        raise ReviewError("Give at least one decision.")
    known = set(category_ids)
    coded = set(unit.get("category_ids") or [])
    out, seen = [], set()
    for raw in decisions:
        if not isinstance(raw, dict):
            raise ReviewError("Each decision must be an object.")
        cid = str(raw.get("category_id") or "")
        verdict = str(raw.get("verdict") or "")
        reason = str(raw.get("reason") or "").strip()[:1000]
        if cid not in known:
            raise ReviewError(f"{cid or 'An empty id'} is not a category of this run's codebook version.")
        if cid in seen:
            raise ReviewError(f"Two decisions for category {cid}.")
        seen.add(cid)
        if verdict not in VERDICTS:
            raise ReviewError(f"verdict must be one of {', '.join(VERDICTS)}.")
        if verdict in ("accepted", "rejected") and cid not in coded:
            raise ReviewError(f"The AI did not code {cid} here: it can only be added.")
        if verdict == "added" and cid in coded:
            raise ReviewError(f"The AI already coded {cid} here: accept or reject it.")
        if verdict == "rejected" and not reason:
            raise ReviewError("A rejection needs a reason: why the category does not fit.")
        out.append({"category_id": cid, "verdict": verdict, "reason": reason})
    return out


def final_categories(unit: Dict[str, Any], decisions: Sequence[Dict[str, Any]]) -> List[str]:
    rejected = {d["category_id"] for d in decisions if d["verdict"] == "rejected"}
    added = [d["category_id"] for d in decisions if d["verdict"] == "added"]
    return sorted((set(unit.get("category_ids") or []) - rejected) | set(added))


def state_of(review: Optional[Dict[str, Any]]) -> str:
    """open (not reviewed), accepted (nothing changed), rejected (only rejections), corrected (anything else)."""
    if not review:
        return "open"
    verdicts = {d["verdict"] for d in review.get("decisions", [])}
    if verdicts <= {"accepted"}:
        return "accepted"
    if verdicts == {"rejected"}:
        return "rejected"
    return "corrected"


def review_doc(unit: Dict[str, Any], decisions: List[Dict[str, Any]], reviewer: str, now: str,
               previous: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    history = list((previous or {}).get("history", []))
    if previous:
        history.append({k: previous[k] for k in ("decisions", "reviewer", "reviewed_at", "final_category_ids")})
    return {"doc_type": "review", "project_id": unit["project_id"], "run_id": unit["run_id"], "unit_id": unit["unit_id"],
            "episode_id": unit.get("episode_id"), "decisions": decisions, "reviewer": reviewer, "reviewed_at": now,
            "final_category_ids": final_categories(unit, decisions), "history": history}


def queue(units: Sequence[Dict[str, Any]], reviews: Dict[str, Dict[str, Any]], *, category_id: Optional[str] = None,
          episode_id: Optional[str] = None, state: Optional[str] = None, max_confidence: Optional[float] = None,
          include_uncoded: bool = False) -> List[Dict[str, Any]]:
    """
    The units to review, each with its review (if any) and state. By default only units
    the AI coded; include_uncoded also lists the others, to find missed categories.
    With max_confidence, units whose lowest code confidence is at most that, least
    certain first; otherwise transcript order.
    """
    if state and state not in STATES:
        raise ReviewError(f"state must be one of {', '.join(STATES)}.")
    out = []
    for u in units:
        if u.get("status") != "coded":
            continue
        codes = u.get("codes") or []
        if not codes and not include_uncoded and not (reviews.get(u["unit_id"]) or {}).get("final_category_ids"):
            continue
        if category_id and category_id not in (u.get("category_ids") or []) and category_id not in (
                (reviews.get(u["unit_id"]) or {}).get("final_category_ids") or []):
            continue
        if episode_id and u.get("episode_id") != episode_id:
            continue
        review = reviews.get(u["unit_id"])
        s = state_of(review)
        if state and not (s == state or (state == "reviewed" and s != "open")):
            continue
        confidences = [c["confidence"] for c in codes if c.get("confidence") is not None]
        lowest = min(confidences) if confidences else None
        if max_confidence is not None and (lowest is None or lowest > max_confidence):
            continue
        out.append({**u, "review": review, "state": s, "lowest_confidence": lowest})
    if max_confidence is not None:
        out.sort(key=lambda x: x["lowest_confidence"])
    return out


def summary(units: Sequence[Dict[str, Any]], reviews: Dict[str, Dict[str, Any]],
            categories: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Progress and, per category, how often its codes were accepted, rejected or added."""
    coded = [u for u in units if u.get("status") == "coded" and u.get("codes")]
    per = {c["id"]: {"category_id": c["id"], "name": c["name"], "accepted": 0, "rejected": 0, "added": 0}
           for c in categories}
    for review in reviews.values():
        for d in review.get("decisions", []):
            if d["category_id"] in per:
                per[d["category_id"]][d["verdict"]] += 1
    return {"coded_units": len(coded), "reviewed": sum(u["unit_id"] in reviews for u in coded),
            "reviewed_total": len(reviews), "categories": list(per.values())}


def learning_example(unit: Dict[str, Any], review: Dict[str, Any], category_id: str, kind: str) -> tuple:
    """
    The example a reviewed decision gives (#53): an accepted or added category is an
    example, with the AI's quote or the unit's words; a rejected one a counter-example
    with the reviewer's reason. Raises ValueError when the decision does not fit the kind.
    """
    decision = next((d for d in review.get("decisions", []) if d["category_id"] == category_id), None)
    if kind not in ("example", "counter_example"):
        raise ValueError("kind must be example or counter_example.")
    if decision is None:
        raise ValueError("There is no review decision on this category for this unit.")
    wanted = ("accepted", "added") if kind == "example" else ("rejected",)
    if decision["verdict"] not in wanted:
        raise ValueError(f"A {decision['verdict']} code cannot be a{'n example' if kind == 'example' else ' counter-example'}.")
    code = next((c for c in unit.get("codes") or [] if c["category_id"] == category_id), None)
    text = (code or {}).get("quote") or unit.get("text") or ""
    example = {"text": text, "source": {"run_id": unit.get("run_id"), "unit_id": unit.get("unit_id"),
                                        "episode_id": unit.get("episode_id"), "start": unit.get("start"),
                                        "reviewer": review.get("reviewer")}}
    if kind == "counter_example":
        example["reason"] = decision.get("reason") or ""
    return ("examples" if kind == "example" else "counter_examples"), example
