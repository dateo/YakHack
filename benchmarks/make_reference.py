"""
Turn an episode into a reference recording for benchmarks/asr_compare.py (#13).

Step 1, draft: cut an excerpt (default 10 minutes), run it through YakHack's own
pipeline (transcription and speakers), and write the transcript as a text file
to correct by hand:

    venv/bin/python benchmarks/make_reference.py draft ~/Downloads/lnp-camp2019.mp4 \\
        --name lnp-camp19 --lang de --start 12:00 --kind "two hosts, live stage"

    -> data/test-audio/lnp-camp19.mp3         the excerpt (16 kHz mono)
       data/test-audio/lnp-camp19.draft.txt   one line per turn, to correct

Step 2 (recommended), list where a second engine disagrees with the draft, so
you listen mainly there (needs the benchmark packages, see asr_compare.py):

    venv-bench/bin/python benchmarks/make_reference.py review lnp-camp19
    -> data/test-audio/lnp-camp19.review.txt

Then correct data/test-audio/lnp-camp19.draft.txt in any editor:
    [03:12.4 - 03:18.9] Speaker B | what was actually said, word for word
Fix the words (including fillers that are clearly spoken), the speaker letter
and, if a turn is clearly off, its times. Split or join lines where speakers
change. Lines starting with # are ignored.

Step 3, finalize: write the reference JSON the benchmark reads. For openly
licensed recordings (preferred: CC0, CC BY, CC BY-SA, checked on the source
page, e.g. the TIB AV-Portal's licence field) record licence and attribution:

    venv/bin/python benchmarks/make_reference.py finalize lnp-camp19 \
        --source "Logbuch:Netzpolitik, Chaos Communication Camp 2019, https://av.tib.eu/media/43193" \
        --license "CC BY 4.0" --attribution "Tim Pritlove, Linus Neumann; TIB AV-Portal"

The API must be running against the local stack with sign-in off
(scripts/dev-api.sh AUTH_MODE=off), or pass an admin's token in YAKHACK_TOKEN.
The excerpt is processed in a temporary podcast that is deleted afterwards.
data/test-audio/ is git-ignored: excerpts of third-party podcasts must not be
committed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "test-audio"
LINE = re.compile(r"^\[(?P<start>[\d:.]+)\s*-\s*(?P<end>[\d:.]+)\]\s*(?P<speaker>[^|]+?)\s*\|\s*(?P<text>.*)$")


def parse_time(value: str) -> float:
    """'754.4', '12:34' or '1:02:05.5' -> seconds."""
    seconds = 0.0
    for part in value.strip().split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def fmt_time(seconds: float) -> str:
    minutes, secs = divmod(max(0.0, seconds), 60)
    return f"{int(minutes):02d}:{secs:04.1f}"


def cut_excerpt(source: Path, target: Path, start: float, duration: float) -> float:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(duration), "-i", str(source),
         "-ac", "1", "-ar", "16000", "-b:a", "64k", str(target)],
        check=True,
    )
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(target)],
        check=True, capture_output=True, text=True,
    )
    return round(float(probe.stdout.strip()), 3)


def api_client(api: str):
    import httpx

    token = os.getenv("YAKHACK_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.Client(base_url=api, timeout=120, headers=headers)


def transcribe_with_yakhack(audio: Path, lang: str, api: str, timeout: int) -> List[Dict]:
    """Upload to a temporary podcast, wait for processing, return its segments, delete the podcast."""
    podcast = f"reference-draft-{uuid.uuid4().hex[:6]}"
    with api_client(api) as client:
        client.post("/podcasts", json={"podcast_name": podcast, "language": lang,
                                       "description": "Temporary: reference draft (benchmarks/make_reference.py).",
                                       "default_speakers": []}).raise_for_status()
        try:
            with open(audio, "rb") as fh:
                resp = client.post(f"/podcasts/{podcast}/episodes", files={"file": (audio.name, fh, "audio/mpeg")},
                                   # "speaker assignment" also switches diarization on: without it every turn is one speaker
                                   data={"with_speaker_assignment": "true", "with_ai_summary": "false"})
            resp.raise_for_status()
            job_id = resp.json()["job"]["job_id"]
            deadline = time.monotonic() + timeout
            while True:
                jobs = client.get("/jobs").raise_for_status().json()["jobs"]
                job = next((j for j in jobs if j["job_id"] == job_id), None)
                if job and job["status"] in ("done", "failed"):
                    break
                if time.monotonic() > deadline:
                    raise SystemExit(f"Processing took longer than {timeout} s; see the Processing page.")
                print(f"  processing … ({job['status'] if job else 'queued'})", flush=True)
                time.sleep(10)
            if job["status"] != "done":
                raise SystemExit(f"Processing failed: {job.get('error')}\nThe excerpt is kept; fix the cause and run draft again.")
            episode = client.get(f"/episodes/{job['episode_id']}").raise_for_status().json()
            return episode.get("segments", [])
        finally:
            client.delete(f"/podcasts/{podcast}", params={"delete_audio": "true"})


def letters(segments: List[Dict]) -> Dict[str, str]:
    """Speaker labels in order of appearance -> Speaker A, B, …"""
    names: Dict[str, str] = {}
    for seg in segments:
        label = seg.get("speaker") or "?"
        if label not in names:
            names[label] = f"Speaker {chr(ord('A') + len(names))}" if len(names) < 26 else label
    return names


def check_api(api: str) -> str:
    """Empty when the API can take the excerpt, else what to do."""
    import httpx

    try:
        with api_client(api) as client:
            client.get("/health", timeout=10)
            me = client.get("/auth/me", timeout=10)
    except httpx.HTTPError as exc:
        return (f"The YakHack API at {api} is not reachable ({exc}). Start it in another terminal with "
                "scripts/dev-api.sh AUTH_MODE=off, wait for 'YakHack API Server ready!', then run draft again.")
    if me.status_code in (401, 403):
        return ("The API needs sign-in: start it with scripts/dev-api.sh AUTH_MODE=off, "
                "or set YAKHACK_TOKEN to an admin's access token.")
    return ""


def draft(args: argparse.Namespace) -> int:
    source = Path(args.audio).expanduser()
    if not source.is_file():
        print(f"{source} does not exist")
        return 1
    problem = check_api(args.api)
    if problem:
        print(problem)
        return 1
    audio = OUT / f"{args.name}.mp3"
    duration = cut_excerpt(source, audio, parse_time(args.start), parse_time(args.duration))
    print(f"excerpt: {audio.relative_to(ROOT)} ({duration:.0f} s from {args.start})")
    segments = transcribe_with_yakhack(audio, args.lang, args.api, args.timeout)
    names = letters(segments)
    lines = [
        f"# Reference draft for {args.name} ({args.lang}), from {source.name} at {args.start}, {duration:.0f} s",
        f"# kind: {args.kind}",
        "# Correct the words, speakers and times; then:",
        f"#   venv/bin/python benchmarks/make_reference.py finalize {args.name} --source \"<podcast, episode>\"",
        "# Format: [start - end] Speaker X | text      (times mm:ss.s, relative to the excerpt)",
        "",
    ]
    lines += [f"[{fmt_time(s['start'])} - {fmt_time(s['end'])}] {names.get(s.get('speaker') or '?', '?')} | {s['text'].strip()}"
              for s in segments if (s.get("text") or "").strip()]
    target = OUT / f"{args.name}.draft.txt"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / f"{args.name}.meta.json").write_text(json.dumps(
        {"name": args.name, "language": args.lang, "kind": args.kind, "from": source.name, "start": args.start,
         "duration_seconds": duration}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"draft:   {target.relative_to(ROOT)} ({len(segments)} turns, {len(names)} speakers). Correct it, then run finalize.")
    return 0


def finalize(args: argparse.Namespace) -> int:
    draft_path = OUT / f"{args.name}.draft.txt"
    meta_path = OUT / f"{args.name}.meta.json"
    audio = OUT / f"{args.name}.mp3"
    if not draft_path.exists() or not audio.exists():
        print(f"{draft_path.relative_to(ROOT)} or {audio.name} is missing; run draft first.")
        return 1
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    segments, problems, previous_start = [], [], -1.0
    for number, line in enumerate(draft_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = LINE.match(line.strip())
        if not m:
            problems.append(f"line {number}: not in the form [start - end] Speaker X | text")
            continue
        start, end, text = parse_time(m["start"]), parse_time(m["end"]), m["text"].strip()
        if end <= start:
            problems.append(f"line {number}: ends before it starts")
        if start < previous_start:
            problems.append(f"line {number}: starts before the previous line")
        if not text:
            problems.append(f"line {number}: no text")
        previous_start = start
        segments.append({"speaker": m["speaker"].strip(), "start": round(start, 2), "end": round(end, 2), "text": text})
    if problems:
        print("Not written; fix these lines first:")
        print("\n".join(f"  {p}" for p in problems))
        return 1
    reference = {
        "name": args.name,
        "language": meta.get("language") or args.lang,
        "audio": audio.name,
        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
        "duration_seconds": meta.get("duration_seconds") or segments[-1]["end"],
        "speakers": sorted({s["speaker"] for s in segments}),
        "kind": meta.get("kind", ""),
        "source": args.source or meta.get("from", ""),
        "license": args.license or "excerpt for internal evaluation only; do not publish or commit",
        "attribution": args.attribution,
        "built": date.today().isoformat(),
        "segments": segments,
    }
    target = OUT / f"{args.name}.json"
    target.write_text(json.dumps(reference, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    words = sum(len(s["text"].split()) for s in segments)
    print(f"reference: {target.relative_to(ROOT)} ({len(segments)} turns, {len(reference['speakers'])} speakers, {words} words)")
    return 0


def _norm(word: str) -> str:
    import unicodedata

    return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", word).lower())


def review(args: argparse.Namespace) -> int:
    """
    List only the places where a second engine (Parakeet v3) disagrees with the
    draft, so a reviewer listens there instead of to all ten minutes. Words
    both engines agree on are rarely wrong; the rest is checked by ear.
    """
    import difflib

    draft_path, audio = OUT / f"{args.name}.draft.txt", OUT / f"{args.name}.mp3"
    if not draft_path.exists() or not audio.exists():
        print(f"{draft_path.name} or {audio.name} is missing; run draft first.")
        return 1
    lines = []  # (line number, start, end, speaker, text)
    for number, line in enumerate(draft_path.read_text(encoding="utf-8").splitlines(), 1):
        m = LINE.match(line.strip())
        if m:
            lines.append((number, parse_time(m["start"]), parse_time(m["end"]), m["speaker"].strip(), m["text"].strip()))
    draft_words, word_line = [], []
    for i, (_, _, _, _, text) in enumerate(lines):
        for w in text.split():
            draft_words.append(w)
            word_line.append(i)

    import av
    import numpy as np
    import onnx_asr

    container = av.open(str(audio))
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    samples = np.concatenate([f.to_ndarray().reshape(-1) for fr in container.decode(audio=0) for f in resampler.resample(fr)])
    model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8")
    vad = onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"])
    other = " ".join(seg.text for seg in model.with_vad(vad).recognize(samples.astype(np.float32))).split()

    a, b = [_norm(w) for w in draft_words], [_norm(w) for w in other]
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    out = [f"# Review for {args.name}: places where Parakeet v3 disagrees with the draft.",
           f"# Listen at each time, fix {draft_path.name} where the draft is wrong, then run finalize.",
           "# Format: line N [time] speaker | draft: …  ||  other engine: …   ([…] marks the difference)", ""]
    spots = 0
    for op, i1, i2, j1, j2 in ops:
        if op == "equal":
            continue
        k = min(i1, len(word_line) - 1)
        number, start, _, speaker, _ = lines[word_line[k]]
        draft_part = " ".join(draft_words[max(i1 - 3, 0):i1]) + " [" + " ".join(draft_words[i1:i2]) + "] " + " ".join(draft_words[i2:i2 + 3])
        other_part = " ".join(other[max(j1 - 3, 0):j1]) + " [" + " ".join(other[j1:j2]) + "] " + " ".join(other[j2:j2 + 3])
        out.append(f"line {number} [{fmt_time(start)}] {speaker} | draft: {draft_part.strip()}  ||  other engine: {other_part.strip()}")
        spots += 1
    target = OUT / f"{args.name}.review.txt"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    agree = sum(i2 - i1 for op, i1, i2, _, _ in ops if op == "equal")
    print(f"review:  {target.relative_to(ROOT)} ({spots} places to check; the engines agree on {agree} of {len(a)} draft words)")
    return 0


SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
# sound annotations in subtitles: [Applaus], (Musik), *Lachen*, ♪ …
ANNOTATION = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪[^♪]*♪?|<[^>]+>|\{[^}]*\}")


def parse_srt(text: str) -> List[Dict]:
    """SRT cues as {start, end, text}; sound annotations and markup removed, empty cues dropped."""
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [l for l in block.split("\n") if l.strip()]
        for i, line in enumerate(lines):
            m = SRT_TIME.search(line)
            if m:
                h1, m1, s1, f1, h2, m2, s2, f2 = (int(x) for x in m.groups())
                start = h1 * 3600 + m1 * 60 + s1 + f1 / 1000
                end = h2 * 3600 + m2 * 60 + s2 + f2 / 1000
                words = re.sub(r"\s+", " ", ANNOTATION.sub(" ", " ".join(lines[i + 1:]))).strip()
                words = words.lstrip("-– ").strip()
                if words:
                    cues.append({"start": start, "end": end, "text": words})
                break
    return cues


def cut_with_pyav(source: Path, target: Path, start: float, duration: float) -> float:
    """16 kHz mono WAV excerpt, decoded with PyAV (no ffmpeg binary needed)."""
    import wave

    import av
    import numpy as np

    container = av.open(str(source))
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = [f.to_ndarray().reshape(-1) for fr in container.decode(audio=0) for f in resampler.resample(fr)]
    samples = np.concatenate(chunks)[int(start * 16000):int((start + duration) * 16000)]
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(samples.astype(np.int16).tobytes())
    return round(len(samples) / 16000, 3)


def from_subtitles(args: argparse.Namespace) -> int:
    """
    A reference from human-made subtitles (e.g. CCC's c3subtitles): no draft and
    no listening. Subtitles carry no speaker labels, and volunteers may leave out
    fillers and stutters, so compare with the WER without fillers.
    """
    source, srt = Path(args.audio).expanduser(), Path(args.subtitles).expanduser()
    for path in (source, srt):
        if not path.is_file():
            print(f"{path} does not exist")
            return 1
    start, length = parse_time(args.start), parse_time(args.duration)
    audio = OUT / f"{args.name}.wav"
    duration = cut_with_pyav(source, audio, start, length)
    cues = [c for c in parse_srt(srt.read_text(encoding="utf-8-sig")) if c["start"] >= start and c["end"] <= start + duration]
    segments = [{"speaker": "?", "start": round(c["start"] - start, 2), "end": round(c["end"] - start, 2), "text": c["text"]}
                for c in cues]
    if not segments:
        print("No subtitle cues fall inside the excerpt; check --start and the subtitle file.")
        return 1
    reference = {
        "name": args.name, "language": args.lang, "audio": audio.name,
        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(), "duration_seconds": duration,
        "speakers": [], "kind": args.kind, "source": args.source,
        "reference_from": f"human-made subtitles ({srt.name}); no speaker labels; fillers may be left out",
        "license": args.license or "excerpt for internal evaluation only; do not publish or commit",
        "attribution": args.attribution, "built": date.today().isoformat(), "segments": segments,
    }
    target = OUT / f"{args.name}.json"
    target.write_text(json.dumps(reference, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    words = sum(len(s["text"].split()) for s in segments)
    print(f"reference: {target.relative_to(ROOT)} ({len(segments)} subtitle cues, {words} words, {duration:.0f} s from {args.start})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("draft", help="cut an excerpt and write a transcript draft")
    d.add_argument("audio")
    d.add_argument("--name", required=True, help="short name, e.g. podcast-42 (letters, digits, dashes)")
    d.add_argument("--lang", required=True)
    d.add_argument("--start", default="0", help="where the excerpt starts (mm:ss or seconds)")
    d.add_argument("--duration", default="600", help="length (mm:ss or seconds, default 10 minutes)")
    d.add_argument("--kind", default="", help='what kind of recording, e.g. "two hosts, studio"')
    d.add_argument("--api", default=os.getenv("YAKHACK_API", "http://localhost:8000"))
    d.add_argument("--timeout", type=int, default=3600)
    r = sub.add_parser("review", help="list where a second engine disagrees with the draft (needs onnx-asr, av)")
    r.add_argument("name")
    st = sub.add_parser("from-subtitles", help="build a reference from human-made subtitles (SRT)")
    st.add_argument("audio")
    st.add_argument("subtitles")
    st.add_argument("--name", required=True)
    st.add_argument("--lang", required=True)
    st.add_argument("--start", default="0")
    st.add_argument("--duration", default="600")
    st.add_argument("--kind", default="")
    st.add_argument("--source", default="")
    st.add_argument("--license", default="")
    st.add_argument("--attribution", default="")
    f = sub.add_parser("finalize", help="turn the corrected draft into the reference JSON")
    f.add_argument("name")
    f.add_argument("--lang", default="")
    f.add_argument("--source", default="", help="where the excerpt comes from (podcast, episode, URL)")
    f.add_argument("--license", default="", help='e.g. "CC BY 4.0"; required attribution goes in --attribution')
    f.add_argument("--attribution", default="", help='e.g. "Tim Pritlove, Linus Neumann; TIB AV-Portal"')
    args = parser.parse_args()
    if getattr(args, "name", "") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", args.name):
        print("--name: letters, digits and dashes only")
        return 1
    return {"draft": draft, "review": review, "finalize": finalize, "from-subtitles": from_subtitles}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
