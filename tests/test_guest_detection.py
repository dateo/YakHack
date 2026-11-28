import numpy as np

import audio_utils
from audio_utils import SpeakerAssignment, assign_speakers_by_voice_sample, assign_speakers_with_confidence
from runner.contract_validation import validate_speaker_outputs
from runner.speaker_profiles import ROLE_GUEST, ROLE_REGULAR, SpeakerProfileManager


class StubEncoder:
    """Returns the embedding baked into each clip's first sample."""

    def __init__(self, table):
        self.table = table

    def embed_utterance(self, wav):
        return np.asarray(self.table[round(float(wav[0]), 3)], dtype=np.float32)


def _speaker(name, marker):
    from metadata import Speaker, VoiceSampleSegment

    return Speaker(
        name=name,
        voice_sample_segment=VoiceSampleSegment(file=f"{name}.wav", start=0, end=1),
    ), marker


def _setup(monkeypatch, table):
    """Feed deterministic clips so each range maps to a known embedding."""
    def fake_load_audio_segments(file_path, ranges):
        return [(np.asarray([start / 1000.0], dtype=np.float32), 16000) for start, _end in ranges]

    monkeypatch.setattr(audio_utils, "load_audio_segments", fake_load_audio_segments)
    return StubEncoder(table)


def _transcript(*speakers):
    return {
        "segments": [
            {"speaker": name, "start": start, "end": start + 1}
            for name, start in speakers
        ],
        "word_segments": [],
    }


def test_guest_below_threshold_is_not_assigned_to_regular(monkeypatch):
    """
    The core bug: argmax with no floor labelled every guest as a regular.
    """
    from metadata import Speaker, VoiceSampleSegment

    regular = Speaker(
        name="Host",
        voice_sample_segment=VoiceSampleSegment(file="host.wav", start=0, end=1),
    )

    # marker 0.0 -> the reference clip; marker 0.1 -> an orthogonal voice
    table = {0.0: [1.0, 0.0], 0.1: [0.0, 1.0]}
    encoder = _setup(monkeypatch, table)

    result = assign_speakers_with_confidence(
        _transcript(("SPEAKER_00", 100)),
        [regular],
        encoder=encoder,
        identify_threshold=0.75,
    )

    assignment = result["SPEAKER_00"]
    assert assignment.is_guest is True
    assert assignment.name == "Guest 1"
    assert assignment.name != "Host"
    assert assignment.closest_match == "Host"
    assert assignment.confidence < 0.75


def test_regular_above_threshold_keeps_name(monkeypatch):
    from metadata import Speaker, VoiceSampleSegment

    regular = Speaker(
        name="Host",
        voice_sample_segment=VoiceSampleSegment(file="host.wav", start=0, end=1),
    )

    table = {0.0: [1.0, 0.0], 0.1: [1.0, 0.0]}
    encoder = _setup(monkeypatch, table)

    result = assign_speakers_with_confidence(
        _transcript(("SPEAKER_00", 100)),
        [regular],
        encoder=encoder,
        identify_threshold=0.75,
    )

    assignment = result["SPEAKER_00"]
    assert assignment.is_guest is False
    assert assignment.name == "Host"
    assert assignment.confidence >= 0.75


def test_legacy_wrapper_returns_name_only_mapping(monkeypatch):
    """The old signature must keep working for existing callers."""
    from metadata import Speaker, VoiceSampleSegment

    regular = Speaker(
        name="Host",
        voice_sample_segment=VoiceSampleSegment(file="host.wav", start=0, end=1),
    )

    table = {0.0: [1.0, 0.0], 0.1: [1.0, 0.0]}
    encoder = _setup(monkeypatch, table)

    mapping = assign_speakers_by_voice_sample(
        _transcript(("SPEAKER_00", 100)), [regular], encoder=encoder
    )

    assert mapping == {"SPEAKER_00": "Host"}
    assert all(isinstance(value, str) for value in mapping.values())


def test_multiple_guests_are_numbered_distinctly(monkeypatch):
    from metadata import Speaker, VoiceSampleSegment

    regular = Speaker(
        name="Host",
        voice_sample_segment=VoiceSampleSegment(file="host.wav", start=0, end=1),
    )

    table = {0.0: [1.0, 0.0], 0.1: [0.0, 1.0], 0.2: [0.0, -1.0]}
    encoder = _setup(monkeypatch, table)

    result = assign_speakers_with_confidence(
        _transcript(("SPEAKER_00", 100), ("SPEAKER_01", 200)),
        [regular],
        encoder=encoder,
        identify_threshold=0.75,
    )

    names = {sid: a.name for sid, a in result.items()}
    assert names == {"SPEAKER_00": "Guest 1", "SPEAKER_01": "Guest 2"}


def test_no_reference_speakers_returns_empty_mapping(monkeypatch):
    """
    With no default speakers there is no reference audio to probe, so this
    path yields nothing; main.py handles that case via basic diarization.
    """
    table = {0.1: [0.0, 1.0]}
    encoder = _setup(monkeypatch, table)

    result = assign_speakers_with_confidence(
        _transcript(("SPEAKER_00", 100)), [], encoder=encoder, identify_threshold=0.75
    )

    assert result == {}


def test_guest_role_persists_on_profile_and_segments(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    transcript = {
        "segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}],
        "word_segments": [],
    }

    result = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=transcript,
        speaker_name_map={"SPEAKER_00": "Guest 1"},
        speaker_roles={"SPEAKER_00": ROLE_GUEST},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )

    assert result["profiles"][0]["role"] == ROLE_GUEST
    assert result["episode_speakers"][0]["role"] == ROLE_GUEST
    assert transcript["segments"][0]["speaker_role"] == ROLE_GUEST


def test_recurring_guest_matches_existing_profile_across_episodes(tmp_path):
    """A guest seen twice must resolve to one profile, not two."""
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)

    first = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript={"segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}], "word_segments": []},
        speaker_roles={"SPEAKER_00": ROLE_GUEST},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )
    second = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript={"segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}], "word_segments": []},
        speaker_roles={"SPEAKER_00": ROLE_GUEST},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )

    assert len(second["profiles"]) == 1
    profile = second["profiles"][0]
    assert profile["speaker_id"] == first["profiles"][0]["speaker_id"]
    assert sorted(profile["episodes"]) == ["episode-1", "episode-2"]
    assert profile["role"] == ROLE_GUEST


def test_guest_is_promoted_to_regular_once_identified(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)

    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript={"segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}], "word_segments": []},
        speaker_roles={"SPEAKER_00": ROLE_GUEST},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )
    second = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript={"segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}], "word_segments": []},
        speaker_roles={"SPEAKER_00": ROLE_REGULAR},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )

    assert second["profiles"][0]["role"] == ROLE_REGULAR


def test_export_snapshot_with_guest_matches_contract(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript={"segments": [{"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}], "word_segments": []},
        speaker_roles={"SPEAKER_00": ROLE_GUEST},
        speaker_embeddings={"SPEAKER_00": [0.0, 1.0]},
    )

    assert validate_speaker_outputs(manager.export_snapshot()) == []


def test_contract_rejects_unknown_role():
    document = {
        "speakers": [],
        "episode_speakers": {
            "episode-1": [
                {"speaker_id": "s1", "start": 0.0, "end": 1.0, "assignment_mode": "auto", "role": "sidekick"}
            ]
        },
        "audit": [],
    }

    errors = validate_speaker_outputs(document)

    assert any("sidekick" in error for error in errors)


def test_identify_threshold_defaults_from_config():
    from runner.speaker_profiles import load_threshold_config

    assert load_threshold_config()["speaker_identify_threshold"] == 0.75


def test_identify_threshold_honours_environment(monkeypatch):
    from runner.speaker_profiles import load_threshold_config

    monkeypatch.setenv("SPEAKER_IDENTIFY_THRESHOLD", "0.6")

    assert load_threshold_config()["speaker_identify_threshold"] == 0.6
