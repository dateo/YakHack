"""Speaker separation always runs; naming from voice samples is a separate choice (#33)."""
import sys
import types
from types import SimpleNamespace

import pytest

try:
    import magic  # noqa: F401
except ImportError:  # libmagic is missing in some dev containers
    sys.modules["magic"] = types.ModuleType("magic")

import main
from runner.models import PodcastEntry, Speaker

TRANSCRIPT = {
    "segments": [
        {"start": 4.0, "end": 6.0, "text": "Second voice.", "speaker": "SPEAKER_00"},
        {"start": 0.0, "end": 3.0, "text": "First voice.", "speaker": "SPEAKER_01"},
        {"start": 6.0, "end": 8.0, "text": "First again.", "speaker": "SPEAKER_01"},
    ],
    "word_segments": [],
}
HOSTED = PodcastEntry(podcast_name="Talk", default_speakers=[Speaker(name="Anna"), Speaker(name="Ben")])


def fake_assign(transcript, speakers):
    return {
        "SPEAKER_01": SimpleNamespace(name="Anna", is_guest=False),
        "SPEAKER_00": SimpleNamespace(name="Guest 1", is_guest=True),
    }


# --- the naming decision ----------------------------------------------------


def test_naming_off_numbers_speakers_in_order_of_appearance():
    mapping, roles, how = main.identify_speakers(TRANSCRIPT, HOSTED, False, assign=lambda *a: pytest.fail("named"))
    assert mapping == {"SPEAKER_01": "Speaker 1", "SPEAKER_00": "Speaker 2"}
    assert set(roles.values()) == {"guest"} and how == "labels only"


def test_naming_on_matches_voices_to_the_regular_speakers():
    mapping, roles, how = main.identify_speakers(TRANSCRIPT, HOSTED, True, assign=fake_assign)
    assert mapping == {"SPEAKER_01": "Anna", "SPEAKER_00": "Guest 1"}
    assert roles == {"SPEAKER_01": "regular", "SPEAKER_00": "guest"} and how == "voice samples"


def test_naming_on_without_regular_speakers_falls_back_to_numbers():
    mapping, _, how = main.identify_speakers(TRANSCRIPT, PodcastEntry(podcast_name="New"), True)
    assert mapping == {"SPEAKER_01": "Speaker 1", "SPEAKER_00": "Speaker 2"} and how == "labels only"


# --- through main.process ---------------------------------------------------


@pytest.fixture
def pipeline(monkeypatch):
    seen = SimpleNamespace(diarize=None, indexed=None, profiles=None)

    def fake_transcribe(path, with_speakers, out_dir, hw, **kwargs):
        seen.diarize = with_speakers
        return {k: [dict(s) for s in v] if isinstance(v, list) else v for k, v in TRANSCRIPT.items()}

    class FakeProfiles:
        def __init__(self, storage):
            pass

        def ingest_episode(self, **kwargs):
            seen.profiles = "ingested"
            return {"episode_speakers": [], "profiles": []}

        def record_empty_episode(self, **kwargs):
            seen.profiles = kwargs["reason"]

    metadata = SimpleNamespace(album="Talk", title="Ep", artist="", date="2026-01-01")
    monkeypatch.setattr(main, "storage", SimpleNamespace(read_file=lambda p: b"mp3", file_exists=lambda p: False))
    monkeypatch.setattr(main, "extract_metadata_with_original_path", lambda *a: metadata)
    monkeypatch.setattr(main, "find_podcast_entry", lambda name: HOSTED)
    monkeypatch.setattr(main, "check_episode_exists", lambda episode_id: False)
    monkeypatch.setattr(main, "runTranscribe", fake_transcribe)
    monkeypatch.setattr(main, "assign_speakers_with_confidence", fake_assign)
    monkeypatch.setattr(main, "SpeakerProfileManager", FakeProfiles)
    monkeypatch.setattr(main, "insert_segment", lambda doc, episode_id: seen.__setattr__("indexed", doc) or {})
    monkeypatch.setattr(main, "index_result_segments_logged", lambda doc, episode_id: None)
    monkeypatch.setitem(sys.modules, "whisperx", SimpleNamespace(load_audio=lambda path: [0.0] * 16000))
    return seen


def run(name_speakers):
    main.process("Talk/ep.mp3", name_speakers, SimpleNamespace(), with_ai_summary=False, podcast_name="Talk")


SOLO = PodcastEntry(podcast_name="Solo", default_speakers=[Speaker(name="Anna")], separate_speakers=False)


@pytest.mark.parametrize("name_speakers, expected", [(True, "Anna"), (False, "Speaker 1")])
def test_single_speaker_podcast_skips_separation(pipeline, monkeypatch, name_speakers, expected):
    monkeypatch.setattr(main, "find_podcast_entry", lambda name: SOLO)
    monkeypatch.setattr(main, "assign_speakers_with_confidence", lambda *a: pytest.fail("voice matching not needed"))
    run(name_speakers)
    assert pipeline.diarize is False
    segments = pipeline.indexed["content"]["segments"]
    assert {s["speaker_name"] for s in segments} == {expected}
    assert [s["name"] for s in pipeline.indexed["speakers"]] == [expected]


def test_upload_with_naming_off_still_has_separate_speakers(pipeline):
    run(False)
    assert pipeline.diarize is True
    segments = pipeline.indexed["content"]["segments"]
    assert {s["speaker_name"] for s in segments} == {"Speaker 1", "Speaker 2"}
    assert {s["name"] for s in pipeline.indexed["speakers"]} == {"Speaker 1", "Speaker 2"}
    assert pipeline.profiles == "speaker_naming_disabled"  # unnamed voices do not become profiles


def test_upload_with_naming_on_names_the_speakers(pipeline):
    run(True)
    assert pipeline.diarize is True
    assert {s["speaker_name"] for s in pipeline.indexed["content"]["segments"]} == {"Anna", "Guest 1"}
    assert pipeline.profiles == "ingested"


# --- the API option ---------------------------------------------------------


@pytest.mark.parametrize(
    "options, expected",
    [
        ({}, True),
        ({"name_speakers": False}, False),
        ({"with_speaker_assignment": False}, False),  # jobs queued before the rename
        ({"name_speakers": True, "with_speaker_assignment": False}, True),
    ],
)
def test_job_option_name_speakers(options, expected):
    api_server = pytest.importorskip("api_server")
    assert api_server._name_speakers(options) is expected
