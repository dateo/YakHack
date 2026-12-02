"""
FastFlowLM: Whisper large-v3-turbo on the AMD Ryzen AI NPU (#31).

FastFlowLM runs as its own server (`flm serve --asr whisper-v3:turbo`) with an
OpenAI-compatible /v1/audio/transcriptions. YakHack sends it the decoded audio
as 16 kHz WAV and gets Whisper segments with start and end, but no word
timestamps; whisperx.align adds those on the CPU, as for CPU Whisper.

    FLM_URL        e.g. http://127.0.0.1:52625/v1 (unset: no NPU engine)
    FLM_ASR_MODEL  model name sent to the server (default whisper-v3)
    FLM_TIMEOUT    seconds per transcription request (default 3600)

Measured on a Ryzen AI 7 PRO 350: German spontaneous speech 16.4 % WER at about
10x real time, against 15.1 % at 2-4x for large-v2 on the CPU
(benchmarks/results/README.md).
"""

from __future__ import annotations

import io
import json
import os
import time
import urllib.error
import urllib.request
import uuid
import wave
from typing import Any, Dict, List, Optional

AVAILABILITY_SECONDS = 60.0
_checked: Dict[str, Any] = {"url": None, "at": 0.0, "ok": False}


class FlmError(RuntimeError):
    """FastFlowLM did not answer, or answered without usable segments."""


def base_url(env: Optional[Dict[str, str]] = None) -> str:
    env = os.environ if env is None else env
    return (env.get("FLM_URL") or "").strip().rstrip("/")


def model_name(env: Optional[Dict[str, str]] = None) -> str:
    env = os.environ if env is None else env
    return (env.get("FLM_ASR_MODEL") or "whisper-v3").strip()


def available(env: Optional[Dict[str, str]] = None, now: Optional[float] = None) -> bool:
    """Is a FastFlowLM server configured and answering? Remembered for a minute."""
    url = base_url(env)
    if not url:
        return False
    now = time.monotonic() if now is None else now
    if _checked["url"] == url and now - _checked["at"] < AVAILABILITY_SECONDS:
        return _checked["ok"]
    try:
        with urllib.request.urlopen(f"{url}/models", timeout=3) as response:
            ok = response.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        ok = False
    _checked.update(url=url, at=now, ok=ok)
    return ok


def wav_bytes(samples: Any, rate: int = 16000) -> bytes:
    """float samples in [-1, 1] (whisperx.load_audio) as 16-bit mono WAV."""
    import numpy as np

    pcm = (np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _multipart(fields: List[tuple], audio: bytes) -> tuple:
    boundary = uuid.uuid4().hex
    body = io.BytesIO()
    for key, value in fields:
        body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\n"
               f"Content-Type: audio/wav\r\n\r\n".encode())
    body.write(audio)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    return body.getvalue(), f"multipart/form-data; boundary={boundary}"


def transcribe(samples: Any, language: str, env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Transcribe 16 kHz samples on the NPU. Returns the whisperx shape
    {"segments": [{"start", "end", "text"}], "language"} without words.

    Raises FlmError when the server is unreachable or gives no timed segments.
    """
    env = os.environ if env is None else env
    url = base_url(env)
    if not url:
        raise FlmError("FLM_URL is not set")
    fields = [("model", model_name(env)), ("response_format", "verbose_json")]
    if language:
        fields.append(("language", language))
    body, content_type = _multipart(fields, wav_bytes(samples))
    request = urllib.request.Request(f"{url}/audio/transcriptions", data=body, method="POST",
                                     headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(request, timeout=float(env.get("FLM_TIMEOUT") or 3600)) as response:
            answer = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise FlmError(f"FastFlowLM answered HTTP {exc.code}: {exc.read()[:200]!r}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise FlmError(f"FastFlowLM at {url} could not be reached: {exc}") from exc
    if not isinstance(answer, dict):
        # FastFlowLM started without a speech model (flm serve … without --asr) answers null
        raise FlmError(f"FastFlowLM gave no transcript ({str(answer)[:80]}); was it started with --asr?")
    segments = []
    for seg in answer.get("segments") or []:
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        start, end = seg.get("start"), seg.get("end")
        if text and isinstance(start, (int, float)) and isinstance(end, (int, float)):
            segments.append({"start": float(start), "end": float(end), "text": text})
    if not segments and str(answer.get("text") or "").strip():
        raise FlmError("FastFlowLM returned text without timed segments (is the model Whisper?)")
    return {"segments": segments, "language": language}


__all__ = ["FlmError", "available", "base_url", "model_name", "transcribe", "wav_bytes"]
