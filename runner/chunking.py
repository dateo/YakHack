"""
Long transcripts in a language model with a fixed context window.

YakHack sends whole transcripts to the language model. An hour-long episode is
10-15k tokens; with an 8k context FastFlowLM refused it (HTTP 400, so the
summary stayed empty) and Ollama silently kept only part of it
(benchmarks/results/README.md, 2026-12-01).

So: if the prompt fits, one request as before. Otherwise the transcript is
split at sentence ends into sections that fit, each section is processed on its
own, and the results are combined in a last request (map-reduce). If even the
section results are too long to combine at once, they are combined in groups
first.

    LLM_CONTEXT_TOKENS  the context the server is started with (default 8192);
                        FastFlowLM's --ctx-len, Ollama's OLLAMA_CONTEXT_LENGTH
"""

from __future__ import annotations

import os
import re
from typing import Callable, List, Optional

ANSWER_RESERVE = 1536   # tokens kept free for the reply
CHARS_PER_TOKEN = 3.0   # conservative for German (measured 3.3-4.4 with Mistral and Gemma 3)
SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


def context_tokens(env: Optional[dict] = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(2048, int(env.get("LLM_CONTEXT_TOKENS") or 8192))
    except ValueError:
        return 8192


def estimate_tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def budget(prompt_without_text: str, context: Optional[int] = None) -> int:
    """Tokens left for transcript text in a prompt, after the instructions and the reply."""
    context = context or context_tokens()
    return max(256, int((context - ANSWER_RESERVE - estimate_tokens(prompt_without_text)) * 0.9))


def fits(text: str, prompt_without_text: str, context: Optional[int] = None) -> bool:
    return estimate_tokens(text) <= budget(prompt_without_text, context)


def split(text: str, max_tokens: int) -> List[str]:
    """Sections of at most max_tokens (estimated), cut at sentence ends; overlong sentences are cut hard."""
    max_chars = max(200, int(max_tokens * CHARS_PER_TOKEN))
    sections: List[str] = []
    current = ""
    for sentence in SENTENCE_END.split(text.strip()):
        while len(sentence) > max_chars:  # a "sentence" without punctuation, e.g. unpunctuated ASR output
            if current:
                sections.append(current)
                current = ""
            cut = sentence.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            sections.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + 1 + len(sentence) > max_chars:
            sections.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        sections.append(current)
    return [s for s in sections if s]


def map_reduce(
    text: str,
    single: Callable[[str], str],
    section: Callable[[str, int, int], str],
    combine: Callable[[List[str]], str],
    ask: Callable[[str], str],
    context: Optional[int] = None,
    log: Callable[[str], None] = lambda message: None,
    check: Optional[Callable[[str, str], str]] = None,
) -> str:
    """
    single(text) builds the one-request prompt; section(text, i, n) the prompt for
    section i of n; combine(results) the prompt that merges section results.
    ask(prompt) sends a prompt and returns the reply ("" on failure).
    check(source, reply), if given, cleans every reply against the text it was built
    from: a section's reply against that section, the others against the whole text.
    """
    context = context or context_tokens()
    fix = check or (lambda source, reply: reply)
    if fits(text, single(""), context):
        return fix(text, ask(single(text)))
    parts = split(text, budget(section("", 1, 1), context))
    log(f"transcript of ~{estimate_tokens(text)} tokens split into {len(parts)} sections for a {context}-token context")
    results = [r for r in (fix(part, ask(section(part, i, len(parts)))).strip() for i, part in enumerate(parts, 1)) if r]
    if not results:
        return ""
    while len(results) > 1:
        group_budget = budget(combine([]), context)
        groups, current = [], []
        for result in results:
            if current and estimate_tokens("\n\n".join(current + [result])) > group_budget:
                groups.append(current)
                current = []
            current.append(result)
        groups.append(current)
        if len(groups) == 1:
            return fix(text, ask(combine(groups[0])))
        log(f"combining {len(results)} section results in {len(groups)} groups first")
        results = [r for r in (fix(text, ask(combine(g))).strip() for g in groups) if r]
        if not results:
            return ""
    return results[0]


__all__ = ["budget", "context_tokens", "estimate_tokens", "fits", "map_reduce", "split"]
