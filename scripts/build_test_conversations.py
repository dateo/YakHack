"""
Build short test conversations from Mozilla Common Voice clips (CC0).

Common Voice clips each hold one sentence from one volunteer. This script picks
a few speakers, alternates their clips with short pauses into one file, and
writes the exact reference next to it: who says what, from when to when. The
result is a realistic multi-speaker recording whose correct transcript and
speaker turns are known, small enough to commit.

Get the input from the Mozilla Data Collective, https://mozilladatacollective.com (free account): download a
Common Voice release for a language. Either pass the downloaded .tar.gz with
--archive (nothing else is unpacked: the script reads validated.tsv, picks the
clips and extracts only those), or extract it yourself so that a folder with
`validated.tsv` and `clips/` exists, e.g. cv-corpus-21.0-2025-03-14/de.

Without downloading the archive: copy the download link from the Data
Collective and stream it; reading stops as soon as enough clips are found,
which also ends the download:
    curl -sSfL "<download link>" | venv/bin/python scripts/build_test_conversations.py --stream

Usage (repo root; needs ffmpeg on PATH). Language and release are detected
from the download (locale column or folder name, and the cv-corpus-<version>
folder); pass --lang or --corpus to override:
    venv/bin/python scripts/build_test_conversations.py --archive ~/Downloads/cv-corpus-21.0-2025-03-14-de.tar.gz
    venv/bin/python scripts/build_test_conversations.py --cv-dir ~/Downloads/cv-corpus-21.0-2025-03-14/de
    venv/bin/python scripts/build_test_conversations.py --cv-dir ~/Downloads/cv-corpus-21.0-2025-03-14/en

Output (tests/fixtures/audio/ by default):
    conversation-<lang>.mp3     16 kHz mono, about 45-60 s
    conversation-<lang>.json    reference: speakers, segments with start, end, text, source clip
    LICENSES.md                 one entry per file, with every clip it uses

Selection is deterministic for a given --seed and input release.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "audio"
DEFAULT_WORK = Path(__file__).resolve().parent.parent / "data" / "test-audio" / "common-voice"  # git-ignored
LABELS = ["Speaker A", "Speaker B", "Speaker C", "Speaker D"]


def load_candidates(cv_dir: Path, min_words: int, max_words: int, require_clips: bool = True) -> Dict[str, List[dict]]:
    """Well-rated clips grouped by speaker (client_id); with require_clips, only clips present in clips/."""
    by_speaker: Dict[str, List[dict]] = defaultdict(list)
    with open(cv_dir / "validated.tsv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            words = len((row.get("sentence") or "").split())
            if not (min_words <= words <= max_words):
                continue
            if int(row.get("up_votes") or 0) < 2 or int(row.get("down_votes") or 0) > 0:
                continue
            if require_clips and not (cv_dir / "clips" / row["path"]).exists():
                continue
            by_speaker[row["client_id"]].append(row)
    return by_speaker


def pick(by_speaker: Dict[str, List[dict]], speakers: int, turns: int, seed: int) -> List[List[dict]]:
    """Choose speakers with enough clips and the clips for each, deterministically."""
    per_speaker = -(-turns // speakers)  # ceil
    eligible = sorted(k for k, v in by_speaker.items() if len(v) >= per_speaker)
    if len(eligible) < speakers:
        raise SystemExit(
            f"only {len(eligible)} speakers have {per_speaker}+ suitable clips; "
            "lower --turns or --speakers, or widen --min-words/--max-words"
        )
    rng = random.Random(seed)
    chosen = rng.sample(eligible, speakers)
    return [rng.sample(sorted(by_speaker[c], key=lambda r: r["path"]), per_speaker) for c in chosen]


def extract_from_archive(archive: Path, work: Path, min_words: int, max_words: int, speakers: int, turns: int,
                         seed: int, log=print) -> Tuple[Path, List[List[dict]]]:
    """
    Read a Common Voice .tar.gz without unpacking it: pass 1 extracts
    validated.tsv, the clips are picked from it, pass 2 extracts only those.
    The choice is the same as from a fully extracted release. Returns the
    language folder under `work` and the picked clips.
    """
    import tarfile

    def stream():
        return tarfile.open(archive, mode="r|*")  # sequential: gzip archives cannot seek

    log(f"reading {archive.name} for validated.tsv (pass 1 of 2; large releases take a few minutes)")
    lang_dir: Optional[Path] = None
    with stream() as tar:
        for member in tar:
            if member.isfile() and Path(member.name).name == "validated.tsv":
                tar.extract(member, work, filter="data")
                lang_dir = work / Path(member.name).parent
                break
    if lang_dir is None:
        raise SystemExit(f"{archive} contains no validated.tsv; is it a Common Voice release?")
    prefix = (Path(member.name).parent / "clips").as_posix() + "/"

    clips = pick(load_candidates(lang_dir, min_words, max_words, require_clips=False), speakers, turns, seed)
    wanted = {prefix + row["path"] for group in clips for row in group}
    missing = {name for name in wanted if not (work / name).exists()}
    if missing:
        log(f"extracting the {len(missing)} picked clips (pass 2 of 2)")
        with stream() as tar:
            for member in tar:
                if member.name in missing and member.isfile():
                    tar.extract(member, work, filter="data")
                    missing.discard(member.name)
                    if not missing:
                        break
    if missing:
        raise SystemExit(f"{len(missing)} picked clips are not in the archive, e.g. {sorted(missing)[0]}")
    return lang_dir, clips


def stream_pick(stream: Any, work: Path, min_words: int, max_words: int, speakers: int, turns: int, seed: int,
                cache_clips: int = 5000, log=print) -> Tuple[Path, List[List[dict]]]:
    """
    One pass over a Common Voice archive read as a stream (a pipe from curl):
    nothing is downloaded in full and nothing large is written.

    Clips are kept on disk until validated.tsv arrives (at most cache_clips of
    them, for archives that store it after the clips); from then on only
    clips that qualify are kept. Reading stops as soon as enough speakers have
    enough clips, which also stops the download. The choice is deterministic
    for one archive and seed, but can differ from --cv-dir on the same release,
    because it is made from the clips that arrived first.
    """
    import tarfile

    lang_dir: Optional[Path] = None
    by_speaker: Optional[Dict[str, List[dict]]] = None  # qualifying clips per speaker, from validated.tsv
    speaker_of: Dict[str, str] = {}
    row_of: Dict[str, dict] = {}
    cached: set = set()  # clip names on disk
    have: Dict[str, List[dict]] = {}  # qualifying clips on disk, per speaker
    per_speaker = -(-turns // speakers)
    seen = 0

    def note(name: str) -> None:
        speaker = speaker_of.get(name)
        if speaker is not None:
            have.setdefault(speaker, []).append(row_of[name])

    def ready() -> bool:
        return sum(1 for rows in have.values() if len(rows) >= per_speaker) >= speakers

    with tarfile.open(fileobj=stream, mode="r|*") as tar:
        for member in tar:
            if not member.isfile():
                continue
            path = Path(member.name)
            seen += 1
            if seen % 20000 == 0:
                log(f"  read {seen} files, kept {len(cached)} clips{'' if lang_dir else ', validated.tsv not seen yet'}")
            if path.name == "validated.tsv":
                tar.extract(member, work, filter="data")
                lang_dir = work / path.parent
                by_speaker = load_candidates(lang_dir, min_words, max_words, require_clips=False)
                speaker_of = {r["path"]: spk for spk, rows in by_speaker.items() for r in rows}
                row_of = {r["path"]: r for rows in by_speaker.values() for r in rows}
                for name in cached:
                    note(name)
                log(f"  validated.tsv found after {seen} files; {len(speaker_of)} clips qualify")
                if ready():
                    break
                continue
            if path.parent.name != "clips":
                continue
            if by_speaker is None:
                if len(cached) >= cache_clips:
                    continue
            elif path.name not in speaker_of:
                continue
            tar.extract(member, work, filter="data")
            cached.add(path.name)
            if by_speaker is not None:
                note(path.name)
                if ready():
                    break
    if lang_dir is None:
        raise SystemExit("The archive contains no validated.tsv; is it a Common Voice release?")
    if not ready():
        raise SystemExit(
            f"The stream ended before {speakers} speakers had enough clips. validated.tsv came late in the "
            f"archive; raise --cache-clips (now {cache_clips}) or lower --turns."
        )
    return lang_dir, pick(have, speakers, turns, seed)


def prune_unpicked(lang_dir: Path, clips: List[List[dict]]) -> int:
    """Remove the cached clips that were not picked; returns how many."""
    keep = {row["path"] for group in clips for row in group}
    removed = 0
    for file in (lang_dir / "clips").glob("*"):
        if file.name not in keep:
            file.unlink()
            removed += 1
    return removed


def build(cv_dir: Path, lang: str, corpus: str, out: Path, speakers: int, turns: int, pause_ms: int, seed: int,
          min_words: int, max_words: int, clips: Optional[List[List[dict]]] = None) -> Path:
    from pydub import AudioSegment  # needs ffmpeg

    if clips is None:
        clips = pick(load_candidates(cv_dir, min_words, max_words), speakers, turns, seed)
    order = [(t % speakers, t // speakers) for t in range(turns)]

    audio = AudioSegment.silent(duration=500, frame_rate=16000)
    segments = []
    for speaker_index, clip_index in order:
        row = clips[speaker_index][clip_index]
        clip = AudioSegment.from_file(cv_dir / "clips" / row["path"]).set_channels(1).set_frame_rate(16000)
        clip = clip.strip_silence(silence_len=200, silence_thresh=clip.dBFS - 20, padding=80) if len(clip) > 600 else clip
        clip = clip.apply_gain(-20.0 - clip.dBFS)  # even loudness
        start = len(audio) / 1000
        audio += clip
        segments.append({
            "speaker": LABELS[speaker_index],
            "start": round(start, 3),
            "end": round(len(audio) / 1000, 3),
            "text": row["sentence"].strip(),
            "source_clip": row["path"],
        })
        audio += AudioSegment.silent(duration=pause_ms, frame_rate=16000)

    out.mkdir(parents=True, exist_ok=True)
    name = f"conversation-{lang}"
    audio_path = out / f"{name}.mp3"
    audio.export(audio_path, format="mp3", bitrate="48k")
    digest = hashlib.sha256(audio_path.read_bytes()).hexdigest()

    reference = {
        "name": name,
        "language": lang,
        "audio": audio_path.name,
        "sha256": digest,
        "duration_seconds": round(len(audio) / 1000, 3),
        "speakers": LABELS[:speakers],
        "source": f"Mozilla {corpus} ({lang}), https://commonvoice.mozilla.org",
        "license": "CC0-1.0",
        "built": date.today().isoformat(),
        "build": {"seed": seed, "speakers": speakers, "turns": turns, "pause_ms": pause_ms,
                  "min_words": min_words, "max_words": max_words},
        "segments": segments,
    }
    (out / f"{name}.json").write_text(json.dumps(reference, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    write_licenses(out)
    return audio_path


def detect_language(cv_dir: Path) -> str:
    """The locale column of validated.tsv (newer releases), else the folder name (…/de)."""
    with open(cv_dir / "validated.tsv", newline="", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE), None) or {}
    locale = (row.get("locale") or "").strip()
    return locale or cv_dir.resolve().name


def detect_corpus(cv_dir: Path) -> str:
    """'cv-corpus-21.0-2025-03-14' -> 'Common Voice 21.0'; falls back to 'Common Voice'."""
    import re

    for part in (cv_dir.resolve().parent.name, cv_dir.resolve().name):
        match = re.match(r"cv-corpus-(\d+(?:\.\d+)?)", part)
        if match:
            return f"Common Voice {match.group(1)}"
    return "Common Voice"


def write_licenses(out: Path) -> None:
    """Regenerate LICENSES.md from every reference file in the folder."""
    lines = ["# Test audio licences", "", "Generated by scripts/build_test_conversations.py from the reference files; do not edit.", ""]
    for ref_path in sorted(out.glob("conversation-*.json")):
        ref = json.loads(ref_path.read_text(encoding="utf-8"))
        lines += [f"## {ref['audio']}", "", f"{ref['source']}, {ref['license']}. Built {ref['built']} with seed {ref['build']['seed']}. Clips:", ""]
        lines += [f"- `{seg['source_clip']}` ({seg['speaker']})" for seg in ref["segments"]]
        lines.append("")
    (out / "LICENSES.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path, help="downloaded Common Voice .tar.gz; only the picked clips are extracted")
    source.add_argument("--stream", action="store_true",
                        help="read the archive from standard input in one pass (curl -sSfL URL | ...); stops reading "
                             "as soon as enough clips are found, so the archive is never stored")
    source.add_argument("--cv-dir", type=Path, help="extracted Common Voice language folder (validated.tsv, clips/)")
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK, help="where --archive extracts to (default data/test-audio/common-voice)")
    parser.add_argument("--cache-clips", type=int, default=5000,
                        help="--stream: clips kept before validated.tsv has arrived (default 5000, about 250 MB)")
    parser.add_argument("--lang", help="language code for the file name; detected from the download if left out")
    parser.add_argument("--corpus", help='release name for the licence note; detected from the folder name if left out')
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--speakers", type=int, default=3, choices=[2, 3, 4])
    parser.add_argument("--turns", type=int, default=9)
    parser.add_argument("--pause-ms", type=int, default=700)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-words", type=int, default=6)
    parser.add_argument("--max-words", type=int, default=20)
    args = parser.parse_args()

    clips = None
    if args.stream:
        print("reading the archive from standard input; reading stops once enough clips are found")
        cv_dir, clips = stream_pick(sys.stdin.buffer, args.work, args.min_words, args.max_words,
                                    args.speakers, args.turns, args.seed, cache_clips=args.cache_clips)
        print(f"picked {sum(len(g) for g in clips)} clips; removed {prune_unpicked(cv_dir, clips)} unused cached clips")
    elif args.archive:
        if not args.archive.is_file():
            print(f"{args.archive} does not exist")
            return 1
        cv_dir, clips = extract_from_archive(args.archive, args.work, args.min_words, args.max_words,
                                             args.speakers, args.turns, args.seed)
    else:
        cv_dir = args.cv_dir
        if not (cv_dir / "validated.tsv").exists():
            print(f"{cv_dir} has no validated.tsv; point --cv-dir at the extracted language folder")
            return 1
    lang = args.lang or detect_language(cv_dir)
    corpus = args.corpus or detect_corpus(cv_dir)
    print(f"language {lang}, release {corpus}")
    path = build(cv_dir, lang, corpus, args.out, args.speakers, args.turns, args.pause_ms, args.seed,
                 args.min_words, args.max_words, clips=clips)
    print(f"wrote {path} and {path.with_suffix('.json').name}; licence note in {args.out / 'LICENSES.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
