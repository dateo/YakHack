"""
Speech recognition engines and which one a podcast uses (#13).

    whisper   WhisperX with faster-whisper large-v2: the more accurate engine for
              German in our measurements (read speech 3.9 % vs 9-10 % WER,
              spontaneous 15 % vs 26-27 %)
    parakeet  NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0) through onnx-asr: more
              accurate on spontaneous English (24 % vs 35 % WER on an AMI
              meeting), 3-4x faster, half the memory
    whisper-npu  Whisper large-v3-turbo on the AMD Ryzen AI NPU through a
              FastFlowLM server (runner/flm_client.py): German about as
              accurate as whisper (16.4 % vs 15.1 %) at about 10x real time,
              with the CPU left free. Word times come from whisperx.align

A podcast's `asr_engine` is "auto" (default), "whisper", "parakeet" or
"whisper-npu". With "auto" the language decides: ASR_PARAKEET_LANGUAGES
(default "en") use Parakeet, everything else Whisper, on the NPU when a
FastFlowLM server is reachable (FLM_URL), else on the CPU. Results:
benchmarks/results/.

Parakeet returns token timestamps per voice-activity segment. They are turned
into the WhisperX shape (segments with words and their start and end) and
split into sentences, so speaker diarization can label each sentence on its
own, as with WhisperX's alignment.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

ENGINES = ("whisper", "parakeet", "whisper-npu")
SETTINGS = ("auto", *ENGINES)
SENTENCE_END = re.compile(r"[.!?…]+[\"'»”)]*$")


class EngineSettingError(ValueError):
    """An asr_engine value YakHack does not know."""


def validate_setting(value: Any) -> str:
    setting = str(value or "auto").strip().lower()
    if setting not in SETTINGS:
        raise EngineSettingError(f"Speech recognition must be one of {', '.join(SETTINGS)}, not {value!r}.")
    return setting


def parakeet_languages(env: Optional[Dict[str, str]] = None) -> set:
    env = os.environ if env is None else env
    raw = env.get("ASR_PARAKEET_LANGUAGES", "en")
    return {part.strip().lower() for part in raw.split(",") if part.strip()}


def resolve_engine(
    setting: Optional[str],
    language: str,
    env: Optional[Dict[str, str]] = None,
    npu_ready: Optional[Callable[[], bool]] = None,
) -> str:
    """
    The engine for one episode: the podcast's choice, or by language when it is
    "auto". npu_ready tells whether the NPU engine can run now (FastFlowLM
    reachable); whisper-npu falls back to whisper when it cannot.
    """
    env = os.environ if env is None else env
    npu_ready = npu_ready or (lambda: False)
    forced = (env.get("ASR_ENGINE") or "").strip().lower()
    if forced in ENGINES:  # operator override for every podcast, e.g. while testing
        chosen = forced
    else:
        chosen = validate_setting(setting)
        if chosen == "auto":
            if (language or "").lower() in parakeet_languages(env):
                return "parakeet"
            chosen = "whisper-npu"
    if chosen == "whisper-npu" and not npu_ready():
        return "whisper"
    return chosen


def _words(segment: Any) -> List[Dict[str, Any]]:
    """Words with start and end from onnx-asr's tokens (a token with a leading space starts a word)."""
    tokens: Sequence[str] = getattr(segment, "tokens", None) or []
    times: Sequence[float] = getattr(segment, "timestamps", None) or []
    seg_start, seg_end = float(segment.start), float(segment.end)
    words: List[Dict[str, Any]] = []
    for token, t in zip(tokens, times):
        if token.startswith((" ", "▁")) or not words:
            words.append({"word": token.strip(" ▁"), "start": round(seg_start + float(t), 3)})
        else:
            words[-1]["word"] += token
    words = [w for w in words if w["word"]]
    for current, following in zip(words, words[1:] + [None]):
        current["end"] = round(following["start"] if following else seg_end, 3)
        current["score"] = None  # Parakeet gives no word confidence; never a made-up 1.0 (#50)
    return words


def _split_sentences(words: List[Dict[str, Any]]) -> Iterable[List[Dict[str, Any]]]:
    sentence: List[Dict[str, Any]] = []
    for word in words:
        sentence.append(word)
        if SENTENCE_END.search(word["word"]):
            yield sentence
            sentence = []
    if sentence:
        yield sentence


def parakeet_result(segments: Iterable[Any], language: str) -> Dict[str, Any]:
    """onnx-asr TimestampedSegmentResults -> the WhisperX result shape, one segment per sentence."""
    out: List[Dict[str, Any]] = []
    for segment in segments:
        words = _words(segment)
        if not words:
            text = (getattr(segment, "text", "") or "").strip()
            if text:
                out.append({"start": round(float(segment.start), 3), "end": round(float(segment.end), 3), "text": text, "words": []})
            continue
        for sentence in _split_sentences(words):
            out.append({
                "start": sentence[0]["start"],
                "end": sentence[-1]["end"],
                "text": " ".join(w["word"] for w in sentence),
                "words": sentence,
            })
    word_segments = [w for seg in out for w in seg["words"]]
    return {"segments": out, "word_segments": word_segments, "language": language}


__all__ = [
    "ENGINES",
    "SETTINGS",
    "EngineSettingError",
    "parakeet_languages",
    "parakeet_result",
    "resolve_engine",
    "validate_setting",
]
