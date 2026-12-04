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
    SUPPORT_CHECK_CHARS    at most this many characters of passages per check (default 3000)
    SUPPORT_CHECK_MODEL    the model that judges (default gemma3:4b, whatever writes the summary)
    SUPPORT_SNAP_WINDOW    passages searched on each side of a citation for a better match (default 3, 0 = off)

Citation snapping: models often cite one to three passages next to the right
one. Within SUPPORT_SNAP_WINDOW of the cited passages, the (at most two)
uncited passages at least as similar to the statement as the best cited one
are read by the check too; when it finds the statement supported, they are
added as evidence marked "snapped".

The check looks at a statement's cited passages TOGETHER, in transcript order,
with one neighbouring passage on each side as context: a sentence usually
rests on several consecutive passages (subtitle lines, half sentences), and
judged one by one each "does not address" all of it (comparison of 2026-12-01).
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

SUPPORT_PROMPT_VERSION = "support-4"  # context reaches SUPPORT_CONTEXT_WORDS words on each side of a citation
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
    "Die Zusammenfassungen tragen Passagennummern in eckigen Klammern. Jeder Satz deiner Zusammenfassung endet "
    "mit solchen Nummern, auch der erste und jeder einleitende oder überblickende Satz: Ein Satz, der mehrere "
    "Abschnitte zusammenfasst, nimmt die Nummern der Sätze, die er zusammenfasst, z. B. [12, 87, 240]. "
    "Übernimm nur Nummern aus den Zusammenfassungen, unverändert; erfinde keine neuen. Einen Satz, für den "
    "du keine Nummer hast, lass weg."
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


PASSAGE_MARK = re.compile(r"(?:^|(?<=\s))\[(\d+)\](?= )")


def passage_numbers(transcript: str) -> Set[int]:
    """The passage numbers a numbered transcript (or a section of it) contains: the "[n] " marks."""
    return {int(n) for n in PASSAGE_MARK.findall(transcript)}


def fix_citations(reply: str, available: Set[int]) -> Tuple[str, int, int]:
    """
    Keep only citations of passages the model was shown. A number it was not shown is
    repaired when exactly one shown number ends with its digits (a dropped leading digit:
    41 for 541), and dropped otherwise. Returns the text and how many were repaired and dropped.
    """
    if not available:
        return reply, 0, 0
    repaired = dropped = 0

    def fix(match: "re.Match[str]") -> str:
        nonlocal repaired, dropped
        kept: List[int] = []
        for n in _numbers(match.group(1)):
            if n in available:
                kept.append(n)
                continue
            candidates = [a for a in available if str(a).endswith(str(n))]
            if len(candidates) == 1:
                kept.append(candidates[0])
                repaired += 1
            else:
                dropped += 1
        kept = list(dict.fromkeys(kept))
        if not kept:
            return ""
        lead = match.group(0)[: match.start(1) - match.start(0) - 1]
        return f"{lead}[{', '.join(str(n) for n in kept)}]"

    return CITATION.sub(fix, reply), repaired, dropped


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


def quote_check(statement: str, quotes: Iterable[str], titles: Iterable[str] = ()) -> Dict[str, Any]:
    """
    Words the statement puts in quotation marks must occur in the cited passages,
    read as one continuous text (a quote may run over a passage boundary).
    Quoted titles (of the episode or podcast) are not quotes from the transcript.
    """
    known_titles = {_norm(t) for t in titles if t}
    quoted = [q.strip() for q in QUOTED.findall(statement)
              if q.strip() and _norm(q) not in known_titles and not any(_norm(q) in t for t in known_titles)]
    if not quoted:
        return {"status": "none", "missing": []}
    haystack = " ".join(_norm(q) for q in quotes)
    missing = [q for q in quoted if _norm(q) not in haystack]
    return {"status": "failed" if missing else "passed", "missing": missing}


SNAP_EXTRA = 2
SNAP_MIN_WORDS = 5  # "Sure", "A beagle": too short to carry a statement, yet they score by chance
SNAP_MARGIN = 0.05  # better than the cited passages by more than noise
_STOP = {"der", "die", "das", "und", "oder", "aber", "nicht", "eine", "einen", "einem", "einer", "auch", "sich", "dass",
         "wird", "werden", "wurde", "sind", "ist", "war", "diese", "dieser", "diesem", "diesen", "dieses", "the", "and", "that", "this", "with", "from", "have", "they"}


def _stems(text: str) -> set:
    """Content words, cut to 5 letters so that inflections meet (Unterstützung/Unterstützer)."""
    return {w[:5] for w in _norm(text).split() if len(w) >= 4 and w not in _STOP}


def lexical_similarity(statement: str, texts: Sequence[str]) -> List[float]:
    """Share of the statement's content words found in each text: the fallback when no embeddings are at hand."""
    words = _stems(statement)
    return [len(words & _stems(t)) / len(words) if words else 0.0 for t in texts]


_embeddings_failed = False


def embedding_similarity(statement: str, texts: Sequence[str]) -> List[float]:
    """
    Embedding cosine (YakHack's search model) plus the word overlap, so either can
    find the near-miss. Without embeddings (SUPPORT_SNAP_EMBEDDINGS=off, or the
    model cannot load) the word overlap alone.
    """
    global _embeddings_failed
    lexical = lexical_similarity(statement, texts)
    if _embeddings_failed or (os.getenv("SUPPORT_SNAP_EMBEDDINGS") or "on").strip().lower() in ("off", "0", "false", "no"):
        return lexical
    try:
        from runner.embedding import EmbeddingService

        vectors = EmbeddingService().encode_texts([statement, *texts])
    except Exception:  # noqa: BLE001 - snapping must never cost a summary
        _embeddings_failed = True
        return lexical
    import math

    def cos(a, b):
        na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
        return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0

    return [cos(vectors[0], v) + w for v, w in zip(vectors[1:], lexical)]


def snap_candidates(
    statement: str,
    cited: Sequence[int],
    segments: Sequence[Dict[str, Any]],
    similarity: Callable[[str, List[str]], List[float]],
    window: int,
) -> List[int]:
    """Uncited passages of some length near the citations that match the statement clearly better than every cited one."""
    if window <= 0 or not cited:
        return []
    cited_set = set(cited)
    nearby = sorted({i + d for i in cited for d in range(-window, window + 1)} - cited_set)
    nearby = [i for i in nearby if 0 <= i < len(segments) and len(segment_text(segments[i]).split()) >= SNAP_MIN_WORDS]
    if not nearby:
        return []
    order = list(cited) + nearby
    try:
        scores = similarity(statement, [segment_text(segments[i]) for i in order])
    except Exception:  # noqa: BLE001 - no similarity, no snapping
        return []
    best_cited = max(scores[: len(cited)], default=0.0)
    ranked = sorted(zip(scores[len(cited):], nearby), reverse=True)
    return [i for score, i in ranked[:SNAP_EXTRA] if score > 0 and score > best_cited + SNAP_MARGIN]


CONTEXT_MAX_STEPS = 6  # never more than this many passages on one side


def context_words() -> int:
    """
    SUPPORT_CONTEXT_WORDS: words of context the check reads on each side of a cited
    passage. Default 0 (one neighbouring passage): more text helped Gemma 3 12B but not
    Gemma 3 4B (2026-12-02); the setup wizard writes 20 when it picks the 12B judge.
    """
    try:
        return max(0, int(os.getenv("SUPPORT_CONTEXT_WORDS", "0")))
    except ValueError:
        return 0


def context_indices(
    cited: Sequence[int],
    count: int,
    neighbours: int = 1,
    segments: Optional[Sequence[Dict[str, Any]]] = None,
    min_words: Optional[int] = None,
) -> List[int]:
    """
    The cited passages with their neighbours, in transcript order, each once. With
    segments, each side reaches further until it holds min_words words (at most
    CONTEXT_MAX_STEPS passages): Parakeet's segments are a median of 4 words, and
    "Um and we're | Aiming to make | Fifte million euro." spread one claim over three.
    """
    wanted = {i + d for i in cited for d in range(-neighbours, neighbours + 1)}
    if segments is not None:
        need = context_words() if min_words is None else min_words
        for i in cited:
            for step in (-1, 1):
                words, j = 0, i + step
                while 0 <= j < count and abs(j - i) <= CONTEXT_MAX_STEPS and (abs(j - i) <= neighbours or words < need):
                    wanted.add(j)
                    words += len(segment_text(segments[j]).split())
                    j += step
    return sorted(i for i in wanted if 0 <= i < count)


# --- support check ---------------------------------------------------------------------


def support_prompt(statement: str, passages: str) -> str:
    return (
        "You check a claim from a summary against the transcript passages it cites. The passages are "
        "consecutive excerpts of one conversation, often cut mid-sentence: read them together as one text.\n"
        "Answer ONLY with JSON: "
        '{"verdict": "supports" | "contradicts" | "not_addressed", "confidence": 0.0-1.0}.\n'
        "supports: the passages, taken together, state or clearly imply the claim, also when the claim "
        "paraphrases or summarises them, or says that something is mentioned and it is mentioned. "
        "contradicts: they say the opposite of the claim. "
        "not_addressed: they say nothing about the claim, or too little to tell.\n\n"
        f"Passages:\n{passages}\n\nClaim: {statement}\n\nJSON:"
    )


def passage_block(segments: Sequence[Dict[str, Any]], indices: Sequence[int], max_chars: int) -> str:
    """'[12] Anna: …' lines for the check, cut at max_chars (the cited passages come first if it overflows)."""
    lines = []
    for i in indices:
        text = segment_text(segments[i])
        if text:
            speaker = speaker_of(segments[i])
            lines.append(f"[{i + 1}] {speaker}: {text}" if speaker else f"[{i + 1}] {text}")
    block = "\n".join(lines)
    return block if len(block) <= max_chars else block[:max_chars].rsplit("\n", 1)[0]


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


DEFAULT_JUDGE = "gemma3:4b"
UNRELIABLE_JUDGES = re.compile(r"qwen", re.IGNORECASE)
_warned: set = set()
# The larger judge and the memory it needs, as the setup wizard decides (setup_wizard/plan.py)
LARGE_JUDGE = "gemma3:12b"
LARGE_JUDGE_RAM_GB = 24.0


def total_ram_gb(meminfo: str = "/proc/meminfo") -> float:
    try:
        with open(meminfo, encoding="utf-8") as f:
            found = re.search(r"MemTotal:\s+(\d+)", f.read())
    except OSError:
        return 0.0
    return int(found.group(1)) / 1024 / 1024 if found else 0.0


def judge_hint(model: str, ram_gb: float, env: Optional[Dict[str, str]] = None) -> Optional[str]:
    """
    A note for the start-up log when the small judge runs on a machine with memory
    for the large one: Gemma 3 12B catches far more planted false statements
    (runner/quality.py). The setup wizard picks it there; this reaches installs set up by hand.
    """
    from runner import quality

    if not support_enabled(env) or ram_gb < LARGE_JUDGE_RAM_GB:
        return None
    small, large = quality.judge(model), quality.judge(LARGE_JUDGE)
    if not small or not large or quality._base(model) == quality._base(LARGE_JUDGE):
        return None
    if small["false_caught"][0] / small["false_caught"][1] >= large["false_caught"][0] / large["false_caught"][1]:
        return None

    def caught(f: Dict[str, Any]) -> str:
        k, n = f["false_caught"]
        return f"{k} of {n} planted false statements ({100 * k / n:.0f} %)"

    return (f"The support check judges with {model}, which caught {caught(small)}. This machine has {ram_gb:.0f} GB RAM, "
            f"enough for {LARGE_JUDGE} ({caught(large)}): set SUPPORT_CHECK_MODEL={LARGE_JUDGE} and "
            f"SUPPORT_CONTEXT_WORDS=20, or run scripts/setup.py again.")


def judge_model(env: Optional[Dict[str, str]] = None) -> str:
    """
    The model for the support check. Gemma 3 by default: in the comparison of
    2026-12-01 it judged with varied and mostly right confidence, while Qwen3 4B
    marked plainly correct statements as contradicted (benchmarks/results/README.md).
    """
    env = os.environ if env is None else env
    model = (env.get("SUPPORT_CHECK_MODEL") or DEFAULT_JUDGE).strip()
    if UNRELIABLE_JUDGES.search(model) and model not in _warned:
        import logging

        _warned.add(model)
        logging.getLogger(__name__).warning(
            "SUPPORT_CHECK_MODEL=%s: Qwen models judged unreliably in the comparison (correct statements marked as "
            "contradicted). Use %s or a larger model for the support check.", model, DEFAULT_JUDGE)
    return model


def support_enabled(env: Optional[Dict[str, str]] = None) -> bool:
    env = os.environ if env is None else env
    return (env.get("SUPPORT_CHECK") or "on").strip().lower() not in ("off", "0", "false", "no")


def overall(statement: Dict[str, Any]) -> str:
    """
    One status per statement: uncited (no passage), quote_failed, supported, contradicted,
    unsupported (the passages do not address it), unchecked (the check was off or failed).
    """
    if not statement["evidence"]:
        return "uncited"
    if statement["quote_check"]["status"] == "failed":
        return "quote_failed"
    verdict = (statement.get("support") or {}).get("verdict")
    return {"supports": "supported", "contradicts": "contradicted", "not_addressed": "unsupported"}.get(verdict, "unchecked")


def build_statements(
    text: str,
    segments: Sequence[Dict[str, Any]],
    ask: Optional[Callable[[str], str]] = None,
    titles: Iterable[str] = (),
    max_chars: Optional[int] = None,
    similarity: Optional[Callable[[str, List[str]], List[float]]] = None,
    snap_window: Optional[int] = None,
    consecutive: bool = True,
) -> List[Dict[str, Any]]:
    """
    Statements from a cited reply. ask(prompt) runs the support check (None: no check);
    citation numbers outside the transcript are dropped as invented; titles are the
    episode's and podcast's names, which a summary may quote. consecutive: the segments
    are one transcript in order, so the check may read further around a citation
    (False for chat answers, whose passages are separate search hits).
    """
    if max_chars is None:
        max_chars = int(os.getenv("SUPPORT_CHECK_CHARS") or 3000)
    if snap_window is None:
        snap_window = int(os.getenv("SUPPORT_SNAP_WINDOW") or 3)
    similarity = similarity or lexical_similarity
    titles = list(titles)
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
        cited = [e["segment_index"] for e in evidence]
        snapped = snap_candidates(sentence, cited, segments, similarity, snap_window) if ask is not None else []
        around = context_indices(cited + snapped, len(segments), segments=segments if consecutive else None)
        statement = {
            "text": sentence,
            "evidence": evidence,
            "invented_citations": invented,
            "quote_check": quote_check(sentence, [segment_text(segments[i]) for i in around], titles),
            "review": {"status": "not_reviewed"},
        }
        if ask is not None and evidence:
            try:
                statement["support"] = parse_support(ask(support_prompt(sentence, passage_block(segments, around, max_chars))))
            except Exception:  # noqa: BLE001 - a failed check leaves the statement unchecked
                statement["support"] = {"verdict": "unchecked", "confidence": None}
            if snapped and statement["support"]["verdict"] == "supports":
                for index in snapped:  # the check read them: show them as sources, marked
                    segment = segments[index]
                    evidence.append({
                        "segment_index": index,
                        "speaker": speaker_of(segment),
                        "start": float(segment.get("start") or 0.0),
                        "end": float(segment.get("end") or 0.0),
                        "quote": segment_text(segment),
                        "snapped": True,
                    })
                evidence.sort(key=lambda e: e["segment_index"])
        statement["status"] = overall(statement)
        statements.append(statement)
    return statements


def summary_counts(statements: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for statement in statements:
        counts[statement["status"]] = counts.get(statement["status"], 0) + 1
    return counts


__all__ = [
    "CITE_INSTRUCTION_DE", "KEEP_CITATIONS_DE", "SUPPORT_PROMPT_VERSION", "build_statements", "fix_citations",
    "numbered_passages", "passage_numbers",
    "parse_support", "quote_check", "split_statements", "strip_citations", "summary_counts", "support_enabled",
]
