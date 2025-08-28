from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class HardwareConfig:
    device: str
    batch_size: int
    compute_type: str

@dataclass
class EpisodeSummary:
    episode: str

@dataclass
class SpeakerSummary:
    id: str
    name: str
    summary: str

@dataclass
class Categorize:
    genre: str
    topics: List[str]
    public_persons: List[str]

@dataclass
class WordSegment:
    word: str
    start: float
    end: float
    score: float
    speaker: str

@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: List[WordSegment]
    speaker: str

@dataclass
class Content:
    segments: List[Segment]
    word_segments: List[WordSegment]

@dataclass
class Metadata:
    title: str
    display_name: str
    artist: str
    album: str
    date: str
    genre: str
    comment: str
    duration_seconds: float
    bitrate_kbps: int
    sample_rate_hz: int
    channels: int

@dataclass
class VoiceSampleSegment:
    file: str
    start: int
    end: int

@dataclass
class Speaker:
    name: str
    description: str
    avatar: str
    voice_sample_segment: Optional[VoiceSampleSegment] = None

@dataclass
class PodcastEntry:
    podcast_name: str
    description: str
    language: str
    banner: str
    default_speakers: List[Speaker] = field(default_factory=list)

@dataclass
class Result:
    podcast: PodcastEntry
    episodeMetadata: Metadata
    content: Content
    summary: EpisodeSummary
    categorize: Optional[Categorize]
    speakers: List[SpeakerSummary]

