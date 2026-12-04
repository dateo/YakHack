"""
The benchmark recordings as YakHack itself transcribes them (#51, realistic measurement).

benchmarks/llm_compare.py measures summaries and their statements on reference
transcripts. Those are not what YakHack's users have: the Swiss talk's reference
is subtitle cues of 6 to 10 words, AMI's is hand-made turns. Citation and the
support check behave differently on such fragments than on the segments
YakHack's own speech recognition writes.

This script runs the recordings through YakHack's pipeline (runTranscribe with
speaker assignment, the engine YakHack would pick: whisper-npu when FastFlowLM
runs, else Whisper or Parakeet) and saves the segments next to the references:

    data/test-audio/yakhack/swiss-36c3.json        German talk, 10 minutes
    data/test-audio/yakhack/ES2002a-first600s.json English meeting, 10 minutes

llm_compare.py then also offers the cases swiss-10min-asr and ami-10min-asr.
data/test-audio/ is git-ignored: the transcripts stay local.

From the repository root (needs ffmpeg; speakers need HUGGING_FACE_TOKEN as for
the app):

    venv/bin/python benchmarks/transcribe_reference.py
    venv/bin/python benchmarks/transcribe_reference.py --only swiss-36c3 --engine whisper
    venv/bin/python benchmarks/llm_compare.py --only swiss-10min swiss-10min-asr ami-10min ami-10min-asr

Prints numbers only: engine, time, segments, words per segment, speakers, peak memory.
"""

from __future__ import annotations

import argparse
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data" / "test-audio"
OUT = DATA / "yakhack"
REFERENCES = [DATA / "swiss-36c3.json", DATA / "ami" / "ES2002a-first600s.json"]


def segment_record(segment: dict) -> dict:
    """What the benchmark needs of a segment: speaker, time, text (no word timings)."""
    return {"speaker": segment.get("speaker"), "start": float(segment["start"]), "end": float(segment["end"]),
            "text": str(segment.get("text", "")).strip()}


def transcribe(reference_path: Path, engine: str | None) -> dict:
    from runner.models import HardwareConfig
    from runner.transcription_service import runTranscribe

    ref = json.loads(reference_path.read_text(encoding="utf-8"))
    work = ROOT / "logs" / "transcribe-reference" / ref["name"]
    shutil.rmtree(work, ignore_errors=True)  # runTranscribe reuses a transcript.json it finds there
    work.mkdir(parents=True)
    started = time.time()
    result = runTranscribe(str(reference_path.parent / ref["audio"]), True, str(work), HardwareConfig(device="cpu"),
                           language=ref["language"], engine=engine)
    segments = [segment_record(s) for s in result.get("segments", []) if str(s.get("text", "")).strip()]
    return {
        "name": ref["name"], "language": ref["language"], "audio": ref["audio"],
        "reference": str(reference_path.relative_to(ROOT)), "asr_engine": result.get("asr_engine"),
        "seconds": round(time.time() - started), "built": time.strftime("%Y-%m-%d"),
        "license": ref.get("license"), "attribution": ref.get("attribution"),
        "segments": segments,
    }


def describe(found: dict) -> str:
    words = [len(s["text"].split()) for s in found["segments"]] or [0]
    speakers = {s["speaker"] for s in found["segments"] if s["speaker"]}
    import resource

    peak_gb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024  # kB on Linux
    return (f"{found['name']}: engine {found['asr_engine']}, {found['seconds']} s, {len(found['segments'])} segments, "
            f"words per segment median {statistics.median(words):.0f} (max {max(words)}), {len(speakers)} speakers, "
            f"peak memory of this process so far {peak_gb:.1f} GB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", help="reference names, e.g. swiss-36c3 ES2002a-first600s")
    parser.add_argument("--engine", help="whisper, parakeet or whisper-npu instead of YakHack's choice")
    args = parser.parse_args()

    chosen = [p for p in REFERENCES if p.exists() and (not args.only or p.stem in args.only)]
    if not chosen:
        print("No reference recordings found. scripts/fetch_test_audio.py downloads them.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for path in chosen:
        found = transcribe(path, args.engine)
        (OUT / f"{found['name']}.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
        print(describe(found))
    print(f"Saved in {OUT.relative_to(ROOT)}/ (git-ignored).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
