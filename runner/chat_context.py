"""
Context construction for chat answers (YakHack#7).

Turns the retrieved transcript segments into numbered passages the language
model answers from. Each passage names its podcast, episode, speaker and time,
so the answer can cite it and the interface can link back to the moment.
The total is capped by characters so the prompt fits the model's context
window; Ollama's default window is small unless OLLAMA_CONTEXT_LENGTH is raised.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence

DEFAULT_MAX_CONTEXT_CHARS = 6000

SYSTEM_PROMPT = (
    "You answer questions about podcast episodes. Use only the numbered transcript "
    "passages you are given. After each statement, cite the passages it rests on, "
    "for example [1] or [2][3]. If the passages do not contain the answer, say so "
    "plainly and do not guess. Answer in the language of the question. Be concise."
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


def build_messages(question: str, context: ChatContext) -> List[Dict[str, str]]:
    """The conversation sent to the model: rules, passages, then the question."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Transcript passages:\n\n{context.text}\n\nQuestion: {question.strip()}"},
    ]


__all__ = [
    "ChatContext",
    "DEFAULT_MAX_CONTEXT_CHARS",
    "SYSTEM_PROMPT",
    "build_context",
    "build_messages",
    "format_timestamp",
]
