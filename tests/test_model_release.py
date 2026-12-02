"""Speech engines free each other's models instead of piling them up (#59)."""
from runner import transcription_service as ts
from runner.hardware_manager import HardwareManager


def test_release_drops_matching_models_except_the_kept_one(monkeypatch):
    monkeypatch.delenv("ASR_KEEP_MODELS", raising=False)
    manager = HardwareManager()
    for key in ("whisperx:model:large-v2:cpu:int8", "whisperx:align:de:cpu", "whisperx:align:en:cpu", "parakeet:x:int8",
                "embedding:minilm"):
        manager.get_or_load(key, object)
    assert sorted(manager.release("whisperx:align:", keep="whisperx:align:en:cpu")) == ["whisperx:align:de:cpu"]
    assert manager.release("parakeet:", "whisperx:model:") == ["whisperx:model:large-v2:cpu:int8", "parakeet:x:int8"]
    assert sorted(manager._cache) == ["embedding:minilm", "whisperx:align:en:cpu"]


def test_models_can_be_kept_where_memory_is_plentiful(monkeypatch):
    monkeypatch.setenv("ASR_KEEP_MODELS", "on")
    manager = HardwareManager()
    manager.get_or_load("parakeet:x", object)
    assert manager.release("parakeet:") == [] and "parakeet:x" in manager._cache


def test_each_engine_frees_what_it_does_not_use(monkeypatch):
    released = []
    monkeypatch.setattr(ts.hardware_manager, "release", lambda *prefixes, keep="": released.append(prefixes) or [])
    for engine in ("parakeet", "whisper-npu", "whisper"):
        ts._free_other_engines(engine)
    assert released == [("whisperx:model:", "whisperx:align:"), ("parakeet:", "whisperx:model:"), ("parakeet:",)]
    # diarization serves every engine and stays
    assert not any("diarization" in p for prefixes in released for p in prefixes)
