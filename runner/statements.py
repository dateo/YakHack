"""
Statements with proof (#51): every sentence YakHack writes about an episode
names the passages it rests on, and is checked.

1. The model reads the transcript as numbered passages, "[12] Anna: …", and
   must put the numbers after each sentence: "… [12, 15]".
2. The reply is split into statements; the numbers become evidence. The quote
   of a piece of evidence is cut out of the transcript by YakHack, never taken
   from the model, so it cannot be invented.
3. Quote check: words the model puts in quotation marks must occur in a cited
   passage (normalised), otherwise the statement is marked.
4. Support check: a short request per statement and passage asks whether the
   passage supports it, contradicts it or does not address it.

A statement keeps its text, evidence (segment index, speaker, start, end,
quote), quote check, support results, an overall status and a review field
for the people who check it later (#53).

    SUPPORT_CHECK          "off" turns the support check off (default on)
    SUPPORT_CHECK_PASSAGES at most this many cited passages checked per statement (default 3)
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

SUPPORT_PROMPT_VERSION = "support-1"
SUPPORT_MAX_TOKENS = 80
CITATION = re.compile(r"\s*\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÄÖÜ\"„»(0-9*-])")
CITE_AFTER_STOP = re.compile(r"([.!?…])((?:\s*\[\d+(?:\s*[-–,]\s*\d+)*\])+)")
QUOTED = re.compile(r"[„\"»“]([^„\"»“”«]{6,}?)[“\"«”]")
VERDICTS = ("supports", "contradicts", "not_addressed")

CITE_INSTRUCTION_DE = (
    "Belege jeden Satz: setze direkt nach jedem Satz die Nummern der Passagen in eckige Klammern, "
    "auf die er sich stützt, z. B. [12] oder [12, 15]. Verwende nur Nummern, die im Transkript stehen; "
    "erfinde keine. Ein Satz, der sich auf keine Passage stützt, gehört nicht in die Zusammenfassung."
)
KEEP_CITATIONS_DE = (
    "Die Zusammenfassungen tragen Passagennummern in eckigen Klammern. Übernimm sie unverändert hinter jeden "
    "Satz, der sich darauf stützt; erfinde keine neuen."
)


# --- passages ---------------------------------------------------------------------


def speaker_of(segment: Dict[str, Any]) -> str:
    return str(segment.get("speaker_name") or segment.get("speaker") or "").strip()


def segment_text(segment: Dict[str, Any]) -> str:
    return " ".join(str(segment.get("text_current") or segment.get("text") or "").split())


def numbered_passages(segments: Sequence[Dict[str, Any]]) -> str:
    """The transcript as the model reads it: one line per segment, "[n] Speaker: text" (n = index + 1)."""
    lines = []
    for index, segment in enumerate(segments):
        text = segment_text(segment)
        if text:
            speaker = speaker_of(segment)
            lines.append(f"[{index + 1}] {speaker}: {text}" if speaker else f"[{index + 1}] {text}")
    return "\n".join(lines)


# --- statements -------------------------------------------------------------------------


def _numbers(spec: str) -> List[int]:
    numbers: List[int] = []
    for part in re.split(r"\s*,\s*", spec):
        if re.search(r"[-–]", part):
            low, high = (int(x) for x in re.split(r"\s*[-–]\s*", part)[:2])
            if 0 < high - low <= 20:
                numbers.extend(range(low, high + 1))
            else:
                numbers.extend([low, high])
        elif part.strip().isdigit():
            numbers.append(int(part))
    return list(dict.fromkeys(numbers))


def strip_citations(text: str) -> str:
    """The text as people read it, without the passage numbers."""
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", CITATION.sub("", text)).strip()


def split_statements(text: str) -> List[Tuple[str, List[int]]]:
    """Sentences with the passage numbers cited in or right after them; headings and empty lines are skipped."""
    found: List[Tuple[str, List[int]]] = []
    for line in text.splitlines():
        line = line.strip().lstrip("-*• ").strip()
        if not line or line.startswith("#"):
            continue
        line = CITE_AFTER_STOP.sub(r"\2\1", line)  # "… Satz. [3]" -> "… Satz [3]." so it stays with its sentence
        for sentence in SENTENCE_END.split(line):
            numbers = [n for match in CITATION.finditer(sentence) for n in _numbers(match.group(1))]
            clean = strip_citations(sentence)
            if len(clean) >= 3:
                found.append((clean, list(dict.fromkeys(numbers))))
    return found


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def quote_check(statement: str, quotes: Iterable[str]) -> Dict[str, Any]:
    """Words the statement puts in quotation marks must occur in a cited passage."""
    quoted = [q.strip() for q in QUOTED.findall(statement) if q.strip()]
    if not quoted:
        return {"status": "none", "missing": []}
    haystack = " ".join(_norm(q) for q in quotes)
    missing = [q for q in quoted if _norm(q) not in haystack]
    return {"status": "failed" if missing else "passed", "missing": missing}


# --- support check ---------------------------------------------------------------------


def support_prompt(statement: str, passage: str, speaker: str) -> str:
    return (
        "You check a claim against a transcript passage. Answer ONLY with JSON: "
        '{"verdict": "supports" | "contradicts" | "not_addressed", "confidence": 0.0-1.0}.\n'
        "supports: the passage states or clearly implies the claim. contradicts: it says the opposite. "
        "not_addressed: it says nothing about the claim, or too little to tell.\n\n"
        f"Claim: {statement}\n\nPassage ({speaker or 'unknown speaker'}): {passage}\n\nJSON:"
    )


def parse_support(reply: str) -> Dict[str, Any]:
    """The verdict and confidence from a reply; anything unreadable counts as unchecked."""
    text = (reply or "").strip()
    verdict, confidence = None, None
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            data = json.loads(match.group(0))
            verdict = str(data.get("verdict", "")).strip().lower().replace(" ", "_")
            confidence = data.get("confidence")
        except (ValueError, AttributeError):
            pass
    if verdict not in VERDICTS:
        lowered = text.lower()
        verdict = next((v for v in VERDICTS if v in lowered or v.replace("_", " ") in lowered), None)
    try:
        confidence = max(0.0, min(1.0, float(confidence))) if confidence is not None else None
    except (TypeError, ValueError):
        confidence = None
    return {"verdict": verdict or "unchecked", "confidence": confidence}


def support_enabled(env: Optional[Dict[str, str]] = None) -> bool:
    env = os.environ if env is None else env
    return (env.get("SUPPORT_CHECK") or "on").strip().lower() not in ("off", "0", "false", "no")


def overall(statement: Dict[str, Any]) -> str:
    """
    One status per statement: uncited (no passage), quote_failed, supported (a passage supports it),
    contradicted (a passage contradicts it, none supports), unsupported (checked, none supports),
    unchecked (the check was off or failed).
    """
    if not statement["evidence"]:
        return "uncited"
    if statement["quote_check"]["status"] == "failed":
        return "quote_failed"
    checked = [e.get("support", {}).get("verdict") for e in statement["evidence"]]
    checked = [v for v in checked if v in VERDICTS]
    if "supports" in checked:
        return "supported"
    if "contradicts" in checked:
        return "contradicted"
    return "unsupported" if checked else "unchecked"


def build_statements(
    text: str,
    segments: Sequence[Dict[str, Any]],
    ask: Optional[Callable[[str], str]] = None,
    max_passages: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Statements from a cited reply. ask(prompt) runs the support check (None: no check);
    citation numbers outside the transcript are dropped as invented.
    """
    if max_passages is None:
        max_passages = int(os.getenv("SUPPORT_CHECK_PASSAGES") or 3)
    statements = []
    for sentence, numbers in split_statements(text):
        evidence = []
        invented = []
        for number in numbers:
            index = number - 1
            if 0 <= index < len(segments) and segment_text(segments[index]):
                segment = segments[index]
                evidence.append({
                    "segment_index": index,
                    "speaker": speaker_of(segment),
                    "start": float(segment.get("start") or 0.0),
                    "end": float(segment.get("end") or 0.0),
                    "quote": segment_text(segment),  # cut by YakHack, never the model's words
                })
            else:
                invented.append(number)
        statement = {
            "text": sentence,
            "evidence": evidence,
            "invented_citations": invented,
            "quote_check": quote_check(sentence, [e["quote"] for e in evidence]),
            "review": {"status": "not_reviewed"},
        }
        if ask is not None:
            for item in evidence[:max_passages]:
                try:
                    item["support"] = parse_support(ask(support_prompt(sentence, item["quote"], item["speaker"])))
                except Exception:  # noqa: BLE001 - one failed check leaves that passage unchecked
                    item["support"] = {"verdict": "unchecked", "confidence": None}
        statement["status"] = overall(statement)
        statements.append(statement)
    return statements


def summary_counts(statements: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for statement in statements:
        counts[statement["status"]] = counts.get(statement["status"], 0) + 1
    return counts


__all__ = [
    "CITE_INSTRUCTION_DE", "KEEP_CITATIONS_DE", "SUPPORT_PROMPT_VERSION", "build_statements", "numbered_passages",
    "parse_support", "quote_check", "split_statements", "strip_citations", "summary_counts", "support_enabled",
]
