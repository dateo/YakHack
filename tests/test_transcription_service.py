from runner.models import HardwareConfig
from runner.transcription_service import (
    _select_transcription_model,
    get_transcription_progress,
    reset_transcription_progress,
    runTranscribe,
    transcribeWithSpeakerAssignment,
)


class DummyModel:
    def transcribe(self, audio, batch_size, language=None):
        return {"segments": [], "word_segments": []}


def test_select_transcription_model_falls_back_directly_to_cpu_on_cuda_driver_mismatch(monkeypatch):
    hw = HardwareConfig(device="cuda", batch_size=8, compute_type="float16")
    attempted = []

    def fake_load(config, language):
        attempted.append((config.device, config.compute_type, config.batch_size))
        if config.device == "cuda":
            raise RuntimeError("CUDA failed with error CUDA driver version is insufficient for CUDA runtime version")
        return DummyModel()

    monkeypatch.setattr("runner.transcription_service._load_transcription_model", fake_load)

    _, selected = _select_transcription_model(hw, "de")

    assert attempted == [
        ("cuda", "float16", 8),
        ("cpu", "int8", 4),
    ]
    assert selected.device == "cpu"


def test_select_transcription_model_logs_concise_warning_for_cuda_driver_mismatch(monkeypatch):
    hw = HardwareConfig(device="cuda", batch_size=8, compute_type="float16")
    warning_calls = []

    def fake_load(config, language):
        if config.device == "cuda":
            raise RuntimeError("CUDA failed with error CUDA driver version is insufficient for CUDA runtime version")
        return DummyModel()

    monkeypatch.setattr("runner.transcription_service._load_transcription_model", fake_load)
    monkeypatch.setattr("runner.transcription_service.logger.warning", lambda *args, **kwargs: warning_calls.append((args, kwargs)))

    _, selected = _select_transcription_model(hw, "de")

    assert selected.device == "cpu"
    assert warning_calls
    assert "falling back to CPU" in warning_calls[0][0][0]
    assert warning_calls[0][1] == {}


def test_diarization_uses_selected_fallback_device(monkeypatch):
    hw = HardwareConfig(device="cuda", batch_size=8, compute_type="float16")
    used_devices = []

    class DummyWhisperX:
        @staticmethod
        def load_audio(audio_file):
            return [0] * 16000

        @staticmethod
        def assign_word_speakers(diarize_segments, base_transcript):
            return base_transcript

    class DummyDiarizer:
        def __call__(self, audio, min_speakers=2, max_speakers=4):
            return []

    monkeypatch.setattr("runner.transcription_service._load_whisperx", lambda: DummyWhisperX())
    monkeypatch.setattr(
        "runner.transcription_service.transcribe",
        lambda audio_file, hw, language="de", engine="whisper": ("audio", {"segments": [], "word_segments": []}, HardwareConfig(device="cpu")),
    )

    def fake_load_diarization_pipeline(device):
        used_devices.append(device)
        return DummyDiarizer()

    monkeypatch.setattr("runner.transcription_service._load_diarization_pipeline", fake_load_diarization_pipeline)

    result = transcribeWithSpeakerAssignment("demo.wav", hw)

    assert used_devices == ["cpu"]
    assert result == {"segments": [], "word_segments": []}


def test_run_transcribe_exposes_completed_progress(monkeypatch, tmp_path):
    reset_transcription_progress()
    monkeypatch.setattr("runner.transcription_service.audio_to_wav", lambda mp3_file, full_path: str(tmp_path / "demo.wav"))
    monkeypatch.setattr("runner.transcription_service.os.path.exists", lambda path: False)
    monkeypatch.setattr(
        "runner.transcription_service.transcribe",
        lambda audio_file, hw, language="de", engine="whisper": ("audio", {"segments": [], "word_segments": []}, HardwareConfig(device="cpu")),
    )

    result = runTranscribe("demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"))
    progress = get_transcription_progress()

    assert result == {"segments": [], "word_segments": [], "asr_engine": "whisper"}
    assert progress["phase"] == "completed"
    assert progress["percent"] == 100
    assert progress["active"] is False


def test_run_transcribe_reports_cached_result_as_completed(monkeypatch, tmp_path):
    reset_transcription_progress()
    transcript_path = tmp_path / "raw_transcript.json"
    transcript_path.write_text('{"segments": [], "word_segments": []}', encoding="utf-8")

    monkeypatch.setattr("runner.transcription_service.audio_to_wav", lambda mp3_file, full_path: str(tmp_path / "demo.wav"))
    monkeypatch.setattr("runner.transcription_service.os.path.exists", lambda path: True)

    result = runTranscribe("demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"))
    progress = get_transcription_progress()

    assert result == {"segments": [], "word_segments": []}
    assert progress["message"] == "Loaded existing transcript"
    assert progress["percent"] == 100


def test_one_model_for_all_languages_but_each_call_gets_its_language(monkeypatch):
    """
    The transcription model is shared across languages (one ~3 GB copy), so
    the language must reach every transcribe() call: otherwise a German
    episode could be transcribed as English. Alignment models stay per language.
    """
    from runner import transcription_service

    keys, calls = [], []

    class RecordingModel:
        def transcribe(self, audio, batch_size, language=None):
            calls.append(language)
            return {"segments": [], "word_segments": []}

    class FakeHardwareManager:
        def get_or_load(self, key, loader):
            keys.append(key)
            return RecordingModel()

        def release(self, *prefixes, keep=""):
            return []

    class FakeWhisperX:
        @staticmethod
        def load_audio(path):
            return []

        @staticmethod
        def align(segments, *args, **kwargs):
            return {"segments": segments, "word_segments": []}

    monkeypatch.setattr(transcription_service, "hardware_manager", FakeHardwareManager())
    monkeypatch.setattr(transcription_service, "_load_whisperx", lambda: FakeWhisperX)
    monkeypatch.setattr(transcription_service, "_load_alignment_model", lambda language, device: (None, {}))

    config = HardwareConfig(device="cpu", batch_size=4, compute_type="float32")
    transcription_service.transcribe("a.wav", config, "en")
    transcription_service.transcribe("b.wav", config, "de")
    assert calls == ["en", "de"]
    assert len({k for k in keys if k.startswith("whisperx:model:")}) == 1

    keys.clear()
    monkeypatch.undo()
    monkeypatch.setattr(transcription_service, "hardware_manager", FakeHardwareManager())
    monkeypatch.setattr(transcription_service, "_load_whisperx", lambda: None)
    transcription_service._load_alignment_model("en", "cpu")
    transcription_service._load_alignment_model("de", "cpu")
    assert keys == ["whisperx:align:en:cpu", "whisperx:align:de:cpu"]


def test_normalize_language_maps_names_and_regions_to_codes():
    from runner.transcription_service import normalize_language

    assert normalize_language("de") == "de"
    assert normalize_language("Deutsch") == "de"
    assert normalize_language("english") == "en"
    assert normalize_language("en-US") == "en"
    assert normalize_language("en_GB") == "en"
    assert normalize_language(None) == "de"
    assert normalize_language("") == "de"
    assert normalize_language("fr") == "fr"


def test_runtranscribe_passes_podcast_language_to_model(monkeypatch, tmp_path):
    """The podcast's language must reach WhisperX, not just the summaries."""
    from runner import transcription_service

    seen = []

    def fake_load(config, language):
        seen.append(language)
        return DummyModel()

    monkeypatch.setattr(transcription_service, "_load_transcription_model", fake_load)
    monkeypatch.setattr(transcription_service, "audio_to_wav", lambda mp3, path: "demo.wav")
    monkeypatch.setattr(
        transcription_service,
        "_load_whisperx",
        lambda: type("W", (), {"load_audio": staticmethod(lambda path: [0.0])})(),
    )
    monkeypatch.setattr(
        transcription_service,
        "_load_alignment_model",
        lambda language, device: (_ for _ in ()).throw(RuntimeError("no align model")),
    )

    transcription_service.runTranscribe(
        "demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"), language="english",
        engine="whisper",
    )

    assert seen == ["en"]


def test_runtranscribe_defaults_to_german_when_language_omitted(monkeypatch, tmp_path):
    from runner import transcription_service

    seen = []

    def fake_load(config, language):
        seen.append(language)
        return DummyModel()

    monkeypatch.setattr(transcription_service, "_load_transcription_model", fake_load)
    monkeypatch.setattr(transcription_service, "audio_to_wav", lambda mp3, path: "demo.wav")
    monkeypatch.setattr(
        transcription_service,
        "_load_whisperx",
        lambda: type("W", (), {"load_audio": staticmethod(lambda path: [0.0])})(),
    )
    monkeypatch.setattr(
        transcription_service,
        "_load_alignment_model",
        lambda language, device: (_ for _ in ()).throw(RuntimeError("no align model")),
    )

    transcription_service.runTranscribe("demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"))

    assert seen == ["de"]


def test_alignment_failure_for_unsupported_language_keeps_transcript(monkeypatch, tmp_path):
    """An exotic language must degrade to unaligned output, never drop the transcript."""
    from runner import transcription_service

    monkeypatch.setattr(transcription_service, "_load_transcription_model", lambda config, language: DummyModel())
    monkeypatch.setattr(transcription_service, "audio_to_wav", lambda mp3, path: "demo.wav")
    monkeypatch.setattr(
        transcription_service,
        "_load_whisperx",
        lambda: type("W", (), {"load_audio": staticmethod(lambda path: [0.0])})(),
    )
    monkeypatch.setattr(
        transcription_service,
        "_load_alignment_model",
        lambda language, device: (_ for _ in ()).throw(RuntimeError("no align model for xx")),
    )

    result = transcription_service.runTranscribe(
        "demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"), language="xx"
    )

    assert "segments" in result


def test_model_candidates_never_offer_devices_ctranslate2_cannot_use():
    from runner.models import HardwareConfig
    from runner.transcription_service import _model_candidates

    npu = _model_candidates(HardwareConfig(device="npu", batch_size=8, compute_type="float16"))
    assert [(c.device, c.compute_type) for c in npu] == [("cpu", "int8"), ("cpu", "float32")]
    cuda = _model_candidates(HardwareConfig(device="cuda", batch_size=16, compute_type="float16"))
    assert [(c.device, c.compute_type, c.batch_size) for c in cuda] == [
        ("cuda", "float16", 16), ("cuda", "float32", 8), ("cpu", "int8", 4), ("cpu", "float32", 4)]
    cpu = _model_candidates(HardwareConfig(device="cpu", batch_size=4, compute_type="float32"))
    assert [c.compute_type for c in cpu] == ["int8", "float32"]


def test_diarization_pipeline_gets_the_token_the_whisperx_3_8_way(monkeypatch):
    import sys
    import types

    import runner.transcription_service as ts

    seen = {}

    class FakePipeline:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setitem(sys.modules, "whisperx.diarize", types.SimpleNamespace(DiarizationPipeline=FakePipeline))
    monkeypatch.setattr(ts.hardware_manager, "get_or_load", lambda key, loader: loader())
    monkeypatch.setattr(ts, "HUGGING_FACE_TOKEN", "hf_x")
    ts._load_diarization_pipeline("cpu")
    assert seen == {"model_name": ts.DIARIZATION_MODEL, "token": "hf_x", "device": "cpu"}


def test_a_gated_diarization_model_says_what_to_do(monkeypatch):
    import sys
    import types

    import pytest

    import runner.transcription_service as ts

    class Gated:
        def __init__(self, **kwargs):
            raise OSError("403 Client Error: gated repo, you are not in the authorized list")

    monkeypatch.setitem(sys.modules, "whisperx.diarize", types.SimpleNamespace(DiarizationPipeline=Gated))
    monkeypatch.setattr(ts.hardware_manager, "get_or_load", lambda key, loader: loader())
    monkeypatch.setattr(ts, "HUGGING_FACE_TOKEN", "hf_x")
    with pytest.raises(RuntimeError, match="Accept its terms at https://huggingface.co/"):
        ts._load_diarization_pipeline("cpu")
    monkeypatch.setattr(ts, "HUGGING_FACE_TOKEN", None)
    with pytest.raises(RuntimeError, match="HUGGING_FACE_TOKEN is not set"):
        ts._load_diarization_pipeline("cpu")


def test_a_rejected_token_is_told_apart_from_missing_access(monkeypatch):
    import sys
    import types

    import pytest

    import runner.transcription_service as ts

    class Unauthenticated:
        def __init__(self, **kwargs):
            raise OSError("401 Client Error. Cannot access gated repo ... Please log in.")

    monkeypatch.setitem(sys.modules, "whisperx.diarize", types.SimpleNamespace(DiarizationPipeline=Unauthenticated))
    monkeypatch.setattr(ts.hardware_manager, "get_or_load", lambda key, loader: loader())
    monkeypatch.setattr(ts, "HUGGING_FACE_TOKEN", "hf_revoked")
    with pytest.raises(RuntimeError, match="did not accept HUGGING_FACE_TOKEN"):
        ts._load_diarization_pipeline("cpu")


def test_one_transcription_model_serves_every_language(monkeypatch):
    import runner.transcription_service as ts

    loads, cache = [], {}

    class FakeWhisperX:
        @staticmethod
        def load_model(name, device, compute_type):
            loads.append((name, device, compute_type))
            return object()

    def get_or_load(key, loader):
        if key not in cache:
            cache[key] = loader()
        return cache[key]

    monkeypatch.setattr(ts, "_load_whisperx", lambda: FakeWhisperX)
    monkeypatch.setattr(ts.hardware_manager, "get_or_load", get_or_load)
    config = HardwareConfig(device="cpu", batch_size=4, compute_type="int8")
    first = ts._load_transcription_model(config, "de")
    second = ts._load_transcription_model(config, "en")
    assert first is second and loads == [("large-v2", "cpu", "int8")]
