"""
Is a stored quote still in the transcript? (#51: every quote shown occurs verbatim in the
current transcript)

Quotes are cut from the transcript when a summary, a chat answer or a coding is made, and
stored. Transcribing the recording again replaces its segments in place: a segment id then
names other words, and the stored quote may be gone. So a quote is looked up by its words,
near its time (the audio is the same), and marked changed when it is not found there.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

TOLERANCE_SECONDS = 5.0  # a new transcription cuts its segments at slightly other times


def _words(text: Any) -> str:
    return " ".join(str(text or "").split())


def _text(segment: Dict[str, Any]) -> str:
    return _words(segment.get("text_current") or segment.get("text"))


def find_quote(quote: str, segments: Sequence[Dict[str, Any]], start: Any, end: Any = None) -> Optional[List[Dict[str, Any]]]:
    """The fewest consecutive segments near that time that hold the quote word for word; None when it is gone."""
    wanted = _words(quote)
    begin = float(start or 0.0)
    finish = max(begin, float(end or 0.0))
    near = [s for s in segments if _text(s) and float(s.get("start") or 0.0) <= finish + TOLERANCE_SECONDS
            and float(s.get("end") or s.get("start") or 0.0) >= begin - TOLERANCE_SECONDS]
    if not wanted:
        return None
    for length in range(1, len(near) + 1):
        runs = [near[i:i + length] for i in range(len(near) - length + 1)]
        found = [run for run in runs if wanted in " ".join(_text(s) for s in run)]
        if found:
            return min(found, key=lambda run: abs(float(run[0].get("start") or 0.0) - begin))
    return None


def mark_changed(evidence: Sequence[Dict[str, Any]], segments: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The evidence, with changed: True on every passage whose quote the transcript no longer has."""
    return [e if find_quote(e.get("quote", ""), segments, e.get("start"), e.get("end")) else {**e, "changed": True}
            for e in evidence]


def mark_answer(doc: Dict[str, Any], transcripts: Dict[str, Sequence[Dict[str, Any]]]) -> Dict[str, Any]:
    """
    A saved chat answer with its passages, and the statements citing them, marked the same way.
    transcripts: the current segments per episode; episodes not in it are left unmarked.
    """
    changed, sources = set(), []
    for source in doc.get("sources") or []:
        segments = transcripts.get(str(source.get("episode_id") or ""))
        if segments is not None and not source.get("kind") and not find_quote(
                source.get("text", ""), segments, source.get("start"), source.get("end")):
            changed.add(source.get("number"))
            source = {**source, "changed": True}
        sources.append(source)
    statements = [{**s, "evidence": [{**e, "changed": True} if e.get("passage") in changed else e
                                     for e in s.get("evidence") or []]} for s in doc.get("statements") or []]
    return {**doc, "sources": sources, "statements": statements}


__all__ = ["find_quote", "mark_answer", "mark_changed"]
