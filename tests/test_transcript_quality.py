"""How sure a transcript and its speaker names are (accuracy plan, slice 3)."""
import sys
import types
from types import SimpleNamespace

try:
    import magic  # noqa: F401
except ImportError:  # libmagic is missing in some dev containers
    sys.modules["magic"] = types.ModuleType("magic")

from runner.library import episode_speakers, transcript_quality
from runner.models import PodcastEntry, Speaker

WHISPER = {"transcription": {"asr_engine": "whisper", "language": "de"}}


def seg(text, score=0.9, uncertain=(), updated=False):
    return {"text": text, "min_word_score": score, "uncertain_words": [{"word": w} for w in uncertain], "updated": updated}


def test_quality_names_the_engine_its_measured_error_and_the_uncertain_share():
    q = transcript_quality(WHISPER, [seg("eins zwei drei vier", 0.3, ["drei"]), seg("fünf sechs sieben acht"),
                                     seg("korrigiert von Hand", 0.1, ["Hand"], updated=True)])
    assert (q["engine"], q["language"], q["word_scores"]) == ("whisper", "de", True)
    assert [(f["condition"], f["value"]) for f in q["wer"]] == [("read", 0.039), ("spontaneous", 0.151)]
    assert (q["words"], q["uncertain_words"], q["uncertain_share"], q["edited_segments"]) == (8, 1, 0.125, 1)
    assert q["uncertain_below"] == 0.5


def test_quality_without_word_scores_or_provenance_is_unknown_not_certain():
    parakeet = transcript_quality({"transcription": {"asr_engine": "parakeet", "language": "en"}},
                                  [seg("hello there", None)])
    assert (parakeet["word_scores"], parakeet["uncertain_share"]) == (False, None)
    assert parakeet["wer"][0]["value"] == 0.083
    old = transcript_quality(None, [])
    assert (old["engine"], old["language"], old["wer"], old["words"]) == (None, None, [], 0)
    assert transcript_quality({"transcription": {"asr_engine": "unknown"}}, [])["engine"] is None


def test_speakers_carry_how_their_name_came_about():
    identity = {"method": "voice samples", "similarity": 0.8, "uncertain": True}
    speakers = episode_speakers({"episode": {"speakers": [
        {"name": "Anna", "role": "regular", "summary": "", "identification": identity},
        {"name": "Guest 1", "role": "guest", "summary": "Fragt nach."}]}}, [])
    assert speakers[0]["identification"] == identity and speakers[1]["identification"] is None
    assert episode_speakers({}, ["SPEAKER_00"])[0]["identification"] is None


def test_voice_sample_names_below_the_review_threshold_are_uncertain(monkeypatch):
    import main

    monkeypatch.setattr(main, "_thresholds", lambda: (0.75, 0.85))
    podcast = PodcastEntry(podcast_name="Talk", default_speakers=[Speaker(name="Anna"), Speaker(name="Ben")])

    def assign(transcript, speakers):
        return {"A": SimpleNamespace(name="Anna", is_guest=False, confidence=0.91, closest_match="Anna"),
                "B": SimpleNamespace(name="Ben", is_guest=False, confidence=0.8, closest_match="Ben"),
                "C": SimpleNamespace(name="Guest 1", is_guest=True, confidence=0.6, closest_match="Ben"),
                "D": SimpleNamespace(name="Unbekannt", is_guest=False, confidence=0.0, closest_match=None)}

    mapping, ids, how = main.speaker_identities({"segments": []}, podcast, True, assign=assign)
    assert how == "voice samples" and mapping["C"] == "Guest 1"
    assert [ids[k]["uncertain"] for k in "ABCD"] == [False, True, False, False]
    assert ids["B"] == {"role": "regular", "method": "voice samples", "similarity": 0.8, "closest_match": "Ben",
                        "uncertain": True, "identify_threshold": 0.75, "review_threshold": 0.85}
    assert (ids["C"]["role"], ids["C"]["closest_match"], ids["D"]["similarity"]) == ("guest", "Ben", None)
    _, labels, how = main.speaker_identities({"segments": [{"speaker": "X", "start": 0}]}, podcast, False)
    assert labels == {"X": {"role": "guest", "method": "labels only"}} and how == "labels only"


def test_the_newest_negative_control_is_quoted():
    from runner import quality

    assert quality.judge("gemma3:4b-it-qat")["false_caught"] == (39, 51)
    assert quality.judge("gemma3:12b")["date"] == "2026-12-04"
    assert len([f for f in quality.JUDGE if f["model"] == "gemma3:4b"]) == 2  # the older figure stays listed
    assert quality.judge("qwen3:8b") is None


def test_figures_belong_to_the_measured_model_only():
    from runner import quality

    assert quality.wer("whisper", "de", "Systran/faster-whisper-large-v2") == quality.wer("whisper", "de") != []
    assert quality.wer("whisper", "de", "Systran/faster-whisper-small") == []
