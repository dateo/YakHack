"""
What YakHack's own measurements say about the accuracy of its steps (accuracy plan, slice 5).

A small registry of measured figures, each with the material it was measured on,
the date and the report in benchmarks/results/. The method appendix and the UI
quote these figures next to the engines and models a project actually used, and
say "not measured" where nothing was measured. A figure is never extrapolated to
other material: the appendix names the material, so readers can judge how close
it is to their own recordings.

Add a figure only from a report in benchmarks/results/; keep the old one when a
newer measurement differs and give the newer one a later date.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import model_catalog

REPORTS = "benchmarks/results/README.md"

# Word error rate of the speech recognition engines, by YakHack's engine name.
# Lower is better. "read": read speech, short clean recordings; "spontaneous": a talk
# or a meeting with several speakers, 10 minutes. Parakeet as YakHack loads it (int8).
WER: List[Dict[str, Any]] = [
    {"engine": "whisper", "model": "faster-whisper large-v2 int8", "language": "de", "condition": "read",
     "value": 0.039, "material": "read German speech", "date": "2026-11-30", "report": REPORTS},
    {"engine": "whisper", "model": "faster-whisper large-v2 int8", "language": "en", "condition": "read",
     "value": 0.056, "material": "read English speech", "date": "2026-11-30", "report": REPORTS},
    {"engine": "whisper", "model": "faster-whisper large-v2 int8", "language": "de", "condition": "spontaneous",
     "value": 0.151, "material": "36C3 talk, 3 speakers, 10 min", "date": "2026-12-01", "report": REPORTS},
    {"engine": "whisper", "model": "faster-whisper large-v2 int8", "language": "en", "condition": "spontaneous",
     "value": 0.352, "material": "AMI meeting ES2002a, 4 speakers, 10 min", "date": "2026-11-30", "report": REPORTS},
    {"engine": "parakeet", "model": "Parakeet TDT 0.6B v3 int8", "language": "de", "condition": "read",
     "value": 0.091, "material": "read German speech", "date": "2026-11-30", "report": REPORTS},
    {"engine": "parakeet", "model": "Parakeet TDT 0.6B v3 int8", "language": "en", "condition": "read",
     "value": 0.083, "material": "read English speech", "date": "2026-11-30", "report": REPORTS},
    {"engine": "parakeet", "model": "Parakeet TDT 0.6B v3 int8", "language": "de", "condition": "spontaneous",
     "value": 0.286, "material": "36C3 talk, 3 speakers, 10 min", "date": "2026-12-01", "report": REPORTS},
    {"engine": "parakeet", "model": "Parakeet TDT 0.6B v3 int8", "language": "en", "condition": "spontaneous",
     "value": 0.254, "material": "AMI meeting ES2002a, 4 speakers, 10 min", "date": "2026-11-30", "report": REPORTS},
    {"engine": "whisper-npu", "model": "Whisper large-v3-turbo (FastFlowLM)", "language": "de", "condition": "read",
     "value": 0.052, "material": "German conversation, 36 s", "date": "2026-12-01", "report": REPORTS},
    {"engine": "whisper-npu", "model": "Whisper large-v3-turbo (FastFlowLM)", "language": "en", "condition": "read",
     "value": 0.056, "material": "English conversation, 39 s", "date": "2026-12-01", "report": REPORTS},
    {"engine": "whisper-npu", "model": "Whisper large-v3-turbo (FastFlowLM)", "language": "de", "condition": "spontaneous",
     "value": 0.164, "material": "36C3 talk, 3 speakers, 10 min", "date": "2026-12-01", "report": REPORTS},
    {"engine": "whisper-npu", "model": "Whisper large-v3-turbo (FastFlowLM)", "language": "en", "condition": "spontaneous",
     "value": 0.310, "material": "AMI meeting ES2002a, 4 speakers, 10 min", "date": "2026-12-01", "report": REPORTS},
]

# Speaker detection: share of words given to the right speaker (full pipeline).
DIARIZATION: List[Dict[str, Any]] = [
    {"value": 0.99, "material": "AMI meeting ES2002a, 10 min, all 4 speakers found",
     "date": "2026-12-01", "report": REPORTS},
]

# The support check of summary statements (negative control, benchmarks/judge_control.py):
# true statements kept as supported, and planted false statements caught. judge() quotes the newest.
JUDGE: List[Dict[str, Any]] = [
    {"model": "gemma3:4b", "true_supported": (55, 55), "false_caught": (39, 51),
     "material": "36C3 talk and AMI meeting, 106 planted statements", "date": "2026-12-04", "report": REPORTS},
    {"model": "gemma3:12b", "true_supported": (54, 55), "false_caught": (50, 51),
     "material": "36C3 talk and AMI meeting, 106 planted statements", "date": "2026-12-04", "report": REPORTS},
    {"model": "gemma3:4b", "true_supported": (17, 17), "false_caught": (17, 23),
     "material": "36C3 talk and AMI meeting, planted errors", "date": "2026-12-01", "report": REPORTS},
    {"model": "gemma3:12b", "true_supported": (17, 17), "false_caught": (21, 23),
     "material": "36C3 talk and AMI meeting, planted errors", "date": "2026-12-01", "report": REPORTS},
]


def _base(model: Optional[str]) -> str:
    """'gemma3:4b-it-qat' and 'gemma3:4b' are the same model for these figures; a path or provider prefix is dropped."""
    name = str(model or "").strip().lower().rsplit("/", 1)[-1]
    family, _, size = name.partition(":")
    return f"{family}:{size.split('-')[0]}" if size else family


# the models behind the whisper and parakeet figures; a transcript made with another one has no figures
MEASURED_MODELS = {"whisper": model_catalog.WHISPER, "parakeet": model_catalog.PARAKEET}


def wer(engine: Optional[str], language: Optional[str], model: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    The measured word error rates of an engine in a language, read speech first; empty when not
    measured. model: what the transcript records; older ones record none and used the measured one.
    """
    if model and model != MEASURED_MODELS.get(str(engine), model):
        return []
    lang = str(language or "").lower()[:2]
    found = [f for f in WER if f["engine"] == engine and f["language"] == lang]
    return sorted(found, key=lambda f: f["condition"] != "read")


def judge(model: Optional[str]) -> Optional[Dict[str, Any]]:
    """The newest negative control of a judge model, or None when it was not measured."""
    wanted = _base(model)
    found = [f for f in JUDGE if _base(f["model"]) == wanted]
    return max(found, key=lambda f: f["date"]) if found else None


__all__ = ["DIARIZATION", "JUDGE", "WER", "judge", "wer"]
