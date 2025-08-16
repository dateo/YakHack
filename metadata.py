from datetime import datetime
from mutagen.mp3 import MP3
from typing import Optional, Dict, List, Any
import os
from typesavtey import Metadata, PodcastEntry, Speaker, VoiceSampleSegment
from opensearch import init_open_search 
import time
from urllib.parse import unquote
from logger import logger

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
            
            logger.info(f"   📁 [PATH] Extracted podcast name from path: '{podcast_dir}' → '{decoded_name}'")
            return decoded_name
        else:
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            logger.info(f"   📁 [PATH] No directory structure, using filename: '{filename}'")
            return filename
            
    except Exception as e:
        logger.warning(f"   ⚠️ [PATH] Error extracting podcast name from path: {e}")
        filename = os.path.splitext(os.path.basename(mp3_path))[0]
        logger.info(f"   📁 [PATH] Fallback to filename: '{filename}'")
        return filename

def get_fallback(d, key, fallback):
    return d[key] if key in d else fallback

def load_podcasts(
    index: str = "yakhack-podcasts"
) -> List[PodcastEntry]:
    client, _, _, _ = init_open_search()
    
    logger.info(f"📂 [START] Loading podcasts from OpenSearch index: {index}")

    try:
        resp = client.search(
            index=index,
            size=1000,
            body={
                "query": {"match_all": {}}
            }
        )
        logger.info(f"✅ [OPENSEARCH] Query successful, found {len(resp['hits']['hits'])} podcast entries")
    except Exception as e:
        logger.exception(f"❌ [OPENSEARCH] Error querying podcasts index: {e}")
        logger.warning(f"⚠️ [OPENSEARCH] This might be because the podcast index doesn't exist yet")
        return []

    podcasts: List[PodcastEntry] = []
    for hit in resp["hits"]["hits"]:
        entry = hit["_source"]
        entry_id = hit["_id"]
        logger.info(f"🔍 [PODCAST] Processing podcast: {entry.get('podcast_name', 'Unknown')} (ID: {entry_id})")
        
        try:
            speakers = []
            for s in entry.get("default_speakers", []):
                logger.info(f"   👤 [SPEAKER] Processing speaker: {s.get('name', 'Unknown')}")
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
            logger.info(f"✅ [PODCAST] Successfully loaded: {entry['podcast_name']}")
            
        except Exception as e:
            logger.exception(f"❌ [PODCAST] Error processing podcast {entry.get('podcast_name', 'Unknown')}: {e}")
            continue
    
    logger.info(f"✅ [END] Loaded {len(podcasts)} podcast entries from OpenSearch.")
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
    logger.info(f"🔍 [START] Searching for podcast entry matching: '{name}'")
    
    if not name or not name.strip():
        logger.warning("⚠️ [WARNING] Empty or None podcast name provided")
        if create_fallback:
            return _create_fallback_podcast("unknown_podcast", "Empty podcast name")
        return None
    
    search_name = name.strip()
    search_name_lower = search_name.lower()
    
    if podcasts is None:
        logger.info("📂 [STEP] Loading podcasts from OpenSearch...")
        load_start = time.time()
        podcasts = load_podcasts()
        load_time = time.time() - load_start
        logger.info(f"✅ [STEP] Loaded {len(podcasts)} podcasts in {load_time:.2f}s")
    
    if not podcasts:
        logger.warning("⚠️ [WARNING] No podcasts loaded from OpenSearch")
        if create_fallback:
            return _create_fallback_podcast(search_name, "No podcasts available in database")
        return None
    
    logger.info(f"🔍 [STEP] Searching through {len(podcasts)} podcast entries...")
    logger.info(f"   Original name: '{search_name}'")
    logger.info(f"   Search term (lowercase): '{search_name_lower}'")
    
    matches = []
    
    for i, entry in enumerate(podcasts):
        podcast_name = entry.podcast_name
        podcast_name_lower = podcast_name.lower()
        
        logger.info(f"   - [CHECK {i+1}] Comparing with: '{podcast_name}'")
        
        if search_name_lower == podcast_name_lower:
            logger.info(f"✅ [EXACT MATCH] Found exact match: {podcast_name}")
            return entry
        
        if podcast_name_lower in search_name_lower:
            confidence = len(podcast_name_lower) / len(search_name_lower)
            matches.append((entry, confidence, "podcast_in_search", podcast_name))
            logger.info(f"   ✅ [SUBSTRING] '{podcast_name}' found in search term (confidence: {confidence:.2f})")
        
        elif search_name_lower in podcast_name_lower:
            confidence = len(search_name_lower) / len(podcast_name_lower)
            matches.append((entry, confidence, "search_in_podcast", podcast_name))
            logger.info(f"   ✅ [REVERSE] Search term found in '{podcast_name}' (confidence: {confidence:.2f})")
        
        search_words = set(search_name_lower.split())
        podcast_words = set(podcast_name_lower.split())
        
        if search_words and podcast_words:
            common_words = search_words.intersection(podcast_words)
            if common_words:
                word_confidence = len(common_words) / max(len(search_words), len(podcast_words))
                if word_confidence >= 0.3: 
                    matches.append((entry, word_confidence, "word_match", podcast_name))
                    logger.info(f"   ✅ [WORDS] Common words {common_words} (confidence: {word_confidence:.2f})")
    
    if matches:
        def match_score(match_tuple):
            entry, confidence, match_type, name = match_tuple
            type_boost = {
                "podcast_in_search": 0.1, 
                "search_in_podcast": 0.05,
                "word_match": 0.0
            }
            return confidence + type_boost.get(match_type, 0)
        
        matches.sort(key=match_score, reverse=True)
        best_match = matches[0]
        entry, confidence, match_type, podcast_name = best_match
        
        logger.info(f"✅ [BEST MATCH] Selected: '{podcast_name}'")
        logger.info(f"   Match type: {match_type}")
        logger.info(f"   Confidence: {confidence:.2f}")
        
        if len(matches) > 1:
            logger.info(f"   📋 Other potential matches:")
            for entry_alt, conf_alt, type_alt, name_alt in matches[1:3]:
                logger.info(f"      - '{name_alt}' ({type_alt}, confidence: {conf_alt:.2f})")
        
        return entry
    
    logger.exception("❌ [NO MATCH] No matching podcast entry found")
    
    if create_fallback:
        logger.info(f"🔧 [FALLBACK] Creating fallback podcast entry")
        return _create_fallback_podcast(search_name, f"No match found for '{search_name}'")
    
    logger.warning("⚠️ [END] No podcast entry found and fallback disabled")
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
    logger.info(f"🔧 [FALLBACK] Creating fallback podcast entry: '{name}'")
    logger.info(f"   Reason: {reason}")
    
    safe_name = name.strip() if name else "unknown_podcast"
    
    fallback_entry = PodcastEntry(
        podcast_name=safe_name,
        description=f"Auto-generated entry for '{safe_name}' - {reason}",
        language="de",  
        banner="",  
        default_speakers=[]
    )
    
    logger.info(f"✅ [FALLBACK] Created fallback podcast:")
    logger.info(f"   Name: {fallback_entry.podcast_name}")
    logger.info(f"   Language: {fallback_entry.language}")
    logger.info(f"   Speakers: {len(fallback_entry.default_speakers)} (none)")
    
    return fallback_entry

def extract_metadata_with_original_path(local_mp3_path: str, original_path: str) -> Metadata:
    """
    Extract metadata from local MP3 file but use original path for podcast name derivation.
    
    Args:
        local_mp3_path: Local temporary path to MP3 file for audio analysis
        original_path: Original SeaweedFS path for podcast name extraction
        
    Returns:
        Metadata with correct podcast name from original path
    """
    logger.info(f"🔍 [START] Extracting metadata from local file: {local_mp3_path}")
    logger.info(f"🔍 [ORIGINAL] Using original path for podcast name: {original_path}")

    logger.info("🔄 [STEP] Loading MP3 file...")
    audio = MP3(local_mp3_path)
    logger.info("✅ [STEP] MP3 file loaded.")
    tags: Dict[str, Any] = audio.tags if audio.tags else {}
    logger.info(f"🔖 [STEP] Found {len(tags)} tags in MP3 file.")

    def get_tag(tag: str, default: str = "") -> str:
        value = tags.get(tag)
        if value:
            tag_value = str(value.text[0]) if hasattr(value, "text") else str(value)
            logger.info(f"   - [TAG] {tag}: {tag_value}")
            return tag_value
        logger.info(f"   - [TAG] {tag}: (default: '{default}')")
        return default

    current_date = datetime.now().strftime("%Y-%m-%d")
    
    raw_date: str = get_tag("TDRC")
    exact_date: str = current_date 
    
    if raw_date and raw_date.strip():
        logger.info(f"📅 [STEP] Parsing date tag: {raw_date}")
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m", "%Y"):
            try:
                dt = datetime.strptime(raw_date.strip(), fmt)
                if fmt == "%Y":
                    exact_date = dt.strftime("%Y-01-01") 
                elif fmt == "%Y-%m":
                    exact_date = dt.strftime("%Y-%m-01") 
                else:
                    exact_date = dt.strftime("%Y-%m-%d")
                logger.info(f"✅ [STEP] Date parsed as: {exact_date}")
                break
            except ValueError:
                continue
        
        if exact_date == current_date:  
            logger.warning(f"⚠️ [WARNING] Could not parse date format '{raw_date}', using current date: {current_date}")
    else:
        logger.warning(f"⚠️ [WARNING] No date tag found, using current date: {current_date}")

    podcast_name_from_path = extract_podcast_name_from_path(original_path)
    logger.info(f"📁 [PATH] Using original path for podcast name: '{podcast_name_from_path}'")
    
    album_tag = get_tag("TALB")
    if album_tag:
        album = album_tag
        logger.info(f"✅ [ALBUM] Using album tag: '{album}'")
    else:
        album = podcast_name_from_path
        logger.info(f"🔧 [ALBUM] No album tag, using podcast name from original path: '{album}'")

    prilogger.infont("🔗 [STEP] Collecting audio technical metadata...")
    metadata = Metadata(
        title=get_tag("TIT2") or os.path.splitext(os.path.basename(original_path))[0], 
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
    logger.info("✅ [STEP] Basic metadata collected.")
    logger.info(f"   📅 Final date: {metadata.date}")
    logger.info(f"   📀 Final album: {metadata.album}")
    logger.info(f"   🎵 Final title: {metadata.title}")

    logger.info(f"✅ [END] Metadata extraction complete using original path.")
    return metadata

