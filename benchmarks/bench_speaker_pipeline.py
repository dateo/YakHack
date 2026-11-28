"""
Measure the speaker pipeline's audio decoding cost.

The optimizations in audio_utils reduced how many times an episode is decoded,
not how fast a single decode is. This script reports both the decode count and
the wall-clock time for the batched path against the per-segment path it
replaced, so the improvement can be quoted from a measurement rather than from
a call-count argument.

Run:
    venv/bin/python benchmarks/bench_speaker_pipeline.py
    venv/bin/python benchmarks/bench_speaker_pipeline.py --minutes 30 --speakers 4

Requires ffmpeg on PATH. Nothing here runs in CI; the equivalent invariants are
asserted in tests/test_audio_utils.py.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pydub import AudioSegment  # noqa: E402

import audio_utils  # noqa: E402


def generate_audio(path: str, minutes: float) -> None:
    """Synthesize a tone of the requested length with ffmpeg."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"sine=frequency=220:duration={minutes * 60:.0f}",
            "-ar", "16000", "-ac", "1",
            path,
        ],
        check=True,
    )


def build_ranges(minutes: float, speakers: int, clips_per_speaker: int) -> List[Tuple[int, int]]:
    total_seconds = int(minutes * 60)
    step = max(1, total_seconds // (speakers * clips_per_speaker + 1))
    ranges = []
    for index in range(speakers * clips_per_speaker):
        start = min(index * step, max(0, total_seconds - 2))
        ranges.append((start, start + 1))
    return ranges


def time_per_segment(path: str, ranges: List[Tuple[int, int]]) -> Tuple[float, int]:
    """The old behaviour: one full decode per range."""
    decodes = 0
    started = time.perf_counter()
    for start, end in ranges:
        AudioSegment.from_file(path)[start * 1000:end * 1000].get_array_of_samples()
        decodes += 1
    return time.perf_counter() - started, decodes


def time_batched(path: str, ranges: List[Tuple[int, int]]) -> Tuple[float, int]:
    """The current behaviour: one decode for every range."""
    started = time.perf_counter()
    audio_utils.load_audio_segments(path, ranges)
    return time.perf_counter() - started, 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=10.0, help="synthetic episode length")
    parser.add_argument("--speakers", type=int, default=4, help="distinct speakers to simulate")
    parser.add_argument("--clips-per-speaker", type=int, default=5, help="clips sampled per speaker")
    args = parser.parse_args()

    ranges = build_ranges(args.minutes, args.speakers, args.clips_per_speaker)

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "episode.wav")
        print(f"Generating {args.minutes:g} min of audio ...")
        generate_audio(path, args.minutes)
        size_mb = os.path.getsize(path) / (1024 * 1024)

        print(f"  file: {size_mb:.1f} MB, {len(ranges)} clips "
              f"({args.speakers} speakers x {args.clips_per_speaker})\n")

        batched_time, batched_decodes = time_batched(path, ranges)
        per_segment_time, per_segment_decodes = time_per_segment(path, ranges)

    rows = [
        ("per-segment (before)", per_segment_time, per_segment_decodes),
        ("batched (after)", batched_time, batched_decodes),
    ]
    print(f"{'variant':<24}{'seconds':>10}{'decodes':>10}")
    for label, seconds, decodes in rows:
        print(f"{label:<24}{seconds:>10.3f}{decodes:>10}")

    if batched_time > 0:
        print(f"\nspeedup: {per_segment_time / batched_time:.1f}x "
              f"({per_segment_decodes}x fewer decodes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
