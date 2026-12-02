"""How each AI result came about, and how sure the transcript is (#50)."""
from types import SimpleNamespace

import pytest

from runner import provenance
from runner.library import build_episode_detail, map_segment_hit
from runner.segment_index import segment_documents_from_result, word_certainty

SEGMENTS = [
    {"start": 0.0, "end": 2.0, "speaker_name": "Anna", "text": "Die E-ID kommt.",
     "words": [{"word": "Die", "start": 0.0, "end": 0.3, "score": 0.91},
               {"word": "E-ID", "start": 0.3, "end": 0.9, "score": 0.22},
               {"word": "kommt.", "start": 0.9, "end": 1.4, "score": 0.74}]},
    {"start": 2.0, "end": 4.0, "speaker_name": "Ben", "text": "Vielleicht.",
     "words": [{"word": "Vielleicht.", "start": 2.0, "end": 2.8, "score": None}]},
]


def test_transcript_version_follows_text_time_and_speaker():
    base = provenance.transcript_version(SEGMENTS)
    assert base.startswith("sha256:") and base == provenance.transcript_version([dict(s) for s in SEGMENTS])
    edited = [dict(SEGMENTS[0], text="Die E-ID kommt nicht."), SEGMENTS[1]]
    moved = [dict(SEGMENTS[0], start=0.5), SEGMENTS[1]]
    renamed = [dict(SEGMENTS[0], speaker_name="Carla"), SEGMENTS[1]]
    assert len({base, provenance.transcript_version(edited), provenance.transcript_version(moved),
                provenance.transcript_version(renamed)}) == 4


def test_server_addresses_lose_their_credentials():
    assert provenance.public_url("https://user:secret@llm.example:8443/v1") == "https://llm.example:8443/v1"
    assert provenance.public_url("http://127.0.0.1:52625/v1") == "http://127.0.0.1:52625/v1"


def test_record_names_model_prompt_settings_and_versions(monkeypatch):
    monkeypatch.setenv("YAKHACK_VERSION", "1.2.3")
    monkeypatch.setenv("LLM_CONTEXT_TOKENS", "16384")
    provenance.yakhack_version.cache_clear()
    entry = provenance.record("summary", "summary-3", model="gemma3:4b", base_url="http://127.0.0.1:52625/v1",
                              max_tokens=1200, transcript="sha256:abc")
    assert entry["task"] == "summary" and entry["prompt_version"] == "summary-3"
    assert entry["model"] == "gemma3:4b" and entry["server"] == "http://127.0.0.1:52625/v1"
    assert entry["temperature"] == 0.0 and entry["max_tokens"] == 1200 and entry["context_tokens"] == 16384
    assert entry["transcript_version"] == "sha256:abc" and entry["yakhack_version"] == "1.2.3"
    assert entry["created_at"].endswith("+00:00")
    provenance.yakhack_version.cache_clear()


def test_episode_provenance_lists_only_the_results_produced(monkeypatch):
    monkeypatch.setenv("SUPPORT_CHECK", "off")
    transcript = {"segments": SEGMENTS, "asr_engine": "whisper-npu", "language": "de"}
    block = provenance.episode_provenance(transcript, summary=True, categories=True, speaker_summaries=False)
    assert block["transcription"]["asr_engine"] == "whisper-npu"
    assert block["transcription"]["transcript_version"] == provenance.transcript_version(SEGMENTS)
    assert set(block) == {"transcription", "summary", "categories"}
    from summarization import SUMMARY_PROMPT_VERSION
    assert block["summary"]["prompt_version"] == SUMMARY_PROMPT_VERSION
    assert block["summary"]["transcript_version"] == block["transcription"]["transcript_version"]
    none = provenance.episode_provenance(transcript, summary=False, categories=False, speaker_summaries=False)
    assert set(none) == {"transcription"}


# --- transcript certainty ------------------------------------------------------


def test_uncertain_words_below_the_threshold_are_kept_with_their_time():
    certainty = word_certainty(SEGMENTS[0], threshold=0.5)
    assert certainty["min_word_score"] == 0.22
    assert certainty["uncertain_words"] == [{"word": "E-ID", "start": 0.3, "end": 0.9, "score": 0.22}]


def test_no_scores_means_unknown_not_certain():
    certainty = word_certainty(SEGMENTS[1])
    assert certainty == {"min_word_score": None, "uncertain_words": []}


def test_threshold_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("TRANSCRIPT_UNCERTAIN_SCORE", "0.8")
    assert [w["word"] for w in word_certainty(SEGMENTS[0])["uncertain_words"]] == ["E-ID", "kommt."]


# --- stored and returned ------------------------------------------------------------


def test_stored_segments_carry_certainty_and_the_episode_carries_provenance():
    result = {"podcast": {"podcast_name": "Netzpolitik"}, "episodeMetadata": {"title": "E-ID"},
              "content": {"segments": SEGMENTS}, "summary": {"episode": "…"},
              "provenance": {"summary": {"model": "gemma3:4b"}}}
    docs = segment_documents_from_result(result, "ep1")
    assert docs[0]["min_word_score"] == 0.22 and docs[0]["uncertain_words"][0]["word"] == "E-ID"
    assert docs[1]["min_word_score"] is None
    assert docs[0]["episode"]["provenance"] == {"summary": {"model": "gemma3:4b"}}

    segments = [map_segment_hit({"_source": doc}) for doc in docs]
    assert segments[0]["uncertain_words"][0]["score"] == 0.22
    detail = build_episode_detail("ep1", docs[0], segments)
    assert detail["provenance"] == {"summary": {"model": "gemma3:4b"}}


def test_chat_answers_carry_their_provenance():
    from runner.chat_answer import ChatAnswerer

    llm = SimpleNamespace(settings=SimpleNamespace(model="gemma3:4b", base_url="http://127.0.0.1:52625/v1"),
                          chat=lambda messages, **kwargs: "Die E-ID kommt [1].")
    answer = ChatAnswerer(llm).answer("Kommt die E-ID?", [
        {"segment_id": "ep1:0", "text": "Die E-ID kommt.", "speaker": "Anna", "start": 0.0, "end": 2.0,
         "podcast_name": "Netzpolitik", "episode_title": "E-ID", "episode_id": "ep1"}])
    record = answer.to_response()["provenance"]
    assert record["task"] == "chat_answer" and record["prompt_version"] == "chat-2"
    assert record["model"] == "gemma3:4b" and record["temperature"] == 0.2
    assert record["passages"] == ["ep1:0"]


def test_support_check_is_recorded_when_it_runs(monkeypatch):
    transcript = {"segments": SEGMENTS}
    monkeypatch.delenv("SUPPORT_CHECK", raising=False)
    block = provenance.episode_provenance(transcript, summary=True, categories=False, speaker_summaries=False)
    from runner.statements import SUPPORT_PROMPT_VERSION

    assert block["support_check"]["prompt_version"] == SUPPORT_PROMPT_VERSION and block["support_check"]["temperature"] == 0.0
    monkeypatch.setenv("SUPPORT_CHECK", "off")
    assert "support_check" not in provenance.episode_provenance(transcript, summary=True, categories=False,
                                                                speaker_summaries=False)
