"""
Whisper large-v3-turbo on the AMD NPU through FastFlowLM: accuracy and speed (#31).

Sends each recording to a running FastFlowLM server (OpenAI-compatible
/v1/audio/transcriptions) and compares the text with the reference, as
benchmarks/asr_compare.py does for the CPU engines. Prints the word error rate
(also without fillers), the time and the speed against real time, plus the
start of the text, so a wrong language is visible at once.

Setup (Ubuntu 24.04/25.10, Ryzen AI 300 with XDNA2; see https://fastflowlm.com/docs/install_lin/):

    sudo add-apt-repository ppa:lemonade-team/stable && sudo apt update
    sudo apt install libxrt-npu2 amdxdna-dkms && sudo reboot
    sudo apt install ./fastflowlm*.deb          # from github.com/ROCm/FastFlowLM/releases
    ulimit -l                                   # must say unlimited (see the docs otherwise)
    flm validate                                # NPU: /dev/accel/accel0, firmware >= 1.1.0.0

In a second terminal, keep the server running (it downloads the model once):

    flm serve --asr whisper-v3:turbo

Then, from the repository root (only the standard library and numpy/PyAV are needed):

    venv/bin/python benchmarks/flm_asr_check.py
    venv/bin/python benchmarks/flm_asr_check.py --no-language      # let Whisper detect the language
    venv/bin/python benchmarks/flm_asr_check.py --only conversation-de

References: tests/fixtures/audio/conversation-{de,en} and, if present,
data/test-audio/swiss-36c3 (German, spontaneous, 10 min) and the AMI
excerpt. CPU numbers to compare with are in benchmarks/results/README.md.
Watch `top` meanwhile: the CPU should stay nearly idle if the NPU does the work.
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCES = [
    ROOT / "tests" / "fixtures" / "audio" / "conversation-de.json",
    ROOT / "tests" / "fixtures" / "audio" / "conversation-en.json",
    ROOT / "data" / "test-audio" / "swiss-36c3.json",
    ROOT / "data" / "test-audio" / "ami" / "ES2002a-first600s.json",
]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def wav_bytes(path: Path) -> tuple:
    """The recording as 16 kHz mono 16-bit WAV (what Whisper uses anyway), and its length in seconds."""
    import wave

    import av
    import numpy as np

    container = av.open(str(path))
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    samples = np.concatenate(
        [f.to_ndarray().reshape(-1) for frame in container.decode(audio=0) for f in resampler.resample(frame)]
    ).astype(np.int16)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(samples.tobytes())
    return buffer.getvalue(), len(samples) / 16000


def transcribe(url: str, model: str, audio: bytes, filename: str, language: str | None, timeout: float,
               words: bool = False) -> dict:
    """POST multipart/form-data with the standard library (no extra dependency)."""
    boundary = uuid.uuid4().hex
    fields = [("model", model), ("response_format", "verbose_json")]
    if language:
        fields.append(("language", language))
    if words:  # OpenAI's form: one field per granularity
        fields += [("timestamp_granularities[]", "segment"), ("timestamp_granularities[]", "word")]
    body = io.BytesIO()
    for key, value in fields:
        body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
               f"Content-Type: audio/wav\r\n\r\n".encode())
    body.write(audio)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    request = urllib.request.Request(
        f"{url}/audio/transcriptions", data=body.getvalue(), method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def describe_timing(result: dict, seconds: float) -> None:
    """What the answer offers for speaker assignment: segment and word timestamps (keys and samples only)."""
    segments = result.get("segments") or []
    words = result.get("words") or [w for seg in segments for w in (seg.get("words") or [])]
    print(f"  language in the answer: {result.get('language')!r}, duration {result.get('duration')!r}")
    if not segments:
        print("  segments: none")
    else:
        first = segments[0]
        timed = [s for s in segments if isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float))]
        lengths = [s["end"] - s["start"] for s in timed]
        print(f"  segments: {len(segments)}, keys {sorted(first)}; with start/end: {len(timed)}")
        if lengths:
            print(f"    lengths {min(lengths):.1f}-{max(lengths):.1f} s, last ends at {timed[-1]['end']:.1f} s of {seconds:.0f} s")
        for seg in segments[:3]:
            print(f"    {seg.get('start')!r}-{seg.get('end')!r}: {str(seg.get('text', ''))[:60]!r}")
    if words:
        print(f"  words: {len(words)}, keys {sorted(words[0])}; first {words[:3]}")
    else:
        print("  words: none")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:52625/v1", help="FastFlowLM server (default port 52625)")
    parser.add_argument("--model", default="whisper-v3")
    parser.add_argument("--only", nargs="+", help="reference names, e.g. conversation-de swiss-36c3")
    parser.add_argument("--no-language", action="store_true", help="do not send the language field")
    parser.add_argument("--runs", type=int, default=2, help="timed runs per recording after the warm-up (default 2)")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--words", action="store_true", help="also ask for word timestamps (timestamp_granularities[])")
    args = parser.parse_args()

    evaluation = _load("yakhack_evaluation", ROOT / "runner" / "evaluation.py")
    compare = _load("yakhack_asr_compare", ROOT / "benchmarks" / "asr_compare.py")

    try:
        with urllib.request.urlopen(f"{args.url}/models", timeout=10) as response:
            models = [m.get("id") for m in json.loads(response.read()).get("data", [])]
        print(f"FastFlowLM at {args.url}: models {models}")
    except (urllib.error.URLError, OSError) as exc:
        print(f"FastFlowLM does not answer at {args.url} ({exc}). Start it first: flm serve --asr whisper-v3:turbo")
        return 1

    refs = []
    for path in REFERENCES:
        if not path.exists():
            continue
        ref = json.loads(path.read_text(encoding="utf-8"))
        if args.only and ref["name"] not in args.only:
            continue
        refs.append((path, ref))
    if not refs:
        print("No reference found.")
        return 1

    warmed = False
    rows = []
    for path, ref in refs:
        audio, seconds = wav_bytes(path.parent / ref["audio"])
        language = None if args.no_language else ref["language"]
        if not warmed:  # the first request also loads the model onto the NPU
            transcribe(args.url, args.model, audio, f"{ref['name']}.wav", language, args.timeout, args.words)
            warmed = True
        times, result = [], {}
        for _ in range(max(1, args.runs)):
            t = time.time()
            try:
                result = transcribe(args.url, args.model, audio, f"{ref['name']}.wav", language, args.timeout, args.words)
            except urllib.error.HTTPError as exc:
                print(f"{ref['name']}: HTTP {exc.code}: {exc.read()[:300]!r}")
                break
            times.append(time.time() - t)
        if not times:
            continue
        text = result.get("text", "")
        reference = " ".join(seg["text"] for seg in ref["segments"])
        wer = evaluation.word_error_rate(reference, text)
        wer_content = evaluation.word_error_rate(compare.without_fillers(reference), compare.without_fillers(text))
        best = min(times)
        extra = sorted(k for k in result if k not in ("text", "model"))
        rows.append((ref["name"], ref["language"], seconds, wer.wer, wer_content.wer, best))
        print(f"\n{ref['name']} ({ref['language']}, {seconds:.0f} s audio)")
        print(f"  WER {wer.wer:.1%} ({wer_content.wer:.1%} without fillers): {wer}")
        print(f"  time {best:.1f} s (runs: {', '.join(f'{t:.1f}' for t in times)}), {seconds / best:.1f}x real time")
        print(f"  other fields in the answer: {extra or 'none'}")
        print(f"  text starts: {text[:120]!r}")
        describe_timing(result, seconds)

    print("\n| Recording | Language | Audio | WER | WER without fillers | Time | × real time |")
    print("|---|---|---|---|---|---|---|")
    for name, lang, seconds, w, wc, best in rows:
        print(f"| {name} | {lang} | {seconds:.0f} s | {w:.1%} | {wc:.1%} | {best:.1f} s | {seconds / best:.1f}× |")
    print(f"\nlanguage field {'not sent' if args.no_language else 'sent'}; model {args.model}; Whisper large-v3-turbo on the NPU")
    return 0


if __name__ == "__main__":
    sys.exit(main())
