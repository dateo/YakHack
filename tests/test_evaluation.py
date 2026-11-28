"""Unit tests for runner/evaluation.py."""
import pytest

from runner.evaluation import distinct_speakers, normalize_text, speaker_at, word_error_rate


def test_normalize_text_drops_punctuation_and_case_but_keeps_umlauts():
    assert normalize_text("Größe, Übermut – und „Spaß“! It’s") == ["größe", "übermut", "und", "spaß", "it's"]


def test_identical_text_has_zero_wer():
    assert word_error_rate("Guten Morgen, Berlin.", "guten morgen berlin").wer == 0.0


def test_counts_substitutions_deletions_and_insertions():
    r = word_error_rate("der schnelle braune fuchs", "der langsame fuchs springt")
    assert (r.substitutions, r.deletions, r.insertions) == (1, 1, 1)
    assert r.wer == pytest.approx(3 / 4)
    assert str(r) == "WER 75.0% (1 substituted, 1 missing, 1 extra of 4 words)"


def test_empty_hypothesis_is_all_deletions():
    r = word_error_rate("eins zwei drei", "")
    assert r.deletions == 3 and r.wer == 1.0


def test_distinct_speakers_ignores_empty_labels():
    assert distinct_speakers([{"speaker": "A"}, {"speaker": "B"}, {"speaker": "A"}, {"speaker": ""}]) == 2


def test_speaker_at_picks_largest_overlap():
    segs = [{"speaker": "A", "start": 0, "end": 5}, {"speaker": "B", "start": 5, "end": 12}]
    assert speaker_at(segs, 4, 10) == "B"
    assert speaker_at(segs, 20, 30) == ""
