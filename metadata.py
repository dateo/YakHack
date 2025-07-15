from datetime import datetime
from mutagen.mp3 import MP3
from typing import Optional, Dict, List, Any, Tuple
import os
from pydub import AudioSegment
import numpy as np
from typesavtey import Metadata, PodcastEntry, Speaker, VoiceSampleSegment
from opensearch import init_open_search 
import time
from urllib.parse import unquote

def extract_podcast_name_from_path(mp3_path: str) -> str:
    """
    Extract podcast name from file path structure: <PODCAST_NAME_URL_ENCODED>/<episode_name>
    
    Args:
        mp3_path: Path to MP3 file
        
    Returns:
        Decoded podcast name or filename as fallback
    """
    try:
        path_parts = mp3_path.replace('\\', '/').split('/')
        
        if len(path_parts) >= 2:
            podcast_dir = path_parts[-2]
            
            decoded_name = unquote(podcast_dir)
            
            print(f"   📁 [PATH] Extracted podcast name from path: '{podcast_dir}' → '{decoded_name}'")
            return decoded_name
        else:
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            print(f"   📁 [PATH] No directory structure, using filename: '{filename}'")
            return filename
            
    except Exception as e:
        print(f"   ⚠️ [PATH] Error extracting podcast name from path: {e}")
        filename = os.path.splitext(os.path.basename(mp3_path))[0]
        print(f"   📁 [PATH] Fallback to filename: '{filename}'")
        return filename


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

    current_date = datetime.now().strftime("%Y-%m-%d")
    
    raw_date: str = get_tag("TDRC")
    exact_date: str = current_date
    
    if raw_date and raw_date.strip():
        print(f"📅 [STEP] Parsing date tag: {raw_date}")
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m", "%Y"):
            try:
                dt = datetime.strptime(raw_date.strip(), fmt)
                if fmt == "%Y":
                    exact_date = dt.strftime("%Y-01-01") 
                elif fmt == "%Y-%m":
                    exact_date = dt.strftime("%Y-%m-01") 
                else:
                    exact_date = dt.strftime("%Y-%m-%d")
                print(f"✅ [STEP] Date parsed as: {exact_date}")
                break
            except ValueError:
                continue
        
        if exact_date == current_date: 
            print(f"⚠️ [WARNING] Could not parse date format '{raw_date}', using current date: {current_date}")
    else:
        print(f"⚠️ [WARNING] No date tag found, using current date: {current_date}")

    podcast_name_from_path = extract_podcast_name_from_path(mp3_path)
    
    album_tag = get_tag("TALB")
    if album_tag:
        album = album_tag
        print(f"✅ [ALBUM] Using album tag: '{album}'")
    else:
        album = podcast_name_from_path
        print(f"🔧 [ALBUM] No album tag, using podcast name from path: '{album}'")

    print("🔗 [STEP] Collecting audio technical metadata...")
    metadata = Metadata(
        title=get_tag("TIT2") or os.path.splitext(os.path.basename(mp3_path))[0],
        artist=get_tag("TPE1") or "Unknown Artist",
        album=album,  
        date=exact_date, 
        genre=get_tag("TCON") or "Unknown",
        comment=get_tag("COMM::'eng'"),
        duration_seconds=round(audio.info.length, 2),
        bitrate_kbps=int(audio.info.bitrate / 1000),
        sample_rate_hz=audio.info.sample_rate,
        channels=audio.info.channels,
    )
    print("✅ [STEP] Basic metadata collected.")
    print(f"   📅 Final date: {metadata.date}")
    print(f"   📀 Final album: {metadata.album}")
    print(f"   🎵 Final title: {metadata.title}")

    print(f"✅ [END] Metadata extraction complete. Keys: {list(metadata.__dataclass_fields__.keys())}")
    return metadata



def get_fallback(d, key, fallback):
    return d[key] if key in d else fallback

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
            
            podcast_entry = PodcastEntry(
                podcast_name=get_fallback(entry, "podcast_name", "Unknown Podcast"),
                description=get_fallback(entry, "description", ""),
                language=get_fallback(entry, "language", "de"),
                banner=get_fallback(entry, "banner", ""),
                default_speakers=speakers if speakers else []
            )
            
            podcasts.append(podcast_entry)
            print(f"✅ [PODCAST] Successfully loaded: {entry['podcast_name']}")
            
        except Exception as e:
            print(f"❌ [PODCAST] Error processing podcast {entry.get('podcast_name', 'Unknown')}: {e}")
            continue
    
    print(f"✅ [END] Loaded {len(podcasts)} podcast entries from OpenSearch.")
    return podcasts

def find_podcast_entry(name: str, podcasts: Optional[List[PodcastEntry]] = None, create_fallback: bool = True) -> Optional[PodcastEntry]:
    """
    Find a podcast entry by name with robust matching and optional fallback creation.
    
    Args:
        name: Album name or podcast identifier from metadata
        podcasts: Optional list of podcasts (loaded from OpenSearch if None)
        create_fallback: Whether to create a fallback entry if no match found
        
    Returns:
        PodcastEntry if found or created, None if no match and create_fallback=False
    """
    print(f"🔍 [START] Searching for podcast entry matching: '{name}'")
    
    # Handle empty or None input
    if not name or not name.strip():
        print("⚠️ [WARNING] Empty or None podcast name provided")
        if create_fallback:
            return _create_fallback_podcast("unknown_podcast", "Empty podcast name")
        return None
    
    # Clean the input name for better matching
    search_name = name.strip()
    search_name_lower = search_name.lower()
    
    # Load podcasts if not provided
    if podcasts is None:
        print("📂 [STEP] Loading podcasts from OpenSearch...")
        load_start = time.time()
        podcasts = load_podcasts()
        load_time = time.time() - load_start
        print(f"✅ [STEP] Loaded {len(podcasts)} podcasts in {load_time:.2f}s")
    
    if not podcasts:
        print("⚠️ [WARNING] No podcasts loaded from OpenSearch")
        if create_fallback:
            return _create_fallback_podcast(search_name, "No podcasts available in database")
        return None
    
    print(f"🔍 [STEP] Searching through {len(podcasts)} podcast entries...")
    print(f"   Original name: '{search_name}'")
    print(f"   Search term (lowercase): '{search_name_lower}'")
    
    # Track potential matches with confidence scores
    matches = []
    
    for i, entry in enumerate(podcasts):
        podcast_name = entry.podcast_name
        podcast_name_lower = podcast_name.lower()
        
        print(f"   - [CHECK {i+1}] Comparing with: '{podcast_name}'")
        
        # Exact match (case insensitive)
        if search_name_lower == podcast_name_lower:
            print(f"✅ [EXACT MATCH] Found exact match: {podcast_name}")
            return entry
        
        # Substring match (original logic)
        if podcast_name_lower in search_name_lower:
            confidence = len(podcast_name_lower) / len(search_name_lower)
            matches.append((entry, confidence, "podcast_in_search", podcast_name))
            print(f"   ✓ [SUBSTRING] '{podcast_name}' found in search term (confidence: {confidence:.2f})")
        
        # Reverse substring match
        elif search_name_lower in podcast_name_lower:
            confidence = len(search_name_lower) / len(podcast_name_lower)
            matches.append((entry, confidence, "search_in_podcast", podcast_name))
            print(f"   ✓ [REVERSE] Search term found in '{podcast_name}' (confidence: {confidence:.2f})")
        
        # Fuzzy word matching
        search_words = set(search_name_lower.split())
        podcast_words = set(podcast_name_lower.split())
        
        if search_words and podcast_words:
            common_words = search_words.intersection(podcast_words)
            if common_words:
                word_confidence = len(common_words) / max(len(search_words), len(podcast_words))
                if word_confidence >= 0.3:  # At least 30% word overlap
                    matches.append((entry, word_confidence, "word_match", podcast_name))
                    print(f"   ✓ [WORDS] Common words {common_words} (confidence: {word_confidence:.2f})")
    
    # Select best match
    if matches:
        # Sort by confidence (descending) and prefer certain match types
        def match_score(match_tuple):
            entry, confidence, match_type, name = match_tuple
            # Boost scores for better match types
            type_boost = {
                "podcast_in_search": 0.1,  # Original substring logic
                "search_in_podcast": 0.05,
                "word_match": 0.0
            }
            return confidence + type_boost.get(match_type, 0)
        
        matches.sort(key=match_score, reverse=True)
        best_match = matches[0]
        entry, confidence, match_type, podcast_name = best_match
        
        print(f"✅ [BEST MATCH] Selected: '{podcast_name}'")
        print(f"   Match type: {match_type}")
        print(f"   Confidence: {confidence:.2f}")
        
        # Log other potential matches for debugging
        if len(matches) > 1:
            print(f"   📋 Other potential matches:")
            for entry_alt, conf_alt, type_alt, name_alt in matches[1:3]:  # Show up to 2 alternatives
                print(f"      - '{name_alt}' ({type_alt}, confidence: {conf_alt:.2f})")
        
        return entry
    
    # No matches found
    print("❌ [NO MATCH] No matching podcast entry found")
    
    if create_fallback:
        print(f"🔧 [FALLBACK] Creating fallback podcast entry")
        return _create_fallback_podcast(search_name, f"No match found for '{search_name}'")
    
    print("⚠️ [END] No podcast entry found and fallback disabled")
    return None


def _create_fallback_podcast(name: str, reason: str) -> PodcastEntry:
    """
    Create a fallback podcast entry when no match is found.
    
    Args:
        name: Name to use for the fallback podcast
        reason: Reason why fallback was created (for logging)
        
    Returns:
        Minimal PodcastEntry with safe defaults
    """
    print(f"🔧 [FALLBACK] Creating fallback podcast entry: '{name}'")
    print(f"   Reason: {reason}")
    
    # Sanitize name for use as podcast identifier
    safe_name = name.strip() if name else "unknown_podcast"
    
    # Create minimal fallback entry
    fallback_entry = PodcastEntry(
        podcast_name=safe_name,
        description=f"Auto-generated entry for '{safe_name}' - {reason}",
        language="de",  # Default to German since most examples are German
        banner="",  # No banner image
        default_speakers=[]  # No predefined speakers
    )
    
    print(f"✅ [FALLBACK] Created fallback podcast:")
    print(f"   Name: {fallback_entry.podcast_name}")
    print(f"   Language: {fallback_entry.language}")
    print(f"   Speakers: {len(fallback_entry.default_speakers)} (none)")
    
    return fallback_entry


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


def extract_metadata_with_original_path(local_mp3_path: str, original_path: str) -> Metadata:
    """
    Extract metadata from local MP3 file but use original path for podcast name derivation.
    
    Args:
        local_mp3_path: Local temporary path to MP3 file for audio analysis
        original_path: Original SeaweedFS path for podcast name extraction
        
    Returns:
        Metadata with correct podcast name from original path
    """
    print(f"🔍 [START] Extracting metadata from local file: {local_mp3_path}")
    print(f"🔍 [ORIGINAL] Using original path for podcast name: {original_path}")

    print("🔄 [STEP] Loading MP3 file...")
    audio = MP3(local_mp3_path)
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

    # Get current date as default fallback
    current_date = datetime.now().strftime("%Y-%m-%d")
    
    raw_date: str = get_tag("TDRC")
    exact_date: str = current_date  # Default to current date
    
    if raw_date and raw_date.strip():
        print(f"📅 [STEP] Parsing date tag: {raw_date}")
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m", "%Y"):
            try:
                dt = datetime.strptime(raw_date.strip(), fmt)
                if fmt == "%Y":
                    exact_date = dt.strftime("%Y-01-01")  # Default to Jan 1st
                elif fmt == "%Y-%m":
                    exact_date = dt.strftime("%Y-%m-01")  # Default to 1st of month
                else:
                    exact_date = dt.strftime("%Y-%m-%d")
                print(f"✅ [STEP] Date parsed as: {exact_date}")
                break
            except ValueError:
                continue
        
        if exact_date == current_date:  # Parsing failed, still using default
            print(f"⚠️ [WARNING] Could not parse date format '{raw_date}', using current date: {current_date}")
    else:
        print(f"⚠️ [WARNING] No date tag found, using current date: {current_date}")

    # Extract podcast name from ORIGINAL file path structure (not temp path)
    podcast_name_from_path = extract_podcast_name_from_path(original_path)
    print(f"📁 [PATH] Using original path for podcast name: '{podcast_name_from_path}'")
    
    # Get album tag or fallback to podcast name from ORIGINAL path
    album_tag = get_tag("TALB")
    if album_tag:
        album = album_tag
        print(f"✅ [ALBUM] Using album tag: '{album}'")
    else:
        album = podcast_name_from_path
        print(f"🔧 [ALBUM] No album tag, using podcast name from original path: '{album}'")

    print("🔗 [STEP] Collecting audio technical metadata...")
    metadata = Metadata(
        title=get_tag("TIT2") or os.path.splitext(os.path.basename(original_path))[0],  # Use original filename
        artist=get_tag("TPE1") or "Unknown Artist",
        album=album,  # Use original path-derived podcast name as fallback
        date=exact_date,  # Always has a valid date now
        genre=get_tag("TCON") or "Unknown",
        comment=get_tag("COMM::'eng'"),
        duration_seconds=round(audio.info.length, 2),
        bitrate_kbps=int(audio.info.bitrate / 1000),
        sample_rate_hz=audio.info.sample_rate,
        channels=audio.info.channels,
    )
    print("✅ [STEP] Basic metadata collected.")
    print(f"   📅 Final date: {metadata.date}")
    print(f"   📀 Final album: {metadata.album}")
    print(f"   🎵 Final title: {metadata.title}")

    print(f"✅ [END] Metadata extraction complete using original path.")
    return metadata
