"""Stored quotes are looked up in the current transcript (#51)."""
from runner.current_quotes import find_quote, mark_answer, mark_changed
from runner.library import build_episode_detail
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_chat_answers import MemoryAnswers, doc
from test_coding import SEGMENTS


def test_a_quote_is_found_by_its_words_near_its_time():
    assert [s["segment_id"] for s in find_quote("liegt beim Staat.", SEGMENTS, 4.0)] == ["ep1:1"]
    across = find_quote("Das Vertrauen liegt beim Staat.  Nicht bei Konzernen.", SEGMENTS, 4.0, 12.0)
    assert [s["segment_id"] for s in across] == ["ep1:1", "ep1:2"]
    assert find_quote("Das Vertrauen liegt beim Start.", SEGMENTS, 4.0) is None
    assert find_quote("Willkommen zur Sendung.", SEGMENTS, 300.0) is None  # the same words elsewhere are another passage
    assert find_quote("", SEGMENTS, 4.0) is None and find_quote("Ja.", [], 0) is None
    edited = [{**SEGMENTS[1], "text_current": "Korrigiert."}]
    assert find_quote("Korrigiert.", edited, 4.0) and find_quote("Das Vertrauen", edited, 4.0) is None


def test_a_recording_marks_summary_passages_that_changed():
    evidence = [{"segment_index": 1, "start": 4.0, "end": 9.0, "quote": "Das Vertrauen liegt beim Staat."},
                {"segment_index": 4, "start": 15.0, "end": 20.0, "quote": "Was kostete das?"}]
    detail = build_episode_detail("ep1", {"summary": {"statements": [{"text": "A.", "evidence": evidence}]}}, SEGMENTS)
    assert [e.get("changed") for e in detail["summary_statements"][0]["evidence"]] == [None, True]
    assert mark_changed([], SEGMENTS) == []


def test_a_saved_answer_marks_the_passage_and_the_statements_citing_it():
    saved = doc()
    episode, text, start = (saved["sources"][0][k] for k in ("episode_id", "text", "start"))
    same = mark_answer(saved, {episode: [{"start": start, "end": start + 5, "text": text}]})
    assert same["sources"] == saved["sources"] and same["statements"] == saved["statements"]
    gone = mark_answer(saved, {episode: []})
    assert gone["sources"][0]["changed"] and gone["statements"][0]["evidence"][0]["changed"]
    assert "changed" not in saved["sources"][0]  # the stored answer stays as it was
    assert mark_answer(saved, {}) == saved  # transcript not loaded: nothing claimed


def test_api_marks_a_saved_answer_after_a_new_transcription(monkeypatch, api):  # noqa: F811
    import api_server

    store = MemoryAnswers()
    store.save(doc())
    monkeypatch.setattr(api_server, "get_chat_answers", lambda: store)
    source = doc()["sources"][0]
    for text, expected in ((source["text"], ""), ("Etwas anderes.", "yes")):
        segments = [{"start": source["start"], "end": source["end"], "text": text}]
        library = type("L", (), {"get_episode": staticmethod(lambda e, s=segments: {"episode_id": e, "segments": s})})()
        monkeypatch.setattr(api_server, "get_library_service", lambda lib=library: lib)
        surface = api.get("/chat/answers/a1", headers=as_("news-viewer")).json()["surface"]
        passages = next(m["updateDataModel"]["value"] for m in surface if m.get("updateDataModel", {}).get("path") == "/passages")
        assert passages[0]["changed"] == expected
