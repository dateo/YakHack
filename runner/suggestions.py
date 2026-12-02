"""
Inductive category suggestions from a coding run (#52, slice 3).

While coding, the model notes for each unit what it says about the research
question that fits no category (the unit's "residual"). This module turns
those notes into proposed categories:

1. The notes, numbered, go to the model in batches that fit the context. It
   groups notes about the same thing and proposes a category per group: name,
   definition, coding rule, the note numbers it covers, and the note whose
   unit is the best anchor example. Notes that do not answer the research
   question (introductions, filler) are left out.
2. With several batches, the proposals are merged in one more request.
3. YakHack keeps a proposal only with at least MIN_SUPPORT units behind it,
   drops names the codebook already has, and takes the anchor example from
   the transcript itself (the named unit's words), never from the model.

People decide: accepting puts the category into the codebook draft (origin
"inductive"), possibly edited first; discarding keeps it out. Both are
recorded in the project's history. Nothing changes the codebook on its own.
After accepting, freezing a new version and coding again recodes the corpus
(the freeze endpoint can start that run).

Suggestions are stored with the run's documents (index yakhack-codings,
doc_type "suggestions", one per run).
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Callable, Dict, List, Optional, Sequence

SUGGESTIONS_PROMPT_VERSION = "suggest-2"  # editors' guidance and language (#53)
SUGGESTIONS_MAX_TOKENS = 1200
BATCH_CHARS = 6000
MIN_SUPPORT = 2
MAX_SUGGESTIONS = 8
ANCHOR_CHARS = 300
ANCHOR_MIN_WORDS = 8  # "Wir hatten auch einige" was picked once: too short to show a category


def residual_notes(units: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The units' residual notes, numbered from 1, each with its unit."""
    notes = [u for u in units if str(u.get("residual") or "").strip() and u.get("status") == "coded"]
    return [{"n": i, "note": str(u["residual"]).strip(), "unit": u} for i, u in enumerate(notes, 1)]


def batches(notes: Sequence[Dict[str, Any]], limit: Optional[int] = None) -> List[List[Dict[str, Any]]]:
    """The notes in groups of at most `limit` characters (default BATCH_CHARS), in order."""
    limit = BATCH_CHARS if limit is None else limit
    out: List[List[Dict[str, Any]]] = [[]]
    size = 0
    for note in notes:
        line = len(note["note"]) + 8
        if out[-1] and size + line > limit:
            out.append([])
            size = 0
        out[-1].append(note)
        size += line
    return [b for b in out if b]


def _codebook(categories: Sequence[Dict[str, Any]]) -> str:
    return "\n".join(f"- {c['name']}: {c.get('definition') or ''}" for c in categories) or "- (none yet)"


ANSWER_FORMAT = (
    'Answer with JSON only: {"categories": [{"name": "<short name>", "definition": "<one or two sentences>", '
    '"coding_rule": "<when to code it, and how to tell it from the existing categories>", '
    '"notes": [<numbers of the notes it covers>], "anchor": <number of the note that shows it best>}]}'
)


def suggest_prompt_parts(project: Dict[str, Any], categories: Sequence[Dict[str, Any]],
                         notes: Sequence[Dict[str, Any]], settings: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """The suggestion prompt in parts, as the coding prompt (#53): editors' guidance, then the fixed rules last."""
    settings = settings or {}
    guidance = str(settings.get("suggestion_guidance") or "").strip()
    language = str(settings.get("language") or "").strip()
    listed = "\n".join(f"{n['n']}. {n['note']}" for n in notes)
    parts = [{"kind": "fixed", "text": (
        "You help build the category system of a qualitative content analysis inductively. Below are notes "
        "on transcript passages that the existing categories did not cover.")}]
    if guidance:
        parts.append({"kind": "guidance", "key": "suggestion_guidance",
                      "text": f"Guidance from the project's editors:\n{guidance}"})
    parts += [
        {"kind": "material", "text": f"Research question: {project.get('research_question')}"},
        {"kind": "material", "text": f"Existing categories:\n{_codebook(categories)}"},
        {"kind": "material", "text": f"Notes:\n{listed}"},
        {"kind": "fixed", "text": (
            "Rules that always apply: group notes that are about the same thing and propose one new category per "
            "group. Only propose categories that help answer the research question; ignore notes about "
            "introductions, filler or the conversation itself. Do not repeat an existing category. At most "
            f"{MAX_SUGGESTIONS} categories, each covering at least {MIN_SUPPORT} notes."
            + (f" Write names, definitions and coding rules in {language}." if language else ""))},
        {"kind": "fixed", "text": ANSWER_FORMAT},
    ]
    return parts


def suggest_prompt(project: Dict[str, Any], categories: Sequence[Dict[str, Any]],
                   notes: Sequence[Dict[str, Any]], settings: Optional[Dict[str, Any]] = None) -> str:
    return "\n\n".join(p["text"] for p in suggest_prompt_parts(project, categories, notes, settings))


def merge_prompt(project: Dict[str, Any], categories: Sequence[Dict[str, Any]],
                 proposals: Sequence[Dict[str, Any]]) -> str:
    listed = "\n".join(
        f"- {p['name']}: {p['definition']} (rule: {p['coding_rule']}; notes {', '.join(map(str, p['notes']))}; "
        f"anchor {p['anchor']})" for p in proposals)
    return (
        "These category proposals for a qualitative content analysis came from separate parts of the material. "
        "Merge proposals that mean the same thing (combine their note numbers), keep the others, and drop "
        "any that repeat an existing category. Keep the note numbers exactly as given.\n\n"
        f"Research question: {project.get('research_question')}\n\n"
        f"Existing categories:\n{_codebook(categories)}\n\nProposals:\n{listed}\n\n{ANSWER_FORMAT}"
    )


def parse_proposals(reply: str, valid_notes: set) -> List[Dict[str, Any]]:
    """Proposals with a name and a definition, note numbers limited to those that exist."""
    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    out = []
    for item in data.get("categories") or [] if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:120]
        definition = str(item.get("definition") or "").strip()[:4000]
        if not name or not definition:
            continue
        notes = []
        for n in item.get("notes") or []:
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if n in valid_notes and n not in notes:
                notes.append(n)
        try:
            anchor = int(item.get("anchor"))
        except (TypeError, ValueError):
            anchor = None
        if anchor not in notes:
            anchor = notes[0] if notes else None
        out.append({"name": name, "definition": definition,
                    "coding_rule": str(item.get("coding_rule") or "").strip()[:4000], "notes": notes, "anchor": anchor})
    return out


def anchor_text(unit: Dict[str, Any]) -> str:
    """The anchor example: the unit's own words, cut at a sentence end near ANCHOR_CHARS."""
    text = " ".join(str(unit.get("text") or "").split())
    if len(text) <= ANCHOR_CHARS:
        return text
    cut = max(text.rfind(". ", 0, ANCHOR_CHARS), text.rfind("? ", 0, ANCHOR_CHARS), text.rfind("! ", 0, ANCHOR_CHARS))
    return text[:cut + 1] if cut > 40 else text[:ANCHOR_CHARS].rstrip() + "…"


def suggest(project: Dict[str, Any], categories: Sequence[Dict[str, Any]], units: Sequence[Dict[str, Any]],
            ask: Callable[[str], str], settings: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Proposed categories, each with the units behind it and an anchor example from the transcript."""
    notes = residual_notes(units)
    if not notes:
        return []
    by_n = {n["n"]: n for n in notes}
    proposals: List[Dict[str, Any]] = []
    for batch in batches(notes):
        proposals += parse_proposals(ask(suggest_prompt(project, categories, batch, settings)), {n["n"] for n in batch})
    if len(batches(notes)) > 1 and len(proposals) > 1:
        merged = parse_proposals(ask(merge_prompt(project, categories, proposals)), set(by_n))
        proposals = merged or proposals
    existing = {c["name"].casefold() for c in categories}
    out, names = [], set()
    for p in proposals:
        if len(p["notes"]) < MIN_SUPPORT or p["name"].casefold() in existing | names:
            continue
        names.add(p["name"].casefold())
        evidence = [by_n[n]["unit"] for n in p["notes"]]
        anchor = by_n[p["anchor"]]["unit"]
        if len(str(anchor.get("text") or "").split()) < ANCHOR_MIN_WORDS:
            anchor = max(evidence, key=lambda u: len(str(u.get("text") or "").split()))
        out.append({
            "suggestion_id": f"s{uuid.uuid4().hex[:10]}", "status": "open", "name": p["name"],
            "definition": p["definition"], "coding_rule": p["coding_rule"], "anchor_example": anchor_text(anchor),
            "anchor_unit_id": anchor["unit_id"], "origin": "inductive",
            "units": [{"unit_id": u["unit_id"], "episode_id": u.get("episode_id"), "start": u.get("start"),
                       "speaker": u.get("speaker"), "note": by_n[n]["note"]} for n, u in zip(p["notes"], evidence)],
        })
    return sorted(out, key=lambda s: len(s["units"]), reverse=True)[:MAX_SUGGESTIONS]


def find(suggestion_set: Optional[Dict[str, Any]], suggestion_id: str) -> Optional[Dict[str, Any]]:
    for s in (suggestion_set or {}).get("suggestions", []):
        if s["suggestion_id"] == suggestion_id:
            return s
    return None
