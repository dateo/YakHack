"""
Why does diarization find 2 of the 3 speakers in the test conversations? (#30)

For tests/fixtures/audio/conversation-{de,en} this prints:

1. Raw pyannote output (no YakHack post-processing) for each model and
   speaker setting: how many labels, seconds per label, and per reference
   turn the label that covers it most. Two reference speakers on the same
   label means pyannote merged them.
2. The production pipeline (runTranscribe with speakers): distinct speakers
   per segment (what the e2e test counts) and per word. Fewer per segment
   than per word means a transcript segment spans two turns and the shorter
   speaker loses the majority vote in whisperx.assign_word_speakers.

Needs HUGGING_FACE_TOKEN (read by config.py from .env) with the pyannote
models' terms accepted, and ffmpeg. From the repository root:

    venv/bin/python scripts/diarization_check.py
    venv/bin/python scripts/diarization_check.py --models pyannote/speaker-diarization-community-1
    venv/bin/python scripts/diarization_check.py --skip-pipeline     # only step 1
    venv/bin/python scripts/diarization_check.py --ami               # the AMI meeting excerpt instead
    ASR_ENGINE=whisper venv/bin/python scripts/diarization_check.py --ami --skip-raw   # pipeline with Whisper

--ami uses data/test-audio/ami/ES2002a-first600s.json (10 minutes, 4 speakers;
scripts/fetch_test_audio.py downloads it). For long recordings the per-turn
list is replaced by a table of seconds per reference speaker and label and
the share of speech on the right label (each label matched to at most one
speaker).

Prints numbers and labels only, no audio or transcript text beyond the
reference sentences' first words.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "tests" / "fixtures" / "audio"
AMI = ROOT / "data" / "test-audio" / "ami" / "ES2002a-first600s.json"
MODELS = ["pyannote/speaker-diarization-community-1", "pyannote/speaker-diarization-3.1"]
SETTINGS = {"min2-max4 (production)": {"min_speakers": 2, "max_speakers": 4},
            "exactly 3": {"num_speakers": 3},
            "no hint": {}}


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def label_per_turn(reference: dict, turns: list) -> list:
    """For each reference segment: (reference speaker, diarization label covering it most, share covered)."""
    rows = []
    for seg in reference["segments"]:
        cover = defaultdict(float)
        for start, end, label in turns:
            cover[label] += overlap(seg["start"], seg["end"], start, end)
        length = max(seg["end"] - seg["start"], 1e-6)
        label, seconds = max(cover.items(), key=lambda kv: kv[1]) if cover else ("-", 0.0)
        rows.append((seg["speaker"], label, seconds / length, seg["start"], seg["end"]))
    return rows


def confusion(reference: dict, turns: list) -> dict:
    """Seconds of overlap per (reference speaker, label)."""
    table = defaultdict(lambda: defaultdict(float))
    for seg in reference["segments"]:
        for start, end, label in turns:
            table[seg["speaker"]][label] += overlap(seg["start"], seg["end"], start, end)
    return table


def matched_share(table: dict, reference: dict) -> float:
    """Share of reference speech on 'its' label, labels matched to speakers one-to-one (largest overlap first)."""
    cells = sorted(((sec, ref, label) for ref, row in table.items() for label, sec in row.items()), reverse=True)
    used_ref, used_label, matched = set(), set(), 0.0
    for sec, ref, label in cells:
        if ref not in used_ref and label not in used_label:
            used_ref.add(ref)
            used_label.add(label)
            matched += sec
    total = sum(seg["end"] - seg["start"] for seg in reference["segments"])
    return matched / total if total else 0.0


def print_confusion(reference: dict, turns: list, indent: str = "        ") -> None:
    table = confusion(reference, turns)
    labels = sorted({label for row in table.values() for label in row})
    print(f"{indent}{'':12s}" + "".join(f"{label:>12s}" for label in labels))
    for ref in sorted(table):
        print(f"{indent}{ref:12s}" + "".join(f"{table[ref].get(label, 0.0):11.1f}s" for label in labels))
    print(f"{indent}speech on the matched label: {matched_share(table, reference):.0%}")


def word_accuracy(reference: dict, words: list) -> tuple:
    """
    Words whose speaker is the reference speaker at the word's middle, with
    labels matched to speakers one-to-one by word count. Words in silence or
    in overlapping speech are left out. Returns (share right, words counted).
    """
    counts = defaultdict(Counter)
    for word in words:
        if word.get("start") is None or word.get("end") is None or not word.get("speaker"):
            continue
        mid = (float(word["start"]) + float(word["end"])) / 2
        speaking = {seg["speaker"] for seg in reference["segments"] if seg["start"] <= mid <= seg["end"]}
        if len(speaking) == 1:
            counts[speaking.pop()][word["speaker"]] += 1
    cells = sorted(((n, ref, label) for ref, row in counts.items() for label, n in row.items()), reverse=True)
    used_ref, used_label, right = set(), set(), 0
    for n, ref, label in cells:
        if ref not in used_ref and label not in used_label:
            used_ref.add(ref)
            used_label.add(label)
            right += n
    total = sum(sum(row.values()) for row in counts.values())
    return (right / total if total else 0.0), total


def verdict(rows: list) -> str:
    by_ref = defaultdict(Counter)
    for ref, label, _, _, _ in rows:
        by_ref[ref][label] += 1
    main_label = {ref: c.most_common(1)[0][0] for ref, c in by_ref.items()}
    merged = defaultdict(list)
    for ref, label in main_label.items():
        merged[label].append(ref)
    joined = [refs for refs in merged.values() if len(refs) > 1]
    if joined:
        return "merged: " + "; ".join(" + ".join(sorted(r)) for r in joined)
    return "all reference speakers on their own label"


def diarize_raw(models: list, references: list, audio_by_name: dict) -> None:
    from config import HUGGING_FACE_TOKEN
    from whisperx.diarize import DiarizationPipeline

    for model in models:
        print(f"\n=== {model} ===")
        t = time.time()
        try:
            pipeline = DiarizationPipeline(model_name=model, token=HUGGING_FACE_TOKEN, device="cpu")
        except Exception as exc:  # noqa: BLE001
            print(f"  could not load: {exc}")
            continue
        print(f"  loaded in {time.time() - t:.0f} s")
        for ref in references:
            audio = audio_by_name[ref["name"]]
            print(f"\n  {ref['name']} (reference: {len(ref['speakers'])} speakers, {len(ref['segments'])} turns)")
            for setting, kwargs in SETTINGS.items():
                t = time.time()
                df = pipeline(audio, **kwargs)
                turns = [(float(r.start), float(r.end), str(r.speaker)) for r in df.itertuples()]
                seconds = Counter()
                for start, end, label in turns:
                    seconds[label] += end - start
                rows = label_per_turn(ref, turns)
                share = matched_share(confusion(ref, turns), ref)
                print(f"    {setting:24s} {len(seconds)} labels "
                      f"({', '.join(f'{k} {v:.1f}s' for k, v in sorted(seconds.items()))}) "
                      f"in {time.time() - t:.1f} s -> {verdict(rows)}; {share:.0%} on the matched label")
                if setting.startswith("min2") and len(rows) <= 12:
                    for ref_speaker, label, covered, start, end in rows:
                        print(f"        {start:5.1f}-{end:5.1f}  {ref_speaker:10s} -> {label:12s} ({covered:.0%} covered)")
                elif setting.startswith("min2") or len(rows) > 12:
                    print_confusion(ref, turns)


def pipeline_check(references: list) -> None:
    from runner.evaluation import distinct_speakers
    from runner.models import HardwareConfig
    from runner.transcription_service import runTranscribe

    print("\n=== production pipeline (runTranscribe, speakers on) ===")
    for ref in references:
        out = ROOT / "logs" / "diarization-check"
        out.mkdir(parents=True, exist_ok=True)
        t = time.time()
        result = runTranscribe(str(ref["_dir"] / ref["audio"]), True, str(out), HardwareConfig(device="cpu"),
                               language=ref["language"])
        segments = result.get("segments", [])
        words = [w for s in segments for w in s.get("words") or []]
        word_speakers = {w.get("speaker") for w in words if w.get("speaker")}
        print(f"\n  {ref['name']}: engine {result.get('asr_engine')}, {time.time() - t:.0f} s")
        print(f"    speakers per segment: {distinct_speakers(segments)}, per word: {len(word_speakers)}, "
              f"reference: {len(ref['speakers'])}")
        turns = [(float(s["start"]), float(s["end"]), str(s.get("speaker"))) for s in segments]
        print(f"    speech on the matched label (segments): {matched_share(confusion(ref, turns), ref):.0%}")
        share, counted = word_accuracy(ref, words)
        seg_words = [{**w, "speaker": seg.get("speaker")} for seg in segments for w in seg.get("words") or []]
        seg_share, _ = word_accuracy(ref, seg_words)
        print(f"    words with the right speaker: {share:.0%} by word label, {seg_share:.0%} by segment label "
              f"({counted} words with one reference speaker)")
        if len(segments) > 20:
            continue
        for seg in segments:
            seg_words = Counter(w.get("speaker") for w in seg.get("words") or [])
            mixed = f"  words: {dict(seg_words)}" if len(seg_words) > 1 else ""
            first = " ".join(seg.get("text", "").split()[:4])
            print(f"      {float(seg['start']):5.1f}-{float(seg['end']):5.1f} {str(seg.get('speaker')):12s} {first!r}{mixed}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--skip-pipeline", action="store_true", help="only the raw diarization")
    parser.add_argument("--skip-raw", action="store_true", help="only the production pipeline")
    parser.add_argument("--ami", action="store_true", help="the AMI meeting excerpt instead of the test conversations")
    parser.add_argument("--settings", nargs="+", choices=list(SETTINGS), help="only these speaker settings")
    args = parser.parse_args()
    if args.settings:
        for name in list(SETTINGS):
            if name not in args.settings:
                del SETTINGS[name]

    import runner  # noqa: F401  (hides harmless library warnings, as in the API)
    import whisperx

    paths = [AMI] if args.ami else sorted(FIXTURES.glob("conversation-*.json"))
    missing = [p for p in paths if not p.exists()]
    if missing:
        print(f"Missing: {', '.join(map(str, missing))}. For AMI run scripts/fetch_test_audio.py first.")
        return 1
    references = []
    for path in paths:
        ref = json.loads(path.read_text(encoding="utf-8"))
        ref["_dir"] = path.parent
        references.append(ref)
    audio_by_name = {ref["name"]: whisperx.load_audio(str(ref["_dir"] / ref["audio"])) for ref in references}
    if not args.skip_raw:
        diarize_raw(args.models, references, audio_by_name)
    if not args.skip_pipeline:
        pipeline_check(references)
    return 0


if __name__ == "__main__":
    sys.exit(main())
