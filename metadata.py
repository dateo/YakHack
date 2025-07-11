from datetime import datetime
from mutagen.mp3 import MP3
from typing import Optional, Dict, List, Any, Tuple
import os
from pydub import AudioSegment
import numpy as np
from typesavtey import Metadata, PodcastEntry, Speaker, VoiceSampleSegment
from opensearch import init_open_search 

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

def load_podcasts(
    index: str = "yakhack-podcasts"
) -> List[PodcastEntry]:
    client, _, _, _ = init_open_search()
    
    print(f"📂 [START] Loading podcasts from OpenSearch index: {index}")

    try:
        resp = client.search(
            index=index,
            size=1000,
            body={
                "query": {"match_all": {}}
            }
        )
        print(f"✅ [OPENSEARCH] Query successful, found {len(resp['hits']['hits'])} podcast entries")
    except Exception as e:
        print(f"❌ [OPENSEARCH] Error querying podcasts index: {e}")
        print(f"⚠️ [OPENSEARCH] This might be because the podcast index doesn't exist yet")
        return []

    podcasts: List[PodcastEntry] = []
    for hit in resp["hits"]["hits"]:
        entry = hit["_source"]
        entry_id = hit["_id"]
        print(f"🔍 [PODCAST] Processing podcast: {entry.get('podcast_name', 'Unknown')} (ID: {entry_id})")
        
        try:
            speakers = []
            for s in entry.get("default_speakers", []):
                print(f"   👤 [SPEAKER] Processing speaker: {s.get('name', 'Unknown')}")
                voice_sample = None
                if s.get("voice_sample_segment"):
                    voice_sample = VoiceSampleSegment(**s["voice_sample_segment"])
                
                speaker = Speaker(
                    name=s["name"],
                    description=s["description"],
                    avatar=s["avatar"],
                    voice_sample_segment=voice_sample
                )
                speakers.append(speaker)
            
            # Note: Removed 'id' parameter as it's not part of PodcastEntry dataclass
            podcast_entry = PodcastEntry(
                podcast_name=entry["podcast_name"],
                description=entry["description"],
                language=entry["language"],
                banner=entry["banner"],
                default_speakers=speakers
            )
            
            # Store the ID separately if needed
            # You could add it as a custom attribute: podcast_entry._id = entry_id
            
            podcasts.append(podcast_entry)
            print(f"✅ [PODCAST] Successfully loaded: {entry['podcast_name']}")
            
        except Exception as e:
            print(f"❌ [PODCAST] Error processing podcast {entry.get('podcast_name', 'Unknown')}: {e}")
            continue
    
    print(f"✅ [END] Loaded {len(podcasts)} podcast entries from OpenSearch.")
    return podcasts

def find_podcast_entry(name: str, podcasts: Optional[List[PodcastEntry]] = None) -> Optional[PodcastEntry]:
    print(f"🔍 [START] Searching for podcast entry matching: '{name}'")
    
    if podcasts is None:
        print("📂 [STEP] Loading podcasts from OpenSearch...")
        podcasts = load_podcasts()
    
    if not podcasts:
        print("⚠️ [WARNING] No podcasts loaded from OpenSearch")
        return None
    
    print(f"🔍 [STEP] Searching through {len(podcasts)} podcast entries...")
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