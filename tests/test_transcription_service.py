from runner.models import HardwareConfig
from runner.transcription_service import _select_transcription_model, transcribeWithSpeakerAssignment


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
