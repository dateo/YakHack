"""
Download larger, realistic test recordings into a local cache (never into git).

Sources
  ami       AMI Meeting Corpus (CC BY 4.0): one meeting's headset mix, four
            English speakers, with a reference built from the official manual
            annotations (who said which words, and when).
            https://groups.inf.ed.ac.uk/ami/corpus/
  librivox  LibriVox (public domain): one scene of the German multi-reader
            recording of Goethe's "Faust I" (LibriVox book 1999). Several readers
            voice the roles, close to a multi-speaker podcast. LibriVox has no
            word timings, so there is no transcript reference; the reader list
            is recorded instead.

Usage (repo root):
    venv/bin/python scripts/fetch_test_audio.py ami
    venv/bin/python scripts/fetch_test_audio.py ami --meeting ES2002a --excerpt 300
    venv/bin/python scripts/fetch_test_audio.py librivox --section Studierzimmer
    venv/bin/python scripts/fetch_test_audio.py all

Files land in data/test-audio/<source>/ (git-ignored) with a JSON next to each
recording: source, licence, attribution and, for AMI, the reference segments in
the same shape as tests/fixtures/audio/*.json. --excerpt cuts the recording and
its reference to the first N seconds (needs ffmpeg).

Respect the sources: each file is downloaded once and then read from the cache.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

import httpx

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "test-audio"
USER_AGENT = "yakhack-test-audio-fetcher/1.0 (+https://github.com/noahzmr/YakHack)"

AMI_AUDIO = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/{meeting}/audio/{meeting}.Mix-Headset.wav"
AMI_ANNOTATIONS = "https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip"
LIBRIVOX_API = "https://librivox.org/api/feed/audiobooks"
LIBRIVOX_FAUST_DE = 1999


def download(url: str, target: Path) -> Path:
    """Fetch url to target unless it is already cached. Errors are explained, not raised raw."""
    if target.exists() and target.stat().st_size > 0:
        print(f"  cached   {target.relative_to(ROOT)}")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    print(f"  download {url}")
    try:
        with httpx.stream("GET", url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=120) as r:
            if r.status_code != 200:
                raise SystemExit(
                    f"{url} answered {r.status_code}. The server may be busy or block this network; "
                    "try again later or download the file in a browser and put it at "
                    f"{target.relative_to(ROOT)}."
                )
            with open(tmp, "wb") as fh:
                for chunk in r.iter_bytes(1 << 16):
                    fh.write(chunk)
    except httpx.HTTPError as exc:
        raise SystemExit(f"{url} could not be downloaded: {exc}") from exc
    tmp.rename(target)
    return target


# --- AMI ---------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_ami_words(xml: bytes) -> List[Dict]:
    """Words with times from an AMI words file (punctuation and gaps skipped)."""
    words = []
    for el in ET.fromstring(xml).iter():
        if _local(el.tag) != "w" or el.get("punc") == "true":
            continue
        start, end = el.get("starttime"), el.get("endtime")
        if start is None or end is None or not (el.text or "").strip():
            continue
        words.append({"start": float(start), "end": float(end), "text": el.text.strip()})
    return words


def parse_ami_segments(xml: bytes) -> List[Dict]:
    """Speaker turns (start, end) from an AMI segments file."""
    segs = []
    for el in ET.fromstring(xml).iter():
        if _local(el.tag) != "segment":
            continue
        start, end = el.get("transcriber_start"), el.get("transcriber_end")
        if start is not None and end is not None:
            segs.append({"start": float(start), "end": float(end)})
    return segs


def ami_reference(archive: zipfile.ZipFile, meeting: str) -> List[Dict]:
    """Reference segments for a meeting: one per annotated turn, text from its words."""
    names = set(archive.namelist())
    segments: List[Dict] = []
    for channel in "ABCDE":
        seg_name, word_name = f"segments/{meeting}.{channel}.segments.xml", f"words/{meeting}.{channel}.words.xml"
        if seg_name not in names or word_name not in names:
            continue
        words = parse_ami_words(archive.read(word_name))
        for turn in parse_ami_segments(archive.read(seg_name)):
            text = " ".join(w["text"] for w in words if turn["start"] - 0.01 <= w["start"] < turn["end"] + 0.01)
            if text:
                segments.append({"speaker": f"Speaker {channel}", "start": round(turn["start"], 3),
                                 "end": round(turn["end"], 3), "text": text})
    if not segments:
        raise SystemExit(f"no annotations for meeting {meeting} in the AMI archive")
    return sorted(segments, key=lambda s: (s["start"], s["speaker"]))


def fetch_ami(meeting: str, excerpt: Optional[int]) -> None:
    print(f"AMI meeting {meeting} (CC BY 4.0)")
    out = CACHE / "ami"
    audio = download(AMI_AUDIO.format(meeting=meeting), out / f"{meeting}.Mix-Headset.wav")
    archive_path = download(AMI_ANNOTATIONS, out / "ami_public_manual_1.6.2.zip")
    with zipfile.ZipFile(archive_path) as archive:
        segments = ami_reference(archive, meeting)

    name, duration = meeting, None
    if excerpt:
        from pydub import AudioSegment  # needs ffmpeg

        clip = AudioSegment.from_file(audio)[: excerpt * 1000]
        name = f"{meeting}-first{excerpt}s"
        audio = out / f"{name}.mp3"
        clip.set_channels(1).set_frame_rate(16000).export(audio, format="mp3", bitrate="48k")
        segments = [s for s in segments if s["end"] <= excerpt]
        duration = excerpt

    ref = {
        "name": name,
        "language": "en",
        "audio": audio.name,
        "duration_seconds": duration,
        "speakers": sorted({s["speaker"] for s in segments}),
        "source": f"AMI Meeting Corpus, meeting {meeting}, headset mix; annotations ami_public_manual_1.6.2",
        "license": "CC-BY-4.0",
        "attribution": "AMI Meeting Corpus, University of Edinburgh and partners, https://groups.inf.ed.ac.uk/ami/corpus/",
        "segments": segments,
    }
    (out / f"{name}.json").write_text(json.dumps(ref, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  wrote    {(out / f'{name}.json').relative_to(ROOT)} ({len(segments)} reference segments)")


# --- LibriVox ----------------------------------------------------------------


def librivox_book(book_id: int) -> Dict:
    r = httpx.get(LIBRIVOX_API, params={"id": book_id, "format": "json", "extended": 1},
                  headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    books = r.json().get("books") or []
    if not books:
        raise SystemExit(f"LibriVox has no book {book_id}")
    return books[0]


def pick_section(book: Dict, wanted: str) -> Dict:
    sections = book.get("sections") or []
    if wanted.isdigit():
        index = int(wanted)
        match = [s for s in sections if str(s.get("section_number")) == str(index)]
    else:
        match = [s for s in sections if wanted.lower() in (s.get("title") or "").lower()]
    if not match:
        titles = ", ".join(f"{s.get('section_number')}: {s.get('title')}" for s in sections)
        raise SystemExit(f"no section matches {wanted!r}. Sections: {titles}")
    return match[0]


def fetch_librivox(section: str) -> None:
    book = librivox_book(LIBRIVOX_FAUST_DE)
    sec = pick_section(book, section)
    print(f"LibriVox {book['title']} (public domain), section {sec.get('section_number')}: {sec.get('title')}")
    out = CACHE / "librivox"
    slug = re.sub(r"[^a-z0-9]+", "-", (sec.get("title") or "section").lower()).strip("-")
    audio = download(sec["listen_url"], out / f"faust1-{int(sec.get('section_number') or 0):02d}-{slug}.mp3")
    readers = sorted({r.get("display_name", "") for r in sec.get("readers", [])} - {""})
    meta = {
        "name": audio.stem,
        "language": "de",
        "audio": audio.name,
        "duration_seconds": int(sec.get("playtime") or 0) or None,
        "readers": readers,
        "source": f"LibriVox {book['title']} (book {book['id']}), section {sec.get('section_number')}: {sec.get('title')}",
        "license": "Public domain (LibriVox recordings are dedicated to the public domain in the USA)",
        "attribution": f"{book.get('url_librivox') or 'https://librivox.org'}; readers: {', '.join(readers) or 'cast listed on the LibriVox page'}",
        "segments": None,
    }
    (out / f"{audio.stem}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cast = f"{len(readers)} readers" if readers else f"cast listed at {book.get('url_librivox') or 'librivox.org'}"
    print(f"  wrote    {(out / f'{audio.stem}.json').relative_to(ROOT)} ({cast})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", choices=["ami", "librivox", "all"])
    parser.add_argument("--meeting", default="ES2002a", help="AMI meeting id")
    parser.add_argument("--excerpt", type=int, default=None, help="AMI: keep only the first N seconds (needs ffmpeg)")
    parser.add_argument("--section", default="Studierzimmer", help="LibriVox: section title text or number")
    args = parser.parse_args()
    if args.source in ("ami", "all"):
        fetch_ami(args.meeting, args.excerpt)
    if args.source in ("librivox", "all"):
        fetch_librivox(args.section)
    return 0


if __name__ == "__main__":
    sys.exit(main())
