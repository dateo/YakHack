"""benchmarks/make_reference.py: time formats, speaker letters and finalize."""
import importlib.util
import json
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("make_reference", ROOT / "benchmarks" / "make_reference.py")
mr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mr)


def test_times_round_trip():
    assert mr.parse_time("754.4") == 754.4
    assert mr.parse_time("12:34") == 754.0
    assert mr.parse_time("1:02:05.5") == 3725.5
    assert mr.fmt_time(754.4) == "12:34.4" and mr.parse_time(mr.fmt_time(754.4)) == 754.4


def test_speakers_become_letters_in_order_of_appearance():
    segs = [{"speaker": "SPEAKER_01"}, {"speaker": "SPEAKER_00"}, {"speaker": "SPEAKER_01"}]
    assert mr.letters(segs) == {"SPEAKER_01": "Speaker A", "SPEAKER_00": "Speaker B"}


def _setup(tmp_path, monkeypatch, draft):
    monkeypatch.setattr(mr, "OUT", tmp_path)
    monkeypatch.setattr(mr, "ROOT", tmp_path)
    (tmp_path / "ep-1.mp3").write_bytes(b"audio")
    (tmp_path / "ep-1.meta.json").write_text(json.dumps({"language": "de", "duration_seconds": 600.0, "kind": "two hosts"}))
    (tmp_path / "ep-1.draft.txt").write_text(draft, encoding="utf-8")
    return types.SimpleNamespace(name="ep-1", lang="", source="Podcast, Folge 1", license="", attribution="")


def test_finalize_writes_a_reference_the_benchmark_reads(tmp_path, monkeypatch):
    args = _setup(tmp_path, monkeypatch, "# comment\n[00:01.0 - 00:04.5] Speaker A | Guten Abend.\n"
                                         "[00:04.6 - 00:09.0] Speaker B | Hallo, ähm, schön hier zu sein.\n")
    assert mr.finalize(args) == 0
    ref = json.loads((tmp_path / "ep-1.json").read_text(encoding="utf-8"))
    assert ref["language"] == "de" and ref["audio"] == "ep-1.mp3" and ref["speakers"] == ["Speaker A", "Speaker B"]
    assert ref["segments"][1] == {"speaker": "Speaker B", "start": 4.6, "end": 9.0, "text": "Hallo, ähm, schön hier zu sein."}
    assert ref["source"] == "Podcast, Folge 1" and "do not publish" in ref["license"]


def test_finalize_refuses_broken_lines(tmp_path, monkeypatch, capsys):
    args = _setup(tmp_path, monkeypatch, "[00:05.0 - 00:04.0] Speaker A | rückwärts\nkein Format\n")
    assert mr.finalize(args) == 1
    out = capsys.readouterr().out
    assert "line 1: ends before it starts" in out and "line 2: not in the form" in out
    assert not (tmp_path / "ep-1.json").exists()


def test_finalize_records_an_open_licence_and_attribution(tmp_path, monkeypatch):
    args = _setup(tmp_path, monkeypatch, "[00:01.0 - 00:04.5] Speaker A | Guten Abend.\n")
    args.license, args.attribution = "CC BY 4.0", "Tim Pritlove, Linus Neumann; TIB AV-Portal"
    assert mr.finalize(args) == 0
    ref = json.loads((tmp_path / "ep-1.json").read_text(encoding="utf-8"))
    assert ref["license"] == "CC BY 4.0" and ref["attribution"].startswith("Tim Pritlove")


def test_words_compare_without_case_and_punctuation():
    assert mr._norm("Sie,") == mr._norm("sie") and mr._norm("rechts-konservativ") == mr._norm("rechtskonservativ")


def test_srt_cues_without_sound_annotations():
    srt = ("1\n00:00:01,000 --> 00:00:03,500\n[Applaus]\n\n"
           "2\n00:00:03,500 --> 00:00:07,250\n- Guten Abend, *Lachen*\nund willkommen.\n\n"
           "3\n00:01:02,100 --> 00:01:04,000\n(Musik)\n")
    assert mr.parse_srt(srt) == [{"start": 3.5, "end": 7.25, "text": "Guten Abend, und willkommen."}]
