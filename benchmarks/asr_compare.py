"""
Compare speech-to-text engines on YakHack's own reference recordings (#13).

Engines:
    whisper   faster-whisper (CTranslate2) with large-v2, batched, as YakHack
              transcribes through whisperx
    parakeet  NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0) through onnx-asr (ONNX
              Runtime), split by Silero voice activity detection

Per recording and engine: word error rate, speed (x real time), peak memory,
how close the recognised words land on the reference speaker changes
("turn start error", the timestamp quality diarization depends on), and
punctuation per 100 words. Each engine runs in its own process, so peak
memory is its own.

Recordings: every reference JSON in tests/fixtures/audio/ (Common Voice
conversations) and, if present, data/test-audio/ (AMI meeting excerpt from
scripts/fetch_test_audio.py). --repeat strings short clips together.

Setup (a separate environment; the project venv stays untouched):

    uv venv --python 3.12 venv-bench
    uv pip install --python venv-bench/bin/python faster-whisper==1.2.1 "onnx-asr[cpu,hub]==0.12.0" av numpy

Run from the repository root:

    venv-bench/bin/python benchmarks/asr_compare.py                  # both engines, CPU
    venv-bench/bin/python benchmarks/asr_compare.py --repeat 5       # ~3 minutes per conversation
    venv-bench/bin/python benchmarks/asr_compare.py --engines parakeet --parakeet-quantization int8

The report goes to benchmarks/results/<date>-<host>.md (and .json).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "benchmarks" / "results"
REFERENCE_DIRS = [ROOT / "tests" / "fixtures" / "audio", ROOT / "data" / "test-audio"]

# Languages YakHack offers for podcasts (web/src/pages/manage.tsx LANGUAGES)
PODCAST_LANGUAGES = ["de", "en", "fr", "es", "it", "nl"]
# Parakeet TDT 0.6B v3 model card: 25 European languages
PARAKEET_V3_LANGUAGES = {
    "bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it",
    "lv", "lt", "mt", "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk",
}


# --- shared helpers -------------------------------------------------------------


def _evaluation():
    """runner/evaluation.py on its own (the runner package needs the whole YakHack stack)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("yakhack_evaluation", ROOT / "runner" / "evaluation.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_audio(path: Path):
    """16 kHz mono float32 samples, decoded with PyAV."""
    import av
    import numpy as np

    container = av.open(str(path))
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = [f.to_ndarray().reshape(-1) for frame in container.decode(audio=0) for f in resampler.resample(frame)]
    return np.concatenate(chunks).astype(np.float32)


def references(selected: Sequence[str]) -> List[Path]:
    found = []
    for folder in REFERENCE_DIRS:
        # also subfolders: scripts/fetch_test_audio.py writes data/test-audio/<source>/
        for path in sorted(p for p in folder.rglob("*.json") if "common-voice" not in p.parts):
            try:
                ref = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            has_text = isinstance(ref, dict) and any((seg.get("text") or "").strip() for seg in ref.get("segments") or [])
            if has_text and "audio" in ref and (path.parent / ref["audio"]).exists():
                if not selected or ref.get("name", path.stem) in selected:
                    found.append(path)
    return found


def repeated(ref: Dict[str, Any], repeat: int) -> Tuple[str, List[Tuple[float, str]]]:
    """Reference text and turn starts (time, first word) for the clip strung together `repeat` times."""
    duration = float(ref.get("duration_seconds") or (ref["segments"][-1]["end"] + 0.5))
    text, turns = [], []
    for k in range(repeat):
        for seg in ref["segments"]:
            text.append(seg["text"])
            words = seg["text"].split()
            if words:
                turns.append((seg["start"] + k * duration, words[0]))
    return " ".join(text), turns


# Hesitations and backchannels: a reference may transcribe them, an engine may smooth them over.
# For search and quotes they carry no meaning, so a second WER leaves them out on both sides.
FILLERS = {
    "um", "uh", "erm", "er", "ah", "mm", "mhm", "hmm", "hm", "mmhmm", "uhhuh", "mmm",
    "äh", "ähm", "öh", "öhm", "ehm", "hm", "mh",
}


def without_fillers(text: str) -> str:
    return " ".join(w for w in text.split() if norm_word(w) not in FILLERS)


def norm_word(word: str) -> str:
    word = unicodedata.normalize("NFKC", word).lower()
    return re.sub(r"[^\w]", "", word)


def turn_start_error(turns: Sequence[Tuple[float, str]], words: Sequence[Tuple[float, str]], window: float = 3.0):
    """
    For each reference turn, the recognised occurrence of its first word nearest
    to the turn start (within `window` s). Returns (median |error| in s, share of
    turns found).
    """
    errors, found = [], 0
    for t_ref, first in turns:
        target = norm_word(first)
        candidates = [abs(t - t_ref) for t, w in words if norm_word(w) == target and abs(t - t_ref) <= window]
        if candidates:
            found += 1
            errors.append(min(candidates))
    if not turns:
        return None, None
    errors.sort()
    median = errors[len(errors) // 2] if errors else None
    return median, found / len(turns)


def punctuation_per_100_words(text: str) -> float:
    words = len(text.split())
    return round(100 * len(re.findall(r"[.,;:?!]", text)) / words, 1) if words else 0.0


def peak_memory_mb() -> float:
    import resource

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0)  # Linux: KB


# --- engines (each runs inside a worker process) -------------------------------


def run_whisper(audio, language: str, args: argparse.Namespace) -> Tuple[str, List[Tuple[float, str]]]:
    from faster_whisper import BatchedInferencePipeline, WhisperModel

    model = _cached("whisper", lambda: WhisperModel(args.whisper_model, device=args.whisper_device,
                                                     compute_type=args.whisper_compute))
    pipeline = BatchedInferencePipeline(model=model)
    segments, _ = pipeline.transcribe(audio, language=language, batch_size=args.batch, beam_size=5, word_timestamps=True)
    text, words = [], []
    for seg in segments:
        text.append(seg.text)
        words.extend((w.start, w.word) for w in (seg.words or []))
    return " ".join(text), words


def run_parakeet(audio, language: str, args: argparse.Namespace) -> Tuple[str, List[Tuple[float, str]]]:
    import onnx_asr

    providers = [p.strip() for p in args.parakeet_providers.split(",") if p.strip()]

    def load():
        model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization=args.parakeet_quantization,
                                    providers=providers or None)
        # The small VAD stays on the CPU: ONNX Runtime would otherwise hand it to every available
        # provider, and MIGraphX cannot parse Silero's branches ("unordered nodes").
        vad = onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"])
        return model.with_vad(vad).with_timestamps()

    engine = _cached("parakeet", load)
    text, words = [], []
    for seg in engine.recognize(audio):
        text.append(seg.text)
        current: Optional[Tuple[float, str]] = None
        for token, t in zip(seg.tokens or [], seg.timestamps or []):
            if token.startswith((" ", "▁")) or current is None:  # a token with a leading space starts a word
                if current:
                    words.append(current)
                current = (seg.start + t, token.strip(" ▁"))
            else:
                current = (current[0], current[1] + token)
        if current:
            words.append(current)
    return " ".join(text), words


ENGINES = {"whisper": run_whisper, "parakeet": run_parakeet}
_CACHE: Dict[str, Any] = {}


def _cached(key: str, factory):
    if key not in _CACHE:
        t = time.time()
        _CACHE[key] = factory()
        _CACHE[f"{key}:load_seconds"] = round(time.time() - t, 1)
    return _CACHE[key]


def worker(args: argparse.Namespace) -> int:
    """One engine over all recordings; prints one JSON result per line."""
    evaluation = _evaluation()
    run = ENGINES[args.worker]
    # Load (and on first use download) the model before any clock starts: a
    # short silent clip goes through the engine once.
    import numpy as np

    run(np.zeros(16000 * 2, dtype=np.float32), "en", args)
    for ref_path in references(args.only):
        ref = json.loads(ref_path.read_text(encoding="utf-8"))
        import numpy as np

        audio = np.tile(load_audio(ref_path.parent / ref["audio"]), args.repeat)
        reference_text, turns = repeated(ref, args.repeat)
        t = time.time()
        try:
            text, words = run(audio, ref["language"], args)
        except Exception as exc:  # noqa: BLE001 - reported in the table
            print(json.dumps({"recording": ref["name"], "engine": args.worker, "error": str(exc)}), flush=True)
            continue
        seconds = time.time() - t
        audio_seconds = len(audio) / 16000
        wer = evaluation.word_error_rate(reference_text, text)
        wer_content = evaluation.word_error_rate(without_fillers(reference_text), without_fillers(text))
        turn_error, turns_found = turn_start_error(turns, words)
        print(json.dumps({
            "recording": ref["name"], "language": ref["language"], "engine": args.worker,
            "audio_seconds": round(audio_seconds, 1), "seconds": round(seconds, 1),
            "x_real_time": round(audio_seconds / seconds, 1),
            "load_seconds": _CACHE.get(f"{args.worker}:load_seconds"),
            "wer": round(wer.wer, 4), "substitutions": wer.substitutions, "deletions": wer.deletions,
            "insertions": wer.insertions, "reference_words": wer.reference_words,
            "wer_without_fillers": round(wer_content.wer, 4),
            "turn_start_error_s": None if turn_error is None else round(turn_error, 2),
            "turns_found": None if turns_found is None else round(turns_found, 2),
            "punctuation_per_100_words": punctuation_per_100_words(text),
            "reference_punctuation_per_100_words": punctuation_per_100_words(reference_text),
            "peak_memory_mb": peak_memory_mb(),
            "sample": text[:160],
            "text": text,
        }, ensure_ascii=False), flush=True)
    return 0


# --- driver ----------------------------------------------------------------------


def hardware() -> Dict[str, Any]:
    cpu = platform.processor() or ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    ram = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                ram = round(int(line.split()[1]) / 1024 / 1024)
    except OSError:
        pass
    return {"host": platform.node(), "cpu": cpu, "cores": os.cpu_count(), "ram_gb": ram, "python": platform.python_version()}


def engine_label(engine: str, args: argparse.Namespace) -> str:
    if engine == "whisper":
        return f"faster-whisper {args.whisper_model} · {args.whisper_device} {args.whisper_compute} · batch {args.batch}"
    return (f"Parakeet TDT 0.6B v3 · onnx-asr · {args.parakeet_providers or 'CPUExecutionProvider'}"
            f" · {args.parakeet_quantization or 'fp32'} · Silero VAD")


def report(rows: List[Dict[str, Any]], args: argparse.Namespace, hw: Dict[str, Any]) -> str:
    lines = [
        f"# Speech-to-text comparison, {date.today().isoformat()}", "",
        f"Machine: {hw['cpu']}, {hw['cores']} threads, {hw['ram_gb']} GB RAM · Python {hw['python']} · clips repeated {args.repeat}x", "",
        "Engines:", *[f"- **{e}**: {engine_label(e, args)}" for e in args.engines], "",
        "| Recording | Engine | WER | WER without fillers | Speed | Turn start error | Turns found | Punct./100 words (ref) | Peak memory |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['recording']} | {r['engine']} | failed: {r['error'][:80]} | | | | | | |")
            continue
        turn_error = "" if r["turn_start_error_s"] is None else f"{r['turn_start_error_s']} s"
        turns_found = "" if r["turns_found"] is None else f"{r['turns_found']:.0%}"
        lines.append(
            f"| {r['recording']} ({r['audio_seconds']:.0f} s) | {r['engine']} | {r['wer']:.1%} "
            f"({r['substitutions']} sub, {r['deletions']} del, {r['insertions']} ins / {r['reference_words']}) | "
            f"{r.get('wer_without_fillers', 0):.1%} | {r['x_real_time']}x | {turn_error} | {turns_found} | "
            f"{r['punctuation_per_100_words']} ({r['reference_punctuation_per_100_words']}) | {r['peak_memory_mb']:.0f} MB |"
        )
    lines += ["", "Language coverage for YakHack's podcast languages:", "",
              "| Language | faster-whisper | Parakeet v3 |", "|---|---|---|"]
    lines += [f"| {lang} | yes | {'yes' if lang in PARAKEET_V3_LANGUAGES else 'no'} |" for lang in PODCAST_LANGUAGES]
    lines += ["", "Samples (first 160 characters):", ""]
    lines += [f"- {r['recording']} · {r['engine']}: “{r.get('sample', '')}”" for r in rows if "sample" in r]
    lines += ["", "Command:", "", "```", " ".join([Path(sys.executable).name, *sys.argv]), "```", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engines", nargs="+", default=["whisper", "parakeet"], choices=sorted(ENGINES))
    parser.add_argument("--only", nargs="*", default=[], help="recording names, e.g. conversation-de")
    parser.add_argument("--repeat", type=int, default=1, help="string each clip together this many times")
    parser.add_argument("--batch", type=int, default=8, help="faster-whisper batch size")
    parser.add_argument("--whisper-model", default="large-v2")
    parser.add_argument("--whisper-device", default="cpu")
    parser.add_argument("--whisper-compute", default="int8")
    parser.add_argument("--parakeet-quantization", default=None, help="int8 for the quantized model (default fp32)")
    parser.add_argument("--parakeet-providers", default="", help="ONNX Runtime providers, comma-separated")
    parser.add_argument("--out", type=Path, default=None, help="report path (default benchmarks/results/<date>-<host>.md)")
    parser.add_argument("--worker", choices=sorted(ENGINES), help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.worker:
        return worker(args)

    refs = references(args.only)
    if not refs:
        print("No reference recordings found (tests/fixtures/audio/*.json, data/test-audio/*.json).")
        return 1
    print(f"{len(refs)} recordings: {', '.join(p.stem for p in refs)}")
    rows: List[Dict[str, Any]] = []
    for engine in args.engines:
        print(f"\n== {engine_label(engine, args)}")
        command = [sys.executable, __file__, "--worker", engine, *_strip_engines(sys.argv[1:])]
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
        for line in proc.stdout:
            line = line.strip()
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            rows.append(row)
            if "error" in row:
                print(f"   {row['recording']}: failed: {row['error']}")
            else:
                print(f"   {row['recording']}: WER {row['wer']:.1%} ({row['wer_without_fillers']:.1%} without fillers), "
                      f"{row['x_real_time']}x real time, "
                      f"turn start error {row['turn_start_error_s']} s, peak {row['peak_memory_mb']:.0f} MB")
        proc.wait()

    hw = hardware()
    out = args.out or RESULTS / f"{date.today().isoformat()}-{re.sub(r'[^A-Za-z0-9_-]', '_', hw['host'])}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(rows, args, hw), encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps({"hardware": hw, "args": {k: v for k, v in vars(args).items() if k != "out"},
                                                    "rows": rows}, ensure_ascii=False, indent=2, default=str) + "\n",
                                        encoding="utf-8")
    print(f"\nReport: {out.relative_to(ROOT) if str(out).startswith(str(ROOT)) else out}")
    return 0


def _strip_engines(argv: Sequence[str]) -> List[str]:
    """The worker gets every option except --engines (and its values) and --out."""
    out, skip = [], False
    for a in argv:
        if a in ("--engines", "--out"):
            skip = True
            continue
        if skip and not a.startswith("--"):
            continue
        skip = False
        out.append(a)
    return out


if __name__ == "__main__":
    sys.exit(main())
