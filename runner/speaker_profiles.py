from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Iterable, List, Optional, Sequence
from uuid import uuid4

import numpy as np
from resemblyzer import VoiceEncoder

from logger import logger


MAX_EMBEDDING_CLIPS_PER_SPEAKER = 5

DEFAULT_HIGH_THRESHOLD = 0.95
DEFAULT_REVIEW_THRESHOLD = 0.85
DEFAULT_IDENTIFY_THRESHOLD = 0.75

ROLE_REGULAR = "regular"
ROLE_GUEST = "guest"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_threshold_config(config_path: Optional[str] = None) -> Dict[str, float]:
    """
    Resolve the speaker matching thresholds.

    Precedence follows AGENT.md section 1: environment variables win over
    runner/config.yaml, which wins over the built-in defaults.
    """
    thresholds = {
        "speaker_match_threshold_high": DEFAULT_HIGH_THRESHOLD,
        "speaker_match_threshold_review": DEFAULT_REVIEW_THRESHOLD,
        "speaker_identify_threshold": DEFAULT_IDENTIFY_THRESHOLD,
    }

    path = Path(config_path) if config_path else Path(__file__).with_name("config.yaml")
    if path.exists():
        try:
            import yaml

            with path.open("r", encoding="utf-8") as handle:
                payload = yaml.safe_load(handle) or {}
            for key in thresholds:
                if key in payload:
                    thresholds[key] = float(payload[key])
        except Exception:
            logger.warning("Failed to read speaker thresholds from %s", path, exc_info=True)

    for key, env_name in (
        ("speaker_match_threshold_high", "SPEAKER_MATCH_THRESHOLD_HIGH"),
        ("speaker_match_threshold_review", "SPEAKER_MATCH_THRESHOLD_REVIEW"),
        ("speaker_identify_threshold", "SPEAKER_IDENTIFY_THRESHOLD"),
    ):
        raw = os.getenv(env_name)
        if raw:
            try:
                thresholds[key] = float(raw)
            except ValueError:
                logger.warning("Ignoring non-numeric %s=%r", env_name, raw)

    return thresholds


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    left_arr = np.asarray(left, dtype=np.float32)
    right_arr = np.asarray(right, dtype=np.float32)
    left_norm = np.linalg.norm(left_arr)
    right_norm = np.linalg.norm(right_arr)
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return float(np.dot(left_arr, right_arr) / (left_norm * right_norm))


@dataclass(slots=True)
class MatchResult:
    speaker_id: str
    confidence: float
    assignment_mode: str
    matched_by: str
    review_required: bool
    created: bool
    role: str = ROLE_REGULAR


class SpeakerProfileManager:
    def __init__(
        self,
        *,
        data_dir: str = "data",
        storage: Any = None,
        high_threshold: Optional[float] = None,
        review_threshold: Optional[float] = None,
        encoder: Optional[VoiceEncoder] = None,
        config_path: Optional[str] = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.storage = storage
        thresholds = load_threshold_config(config_path)
        self.high_threshold = (
            high_threshold if high_threshold is not None else thresholds["speaker_match_threshold_high"]
        )
        self.review_threshold = (
            review_threshold if review_threshold is not None else thresholds["speaker_match_threshold_review"]
        )
        self._encoder = encoder

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.speakers_path = self.data_dir / "speakers.json"
        self.episode_speakers_path = self.data_dir / "episode_speakers.json"
        self.audit_path = self.data_dir / "speaker_audit.jsonl"
        self.legacy_audit_path = self.data_dir / "speaker_audit.json"

    def _get_encoder(self) -> VoiceEncoder:
        if self._encoder is None:
            from audio_utils import get_voice_encoder

            self._encoder = get_voice_encoder()
        return self._encoder

    def load_profiles(self) -> List[Dict[str, Any]]:
        return self._load_json_list(self.speakers_path)

    def load_episode_speakers(self) -> Dict[str, Any]:
        return self._load_json_object(self.episode_speakers_path)

    def load_audit_records(self) -> List[Dict[str, Any]]:
        """
        Read the append-only audit log, including any pre-JSONL history.
        """
        records: List[Dict[str, Any]] = self._load_json_list(self.legacy_audit_path)

        if self.audit_path.exists():
            with self.audit_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed audit line in %s", self.audit_path)
        return records

    def _append_audit(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Append one audit entry.

        The log is written line-by-line so a merge or rename costs a single
        append instead of rewriting the entire history.
        """
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._sync_to_storage(self.audit_path)
        return record

    def ingest_episode(
        self,
        *,
        episode_id: str,
        audio_file_path: str,
        transcript: Dict[str, Any],
        speaker_name_map: Optional[Dict[Any, str]] = None,
        actor: str = "system",
        reason: str = "episode_processing",
        speaker_embeddings: Optional[Dict[str, List[float]]] = None,
        speaker_roles: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        speaker_name_map = speaker_name_map or {}
        speaker_roles = speaker_roles or {}
        profiles = self.load_profiles()
        episode_speakers = self.load_episode_speakers()
        audit_records = self.load_audit_records()

        embeddings = speaker_embeddings or self._compute_speaker_embeddings(audio_file_path, transcript)
        speaker_results: Dict[str, MatchResult] = {}

        for speaker_label, embedding in embeddings.items():
            speaker_results[speaker_label] = self._match_or_create_profile(
                profiles=profiles,
                episode_id=episode_id,
                speaker_label=speaker_label,
                embedding=embedding,
                actor=actor,
                speaker_name=speaker_name_map.get(speaker_label),
                role=speaker_roles.get(speaker_label, ROLE_REGULAR),
            )

        assignments = self._build_episode_assignments(
            episode_id=episode_id,
            transcript=transcript,
            speaker_results=speaker_results,
            speaker_name_map=speaker_name_map,
            actor=actor,
        )
        episode_speakers[episode_id] = assignments

        assigned_speaker_ids = {item["speaker_id"] for item in assignments}
        for profile in profiles:
            episode_list = profile.setdefault("episodes", [])
            if profile["speaker_id"] in assigned_speaker_ids and episode_id not in episode_list:
                episode_list.append(episode_id)
                profile["last_updated"] = utc_now_iso()

        audit_records.append(
            {
                "action": "reprocess" if reason == "reprocess" else "episode_processed",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": [episode_id],
                "affected_speaker_ids": sorted(assigned_speaker_ids),
            }
        )

        self._save_json(self.speakers_path, profiles)
        self._save_json(self.episode_speakers_path, episode_speakers)
        self._append_audit(audit_records[-1])

        return {
            "profiles": profiles,
            "episode_speakers": assignments,
            "audit_records": audit_records,
            "speaker_results": speaker_results,
        }

    def record_empty_episode(self, *, episode_id: str, actor: str = "system", reason: str = "speaker_assignment_disabled") -> Dict[str, Any]:
        episode_speakers = self.load_episode_speakers()
        audit_records = self.load_audit_records()
        episode_speakers[episode_id] = []
        audit_records.append(
            {
                "action": "episode_processed",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": [episode_id],
                "affected_speaker_ids": [],
            }
        )
        self._save_json(self.episode_speakers_path, episode_speakers)
        self._append_audit(audit_records[-1])
        return {"episode_speakers": [], "audit_records": audit_records}

    def merge_profiles(self, primary_id: str, secondary_id: str, *, actor: str, reason: str) -> Dict[str, Any]:
        profiles = self.load_profiles()
        episode_speakers = self.load_episode_speakers()
        audit_records = self.load_audit_records()

        primary = next((profile for profile in profiles if profile["speaker_id"] == primary_id), None)
        secondary = next((profile for profile in profiles if profile["speaker_id"] == secondary_id), None)
        if primary is None or secondary is None:
            raise KeyError(f"Unknown speaker profile merge: {primary_id}, {secondary_id}")

        primary["embedding"] = self._average_embeddings([primary.get("embedding", []), secondary.get("embedding", [])])
        primary["episodes"] = sorted(set(primary.get("episodes", [])) | set(secondary.get("episodes", [])))
        primary["last_updated"] = utc_now_iso()
        primary.setdefault("merge_history", []).append(
            {
                "merged_speaker_id": secondary_id,
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
            }
        )

        affected_episode_ids: List[str] = []
        for episode_id, items in episode_speakers.items():
            updated = False
            for item in items:
                if item.get("speaker_id") == secondary_id:
                    item["speaker_id"] = primary_id
                    item["assignment_mode"] = "merged"
                    item["matched_by"] = "manual_merge"
                    item["provenance"] = {
                        "actor": actor,
                        "timestamp": utc_now_iso(),
                        "reason": reason,
                    }
                    updated = True
            if updated:
                affected_episode_ids.append(episode_id)

        profiles = [profile for profile in profiles if profile["speaker_id"] != secondary_id]
        audit_records.append(
            {
                "action": "merge",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": affected_episode_ids,
                "affected_speaker_ids": [primary_id, secondary_id],
            }
        )

        self._save_json(self.speakers_path, profiles)
        self._save_json(self.episode_speakers_path, episode_speakers)
        self._append_audit(audit_records[-1])
        return {"profiles": profiles, "episode_speakers": episode_speakers, "audit_records": audit_records}

    def update_speaker_name(self, speaker_id: str, *, name: str, actor: str, reason: str) -> Dict[str, Any]:
        profiles = self.load_profiles()
        audit_records = self.load_audit_records()

        profile = next((item for item in profiles if item["speaker_id"] == speaker_id), None)
        if profile is None:
            raise KeyError(f"Unknown speaker profile: {speaker_id}")

        profile["name"] = name
        profile["updated_by"] = actor
        profile["source"] = "manual"
        profile["last_updated"] = utc_now_iso()

        audit_records.append(
            {
                "action": "manual_update",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": list(profile.get("episodes", [])),
                "affected_speaker_ids": [speaker_id],
            }
        )

        self._save_json(self.speakers_path, profiles)
        self._append_audit(audit_records[-1])
        return profile

    def set_assignment_review(
        self,
        episode_id: str,
        assignment_index: int,
        *,
        accepted: bool,
        actor: str,
        reason: str,
    ) -> Dict[str, Any]:
        episode_speakers = self.load_episode_speakers()
        audit_records = self.load_audit_records()

        assignments = episode_speakers.get(episode_id)
        if assignments is None:
            raise KeyError(f"Unknown episode speaker assignments: {episode_id}")
        if assignment_index < 0 or assignment_index >= len(assignments):
            raise IndexError(f"Assignment index out of range: {assignment_index}")

        assignment = assignments[assignment_index]
        provenance = assignment.setdefault("provenance", {})
        provenance["actor"] = actor
        provenance["timestamp"] = utc_now_iso()
        provenance["reason"] = reason
        provenance["review_required"] = False
        provenance["assignment_accepted"] = accepted

        assignment["review_status"] = "accepted" if accepted else "rejected"
        assignment["assignment_mode"] = "manual" if accepted else "rejected"
        if not accepted:
            assignment["confidence"] = 0.0
            assignment["matched_by"] = "manual_rejection"
            assignment["source"] = "human_review"
        else:
            assignment["matched_by"] = assignment.get("matched_by") or "manual_review"
            assignment["source"] = assignment.get("source") or "human_review"

        audit_records.append(
            {
                "action": "manual_update",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": [episode_id],
                "affected_speaker_ids": [assignment["speaker_id"]],
            }
        )

        self._save_json(self.episode_speakers_path, episode_speakers)
        self._append_audit(audit_records[-1])
        return assignment

    def mark_episode_for_reprocess(self, episode_id: str, *, actor: str, reason: str, speaker_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        return self._append_audit(
            {
                "action": "reprocess",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": [episode_id],
                "affected_speaker_ids": speaker_ids or [],
            }
        )

    def mark_speaker_for_reprocess(self, speaker_id: str, *, actor: str, reason: str) -> Dict[str, Any]:
        """
        Queue every episode a speaker appears in for reprocessing.

        Covers the "all episodes for a speaker" reprocess target in AGENT.md
        section 5, alongside the single-episode variant above.
        """
        profiles = self.load_profiles()
        profile = next((item for item in profiles if item["speaker_id"] == speaker_id), None)
        if profile is None:
            raise KeyError(f"Unknown speaker profile: {speaker_id}")

        episode_ids = sorted(set(profile.get("episodes", [])))
        return self._append_audit(
            {
                "action": "reprocess",
                "actor": actor,
                "timestamp": utc_now_iso(),
                "reason": reason,
                "affected_episode_ids": episode_ids,
                "affected_speaker_ids": [speaker_id],
            }
        )

    def export_snapshot(self) -> Dict[str, Any]:
        """
        Return the full speaker output document described by
        shared/contracts/speaker_outputs_schema.json.
        """
        return {
            "speakers": self.load_profiles(),
            "episode_speakers": self.load_episode_speakers(),
            "audit": self.load_audit_records(),
        }

    def _compute_speaker_embeddings(self, audio_file_path: str, transcript: Dict[str, Any]) -> Dict[str, List[float]]:
        from audio_utils import load_audio_segments

        segments_by_speaker: Dict[str, List[Dict[str, Any]]] = {}
        for segment in transcript.get("segments", []):
            speaker = str(segment.get("speaker") or "").strip()
            if not speaker:
                continue
            segments_by_speaker.setdefault(speaker, []).append(segment)

        # Collect every clip up front so the audio file is decoded once rather
        # than once per sampled segment.
        speaker_labels: List[str] = []
        ranges: List[tuple[int, int]] = []
        for speaker, segments in segments_by_speaker.items():
            for segment in segments[:MAX_EMBEDDING_CLIPS_PER_SPEAKER]:
                start = int(max(0, float(segment.get("start", 0.0))))
                end = int(max(start + 1, float(segment.get("end", start + 1))))
                speaker_labels.append(speaker)
                ranges.append((start, end))

        if not ranges:
            return {}

        try:
            clips = load_audio_segments(audio_file_path, ranges)
        except Exception:
            logger.warning("Speaker embedding extraction failed for %s", audio_file_path, exc_info=True)
            return {}

        encoder = self._get_encoder()
        clips_by_speaker: Dict[str, List[np.ndarray]] = {}
        for speaker, (start, end), (wav, _sr) in zip(speaker_labels, ranges, clips):
            try:
                clips_by_speaker.setdefault(speaker, []).append(encoder.embed_utterance(wav))
            except Exception:
                logger.warning("Speaker embedding extraction failed for %s [%s-%s]", speaker, start, end, exc_info=True)

        embeddings: Dict[str, List[float]] = {}
        for speaker, clip_embeddings in clips_by_speaker.items():
            if clip_embeddings:
                averaged = np.mean(np.asarray(clip_embeddings, dtype=np.float32), axis=0)
                embeddings[speaker] = averaged.astype(float).tolist()
        return embeddings

    def _match_or_create_profile(
        self,
        *,
        profiles: List[Dict[str, Any]],
        episode_id: str,
        speaker_label: str,
        embedding: List[float],
        actor: str,
        speaker_name: Optional[str],
        role: str = ROLE_REGULAR,
    ) -> MatchResult:
        best_profile, best_score = self._best_matching_profile(profiles, embedding)

        if best_profile is not None and best_score >= self.high_threshold:
            best_profile["confidence"] = best_score
            best_profile["matched_by"] = "embedding_similarity"
            best_profile["source"] = best_profile.get("source") or "auto"
            best_profile["updated_by"] = actor
            best_profile["last_updated"] = utc_now_iso()
            if speaker_name and not best_profile.get("name"):
                best_profile["name"] = speaker_name
            # A profile identified as a regular keeps that role; a guest
            # profile is promoted once the speaker is recognised as a regular.
            existing_role = best_profile.get("role", ROLE_REGULAR)
            resolved_role = ROLE_REGULAR if ROLE_REGULAR in (existing_role, role) else ROLE_GUEST
            best_profile["role"] = resolved_role
            return MatchResult(
                speaker_id=best_profile["speaker_id"],
                confidence=best_score,
                assignment_mode="auto",
                matched_by="embedding_similarity",
                review_required=False,
                created=False,
                role=resolved_role,
            )

        review_required = best_profile is not None and best_score >= self.review_threshold
        new_profile = {
            "speaker_id": str(uuid4()),
            "embedding": embedding,
            "episodes": [episode_id],
            "last_updated": utc_now_iso(),
            "confidence": best_score if best_profile is not None else 0.0,
            "created_from_episode": episode_id,
            "name": speaker_name or "",
            "source": "auto",
            "matched_by": "embedding_similarity" if best_profile is not None else "new_profile",
            "updated_by": actor,
            "merge_history": [],
            "review_required": review_required,
            "source_speaker_label": speaker_label,
            "role": role,
        }
        profiles.append(new_profile)
        return MatchResult(
            speaker_id=new_profile["speaker_id"],
            confidence=new_profile["confidence"],
            assignment_mode="manual" if review_required else "auto",
            matched_by=new_profile["matched_by"],
            review_required=review_required,
            created=True,
            role=role,
        )

    def _best_matching_profile(
        self,
        profiles: List[Dict[str, Any]],
        embedding: Sequence[float],
    ) -> tuple[Optional[Dict[str, Any]], float]:
        """
        Return the profile most similar to embedding and its cosine score.

        Scores every candidate in a single matrix product; the per-profile
        Python loop dominated matching once the profile store grew.
        """
        query = np.asarray(embedding, dtype=np.float32)
        query_norm = np.linalg.norm(query)
        if query_norm == 0.0:
            return None, 0.0

        # Profiles written by an older encoder can carry a different embedding
        # width; skip those rather than failing the whole match.
        candidates = [
            profile
            for profile in profiles
            if profile.get("embedding") and len(profile["embedding"]) == query.shape[0]
        ]
        if not candidates:
            return None, 0.0

        matrix = np.asarray([profile["embedding"] for profile in candidates], dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1)
        valid = norms > 0.0
        if not valid.any():
            return None, 0.0

        scores = np.zeros(len(candidates), dtype=np.float32)
        scores[valid] = (matrix[valid] @ query) / (norms[valid] * query_norm)

        best_index = int(np.argmax(scores))
        best_score = float(scores[best_index])
        if best_score <= 0.0:
            return None, 0.0
        return candidates[best_index], best_score

    def _build_episode_assignments(
        self,
        *,
        episode_id: str,
        transcript: Dict[str, Any],
        speaker_results: Dict[str, MatchResult],
        speaker_name_map: Dict[Any, str],
        actor: str,
    ) -> List[Dict[str, Any]]:
        assignments: List[Dict[str, Any]] = []
        timestamp = utc_now_iso()
        for segment in transcript.get("segments", []):
            speaker_label = str(segment.get("speaker") or "").strip()
            result = speaker_results.get(speaker_label)
            if result is None:
                continue
            assignment = {
                "speaker_id": result.speaker_id,
                "start": float(segment.get("start", 0.0)),
                "end": float(segment.get("end", 0.0)),
                "assignment_mode": result.assignment_mode,
                "review_status": "pending" if result.review_required else "accepted",
                "confidence": result.confidence,
                "source": "ASR",
                "matched_by": result.matched_by,
                "role": result.role,
                "provenance": {
                    "actor": actor,
                    "timestamp": timestamp,
                    "review_required": result.review_required,
                    "assignment_accepted": not result.review_required,
                    "episode_id": episode_id,
                    "source_speaker_label": speaker_label,
                    "speaker_name": speaker_name_map.get(speaker_label, ""),
                },
            }
            assignments.append(assignment)

            segment["speaker_id"] = result.speaker_id
            if speaker_name_map.get(speaker_label):
                segment["speaker_name"] = speaker_name_map[speaker_label]
            segment["speaker_role"] = result.role
            segment["speaker_profile_confidence"] = result.confidence
            segment["speaker_assignment_mode"] = result.assignment_mode
            segment["speaker_review_required"] = result.review_required
        return assignments

    def _average_embeddings(self, embeddings: Iterable[Sequence[float]]) -> List[float]:
        valid = [np.asarray(embedding, dtype=np.float32) for embedding in embeddings if embedding]
        if not valid:
            return []
        return np.mean(np.asarray(valid, dtype=np.float32), axis=0).astype(float).tolist()

    def _load_json_list(self, path: Path) -> List[Dict[str, Any]]:
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _load_json_object(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _save_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            json.dump(payload, handle, indent=2)
            temp_path = Path(handle.name)
        temp_path.replace(path)
        self._sync_to_storage(path)

    def _sync_to_storage(self, path: Path) -> None:
        if self.storage is None:
            return

        remote_path = f"data/{path.name}"
        try:
            self.storage.save_file(remote_path, path.read_bytes(), content_type="application/json")
        except Exception:
            logger.warning("Failed to sync %s to SeaweedFS", remote_path, exc_info=True)
