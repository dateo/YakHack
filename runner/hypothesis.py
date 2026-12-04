"""
Hypothesis check (#54, slice 4): test a statement against a project's corpus.

The user enters a statement ("the speakers argue more with data protection than with
security"). YakHack never answers it from the model's knowledge, only from passages:

1. **Search.** The language model writes a few search queries for both sides of the
   statement; each query, and the statement itself, searches the corpus' segments
   (YakHack's semantic search). The results are pooled, without duplicates, to at most
   MAX_CANDIDATES passages, restricted to the project's episodes and period.
2. **Judge.** Each passage is judged on its own against the statement: supports,
   contradicts, neutral (on the topic, takes no side) or irrelevant, with the exact
   words of the passage that show it. A judgement whose words are not in the passage
   has no evidence and counts as irrelevant ("no_evidence").
3. **Count.** Supports / contradicts / neutral per episode and per speaker.
4. **Summarise.** A balanced summary of both sides, every sentence citing the passages
   it rests on as [n]; the citations are checked like a summary's statements (#51).
   There is no verdict: the counts and the cited passages are the result.

Recall is measured against a list of relevant passages people made (#54: at least
80 %); passages the search does not return cannot be judged.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

HYPOTHESIS_PROMPT_VERSION = "hypothesis-3"  # transcripts of recordings, not podcasts
MAX_CANDIDATES = 100
PER_QUERY = 40
MAX_QUERIES = 5
JUDGE_MAX_TOKENS = 200
SUMMARY_MAX_TOKENS = 900
VERDICTS = ("supports", "contradicts", "neutral", "irrelevant")
COUNTED = ("supports", "contradicts", "neutral")


def queries_prompt(statement: str, research_question: str = "") -> str:
    return (
        "You prepare a search in transcripts of recordings. Write short search queries (a few words each) that find "
        "passages relevant to the statement below: passages that would support it AND passages that would "
        "contradict it, using the words speakers would likely say. Write them in the transcripts' language "
        "(the language of the statement unless told otherwise).\n\n"
        + (f"Research question: {research_question}\n" if research_question else "")
        + f"Statement: {statement}\n\n"
        f'Answer with JSON only: {{"queries": ["…", "…"]}} (at most {MAX_QUERIES}).'
    )


def parse_queries(reply: str) -> List[str]:
    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    queries = data.get("queries") if isinstance(data, dict) else None
    out = []
    for q in queries if isinstance(queries, list) else []:
        q = " ".join(str(q).split())[:200]
        if q and q.casefold() not in {x.casefold() for x in out}:
            out.append(q)
    return out[:MAX_QUERIES]


def pool(results: Sequence[Sequence[Dict[str, Any]]], allowed: Callable[[Dict[str, Any]], bool],
         limit: int = MAX_CANDIDATES) -> List[Dict[str, Any]]:
    """
    The passages of several searches, each once, the best of each search first in turn
    (round robin), so one query cannot fill the pool alone. Only passages allowed by
    the project's corpus.
    """
    seen, out = set(), []
    depth = max((len(r) for r in results), default=0)
    for i in range(depth):
        for r in results:
            if i < len(r):
                hit = r[i]
                key = hit.get("segment_id")
                if key and key not in seen and allowed(hit):
                    seen.add(key)
                    out.append(hit)
                    if len(out) >= limit:
                        return out
    return out


def judge_prompt(statement: str, passage: Dict[str, Any]) -> str:
    return (
        "You judge whether a transcript passage bears on a statement. Judge only what the passage itself says; "
        "do not use outside knowledge.\n\n"
        f"Statement: {statement}\n\n"
        f"Passage ({passage.get('speaker') or 'unknown speaker'}): {passage.get('text')}\n\n"
        "Answer with JSON only:\n"
        '{"verdict": "supports | contradicts | neutral | irrelevant", '
        '"quote": "<the words copied exactly from the passage that show it; empty if irrelevant>", '
        '"reason": "<why, in one short sentence>"}\n'
        "supports: the passage gives a reason or evidence for the statement. contradicts: against it. neutral: "
        "it is about the statement's topic but takes no side. irrelevant: not about it."
    )


def parse_judgement(reply: str, passage_text: str) -> Dict[str, Any]:
    from runner.statements import _norm

    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {"verdict": "failed", "quote": "", "reason": "unreadable answer"}
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        return {"verdict": "failed", "quote": "", "reason": f"unknown verdict {verdict!r}"}
    quote = str(data.get("quote") or "").strip()
    reason = str(data.get("reason") or "").strip()[:300]
    if verdict in COUNTED and (not quote or _norm(quote) not in _norm(passage_text)):
        return {"verdict": "no_evidence", "claimed": verdict, "quote": quote, "reason": reason}
    return {"verdict": verdict, "quote": quote, "reason": reason}


def counts(passages: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Supports / contradicts / neutral in all, per episode and per speaker."""
    def empty():
        return {"supports": 0, "contradicts": 0, "neutral": 0}

    total, episodes, speakers = empty(), {}, {}
    for p in passages:
        verdict = p.get("judgement", {}).get("verdict")
        if verdict not in COUNTED:
            continue
        total[verdict] += 1
        episode = episodes.setdefault(p.get("episode_id"), {"episode_id": p.get("episode_id"),
                                                              "title": p.get("episode_title"), **empty()})
        episode[verdict] += 1
        speaker = speakers.setdefault(p.get("speaker") or "unknown", {"speaker": p.get("speaker") or "unknown", **empty()})
        speaker[verdict] += 1
    order = lambda d: sorted(d.values(), key=lambda x: -(x["supports"] + x["contradicts"] + x["neutral"]))  # noqa: E731
    return {"total": total, "episodes": order(episodes), "speakers": order(speakers)}


def summary_prompt(statement: str, cited: Sequence[Dict[str, Any]], language: str = "") -> str:
    listed = "\n".join(f"[{i}] ({p['judgement']['verdict']}; {p.get('speaker') or 'unknown'}, "
                       f"{p.get('episode_title') or p.get('episode_id')}): {p.get('text')}"
                       for i, p in enumerate(cited, 1))
    return (
        "Summarise what the passages below say about the statement, fairly and from both sides: first what "
        "supports it, then what contradicts it, then what is undecided. Use only these passages. After every "
        "sentence, cite the passages it rests on in square brackets, e.g. [2] or [2, 5]. Do not give a verdict "
        "on whether the statement is true; say how the passages are distributed. 100 to 250 words. Answer only "
        "with the summary itself: no introduction such as \"Here is a summary\" or \"Okay, …\", no closing remarks."
        + (f" Write in {language}." if language else "")
        + f"\n\nStatement: {statement}\n\nPassages:\n{listed}"
    )


class Checker:
    """One hypothesis check, step by step; search and ask are injected (tests use fakes)."""

    def __init__(self, search: Callable[[str], List[Dict[str, Any]]], ask: Callable[[str, int], str],
                 allowed: Callable[[Dict[str, Any]], bool], progress: Callable[[str, int, int], None] = lambda *a: None):
        self.search, self.ask, self.allowed, self.progress = search, ask, allowed, progress

    def run(self, statement: str, research_question: str = "", language: str = "") -> Dict[str, Any]:
        self.progress("searching", 0, 1)
        queries = parse_queries(self.ask(queries_prompt(statement, research_question), 300))
        candidates = pool([self.search(q) for q in [statement, *queries]], self.allowed)
        passages = []
        for i, passage in enumerate(candidates):
            self.progress("judging", i, len(candidates))
            try:
                judgement = parse_judgement(self.ask(judge_prompt(statement, passage), JUDGE_MAX_TOKENS), passage.get("text", ""))
            except Exception as exc:  # noqa: BLE001 - one passage's failure is recorded, the check goes on
                judgement = {"verdict": "failed", "quote": "", "reason": str(exc)[:200]}
            passages.append({k: passage.get(k) for k in ("segment_id", "episode_id", "episode_title", "podcast_name",
                                                         "speaker", "start", "end", "text", "score")}
                            | {"judgement": judgement})
        self.progress("summarising", 0, 1)
        sides = [p for p in passages if p["judgement"]["verdict"] in COUNTED]
        sides.sort(key=lambda p: ["supports", "contradicts", "neutral"].index(p["judgement"]["verdict"]))
        cited = sides[:40]
        summary, statements = "", []
        if cited:
            from runner import statements as st

            raw = self.ask(summary_prompt(statement, cited, language), SUMMARY_MAX_TOKENS)
            judge = lambda prompt: self.ask(prompt, st.SUPPORT_MAX_TOKENS)  # noqa: E731
            statements = st.build_statements(raw, [{**p, "text": p["text"]} for p in cited], judge, consecutive=False)
            summary = " ".join(s["text"] for s in statements)
            for s in statements:  # passage numbers in the summary refer to the cited list
                for e in s.get("evidence", []):
                    e["segment_id"] = cited[e["segment_index"]]["segment_id"]
        return {"queries": queries, "passages": passages, "counts": counts(passages), "summary": summary,
                "summary_statements": statements, "cited_segment_ids": [p["segment_id"] for p in cited]}
