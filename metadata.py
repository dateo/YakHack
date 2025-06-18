from datetime import datetime
from mutagen.mp3 import MP3
import json
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Tuple, Union
import os
from pydub import AudioSegment
import numpy as np

@dataclass
class Metadata:
    title: str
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
    voice_sample_segment: Optional[VoiceSampleSegment] = None

@dataclass
class PodcastEntry:
    podcast_name: str
    description: str
    language: str
    default_speakers: List[Speaker] = field(default_factory=list)

def extract_metadata(mp3_path: str) -> Metadata:
    print(f"🔍 [START] Extracting metadata from: {mp3_path}")

    print("🔄 [STEP] Loading MP3 file...")
    audio = MP3(mp3_path)
    print("✅ [STEP] MP3 file loaded.")
    tags: Dict[str, Any] = audio.tags if audio.tags else {}
    print(f"🔖 [STEP] Found {len(tags)} tags in MP3 file.")

    def get_tag(tag: str, default: str = "") -> str:
        value = tags.get(tag)
        if value:
            tag_value = str(value.text[0]) if hasattr(value, "text") else str(value)
            print(f"   - [TAG] {tag}: {tag_value}")
            return tag_value
        print(f"   - [TAG] {tag}: (default: '{default}')")
        return default

    raw_date: str = get_tag("TDRC")
    exact_date: str = ""
    if raw_date:
        print(f"📅 [STEP] Parsing date tag: {raw_date}")
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m", "%Y"):
            try:
                dt = datetime.strptime(raw_date, fmt)
                if fmt == "%Y":
                    exact_date = dt.strftime("%Y")
                elif fmt == "%Y-%m":
                    exact_date = dt.strftime("%Y-%m")
                else:
                    exact_date = dt.strftime("%Y-%m-%d")
                print(f"✅ [STEP] Date parsed as: {exact_date}")
                break
            except ValueError:
                continue
        if not exact_date:
            print(f"⚠️ [WARNING] Could not parse date format, using raw: {raw_date}")
            exact_date = raw_date

    print("🔗 [STEP] Collecting audio technical metadata...")
    metadata = Metadata(
        title=get_tag("TIT2"),
        artist=get_tag("TPE1"),
        album=get_tag("TALB"),
        date=exact_date,
        genre=get_tag("TCON"),
        comment=get_tag("COMM::'eng'"),
        duration_seconds=round(audio.info.length, 2),
        bitrate_kbps=int(audio.info.bitrate / 1000),
        sample_rate_hz=audio.info.sample_rate,
        channels=audio.info.channels,
    )
    print("✅ [STEP] Basic metadata collected.")

    print(f"✅ [END] Metadata extraction complete. Keys: {list(metadata.__dataclass_fields__.keys())}")
    return metadata

def load_podcasts(json_path: str = "podcast/podcast.json") -> List[PodcastEntry]:
    print(f"📂 [START] Loading podcasts from: {json_path}")
    with open(json_path, "r", encoding="utf-8") as f:
        podcasts_raw: List[Dict[str, Any]] = json.load(f)
    podcasts: List[PodcastEntry] = []
    for entry in podcasts_raw:
        speakers = [
            Speaker(
                name=s["name"],
                description=s["description"],
                voice_sample_segment=VoiceSampleSegment(**s["voice_sample_segment"]) if s.get("voice_sample_segment") else None
            )
            for s in entry.get("default_speakers", [])
        ]
        podcasts.append(
            PodcastEntry(
                podcast_name=entry["podcast_name"],
                description=entry["description"],
                language=entry["language"],
                default_speakers=speakers
            )
        )
    print(f"✅ [END] Loaded {len(podcasts)} podcast entries.")
    return podcasts

def find_podcast_entry(name: str, podcasts: Optional[List[PodcastEntry]] = None) -> Optional[PodcastEntry]:
    print(f"🔍 [START] Searching for podcast entry matching: '{name}'")
    if podcasts is None:
        podcasts = load_podcasts()
    for entry in podcasts:
        print(f"   - [CHECK] Comparing with: '{entry.podcast_name}'")
        if entry.podcast_name.lower() in name.lower():
            print(f"✅ [FOUND] Match found: {entry.podcast_name}")
            return entry
    print("⚠️ [END] No matching podcast entry found.")
    return None

def load_audio_segment(file_path: str, start_sec: int, end_sec: int) -> Tuple[np.ndarray, int]:
    print(f"Trying to load: {file_path}")
    if not file_path:
        raise ValueError("File path is None or empty!")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")
    audio = AudioSegment.from_file(file_path)
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate
