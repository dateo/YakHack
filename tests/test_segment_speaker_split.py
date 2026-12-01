"""Segments are split where their words change speaker (#30)."""
from runner.segmentation import split_segments_at_speaker_changes


def w(word, start, speaker):
    return {"word": word, "start": start, "end": start + 0.3, "speaker": speaker}


def seg(words, speaker="A", start=None, end=None):
    return {"start": start if start is not None else words[0]["start"], "end": end if end is not None else words[-1]["end"],
            "text": " ".join(x["word"] for x in words), "speaker": speaker, "words": words}


def test_a_segment_spanning_a_turn_change_is_split():
    words = [w("Wie", 32.0, "B"), w("lange", 32.3, "B"), w("fährt", 32.6, "B"),
             w("man", 33.0, "A"), w("bis", 33.3, "A"), w("Berlin?", 33.6, "A"), w("Gut.", 34.0, "A")]
    out = split_segments_at_speaker_changes({"segments": [seg(words, "A", 31.9, 34.7)], "word_segments": []})
    pieces = out["segments"]
    assert [(p["speaker"], p["text"]) for p in pieces] == [("B", "Wie lange fährt"), ("A", "man bis Berlin? Gut.")]
    assert pieces[0]["start"] == 31.9 and pieces[1]["end"] == 34.7  # outer bounds kept
    assert pieces[0]["end"] == 32.9 and pieces[1]["start"] == 33.0


def test_a_short_blip_stays_with_its_neighbour():
    words = [w("one", 0, "A"), w("two", 1, "A"), w("three", 2, "A"), w("hm", 3, "B"), w("four", 4, "A"), w("five", 5, "A")]
    out = split_segments_at_speaker_changes({"segments": [seg(words)]})
    assert len(out["segments"]) == 1 and out["segments"][0]["speaker"] == "A"


def test_a_short_run_at_the_start_joins_the_next_run():
    words = [w("so", 0, "B"), w("we", 1, "A"), w("go", 2, "A"), w("now", 3, "A")]
    out = split_segments_at_speaker_changes({"segments": [seg(words)]})
    assert [(p["speaker"], len(p["words"])) for p in out["segments"]] == [("A", 4)]


def test_words_without_a_speaker_stay_with_their_run():
    words = [w("a", 0, "A"), w("b", 1, "A"), {"word": "42"}, w("c", 2, "A"),
             w("x", 3, "B"), w("y", 4, "B"), w("z", 5, "B")]
    pieces = split_segments_at_speaker_changes({"segments": [seg(words)]})["segments"]
    assert [p["text"] for p in pieces] == ["a b 42 c", "x y z"]


def test_segments_without_words_or_changes_are_untouched():
    plain = {"start": 0, "end": 1, "text": "Hi", "speaker": "A"}
    same = seg([w("a", 0, "A"), w("b", 1, "A"), w("c", 2, "A")])
    out = split_segments_at_speaker_changes({"segments": [plain, same], "language": "de"})
    assert out["segments"] == [plain, same] and out["language"] == "de"
