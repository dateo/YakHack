"""
Measures for comparing YakHack's output with a known reference.

Used by the end-to-end test and the benchmarks: word error rate for the
transcript, and simple speaker checks (how many speakers, and whether a
passage was attributed to the right one). No external dependency, so the
numbers are reproducible everywhere.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence

_PUNCT = re.compile(r"[^\w\s']", re.UNICODE)


def normalize_text(text: str) -> List[str]:
    """Lower-case words without punctuation; umlauts and ß are kept, ’ becomes '."""
    text = unicodedata.normalize("NFC", text or "").replace("’", "'").lower()
    text = _PUNCT.sub(" ", text)
    return [w.strip("'") for w in text.split() if w.strip("'")]


@dataclass(frozen=True)
class WerResult:
    wer: float
    substitutions: int
    deletions: int
    insertions: int
    reference_words: int

    def __str__(self) -> str:
        return (
            f"WER {self.wer:.1%} ({self.substitutions} substituted, {self.deletions} missing, "
            f"{self.insertions} extra of {self.reference_words} words)"
        )


def word_error_rate(reference: str, hypothesis: str) -> WerResult:
    """Levenshtein word error rate after normalize_text on both sides."""
    ref, hyp = normalize_text(reference), normalize_text(hypothesis)
    rows, cols = len(ref) + 1, len(hyp) + 1
    # cost, substitutions, deletions, insertions
    table = [[(0, 0, 0, 0)] * cols for _ in range(rows)]
    for i in range(1, rows):
        table[i][0] = (i, 0, i, 0)
    for j in range(1, cols):
        table[0][j] = (j, 0, 0, j)
    for i in range(1, rows):
        for j in range(1, cols):
            if ref[i - 1] == hyp[j - 1]:
                table[i][j] = table[i - 1][j - 1]
                continue
            sub, dele, ins = table[i - 1][j - 1], table[i - 1][j], table[i][j - 1]
            best = min(
                (sub[0] + 1, sub[1] + 1, sub[2], sub[3]),
                (dele[0] + 1, dele[1], dele[2] + 1, dele[3]),
                (ins[0] + 1, ins[1], ins[2], ins[3] + 1),
            )
            table[i][j] = best
    cost, s, d, n = table[-1][-1]
    return WerResult(wer=cost / max(1, len(ref)), substitutions=s, deletions=d, insertions=n, reference_words=len(ref))


def distinct_speakers(segments: Iterable[Dict]) -> int:
    """Number of distinct non-empty speaker labels."""
    return len({str(s.get("speaker") or "").strip() for s in segments} - {""})


def overlap_seconds(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def speaker_at(segments: Sequence[Dict], start: float, end: float) -> str:
    """The speaker whose segments overlap [start, end] the most ('' if none)."""
    totals: Dict[str, float] = {}
    for s in segments:
        o = overlap_seconds(start, end, float(s.get("start", 0)), float(s.get("end", 0)))
        if o > 0:
            totals[s.get("speaker", "")] = totals.get(s.get("speaker", ""), 0.0) + o
    return max(totals, key=totals.get) if totals else ""


__all__ = ["WerResult", "distinct_speakers", "normalize_text", "overlap_seconds", "speaker_at", "word_error_rate"]
