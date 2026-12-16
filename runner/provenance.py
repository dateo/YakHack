"""
How each AI result came about (#50): model, server, prompt version, settings,
transcript version, YakHack version and time.

A thesis has to state its method, and a second run has to be comparable with
the first. So every summary, category set, speaker summary and chat answer
carries a record of what produced it. Prompt versions are bumped in
summarization.py / runner/chat_context.py whenever a prompt's wording changes.

Analysis tasks run at temperature 0, so the same transcript, prompt version and
model give the same result (as far as the server is deterministic).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, Optional
from urllib.parse import urlsplit, urlunsplit

ANALYSIS_TEMPERATURE = 0.0
ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def yakhack_version() -> str:
    """YAKHACK_VERSION (set in images), else the git revision of this checkout, else "unknown"."""
    configured = (os.getenv("YAKHACK_VERSION") or "").strip()
    if configured:
        return configured
    try:
        done = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                              text=True, timeout=5)
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "unknown"


def public_url(url: str) -> str:
    """The server address without credentials that may sit in it (user:password@host)."""
    parts = urlsplit(url or "")
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def transcript_version(segments: Iterable[Dict[str, Any]]) -> str:
    """A short fingerprint of the transcript the AI read: changes when any text, time or speaker changes."""
    canonical = [
        [round(float(s.get("start") or 0.0), 2), round(float(s.get("end") or 0.0), 2),
         str(s.get("speaker_name") or s.get("speaker") or ""),
         " ".join(str(s.get("text_current") or s.get("text") or "").split())]
        for s in segments
    ]
    digest = hashlib.sha256(json.dumps(canonical, ensure_ascii=False).encode("utf-8")).hexdigest()
    return f"sha256:{digest[:16]}"


def record(
    task: str,
    prompt_version: str,
    *,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    temperature: Optional[float] = ANALYSIS_TEMPERATURE,
    max_tokens: Optional[int] = None,
    transcript: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """One result's provenance. model / base_url default to the configured language model."""
    from config import LLM_BASE_URL, LLM_MODEL
    from runner.chunking import context_tokens

    entry: Dict[str, Any] = {
        "task": task,
        "prompt_version": prompt_version,
        "model": model or LLM_MODEL,
        "server": public_url(base_url or LLM_BASE_URL),
        "temperature": temperature,
        "max_tokens": max_tokens,
        "context_tokens": context_tokens(),
        "transcript_version": transcript,
        "yakhack_version": yakhack_version(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if extra:
        entry.update(extra)
    return entry


def episode_provenance(
    transcript: Dict[str, Any],
    *,
    summary: bool,
    categories: bool,
    speaker_summaries: bool,
    support_check: Optional[bool] = None,
) -> Dict[str, Any]:
    """The provenance block stored with an episode: its transcription and each AI result produced."""
    from summarization import (
        CATEGORIES_MAX_TOKENS,
        CATEGORIES_PROMPT_VERSION,
        SPEAKER_SUMMARY_PROMPT_VERSION,
        SUMMARY_MAX_TOKENS,
        SUMMARY_PROMPT_VERSION,
    )

    segments = transcript.get("segments") or []
    version = transcript_version(segments)
    block: Dict[str, Any] = {
        "transcription": {
            "asr_engine": transcript.get("asr_engine") or "unknown",
            "asr_model": transcript.get("asr_model"),
            "language": transcript.get("language"),
            "segments": len(segments),
            "transcript_version": version,
            "yakhack_version": yakhack_version(),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    }
    if summary:
        block["summary"] = record("summary", SUMMARY_PROMPT_VERSION, max_tokens=SUMMARY_MAX_TOKENS, transcript=version)
    if categories:
        block["categories"] = record("categories", CATEGORIES_PROMPT_VERSION, max_tokens=CATEGORIES_MAX_TOKENS,
                                     transcript=version)
    if support_check is None:
        from runner.statements import support_enabled

        support_check = summary and support_enabled()
    if support_check:
        from runner.statements import SUPPORT_MAX_TOKENS, SUPPORT_PROMPT_VERSION, judge_model

        from runner.llm import judge_base_url

        block["support_check"] = record("support_check", SUPPORT_PROMPT_VERSION, model=judge_model(), base_url=judge_base_url(),
                                        max_tokens=SUPPORT_MAX_TOKENS, transcript=version)
    if speaker_summaries:
        block["speaker_summaries"] = record("speaker_summaries", SPEAKER_SUMMARY_PROMPT_VERSION,
                                            max_tokens=SUMMARY_MAX_TOKENS, transcript=version)
    return block


__all__ = ["ANALYSIS_TEMPERATURE", "episode_provenance", "public_url", "record", "transcript_version", "yakhack_version"]
