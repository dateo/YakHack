import numpy as np
import json

from runner.contract_validation import validate_speaker_outputs
from runner.speaker_profiles import SpeakerProfileManager


def _transcript(*segments):
    return {"segments": list(segments), "word_segments": []}


def test_ingest_episode_creates_profile_and_episode_export(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)

    result = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}),
        speaker_name_map={"SPEAKER_00": "Host"},
        speaker_embeddings={"SPEAKER_00": [1.0, 0.0]},
    )

    assert len(result["profiles"]) == 1
    assert result["profiles"][0]["created_from_episode"] == "episode-1"
    assert result["episode_speakers"][0]["speaker_id"] == result["profiles"][0]["speaker_id"]
    assert json.loads((tmp_path / "speakers.json").read_text(encoding="utf-8"))[0]["name"] == "Host"
    assert "episode-1" in json.loads((tmp_path / "episode_speakers.json").read_text(encoding="utf-8"))


def test_ingest_episode_marks_borderline_match_for_review(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )

    result = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [0.9, 0.3]},
    )

    assert result["episode_speakers"][0]["assignment_mode"] == "manual"
    assert result["episode_speakers"][0]["provenance"]["review_required"] is True


def test_merge_profiles_updates_episode_assignments(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    first = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    second = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [0.0, 1.0]},
    )

    primary_id = first["profiles"][0]["speaker_id"]
    secondary_id = next(profile["speaker_id"] for profile in second["profiles"] if profile["speaker_id"] != primary_id)

    merged = manager.merge_profiles(primary_id, secondary_id, actor="admin", reason="duplicate speaker")

    assert all(profile["speaker_id"] != secondary_id for profile in merged["profiles"])
    assert merged["episode_speakers"]["episode-2"][0]["speaker_id"] == primary_id
    assert merged["episode_speakers"]["episode-2"][0]["assignment_mode"] == "merged"


def test_record_empty_episode_writes_valid_empty_export(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path))

    result = manager.record_empty_episode(episode_id="episode-empty", actor="system", reason="speaker_assignment_disabled")

    assert result["episode_speakers"] == []
    assert json.loads((tmp_path / "episode_speakers.json").read_text(encoding="utf-8"))["episode-empty"] == []


def test_update_speaker_name_persists_manual_name(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    created = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "SPEAKER_00", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"SPEAKER_00": [1.0, 0.0]},
    )

    speaker_id = created["profiles"][0]["speaker_id"]
    updated = manager.update_speaker_name(speaker_id, name="Jane Doe", actor="admin", reason="correct speaker name")

    assert updated["name"] == "Jane Doe"
    assert updated["source"] == "manual"
    assert json.loads((tmp_path / "speakers.json").read_text(encoding="utf-8"))[0]["name"] == "Jane Doe"


def test_set_assignment_review_rejects_false_positive(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [0.9, 0.3]},
    )

    updated = manager.set_assignment_review(
        "episode-2",
        0,
        accepted=False,
        actor="admin",
        reason="false positive assignment",
    )

    assert updated["assignment_mode"] == "rejected"
    assert updated["review_status"] == "rejected"
    assert updated["confidence"] == 0.0
    assert updated["provenance"]["assignment_accepted"] is False


def test_set_assignment_review_accepts_manual_assignment(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [0.9, 0.3]},
    )

    updated = manager.set_assignment_review(
        "episode-2",
        0,
        accepted=True,
        actor="admin",
        reason="verified assignment",
    )

    assert updated["assignment_mode"] == "manual"
    assert updated["review_status"] == "accepted"
    assert updated["provenance"]["assignment_accepted"] is True


def test_merge_profiles_persists_audit_record(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    first = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    second = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [0.0, 1.0]},
    )

    primary_id = first["profiles"][0]["speaker_id"]
    secondary_id = next(profile["speaker_id"] for profile in second["profiles"] if profile["speaker_id"] != primary_id)
    manager.merge_profiles(primary_id, secondary_id, actor="admin", reason="same speaker")

    audit = manager.load_audit_records()
    assert audit[-1]["action"] == "merge"
    assert audit[-1]["affected_speaker_ids"] == [primary_id, secondary_id]

    lines = (tmp_path / "speaker_audit.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert json.loads(lines[-1])["action"] == "merge"


def test_load_audit_records_includes_legacy_json_history(tmp_path):
    legacy = [
        {
            "action": "manual_update",
            "actor": "admin",
            "timestamp": "2026-01-01T00:00:00Z",
            "reason": "legacy entry",
            "affected_episode_ids": ["episode-0"],
            "affected_speaker_ids": ["speaker-0"],
        }
    ]
    (tmp_path / "speaker_audit.json").write_text(json.dumps(legacy), encoding="utf-8")

    manager = SpeakerProfileManager(data_dir=str(tmp_path))
    manager.record_empty_episode(episode_id="episode-1", actor="system", reason="speaker_assignment_disabled")

    audit = manager.load_audit_records()
    assert audit[0]["reason"] == "legacy entry"
    assert audit[-1]["affected_episode_ids"] == ["episode-1"]


def test_mark_speaker_for_reprocess_targets_all_episodes(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    created = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    speaker_id = created["profiles"][0]["speaker_id"]

    manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )

    entry = manager.mark_speaker_for_reprocess(speaker_id, actor="admin", reason="model upgrade")

    assert entry["action"] == "reprocess"
    assert entry["affected_speaker_ids"] == [speaker_id]
    assert entry["affected_episode_ids"] == ["episode-1", "episode-2"]


def test_export_snapshot_matches_contract(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )

    assert validate_speaker_outputs(manager.export_snapshot()) == []


def test_export_snapshot_valid_when_no_speakers_detected(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path))
    manager.record_empty_episode(episode_id="episode-empty", actor="system", reason="diarization_failed")

    assert validate_speaker_outputs(manager.export_snapshot()) == []


def test_validate_speaker_outputs_reports_missing_required_field():
    document = {
        "speakers": [{"speaker_id": "abc"}],
        "episode_speakers": {},
        "audit": [],
    }

    errors = validate_speaker_outputs(document)

    assert any("embedding" in error for error in errors)


def test_thresholds_read_from_config_yaml(tmp_path, monkeypatch):
    monkeypatch.delenv("SPEAKER_MATCH_THRESHOLD_HIGH", raising=False)
    monkeypatch.delenv("SPEAKER_MATCH_THRESHOLD_REVIEW", raising=False)
    config = tmp_path / "config.yaml"
    config.write_text(
        "speaker_match_threshold_high: 0.91\nspeaker_match_threshold_review: 0.71\n",
        encoding="utf-8",
    )

    manager = SpeakerProfileManager(data_dir=str(tmp_path), config_path=str(config))

    assert manager.high_threshold == 0.91
    assert manager.review_threshold == 0.71


def test_environment_overrides_config_yaml_thresholds(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("speaker_match_threshold_high: 0.91\n", encoding="utf-8")
    monkeypatch.setenv("SPEAKER_MATCH_THRESHOLD_HIGH", "0.99")

    manager = SpeakerProfileManager(data_dir=str(tmp_path), config_path=str(config))

    assert manager.high_threshold == 0.99


def test_match_skips_profiles_with_other_embedding_width(tmp_path):
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0, 0.0]},
    )

    result = manager.ingest_episode(
        episode_id="episode-2",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "B", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"B": [1.0, 0.0]},
    )

    assert len(result["profiles"]) == 2


def test_audit_append_does_not_rewrite_history(tmp_path):
    """
    The audit log is append-only: earlier bytes must stay byte-identical so a
    rename costs one append instead of rewriting the whole history.
    """
    manager = SpeakerProfileManager(data_dir=str(tmp_path), high_threshold=0.95, review_threshold=0.85)
    created = manager.ingest_episode(
        episode_id="episode-1",
        audio_file_path="demo.wav",
        transcript=_transcript({"speaker": "A", "start": 0.0, "end": 5.0}),
        speaker_embeddings={"A": [1.0, 0.0]},
    )
    speaker_id = created["profiles"][0]["speaker_id"]

    audit_file = tmp_path / "speaker_audit.jsonl"
    prefix = audit_file.read_bytes()

    manager.update_speaker_name(speaker_id, name="Jane", actor="admin", reason="rename")

    after = audit_file.read_bytes()
    assert after.startswith(prefix)
    assert len(after) > len(prefix)
    assert len(manager.load_audit_records()) == 2


def test_compute_speaker_embeddings_decodes_audio_once(tmp_path, monkeypatch):
    """Embedding extraction sampled up to 5 clips per speaker, each a decode."""
    import runner.speaker_profiles as sp

    decodes = []

    def fake_load_audio_segments(file_path, ranges):
        decodes.append(len(ranges))
        return [(np.asarray([0.0], dtype=np.float32), 16000) for _ in ranges]

    class StubEncoder:
        def embed_utterance(self, wav):
            return np.asarray([1.0, 0.0], dtype=np.float32)

    monkeypatch.setattr("audio_utils.load_audio_segments", fake_load_audio_segments)

    manager = SpeakerProfileManager(data_dir=str(tmp_path), encoder=StubEncoder())
    transcript = _transcript(
        *[{"speaker": "A", "start": float(i), "end": float(i) + 1} for i in range(4)],
        *[{"speaker": "B", "start": float(i + 10), "end": float(i) + 11} for i in range(4)],
    )

    embeddings = manager._compute_speaker_embeddings("demo.wav", transcript)

    assert set(embeddings) == {"A", "B"}
    # One batched call covering every sampled clip, not one call per clip.
    assert len(decodes) == 1
    assert decodes[0] == 8
