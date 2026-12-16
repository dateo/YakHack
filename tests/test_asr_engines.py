import sys
import types
from types import SimpleNamespace

import pytest

from runner.asr_engines import EngineSettingError, parakeet_result, resolve_engine, validate_setting
from runner.models import HardwareConfig


def seg(start, end, tokens, timestamps, text=None):
    return SimpleNamespace(start=start, end=end, tokens=tokens, timestamps=timestamps, text=text or "".join(tokens).strip())


# --- which engine ---------------------------------------------------------


@pytest.mark.parametrize(
    "setting, language, expected",
    [
        (None, "de", "whisper"),
        ("auto", "de", "whisper"),
        ("auto", "en", "parakeet"),
        ("whisper", "en", "whisper"),
        ("parakeet", "de", "parakeet"),
        ("  Parakeet ", "de", "parakeet"),
        ("auto", "fr", "whisper"),
    ],
)
def test_resolve_engine_by_setting_and_language(setting, language, expected):
    assert resolve_engine(setting, language, env={}) == expected


def test_parakeet_languages_are_configurable():
    env = {"ASR_PARAKEET_LANGUAGES": "en, fr"}
    assert resolve_engine("auto", "fr", env=env) == "parakeet"
    assert resolve_engine("auto", "de", env=env) == "whisper"


def test_asr_engine_env_overrides_every_podcast():
    assert resolve_engine("whisper", "en", env={"ASR_ENGINE": "parakeet"}) == "parakeet"
    assert resolve_engine("auto", "en", env={"ASR_ENGINE": "whisper"}) == "whisper"


def test_unknown_setting_is_rejected():
    with pytest.raises(EngineSettingError):
        validate_setting("kaldi")
    assert validate_setting("") == "auto"


# --- Parakeet output in the WhisperX shape --------------------------------


def test_tokens_become_words_with_absolute_times():
    result = parakeet_result([seg(10.0, 12.0, [" Hel", "lo", " world", "."], [0.0, 0.2, 0.6, 1.1])], "en")
    words = result["segments"][0]["words"]
    assert [w["word"] for w in words] == ["Hello", "world."]
    assert words[0] == {"word": "Hello", "start": 10.0, "end": 10.6, "score": None}  # no confidence from Parakeet (#50)
    assert words[1]["start"] == 10.6 and words[1]["end"] == 12.0  # last word ends with the segment
    assert result["language"] == "en"
    assert result["word_segments"] == words


def test_segments_are_split_into_sentences_for_speaker_assignment():
    tokens = [" Yes", ".", " Are", " you", " sure", "?", " Fine"]
    times = [0.0, 0.3, 1.0, 1.2, 1.4, 1.7, 2.5]
    result = parakeet_result([seg(0.0, 3.0, tokens, times)], "en")
    assert [s["text"] for s in result["segments"]] == ["Yes.", "Are you sure?", "Fine"]
    assert [(s["start"], s["end"]) for s in result["segments"]] == [(0.0, 1.0), (1.0, 2.5), (2.5, 3.0)]


def test_segment_without_tokens_keeps_its_text():
    result = parakeet_result([seg(1.0, 2.0, [], [], text=" Hm ")], "en")
    assert result["segments"] == [{"start": 1.0, "end": 2.0, "text": "Hm", "words": []}]


def test_sentencepiece_marker_starts_a_word():
    result = parakeet_result([seg(0.0, 1.0, ["▁Gu", "ten", "▁Tag"], [0.0, 0.1, 0.5])], "de")
    assert [w["word"] for w in result["segments"][0]["words"]] == ["Guten", "Tag"]


# --- the Parakeet path in the transcription service -----------------------


class FakeHardwareManager:
    def __init__(self):
        self.keys = []

    def get_or_load(self, key, loader):
        self.keys.append(key)
        return loader()

    def release(self, *prefixes, keep=""):
        self.released = getattr(self, "released", []) + list(prefixes)
        return []


def test_runtranscribe_uses_parakeet_for_english(monkeypatch, tmp_path):
    from runner import transcription_service

    loaded = {}

    class FakeEngine:
        def recognize(self, audio):
            loaded["audio"] = audio
            return [seg(0.0, 1.0, [" Hi", " there", "."], [0.0, 0.3, 0.6])]

    class FakeModel:
        def with_vad(self, vad):
            loaded["vad"] = vad
            return self

        def with_timestamps(self):
            return FakeEngine()

    fake_onnx_asr = types.ModuleType("onnx_asr")
    fake_onnx_asr.load_model = lambda name, quantization=None, providers=None: loaded.update(
        model=name, quantization=quantization, providers=providers
    ) or FakeModel()
    fake_onnx_asr.load_vad = lambda name, providers=None: f"vad:{name}"
    monkeypatch.setitem(sys.modules, "onnx_asr", fake_onnx_asr)
    manager = FakeHardwareManager()
    monkeypatch.setattr(transcription_service, "hardware_manager", manager)
    monkeypatch.setattr(transcription_service, "audio_to_wav", lambda mp3, path: "demo.wav")
    monkeypatch.setattr(
        transcription_service,
        "_load_whisperx",
        lambda: type("W", (), {"load_audio": staticmethod(lambda path: [0.0])})(),
    )
    monkeypatch.setattr(
        transcription_service,
        "_load_transcription_model",
        lambda config, language: pytest.fail("Whisper must not load for an English podcast on auto"),
    )
    monkeypatch.delenv("ASR_ENGINE", raising=False)
    monkeypatch.delenv("ASR_PARAKEET_LANGUAGES", raising=False)
    monkeypatch.delenv("PARAKEET_QUANTIZATION", raising=False)

    result = transcription_service.runTranscribe(
        "demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"), language="en", engine="auto"
    )

    assert result["asr_engine"] == "parakeet"
    assert [s["text"] for s in result["segments"]] == ["Hi there."]
    assert loaded["model"] == result["asr_model"] == "istupakov/parakeet-tdt-0.6b-v3-onnx"
    assert loaded["quantization"] == "int8"
    assert loaded["providers"] == ["CPUExecutionProvider"]
    assert loaded["vad"] == "vad:silero"
    assert manager.keys == ["parakeet:istupakov/parakeet-tdt-0.6b-v3-onnx:int8"]


def test_parakeet_runs_on_cpu_so_diarization_does_too(monkeypatch):
    from runner import transcription_service

    monkeypatch.setattr(
        transcription_service, "_load_parakeet", lambda: (SimpleNamespace(recognize=lambda audio: []), "int8")
    )
    monkeypatch.setattr(
        transcription_service,
        "_load_whisperx",
        lambda: type("W", (), {"load_audio": staticmethod(lambda path: [0.0])})(),
    )

    _, result, config = transcription_service.transcribe("demo.wav", HardwareConfig(device="cuda"), "en", "parakeet")

    assert config.device == "cpu"
    assert result["segments"] == []
