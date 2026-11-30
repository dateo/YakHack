"""Unit tests for the test-audio scripts: Common Voice selection and AMI annotation parsing."""
import importlib.util
import io
import os
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build_test_conversations")
fetch = _load("fetch_test_audio")


def _cv_dir(tmp_path, rows):
    (tmp_path / "clips").mkdir()
    header = "client_id\tpath\tsentence\tup_votes\tdown_votes\n"
    lines = []
    for client, path, sentence, up, down in rows:
        (tmp_path / "clips" / path).write_bytes(b"x")
        lines.append(f"{client}\t{path}\t{sentence}\t{up}\t{down}\n")
    (tmp_path / "validated.tsv").write_text(header + "".join(lines), encoding="utf-8")
    return tmp_path


SENT = "Das ist ein ganz normaler Satz für den Test"


def test_candidates_keep_only_well_rated_clips_of_suitable_length(tmp_path):
    cv = _cv_dir(tmp_path, [
        ("a", "a1.mp3", SENT, 2, 0),
        ("a", "a2.mp3", "Zu kurz", 2, 0),
        ("a", "a3.mp3", SENT, 1, 0),
        ("b", "b1.mp3", SENT, 3, 1),
        ("b", "b2.mp3", SENT, 3, 0),
    ])
    found = build.load_candidates(cv, min_words=6, max_words=20)
    assert {k: [r["path"] for r in v] for k, v in found.items()} == {"a": ["a1.mp3"], "b": ["b2.mp3"]}


def test_pick_is_deterministic_and_balanced(tmp_path):
    rows = [(c, f"{c}{i}.mp3", SENT, 2, 0) for c in "abcde" for i in range(4)]
    cands = build.load_candidates(_cv_dir(tmp_path, rows), 6, 20)
    first = build.pick(cands, speakers=3, turns=9, seed=7)
    again = build.pick(cands, speakers=3, turns=9, seed=7)
    assert first == again
    assert [len(c) for c in first] == [3, 3, 3]
    assert len({c[0]["client_id"] for c in first}) == 3


def test_pick_explains_when_too_few_speakers(tmp_path):
    cands = build.load_candidates(_cv_dir(tmp_path, [("a", "a1.mp3", SENT, 2, 0)]), 6, 20)
    with pytest.raises(SystemExit, match="only 0 speakers"):
        build.pick(cands, speakers=2, turns=4, seed=1)


AMI_WORDS = b"""<?xml version="1.0"?>
<nite:root xmlns:nite="http://nite.sourceforge.net/">
  <w nite:id="w1" starttime="1.0" endtime="1.4">Okay</w>
  <w nite:id="w2" starttime="1.4" endtime="1.5" punc="true">.</w>
  <w nite:id="w3" starttime="1.6" endtime="2.0">let's</w>
  <w nite:id="w4" starttime="2.0" endtime="2.3">start</w>
  <w nite:id="w5" starttime="9.0" endtime="9.5">Later</w>
</nite:root>"""
AMI_SEGMENTS = b"""<?xml version="1.0"?>
<nite:root xmlns:nite="http://nite.sourceforge.net/">
  <segment nite:id="s1" transcriber_start="0.9" transcriber_end="2.4"/>
  <segment nite:id="s2" transcriber_start="8.8" transcriber_end="9.6"/>
</nite:root>"""


def test_ami_reference_joins_words_into_speaker_turns():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("words/ES2002a.A.words.xml", AMI_WORDS)
        z.writestr("segments/ES2002a.A.segments.xml", AMI_SEGMENTS)
        z.writestr("words/ES2002a.B.words.xml", AMI_WORDS.replace(b"Later", b"Yes"))
        z.writestr("segments/ES2002a.B.segments.xml", AMI_SEGMENTS.replace(b'0.9"', b'5.0"').replace(b'2.4"', b'5.5"'))
    with zipfile.ZipFile(buf) as z:
        ref = fetch.ami_reference(z, "ES2002a")
    assert ref == [
        {"speaker": "Speaker A", "start": 0.9, "end": 2.4, "text": "Okay let's start"},
        {"speaker": "Speaker A", "start": 8.8, "end": 9.6, "text": "Later"},
        {"speaker": "Speaker B", "start": 8.8, "end": 9.6, "text": "Yes"},
    ]


def test_librivox_section_lookup_by_title_or_number():
    book = {"sections": [{"section_number": "1", "title": "Zueignung"}, {"section_number": "5", "title": "Studierzimmer (I)"}]}
    assert fetch.pick_section(book, "studierzimmer")["section_number"] == "5"
    assert fetch.pick_section(book, "1")["title"] == "Zueignung"
    with pytest.raises(SystemExit, match="Sections: 1: Zueignung"):
        fetch.pick_section(book, "Walpurgisnacht")


def test_language_and_release_are_detected_from_the_download(tmp_path):
    cv = tmp_path / "cv-corpus-21.0-2025-03-14" / "de"
    cv.mkdir(parents=True)
    (cv / "validated.tsv").write_text("client_id\tpath\tsentence\tup_votes\tdown_votes\n", encoding="utf-8")
    assert build.detect_language(cv) == "de"
    assert build.detect_corpus(cv) == "Common Voice 21.0"

    (cv / "validated.tsv").write_text("client_id\tpath\tsentence\tup_votes\tdown_votes\tlocale\nc\tp.mp3\tSatz\t2\t0\tde-AT\n", encoding="utf-8")
    assert build.detect_language(cv) == "de-AT"
    assert build.detect_corpus(tmp_path) == "Common Voice"


def test_archive_extracts_only_the_picked_clips_and_picks_the_same(tmp_path):
    import tarfile

    rows = [(c, f"{c}{i}.mp3", SENT, 2, 0) for c in "abcde" for i in range(4)]
    lang = tmp_path / "cv-corpus-27.0-2026-09-11" / "de"
    lang.mkdir(parents=True)
    full = _cv_dir(lang, rows)
    archive = tmp_path / "1789-cv-corpus-27.0-2026-09-11-de.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(full / "clips", arcname="cv-corpus-27.0-2026-09-11/de/clips")  # clips first, as in real releases
        tar.add(full / "validated.tsv", arcname="cv-corpus-27.0-2026-09-11/de/validated.tsv")

    work = tmp_path / "work"
    lang_dir, clips = build.extract_from_archive(archive, work, 6, 20, speakers=3, turns=9, seed=42, log=lambda *_: None)

    assert lang_dir == work / "cv-corpus-27.0-2026-09-11" / "de"
    assert clips == build.pick(build.load_candidates(full, 6, 20), 3, 9, 42)
    extracted = sorted(p.name for p in (lang_dir / "clips").iterdir())
    assert extracted == sorted(r["path"] for g in clips for r in g) and len(extracted) == 9
    assert build.detect_corpus(lang_dir) == "Common Voice 27.0"


class _OneWay:
    """A pipe: read() only, no seek, counts what was read."""

    def __init__(self, data):
        import io

        self._buf, self.read_bytes = io.BytesIO(data), 0

    def read(self, n=-1):
        chunk = self._buf.read(n)
        self.read_bytes += len(chunk)
        return chunk


def _archive_bytes(tmp_path, rows, tsv_first, extra_clips=0):
    import io
    import tarfile

    lang = tmp_path / "src" / "cv-corpus-27.0-2026-09-11" / "en"
    lang.mkdir(parents=True)
    full = _cv_dir(lang, rows)
    for i in range(extra_clips):  # unrelated clips, like the rest of a big release
        (full / "clips" / f"zz{i:05d}.mp3").write_bytes(os.urandom(2048))  # audio barely compresses
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        root = "cv-corpus-27.0-2026-09-11/en"
        if tsv_first:
            tar.add(full / "validated.tsv", arcname=f"{root}/validated.tsv")
        for clip in sorted((full / "clips").iterdir()):
            tar.add(clip, arcname=f"{root}/clips/{clip.name}")
        if not tsv_first:
            tar.add(full / "validated.tsv", arcname=f"{root}/validated.tsv")
    return data.getvalue(), full


ROWS = [(c, f"{c}{i}.mp3", SENT, 2, 0) for c in "abcde" for i in range(4)]


def test_stream_stops_early_when_validated_tsv_comes_first(tmp_path):
    data, _ = _archive_bytes(tmp_path, ROWS, tsv_first=True, extra_clips=3000)
    pipe = _OneWay(data)
    lang_dir, clips = build.stream_pick(pipe, tmp_path / "work", 6, 20, 3, 9, 42, log=lambda *_: None)
    assert sum(len(g) for g in clips) == 9 and lang_dir.name == "en"
    assert pipe.read_bytes < len(data)  # the rest of the release was never read
    assert build.detect_corpus(lang_dir) == "Common Voice 27.0"
    build.prune_unpicked(lang_dir, clips)
    assert sorted(p.name for p in (lang_dir / "clips").iterdir()) == sorted(r["path"] for g in clips for r in g)


def test_stream_uses_cached_clips_when_validated_tsv_comes_last(tmp_path):
    data, _ = _archive_bytes(tmp_path, ROWS, tsv_first=False)
    lang_dir, clips = build.stream_pick(_OneWay(data), tmp_path / "work", 6, 20, 3, 9, 42, log=lambda *_: None)
    assert sum(len(g) for g in clips) == 9


def test_stream_explains_a_too_small_cache(tmp_path):
    data, _ = _archive_bytes(tmp_path, ROWS, tsv_first=False)
    with pytest.raises(SystemExit, match="raise --cache-clips"):
        build.stream_pick(_OneWay(data), tmp_path / "work", 6, 20, 3, 9, 42, cache_clips=4, log=lambda *_: None)
