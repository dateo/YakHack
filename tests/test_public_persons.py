"""Public persons: only publicly known people named in the episode (runner/public_persons.py)."""
import pytest

from runner.public_persons import clean_public_persons, looks_like_organisation

TRANSCRIPT = ("Sarah Jamie Lewis von der Open Privacy Research Society hat den Code geprüft. "
              "Ruedi Noser hat im Ständerat dagegen gestimmt. Die Bundeskanzlei und die Post schweigen. "
              "Laura eröffnet das Meeting, Craig zeichnet einen Wal. Patrick Stählin moderiert.")


def test_keeps_public_figures_named_in_the_episode():
    assert clean_public_persons(["Sarah Jamie Lewis", "Ruedi Noser"], TRANSCRIPT) == ["Sarah Jamie Lewis", "Ruedi Noser"]


@pytest.mark.parametrize("name", ["Bundeskanzlei", "Post", "Nationalrat", "Open Privacy Research Society", "SBB",
                                  "Swisscom AG", "Digitale Gesellschaft", "ETH Zürich", "EU Kommission"])
def test_organisations_are_dropped(name):
    assert looks_like_organisation(name)
    assert clean_public_persons([name], TRANSCRIPT + " " + name) == []


@pytest.mark.parametrize("name", ["Sarah Jamie Lewis", "Ruedi Noser", "Angela Merkel"])
def test_people_are_not_organisations(name):
    assert not looks_like_organisation(name)


def test_speakers_of_the_episode_are_dropped_by_full_name_and_first_name():
    kept = clean_public_persons(["Patrick Stählin", "Patrick", "Ruedi Noser"], TRANSCRIPT,
                                speaker_names={"Patrick Stählin", "Speaker 2"})
    assert kept == ["Ruedi Noser"]


def test_single_words_need_to_be_known_public_persons():
    assert clean_public_persons(["Laura", "Craig"], TRANSCRIPT) == []
    assert clean_public_persons(["Noser"], TRANSCRIPT, known_persons={"Noser"}) == ["Noser"]


def test_names_not_in_the_transcript_are_dropped():
    log = []
    assert clean_public_persons(["Erik Nüssli", "Sarah Jamie Lewis"], TRANSCRIPT, log=log.append) == ["Sarah Jamie Lewis"]
    assert "not in the transcript" in log[0]


def test_duplicates_and_noise_are_removed():
    assert clean_public_persons([" Ruedi  Noser ", "ruedi noser", "", "Ruedi Noser."], TRANSCRIPT) == ["Ruedi Noser"]


def test_categorize_applies_the_filter(monkeypatch):
    import json
    from types import SimpleNamespace

    import summarization

    answer = {"genre": "Politik", "topics": ["E-ID"],
              "public_persons": ["Ruedi Noser", "Post", "Laura", "Patrick Stählin"]}
    client = SimpleNamespace(chat=lambda messages, model=None, **kw: json.dumps(answer))
    monkeypatch.setattr(summarization, "get_llm_client", lambda: client)
    segments = [{"text": TRANSCRIPT, "speaker": "SPEAKER_00", "speaker_name": "Patrick Stählin", "start": 0, "end": 5}]
    result = summarization.categorize_podcast_enhanced({"segments": segments}, use_opensearch_context=False,
                                                        apply_speaker_merging=False)
    assert result["public_persons"] == ["Ruedi Noser"]
