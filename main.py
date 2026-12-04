import os
from runner.segment_index import index_result_segments_logged
from opensearch import insert_segment, test_opensearch_connection, check_episode_exists
from transcription import runTranscribe
from metadata import extract_metadata_with_original_path, find_podcast_entry, extract_podcast_name_from_path
from audio_utils import assign_speakers_with_confidence
from summarization import categorize_podcast_enhanced, summarize_episode_with_statements, summarize_speaker_opinion_from_transcript
from speakerMerger import apply_final_transcript_cleanup
from hardware import HardwareDetector
from config import LLM_BASE_URL, LLM_USES_OLLAMA, OLLAMA_ENDPOINT
from runner.llm import check_llm_connection
from typesavtey import Result, EpisodeSummary, SpeakerSummary
from dataclasses import asdict
from seaweed_storage import SeaweedStorage 
import tempfile
import time
import hashlib
from setup_ollama import ensure_ollama_ready
from logger import logger
from runner.speaker_profiles import SpeakerProfileManager
from runner.provenance import episode_provenance

storage = SeaweedStorage()

def generate_episode_id(mp3_file_path: str, metadata=None) -> str:
    """
    Generate a unique ID for an episode based on file path and metadata.
    
    Args:
        mp3_file_path: Path to the MP3 file
        metadata: Optional metadata object
        
    Returns:
        Unique episode ID
    """
    base_content = mp3_file_path
    
    if metadata:
        base_content += f"_{metadata.title}_{metadata.artist}_{metadata.date}"
    
    episode_id = hashlib.sha256(base_content.encode()).hexdigest()[:16]
    return episode_id

def apply_post_processing_cleanup(transcript_data, speaker_mapping=None):
    """
    Apply post-processing cleanup including speaker merging and optional re-assignment.
    
    Args:
        transcript_data: Raw transcript data from transcription
        speaker_mapping: Optional speaker ID to name mapping
        
    Returns:
        Cleaned and optimized transcript data
    """
    logger.info(" [POST-PROCESS] Starting post-processing cleanup...")
    post_start = time.time()
    
    cleaned_data = apply_final_transcript_cleanup(transcript_data)
    
    if speaker_mapping:
        logger.info(" [POST-PROCESS] Applying speaker name mapping to merged segments...")
        segments = cleaned_data.get("segments", [])
        word_segments = cleaned_data.get("word_segments", [])
        
        for segment in segments:
            speaker_id = segment.get("speaker")
            if speaker_id in speaker_mapping:
                segment["speaker_name"] = speaker_mapping[speaker_id]
                segment["speaker_id"] = speaker_id
        
        for word in word_segments:
            speaker_id = word.get("speaker")
            if speaker_id in speaker_mapping:
                word["speaker_name"] = speaker_mapping[speaker_id]
                word["speaker_id"] = speaker_id
    
    post_time = time.time() - post_start
    logger.info(f" [POST-PROCESS] Post-processing completed in {post_time:.2f}s")
    
    return cleaned_data

SOLE_SPEAKER = "SPEAKER_00"


def mark_single_speaker(transcript):
    """A single-speaker show (separate_speakers off): every segment and word gets the same speaker label."""
    for segment in transcript.get("segments", []):
        segment["speaker"] = SOLE_SPEAKER
        for word in segment.get("words") or []:
            word["speaker"] = SOLE_SPEAKER
    for word in transcript.get("word_segments") or []:
        word["speaker"] = SOLE_SPEAKER
    return transcript


def _thresholds():
    from runner.speaker_profiles import load_threshold_config

    config = load_threshold_config()
    return config["speaker_identify_threshold"], config["speaker_match_threshold_review"]


def speaker_identities(transcript, podcast, name_speakers, assign=None, separated=True):
    """
    Like identify_speakers, with how each name came about (accuracy plan, slice 3).

    Returns (mapping, identities, how); identities is {label: {"role", "method",
    "similarity", "closest_match", "uncertain", "identify_threshold",
    "review_threshold"}}. A regular's name from a voice sample is uncertain when
    its similarity is below the review threshold (it cleared the identification
    threshold, else it would be a guest). The thresholds in effect are kept, as
    they can be changed later.
    """
    if not separated and name_speakers and podcast and len(podcast.default_speakers) == 1:
        host = podcast.default_speakers[0].name
        return {SOLE_SPEAKER: host}, {SOLE_SPEAKER: {"role": "regular", "method": "single speaker"}}, "single speaker"
    if name_speakers and podcast and podcast.default_speakers:
        identify, review = _thresholds()
        assignments = (assign or assign_speakers_with_confidence)(transcript, podcast.default_speakers)
        mapping = {sid: a.name for sid, a in assignments.items()}
        identities = {}
        for sid, a in assignments.items():
            similarity = getattr(a, "confidence", None)
            similarity = round(float(similarity), 3) if similarity else None  # 0.0: no comparison was made
            identities[sid] = {
                "role": "guest" if a.is_guest else "regular", "method": "voice samples", "similarity": similarity,
                "closest_match": getattr(a, "closest_match", None),
                "uncertain": bool(not a.is_guest and similarity is not None and similarity < review),
                "identify_threshold": identify, "review_threshold": review,
            }
        return mapping, identities, "voice samples"
    labels: list = []
    for seg in sorted(transcript.get("segments", []), key=lambda seg: float(seg.get("start") or 0)):
        if seg.get("speaker") and seg["speaker"] not in labels:
            labels.append(seg["speaker"])
    mapping = {sid: f"Speaker {number}" for number, sid in enumerate(labels, start=1)}  # in order of appearance
    return mapping, {sid: {"role": "guest", "method": "labels only"} for sid in labels}, "labels only"


def identify_speakers(transcript, podcast, name_speakers, assign=None, separated=True):
    """
    Speaker names and roles for the diarized speakers (#33).

    Speaker separation ("who speaks when") has already happened. With
    name_speakers and a podcast with regular speakers, voices are matched to
    them (everyone else is a guest); otherwise speakers are numbered in the
    order they first speak: "Speaker 1", "Speaker 2", ...

    A single-speaker show (separated=False) with exactly one regular speaker
    is that speaker; no voice sample needed.

    Returns (mapping, roles, how) where mapping is {label: name} and roles is
    {label: "regular" | "guest"}.
    """
    mapping, identities, how = speaker_identities(transcript, podcast, name_speakers, assign=assign, separated=separated)
    return mapping, {sid: i["role"] for sid, i in identities.items()}, how


def process(mp3_file_path, name_speakers=True, hw=any, with_ai_summary=True, display_name="", podcast_name=None):
    """
    Process a podcast file from SeaweedFS - OpenSearch only, no file creation.
    
    Args:
        mp3_file_path: Path to MP3 file in SeaweedFS (e.g., "Emily_Interview/interview-14-07-2025.mp3")
        name_speakers: Name the speakers from the podcast's voice samples.
            Speaker separation (diarization) always runs (#33).
        hw: Hardware configuration
        with_ai_summary: Whether to generate AI-powered summaries and categorization
        display_name: The Human readable display name
        podcast_name: Podcast the episode belongs to, when the caller already
            knows it (web uploads). Looked up instead of the album tag, which
            may name something else; None keeps the album-tag lookup.
    """
    logger.info(f" [START] Processing: {mp3_file_path}")
    process_start_time = time.time()
    
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    
    podcast_name_from_path = extract_podcast_name_from_path(mp3_file_path)
    logger.info(f" [PATH] Extracted podcast name: '{podcast_name_from_path}'")
    
    categorize = None
    speakers_section = []
    episodeSummary = ""
    summaryStatements = []
    
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        
        logger.info(f" [DOWNLOAD] Downloading MP3 from SeaweedFS...")
        download_start = time.time()
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            logger.error(f" [ERROR] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        download_time = time.time() - download_start
        logger.info(f" [DOWNLOAD] MP3 downloaded to temporary location ({len(mp3_content)} bytes) in {download_time:.2f}s")
        
        logger.info(" [METADATA] Loading podcast metadata...")
        metadata_start = time.time()
        
        metadata = extract_metadata_with_original_path(local_mp3_path, mp3_file_path, display_name)
        
        if metadata.album in ["Unknown Album", "", "tmpp6sdf56n"]:
            metadata.album = podcast_name_from_path
            logger.info(f" [METADATA] Ensured album uses path-derived name: '{metadata.album}'")
        
        podcast = find_podcast_entry(podcast_name or metadata.album)
        metadata_time = time.time() - metadata_start
        logger.info(f" [METADATA] Metadata extraction completed in {metadata_time:.2f}s")
        
        if not podcast:
            logger.warning(f" [WARNING] No podcast configuration found for album: '{metadata.album}'")
            logger.info(f" [FALLBACK] Creating fallback podcast entry using path-derived name: '{podcast_name_from_path}'")
            
            from typesavtey import PodcastEntry
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path, 
                description=f"Auto-generated entry for {podcast_name_from_path}",
                language="de", 
                banner="",
                default_speakers=[] 
            )
            if name_speakers:
                logger.info(" [FALLBACK] Speakers are separated but not named (no regular speakers defined)")
                name_speakers = False
        
        episode_id = generate_episode_id(mp3_file_path, metadata)
        logger.info(f" [ID] Generated episode ID: {episode_id}")
        
        logger.info(f" [CHECK] Checking if episode exists in OpenSearch...")
        check_start = time.time()
        exists = check_episode_exists(episode_id)
        check_time = time.time() - check_start
        
        if exists:
            logger.info(f" [SKIP] Episode already exists in OpenSearch (checked in {check_time:.2f}s)")
            logger.info(f"   Episode ID: {episode_id}")
            logger.info(f"   File: {mp3_file_path}")
            return
        
        logger.info(f" [CHECK] Episode not found, proceeding with processing ({check_time:.2f}s)")
        
        logger.info(f" [TRANSCRIPTION] Starting word-for-word transcription pipeline...")
        transcription_start = time.time()
        
        import whisperx
        temp_audio = whisperx.load_audio(local_mp3_path)
        audio_duration = len(temp_audio) / 16000
        del temp_audio  
        
        logger.info(f" [AUDIO] Duration: {audio_duration:.1f}s ({audio_duration/60:.1f} minutes)")
        logger.info(f" [MODE] Word-for-word transcription (preserving exact WhisperX output)")
        
        separated = getattr(podcast, "separate_speakers", True)
        if not separated:
            logger.info(" [SPEAKERS] Single-speaker podcast: speaker separation skipped")
        transcript = runTranscribe(
            local_mp3_path, 
            separated,  # off only for single-speaker podcasts; naming is separate (#33)
            local_output_dir, 
            hw, 
            enable_post_processing=False,
            language=podcast.language,
            engine=podcast.asr_engine,
        )
        
        transcription_time = time.time() - transcription_start
        realtime_factor = transcription_time / audio_duration
        logger.info(f" [TRANSCRIPTION] Word-for-word pipeline completed in {transcription_time:.2f}s ({realtime_factor:.2f}x realtime)")
        logger.info(f"    Result: Exact WhisperX output with speaker assignments")
        
        speaker_mapping = {}
        speaker_roles = {}
        speaker_time = 0  
        
        if not separated:
            mark_single_speaker(transcript)
        
        if separated and name_speakers and podcast and podcast.default_speakers:
            logger.info(f" [VOICE SAMPLES] Processing voice samples for {len(podcast.default_speakers)} speakers...")
            for speaker in podcast.default_speakers:
                if speaker.voice_sample_segment and speaker.voice_sample_segment.file:
                    vs_file = speaker.voice_sample_segment.file
                    vs_base = os.path.splitext(os.path.basename(vs_file))[0]
                    seaweed_vs_path = f"output/{vs_base}/{vs_file}"
                    
                    if storage.file_exists(seaweed_vs_path):
                        local_vs_dir = os.path.join(temp_dir, "output", vs_base)
                        os.makedirs(local_vs_dir, exist_ok=True)
                        local_vs_path = os.path.join(local_vs_dir, vs_file)
                        
                        vs_content = storage.read_file(seaweed_vs_path)
                        if vs_content:
                            with open(local_vs_path, 'wb') as f:
                                f.write(vs_content)
                            logger.info(f" [DOWNLOAD] Voice sample downloaded: {vs_file}")
                    else:
                        logger.warning(f" [WARNING] Voice sample not found in SeaweedFS: {seaweed_vs_path}")
            

        logger.info("[SPEAKER ASSIGNMENT] Naming speakers..." if name_speakers else "[SPEAKER ASSIGNMENT] Speaker labels only (naming off)")
        speaker_start = time.time()
        speaker_mapping, speaker_identity, how = speaker_identities(transcript, podcast, name_speakers, separated=separated)
        speaker_roles = {sid: i["role"] for sid, i in speaker_identity.items()}
        speaker_time = time.time() - speaker_start
        logger.info(f" [SPEAKER ASSIGNMENT] {len(speaker_mapping)} speakers ({how}) in {speaker_time:.2f}s")
        logger.info(f"    Speaker mapping: {speaker_mapping}")
        guests = [sid for sid, role in speaker_roles.items() if role == "guest"]
        if name_speakers and guests:
            logger.info(f"    Guests detected: {len(guests)} of {len(speaker_mapping)} speakers")
        
        logger.info(" [POST-PROCESSING] Applying final cleanup and speaker merging...")
        postprocess_start = time.time()
        transcript = apply_post_processing_cleanup(transcript, speaker_mapping)
        postprocess_time = time.time() - postprocess_start
        logger.info(f" [POST-PROCESSING] Cleanup and merging completed in {postprocess_time:.2f}s")

        speaker_profile_manager = SpeakerProfileManager(storage=storage)
        speaker_profile_result = {"episode_speakers": [], "profiles": []}
        if name_speakers:
            try:
                speaker_profile_result = speaker_profile_manager.ingest_episode(
                    episode_id=episode_id,
                    audio_file_path=local_mp3_path,
                    transcript=transcript,
                    speaker_name_map=speaker_mapping,
                    speaker_roles=speaker_roles,
                    actor="system",
                )
                logger.info(
                    " [SPEAKER PROFILES] Persisted %s speaker assignments and %s profiles",
                    len(speaker_profile_result["episode_speakers"]),
                    len(speaker_profile_result["profiles"]),
                )
            except Exception as exc:
                logger.error(" [SPEAKER PROFILES] Failed to persist speaker profiles: %s", exc, exc_info=True)
                speaker_profile_manager.record_empty_episode(
                    episode_id=episode_id,
                    actor="system",
                    reason="speaker_profile_persistence_failed",
                )
        else:
            speaker_profile_manager.record_empty_episode(
                episode_id=episode_id,
                actor="system",
                reason="speaker_naming_disabled",
            )

        profile_id_by_label = {
            item["provenance"]["source_speaker_label"]: item["speaker_id"]
            for item in speaker_profile_result.get("episode_speakers", [])
            if item.get("provenance", {}).get("source_speaker_label")
        }

        categorize_time = 0
        summary_time = 0
        speaker_summary_time = 0
        
        if with_ai_summary:
            logger.info(" [CATEGORIZATION] Analyzing content with enhanced categorization...")
            categorize_start = time.time()
            categorize = categorize_podcast_enhanced(
                transcript,
                use_opensearch_context=True,  
                apply_speaker_merging=False
            )
            categorize_time = time.time() - categorize_start
            logger.info(f" [CATEGORIZATION] Completed in {categorize_time:.2f}s")
            
            if categorize:
                logger.info(f"    Results:")
                logger.info(f"      - Genre: {categorize.get('genre', 'unknown')}")
                topics = categorize.get('topics', [])
                logger.info(f"      - Topics ({len(topics)}): {topics}")
                public_persons = categorize.get('public_persons', [])
                logger.info(f"      - Public figures ({len(public_persons)}): {public_persons}")
            else:
                logger.info("    Categorization failed, using defaults")
                categorize = Categorize(
                    genre="unknown",
                    topics=[],
                    public_persons=[]
                )

            logger.info(" [SUMMARIZATION] Generating episode summary...")
            summary_start = time.time()
            episodeSummary, summaryStatements = summarize_episode_with_statements(
                transcript, podcast, metadata, bool(speaker_mapping), 
                language=podcast.language if podcast else "de"
            )
            summary_time = time.time() - summary_start
            logger.info(f" [SUMMARIZATION] Episode summary completed in {summary_time:.2f}s")

            if speaker_mapping:
                logger.info(" [SPEAKER SUMMARIES] Generating individual speaker summaries...")
                speaker_summary_start = time.time()
                speaker_summaries = summarize_speaker_opinion_from_transcript(
                    transcript, speaker_mapping, episodeSummary
                )
                speaker_summary_time = time.time() - speaker_summary_start
                logger.info(f" [SPEAKER SUMMARIES] Completed in {speaker_summary_time:.2f}s")

                for speaker_id, speaker_name in speaker_mapping.items():
                    summary = speaker_summaries.get(speaker_name, "")
                    speakers_section.append(SpeakerSummary(
                        id=profile_id_by_label.get(speaker_id, speaker_id),
                        name=speaker_name,
                        summary=summary,
                        role=speaker_roles.get(speaker_id, "regular"),
                        identification=speaker_identity.get(speaker_id),
                    ))
                    logger.info(f"    {speaker_name}: {len(summary)} characters")
        else:
            logger.info(" [SKIP] AI summary disabled - using basic mode")
            if speaker_mapping:
                for speaker_id, speaker_name in speaker_mapping.items():
                    speakers_section.append(SpeakerSummary(
                        id=profile_id_by_label.get(speaker_id, speaker_id),
                        name=speaker_name,
                        summary="",
                        role=speaker_roles.get(speaker_id, "regular"),
                        identification=speaker_identity.get(speaker_id),
                    ))

        logger.info(" [RESULT] Building final result structure...")
        result = Result(
            podcast=podcast,
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary, statements=summaryStatements),
            categorize=categorize,
            speakers=speakers_section
        )
        
        result_dict = asdict(result)
        
        result_dict["episode_id"] = episode_id
        result_dict["source_file"] = mp3_file_path
        result_dict["provenance"] = episode_provenance(  # how each AI result came about (#50)
            transcript, summary=with_ai_summary, categories=with_ai_summary,
            speaker_summaries=with_ai_summary and bool(speaker_mapping),
        )
        
        logger.info(" [OPENSEARCH] Indexing to OpenSearch...")
        index_start = time.time()
        try:
            logger.info(f"DEBUG {mp3_file_path}")
            response = insert_segment(result_dict, episode_id)
            index_result_segments_logged(result_dict, episode_id)
            index_time = time.time() - index_start
            logger.info(f" [OPENSEARCH] Successfully indexed in {index_time:.2f}s")
            logger.info(f"   Document ID: {response.get('_id', 'unknown')}")
            logger.info(f"   Index: {response.get('_index', 'unknown')}")
            logger.info(f"    Final podcast name stored: '{podcast.podcast_name}'")
        except Exception as e:
            index_time = time.time() - index_start
            logger.error(f" [OPENSEARCH] Failed to index after {index_time:.2f}s: {e}")
            raise 
        
        total_time = time.time() - process_start_time
        logger.info(f" [SUMMARY] Total processing time: {total_time:.2f}s")
        logger.info(f"    Breakdown:")
        logger.info(f"      - Download: {download_time:.2f}s ({(download_time/total_time)*100:.1f}%)")
        logger.info(f"      - Existence check: {check_time:.2f}s ({(check_time/total_time)*100:.1f}%)")
        logger.info(f"      - Metadata: {metadata_time:.2f}s ({(metadata_time/total_time)*100:.1f}%)")
        logger.info(f"      - Transcription: {transcription_time:.2f}s ({(transcription_time/total_time)*100:.1f}%)")
        if speaker_time > 0:
            logger.info(f"      - Speaker assignment: {speaker_time:.2f}s ({(speaker_time/total_time)*100:.1f}%)")
        logger.info(f"      - Post-processing: {postprocess_time:.2f}s ({(postprocess_time/total_time)*100:.1f}%)")
        
        if with_ai_summary:
            logger.info(f"      - Categorization: {categorize_time:.2f}s ({(categorize_time/total_time)*100:.1f}%)")
            logger.info(f"      - Summarization: {summary_time:.2f}s ({(summary_time/total_time)*100:.1f}%)")
            if speaker_summary_time > 0:
                logger.info(f"      - Speaker summaries: {speaker_summary_time:.2f}s ({(speaker_summary_time/total_time)*100:.1f}%)")
        
        logger.info(f"      - OpenSearch indexing: {index_time:.2f}s ({(index_time/total_time)*100:.1f}%)")
        
        logger.info(f" [END] Finished processing: {mp3_file_path}")
        logger.info(f" [RESULT] Episode indexed with ID: {episode_id}")
        logger.info(f" [PODCAST] Podcast name: '{podcast.podcast_name}' (for episode fetching)")
        logger.info(f" [MODE] AI Summary: {'Enabled' if with_ai_summary else 'Disabled'}")
        
def process_all_mp3s_from_seaweed_recursive(bucket="yakhack", input_prefix="", withSpeakerAssignment=True, hw=any):
    """
    Recursively process all MP3 files from SeaweedFS including subdirectories.
    Only creates OpenSearch entries, no file storage.
    
    Args:
        bucket: SeaweedFS bucket/directory name
        input_prefix: Subdirectory within bucket to scan (empty = scan entire bucket)
        withSpeakerAssignment: Name the speakers from voice samples (separation always runs)
        hw: Hardware configuration
    """
    logger.info(f" [SEAWEED] Scanning bucket '{bucket}' for MP3 files...")
    if input_prefix:
        logger.info(f"   Starting from subdirectory: '{input_prefix}'")
    
    logger.info(f" [TEST] Testing SeaweedFS connection...")
    test_entries = storage.list_files_s3("")
    if not test_entries and input_prefix == "":
        logger.error(f" [ERROR] Cannot connect to SeaweedFS or bucket is empty")
        logger.info(f"   URL: {storage.filer_url}")
        logger.info(f"   Bucket: {storage.bucket}")
        return
    
    logger.info(f" [SCAN] Starting recursive scan...")
    scan_start = time.time()
    mp3_files = storage.find_files_recursive(
        dir_path=input_prefix, 
        file_extensions=['.mp3']
    )
    scan_time = time.time() - scan_start
    
    if not mp3_files:
        logger.error(f" No MP3 files found in SeaweedFS bucket '{bucket}' after {scan_time:.2f}s scan")
        if input_prefix:
            logger.info(f"   Searched in subdirectory: '{input_prefix}'")
        
        all_files = storage.find_files_recursive(dir_path=input_prefix)
        if all_files:
            logger.info(f" Found {len(all_files)} total files:")
            for file_info in all_files[:10]:  
                logger.info(f"    {file_info['path']}")
        return
    
    logger.info(f" Found {len(mp3_files)} MP3 files in {scan_time:.2f}s:")
    
    total_size = 0
    for i, file_info in enumerate(mp3_files, 1):
        size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
        total_size += file_info['size']
        logger.info(f"   {i:2d}. {file_info['path']} ({size_mb:.1f} MB)")
    
    total_size_mb = total_size / (1024 * 1024)
    logger.info(f" Total size: {total_size_mb:.1f} MB")
    logger.info(f" Processing mode: OpenSearch indexing only (no file creation)")
    logger.info()
    
    processed_count = 0
    failed_count = 0
    skipped_count = 0
    total_processing_time = 0
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        file_name = file_info['name']
        
        logger.info(f" [{i}/{len(mp3_files)}] Processing: {file_path}")
        file_start_time = time.time()
        
        try:
            process(file_path, name_speakers=withSpeakerAssignment, hw=hw)
            file_time = time.time() - file_start_time
            total_processing_time += file_time
            processed_count += 1
            logger.info(f" Successfully processed: {file_name} in {file_time:.2f}s")
            
        except Exception as e:
            file_time = time.time() - file_start_time
            total_processing_time += file_time
            
            if "already exists" in str(e).lower() or "skip" in str(e).lower():
                skipped_count += 1
                logger.info(f" Skipped (already exists): {file_name} in {file_time:.2f}s")
            else:
                failed_count += 1
                logger.error(f" Error processing {file_name} after {file_time:.2f}s: {e}", exc_info=True)
    
    avg_time = total_processing_time / len(mp3_files) if mp3_files else 0
    logger.info()
    logger.info(f" Processing Summary:")
    logger.info(f"    Successfully processed: {processed_count}")
    logger.info(f"    Skipped (already exist): {skipped_count}")
    logger.info(f"    Failed: {failed_count}")
    logger.info(f"   ️  Total time: {total_processing_time:.2f}s")
    logger.info(f"    Average time per file: {avg_time:.2f}s")
    logger.info(f"    Bucket: {bucket}")
    logger.info(f"    Mode: OpenSearch indexing only")
    if input_prefix:
        logger.info(f"    Subdirectory: {input_prefix}")

def test_seaweed_connection():
    """Test SeaweedFS connection and JWT authentication."""
    logger.info(" [TEST] Testing SeaweedFS connection and authentication...")
    
    try:
        test_start = time.time()
        status = storage.validate_setup()
        if not status["bucket_ok"]:
            logger.error(f" [TEST] SeaweedFS setup invalid: {status['errors']}")
            return False

        entries = storage.list_files_s3("") if storage.s3_available else storage.find_files_recursive()
        test_time = time.time() - test_start
        logger.info(f" [TEST] Connection successful in {test_time:.2f}s, found {len(entries)} entries")

        for entry in entries[:3]:
            logger.info(f"   {entry.get('path', entry.get('name', 'Unknown'))}")
        
        return True
        
    except Exception as e:
        test_time = time.time() - test_start if 'test_start' in locals() else 0
        logger.error(f" [TEST] Connection failed after {test_time:.2f}s: {e}")
        return False

if __name__ == "__main__":
    logger.info(" Streamlined YakHack Processor - OpenSearch Only")
    logger.info("=" * 55)
    logger.info(" Mode: Direct OpenSearch indexing (no file storage)")
    logger.info(" Features: Duplicate detection, speaker merging, enhanced categorization")
    
    logger.info("\n Testing OpenSearch connection...")
    opensearch_ok, opensearch_msg = test_opensearch_connection()
    if not opensearch_ok:
        logger.info(" Cannot connect to OpenSearch. Please check:")
        logger.info("   1. OpenSearch is running and accessible")
        logger.info("   2. Credentials are correct in .env file")
        logger.info("   3. Network connectivity")
        logger.info(f"   Error: {opensearch_msg}")
        exit(1)
    
    logger.info("\n Testing SeaweedFS connection...")
    if not test_seaweed_connection():
        logger.info(" Cannot connect to SeaweedFS. Please check:")
        logger.info("   1. SeaweedFS is running")
        logger.info("   2. JWT secret key is correct")
        logger.info("   3. Network connectivity")
        exit(1)
    
    if LLM_USES_OLLAMA:
        logger.info(f"\n Testing Ollama connection at {OLLAMA_ENDPOINT}...")
        if not ensure_ollama_ready(max_retries=10, retry_delay=3):
            logger.info(" Cannot connect to Ollama. Please check:")
            logger.info(f"   1. Ollama is running at {OLLAMA_ENDPOINT}")
            logger.info("   2. Network connectivity to Ollama service")
            logger.info("   3. OLLAMA_ENDPOINT environment variable is correct")
            logger.info("   4. Required models can be pulled from Ollama")
            exit(1)
    else:
        logger.info(f"\n Testing language model server at {LLM_BASE_URL}...")
        reachable, message = check_llm_connection()
        if not reachable:
            logger.info(f" {message}")
            logger.info("   Check LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.")
            exit(1)
    
    logger.info("\n Detecting hardware...")
    hw_start = time.time()
    detector = HardwareDetector()
    hw = detector.detect_all()
    hw_time = time.time() - hw_start
    logger.info(f" Hardware detection completed in {hw_time:.2f}s")
    
    logger.info("\n Starting streamlined MP3 processing...")
    logger.info(f"   Hardware: {hw.device}")
    logger.info(f"   Batch size: {hw.batch_size}")
    logger.info(f"   Compute type: {hw.compute_type}")
    logger.info(f"   Speaker assignment: Enabled")
    logger.info(f"    Speaker merging: Enabled")
    logger.info(f"    File storage: Disabled")
    logger.info(f"    OpenSearch only: Enabled")
    logger.info(f"    Duplicate detection: Enabled")
    logger.info()
    
    processing_start = time.time()
    process_all_mp3s_from_seaweed_recursive(
        bucket="yakhack",
        input_prefix="",  
        withSpeakerAssignment=True,
        hw=hw
    )
    total_processing_time = time.time() - processing_start
    logger.info(f"\n All processing completed in {total_processing_time:.2f}s")
