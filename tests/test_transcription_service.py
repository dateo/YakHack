from runner.models import HardwareConfig
from runner.transcription_service import (
    _select_transcription_model,
    get_transcription_progress,
    reset_transcription_progress,
    runTranscribe,
    transcribeWithSpeakerAssignment,
)


class DummyModel:
    def transcribe(self, audio, batch_size):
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
        ("cpu", "float32", 4),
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
        lambda audio_file, hw: ("audio", {"segments": [], "word_segments": []}, HardwareConfig(device="cpu")),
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
        lambda audio_file, hw: ("audio", {"segments": [], "word_segments": []}, HardwareConfig(device="cpu")),
    )

    result = runTranscribe("demo.mp3", False, str(tmp_path), HardwareConfig(device="cpu"))
    progress = get_transcription_progress()

    assert result == {"segments": [], "word_segments": []}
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


def test_model_cache_keys_stay_language_scoped(monkeypatch):
    """
    Transcription and alignment models must never be shared across languages.

    Collapsing these cache keys would silently serve a German model for an
    English episode, so the language segment is asserted explicitly.
    """
    from runner import transcription_service

    keys = []

    class FakeHardwareManager:
        def get_or_load(self, key, loader):
            keys.append(key)
            return DummyModel()

    monkeypatch.setattr(transcription_service, "hardware_manager", FakeHardwareManager())
    monkeypatch.setattr(transcription_service, "_load_whisperx", lambda: None)

    config = HardwareConfig(device="cpu", batch_size=4, compute_type="float32")
    transcription_service._load_transcription_model(config, "en")
    transcription_service._load_transcription_model(config, "de")
    transcription_service._load_alignment_model("en", "cpu")
    transcription_service._load_alignment_model("de", "cpu")

    assert len(set(keys)) == 4
    assert all(":en:" in key or ":de:" in key for key in keys)
