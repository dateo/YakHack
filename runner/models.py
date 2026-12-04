from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def dataclass_to_dict(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, list):
        return [dataclass_to_dict(item) for item in value]
    if isinstance(value, dict):
        return {key: dataclass_to_dict(item) for key, item in value.items()}
    return value


@dataclass(slots=True)
class HardwareConfig:
    device: str = "cpu"
    batch_size: int = 4
    compute_type: str = "float32"
    gpu_memory_gb: Optional[float] = None
    accelerator_kind: str = "cpu"
    accelerator_backend: str = "cpu"
    accelerator_name: str = "CPU"
    cpu_cores: int = 1
    ram_gb: float = 0.0
    detected_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class VoiceSampleSegment:
    file: str = ""
    start: int = 0
    end: int = 0


@dataclass(slots=True)
class Speaker:
    name: str
    description: str = ""
    avatar: str = ""
    voice_sample_segment: Optional[VoiceSampleSegment] = None


@dataclass(slots=True)
class PodcastEntry:
    podcast_name: str
    description: str = ""
    language: str = "de"
    banner: str = ""
    default_speakers: List[Speaker] = field(default_factory=list)
    asr_engine: str = "auto"  # "auto" (by language), "whisper" or "parakeet": runner/asr_engines.py
    separate_speakers: bool = True  # False: single-speaker show, skip diarization (saves time)


def podcast_entry_from_dict(source: Dict[str, Any]) -> "PodcastEntry":
    """
    Build a PodcastEntry from a yakhack-podcasts document.

    Unknown keys (such as the document's own id) are ignored; a speaker without
    a name is skipped, and a malformed voice sample is dropped rather than failing
    the whole podcast.
    """
    name = str(source.get("podcast_name") or "").strip()
    if not name:
        raise ValueError("podcast document has no podcast_name")
    speakers: List[Speaker] = []
    for raw in source.get("default_speakers") or []:
        if not isinstance(raw, dict) or not str(raw.get("name") or "").strip():
            continue
        sample = raw.get("voice_sample_segment")
        segment = None
        if isinstance(sample, dict) and sample.get("file"):
            try:
                segment = VoiceSampleSegment(
                    file=str(sample.get("file")),
                    start=int(float(sample.get("start") or 0)),
                    end=int(float(sample.get("end") or 0)),
                )
            except (TypeError, ValueError):
                segment = None
        speakers.append(
            Speaker(
                name=str(raw["name"]).strip(),
                description=str(raw.get("description") or ""),
                avatar=str(raw.get("avatar") or ""),
                voice_sample_segment=segment,
            )
        )
    return PodcastEntry(
        podcast_name=name,
        description=str(source.get("description") or ""),
        language=str(source.get("language") or "de"),
        banner=str(source.get("banner") or ""),
        default_speakers=speakers,
        asr_engine=_asr_engine_setting(source.get("asr_engine")),
        separate_speakers=source.get("separate_speakers") is not False,
    )


def _asr_engine_setting(value: Any) -> str:
    """A stored engine setting; an unknown one (edited by hand) falls back to "auto" instead of breaking the podcast."""
    from runner.asr_engines import EngineSettingError, validate_setting

    try:
        return validate_setting(value)
    except EngineSettingError:
        return "auto"


@dataclass(slots=True)
class Metadata:
    title: str = ""
    artist: str = ""
    album: str = ""
    date: str = ""
    genre: str = ""
    comment: str = ""
    duration_seconds: float = 0.0
    bitrate_kbps: int = 0
    sample_rate_hz: int = 0
    channels: int = 0
    display_name: str = ""
    file_path: str = ""


@dataclass(slots=True)
class WordSegment:
    word: str
    start: float = 0.0
    end: float = 0.0
    score: float = 0.0
    speaker: str = ""
    speaker_name: str = ""
    speaker_id: str = ""


@dataclass(slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str = ""
    speaker: str = ""
    words: List[WordSegment] = field(default_factory=list)
    merged_from: int = 1
    text_original: str = ""
    text_current: str = ""
    updated: bool = False
    updated_by: str = ""
    updated_at: str = ""
    speaker_name: str = ""
    speaker_id: str = ""
    embedding: Optional[List[float]] = None
    embedding_updated_at: str = ""
    segment_id: str = ""

    def __post_init__(self) -> None:
        if not self.text_original:
            self.text_original = self.text
        if not self.text_current:
            self.text_current = self.text or self.text_original
        if not self.text:
            self.text = self.text_current

    def active_text(self) -> str:
        return self.text_current or self.text or self.text_original


@dataclass(slots=True)
class Content:
    segments: List[TranscriptSegment] = field(default_factory=list)
    word_segments: List[WordSegment] = field(default_factory=list)


@dataclass(slots=True)
class Categorize:
    genre: str = "unknown"
    topics: List[str] = field(default_factory=list)
    public_persons: List[str] = field(default_factory=list)


@dataclass(slots=True)
class EpisodeSummary:
    episode: str = ""
    statements: List[Dict[str, Any]] = field(default_factory=list)  # with evidence and checks (#51)


@dataclass(slots=True)
class SpeakerSummary:
    id: str = ""
    name: str = ""
    summary: str = ""
    role: str = "regular"
    # how the name came about (accuracy plan, slice 3): main.speaker_identities
    identification: Optional[Dict[str, Any]] = None


@dataclass(slots=True)
class Result:
    podcast: PodcastEntry
    episodeMetadata: Metadata
    content: Content
    summary: EpisodeSummary = field(default_factory=EpisodeSummary)
    categorize: Categorize = field(default_factory=Categorize)
    speakers: List[SpeakerSummary] = field(default_factory=list)
    episode_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return dataclass_to_dict(self)


@dataclass(slots=True)
class Episode:
    episode_id: str
    podcast: PodcastEntry
    metadata: Metadata
    content: Content
    summary: EpisodeSummary = field(default_factory=EpisodeSummary)
    categorize: Categorize = field(default_factory=Categorize)
    speakers: List[SpeakerSummary] = field(default_factory=list)
    status: str = "uploaded"
    updated_at: str = field(default_factory=utc_now_iso)

    def to_result(self) -> Result:
        return Result(
            podcast=self.podcast,
            episodeMetadata=self.metadata,
            content=self.content,
            summary=self.summary,
            categorize=self.categorize,
            speakers=self.speakers,
            episode_id=self.episode_id,
        )

    def to_ui_document(self) -> Dict[str, Any]:
        return {
            "episode": {
                "episode_id": self.episode_id,
                "status": self.status,
                "updated_at": self.updated_at,
                "podcast": dataclass_to_dict(self.podcast),
                "metadata": dataclass_to_dict(self.metadata),
                "categorize": dataclass_to_dict(self.categorize),
                "speakers": dataclass_to_dict(self.speakers),
            },
            "segment": [dataclass_to_dict(segment) for segment in self.content.segments],
            "summary": dataclass_to_dict(self.summary),
        }


@dataclass(slots=True)
class NotificationChannel:
    kind: str
    target: str
    enabled: bool = True
    retries: int = 3


@dataclass(slots=True)
class NotificationEvent:
    event: str
    payload: Dict[str, Any]
    created_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class NotificationConfig:
    mapping: Dict[str, List[NotificationChannel]] = field(default_factory=dict)
