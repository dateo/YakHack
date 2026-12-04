"""
Context construction for chat answers (YakHack#7).

Turns the retrieved transcript segments into numbered passages the language
model answers from. Each passage names its podcast, episode, speaker and time,
so the answer can cite it and the interface can link back to the moment.
The total is capped by characters so the prompt fits the model's context
window; Ollama's default window is small unless OLLAMA_CONTEXT_LENGTH is raised.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

DEFAULT_MAX_CONTEXT_CHARS = 6000
CHAT_PROMPT_VERSION = "chat-3"  # recorded with every answer (runner/provenance.py, #50); bump when the prompt changes
MAX_HISTORY_TURNS = 3
MAX_HISTORY_CHARS = 1200  # per question or answer
MAX_FOLLOW_UPS = 3

SYSTEM_PROMPT = (
    "You answer questions about recordings (such as interviews, lectures, discussions or podcasts). Use only the numbered transcript "
    "passages you are given. After each statement, cite the passages it rests on, "
    "for example [1] or [2][3]. If the passages do not contain the answer, say so "
    "plainly and do not guess. Answer in the language of the question. Be concise. "
    "Passages headed \"Questionnaire answer\" are what someone wrote in a questionnaire "
    "about the project, not something said in a recording: when you use one, say so, for example "
    "\"according to a questionnaire answer\"."
)


def format_timestamp(seconds: float) -> str:
    """12.0 -> '0:12', 754.4 -> '12:34', 3725 -> '1:02:05'."""
    total = max(0, int(round(float(seconds or 0))))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


@dataclass
class ChatContext:
    """The passages given to the model, in the order they are numbered."""

    text: str
    sources: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.sources


def _header(number: int, segment: Dict[str, Any]) -> str:
    if segment.get("kind") == "questionnaire_answer":  # #85: never presented as said in an episode
        parts = ["Questionnaire answer", segment.get("podcast_name") or "", segment.get("questionnaire_title") or "",
                 f"question: {segment.get('question') or ''}"]
        return f"[{number}] " + " · ".join(p for p in parts if p)
    parts = [
        segment.get("podcast_name") or "",
        segment.get("episode_title") or "",
        segment.get("speaker") or "Unknown speaker",
        f"{format_timestamp(segment.get('start', 0))}–{format_timestamp(segment.get('end', 0))}",
    ]
    return f"[{number}] " + " · ".join(p for p in parts if p)


def build_context(
    segments: Sequence[Dict[str, Any]],
    *,
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
) -> ChatContext:
    """
    Number the segments as passages, most relevant first, within max_chars.

    Segments without text are skipped. A passage that would exceed the budget
    ends the list, except the first, which is shortened so the model always
    gets something to answer from.
    """
    blocks: List[str] = []
    sources: List[Dict[str, Any]] = []
    used = 0

    for segment in segments:
        text = " ".join(str(segment.get("text") or "").split())
        if not text:
            continue
        number = len(sources) + 1
        header = _header(number, segment)
        block = f"{header}\n{text}"
        separator = 2 if blocks else 0

        if used + separator + len(block) > max_chars:
            if blocks:
                break
            room = max_chars - len(header) - 2
            if room <= 0:
                break
            block = f"{header}\n{text[: room - 1].rstrip()}…"

        blocks.append(block)
        sources.append({**segment, "number": number, "text": text})
        used += separator + len(block)

    return ChatContext(text="\n\n".join(blocks), sources=sources)


_CITATION = re.compile(r"\s*(\[\d+\])+")


def clean_history(raw: Any) -> List[Dict[str, str]]:
    """
    The last few question/answer pairs of the conversation, trimmed. Answers
    lose their [n] citations: those numbers referred to earlier passages.
    """
    turns: List[Dict[str, str]] = []
    for item in raw if isinstance(raw, list) else []:
        item = item if isinstance(item, dict) else {}
        question = str(item.get("question") or "").strip()[:MAX_HISTORY_CHARS]
        answer = _CITATION.sub("", str(item.get("answer") or "")).strip()[:MAX_HISTORY_CHARS]
        if question and answer:
            turns.append({"question": question, "answer": answer})
    return turns[-MAX_HISTORY_TURNS:]


def retrieval_query(question: str, history: Optional[Sequence[Dict[str, str]]] = None) -> str:
    """
    What to search the transcripts for. A follow-up such as "and what did he
    say next?" carries little meaning alone, so the previous question joins it.
    """
    question = question.strip()
    if history:
        return f"{history[-1]['question']} {question}"
    return question


def build_messages(
    question: str, context: ChatContext, history: Optional[Sequence[Dict[str, str]]] = None
) -> List[Dict[str, str]]:
    """The conversation sent to the model: rules, earlier turns, passages, then the question."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history or []:
        messages.append({"role": "user", "content": f"Question: {turn['question']}"})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": f"Transcript passages:\n\n{context.text}\n\nQuestion: {question.strip()}"})
    return messages


_CITED = re.compile(r"\[(\d+)\]")
_GERMAN = {"der", "die", "das", "und", "ist", "nicht", "ein", "eine", "was", "wie", "welche", "welcher", "wer", "sich",
           "mit", "von", "zu", "den", "dem", "des", "im", "auf", "für", "über", "haben", "hat", "sind", "wird", "werden"}


def _is_german(text: str) -> bool:
    words = re.findall(r"[a-zäöüß]+", text.lower())
    return bool(words) and (any(ch in text.lower() for ch in "äöüß") or sum(w in _GERMAN for w in words) * 5 >= len(words))


def questionnaire_note(question: str, answer: str, sources: Sequence[Dict[str, Any]]) -> str:
    """
    A note under an answer that cites questionnaire answers (#85): which [n] they are and
    that nobody said them in the podcast. Added in code, because the model does not
    reliably say so itself (seen with Gemma 3 4B). Empty when no such passage is cited.
    In German for a German question, else in English.
    """
    kinds = {int(s.get("number", i + 1)): s.get("kind") for i, s in enumerate(sources)}
    cited = sorted({int(n) for n in _CITED.findall(answer) if kinds.get(int(n)) == "questionnaire_answer"})
    if not cited:
        return ""
    german = _is_german(question)
    refs = [f"[{n}]" for n in cited]
    joined = refs[0] if len(refs) == 1 else ", ".join(refs[:-1]) + (" und " if german else " and ") + refs[-1]
    if german:
        return (f"Hinweis: {joined} ist eine Antwort aus einem Fragebogen, nicht etwas, das in einer Aufnahme gesagt wurde."
                if len(cited) == 1 else
                f"Hinweis: {joined} sind Antworten aus Fragebögen, nicht etwas, das in einer Aufnahme gesagt wurde.")
    return (f"Note: {joined} is a questionnaire answer, not something said in a recording." if len(cited) == 1 else
            f"Note: {joined} are questionnaire answers, not something said in a recording.")


def with_note(answer: str, note: str) -> str:
    return f"{answer.strip()}\n\n{note}" if note else answer.strip()


FOLLOW_UP_PROMPT = (
    "Suggest up to {n} short follow-up questions someone might ask next about these "
    "transcript passages. Each must be answerable from the passages, must not repeat the "
    "question, and must be in the language of the question. Write one question per line, "
    "without numbers, bullets or anything else.\n\n"
    "Passages:\n{passages}\n\nQuestion: {question}\n\nAnswer: {answer}"
)


def build_follow_up_messages(question: str, answer: str, context: ChatContext) -> List[Dict[str, str]]:
    prompt = FOLLOW_UP_PROMPT.format(
        n=MAX_FOLLOW_UPS, passages=context.text, question=question.strip(), answer=_CITATION.sub("", answer).strip()
    )
    return [{"role": "user", "content": prompt}]


_LIST_MARK = re.compile(r"^\s*(?:[-*•]+|\d+[.)]|\(\d+\))\s*")


def parse_follow_ups(text: str, question: str = "") -> List[str]:
    """Up to MAX_FOLLOW_UPS clean, distinct questions from the model's lines."""
    seen = {question.strip().lower()}
    result: List[str] = []
    for line in (text or "").splitlines():
        line = _LIST_MARK.sub("", line).strip().strip('"\'“”„').strip()
        if not line.endswith("?") or not (8 <= len(line) <= 160):
            continue
        if line.lower() in seen:
            continue
        seen.add(line.lower())
        result.append(line)
        if len(result) == MAX_FOLLOW_UPS:
            break
    return result


__all__ = [
    "build_follow_up_messages",
    "clean_history",
    "parse_follow_ups",
    "retrieval_query",
    "ChatContext",
    "DEFAULT_MAX_CONTEXT_CHARS",
    "SYSTEM_PROMPT",
    "build_context",
    "build_messages",
    "format_timestamp",
]
