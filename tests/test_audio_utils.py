import numpy as np
import pytest

import audio_utils


class FakeSegment:
    """Minimal AudioSegment stand-in supporting slicing and sample export."""

    def __init__(self, length_ms=60_000):
        self.length_ms = length_ms
        self.frame_rate = 16000

    def __getitem__(self, item):
        return self

    def get_array_of_samples(self):
        return [0, 1, 2, 3]


@pytest.fixture
def decode_counter(monkeypatch, tmp_path):
    """Count full-file decodes and point audio_utils at a real local file."""
    calls = []
    audio_file = tmp_path / "episode.wav"
    audio_file.write_bytes(b"stub")

    def fake_from_file(path, *args, **kwargs):
        calls.append(path)
        return FakeSegment()

    monkeypatch.setattr(audio_utils.AudioSegment, "from_file", staticmethod(fake_from_file))
    return calls, str(audio_file)


def test_load_audio_segments_decodes_file_once(decode_counter):
    """
    Decoding dominates segment extraction, so N ranges must cost one decode.
    """
    calls, path = decode_counter

    clips = audio_utils.load_audio_segments(path, [(0, 1), (5, 6), (10, 11), (20, 21)])

    assert len(clips) == 4
    assert len(calls) == 1


def test_load_audio_segments_returns_empty_without_decoding(decode_counter):
    calls, path = decode_counter

    assert audio_utils.load_audio_segments(path, []) == []
    assert calls == []


def test_load_audio_segment_still_works_for_single_range(decode_counter):
    calls, path = decode_counter

    samples, rate = audio_utils.load_audio_segment(path, 0, 1)

    assert rate == 16000
    assert isinstance(samples, np.ndarray)
    assert len(calls) == 1


def test_speaker_assignment_decodes_each_file_once(monkeypatch, decode_counter):
    """
    Reference loading plus per-speaker probing previously decoded the same
    file once per speaker; both phases must now share a single decode.
    """
    from metadata import Speaker, VoiceSampleSegment

    calls, path = decode_counter

    class StubEncoder:
        def embed_utterance(self, wav):
            return np.asarray([1.0, 0.0], dtype=np.float32)

    regular = Speaker(
        name="Host",
        voice_sample_segment=VoiceSampleSegment(file="episode.wav", start=0, end=1),
    )
    monkeypatch.setattr(audio_utils.os.path, "exists", lambda p: True)

    transcript = {
        "segments": [
            {"speaker": "SPEAKER_00", "start": 0, "end": 1},
            {"speaker": "SPEAKER_01", "start": 5, "end": 6},
            {"speaker": "SPEAKER_02", "start": 9, "end": 10},
        ],
        "word_segments": [],
    }

    audio_utils.assign_speakers_with_confidence(
        transcript, [regular], encoder=StubEncoder(), use_seaweed=False, identify_threshold=0.5
    )

    # One decode for the reference sample, one for the batch of speaker probes.
    assert len(calls) == 2


def test_voice_encoder_is_shared_across_calls(monkeypatch):
    """
    A VoiceEncoder reloads model weights, so it must be built at most once.
    """
    from runner.hardware_manager import hardware_manager

    constructed = []

    class FakeEncoder:
        def __init__(self):
            constructed.append(1)

    hardware_manager.clear_cache()
    monkeypatch.setattr(audio_utils, "VoiceEncoder", FakeEncoder)

    first = audio_utils.get_voice_encoder()
    second = audio_utils.get_voice_encoder()

    assert first is second
    assert len(constructed) == 1
    hardware_manager.clear_cache()
