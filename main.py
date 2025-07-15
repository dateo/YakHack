import os
import json
from opensearch import insert_segment, test_opensearch_connection, check_episode_exists
from transcription import runTranscribe
from metadata import extract_metadata_with_original_path,extract_metadata, find_podcast_entry, extract_podcast_name_from_path
from audio_utils import assign_speakers_by_voice_sample
from summarization import categorize_podcast_enhanced, summarize_with_ollama, summarize_speaker_opinion_from_transcript
from speakerMerger import apply_final_transcript_cleanup  # Import your speaker merger
from hardware import check_ollama_and_models, detect_hardware
from config import OUTPUT_DIR, INPUT_DIR
from typesavtey import Result, EpisodeSummary
from dataclasses import asdict
from seaweed_storage import SeaweedStorage 
import tempfile
import logging
import time
import hashlib

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
    print("🔧 [POST-PROCESS] Starting post-processing cleanup...")
    post_start = time.time()
    
    cleaned_data = apply_final_transcript_cleanup(transcript_data)
    
    if speaker_mapping:
        print("👥 [POST-PROCESS] Applying speaker name mapping to merged segments...")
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
    print(f"✅ [POST-PROCESS] Post-processing completed in {post_time:.2f}s")
    
    return cleaned_data

def process(mp3_file_path, withSpeakerAssignment=True, hw=any):
    """
    Process a podcast file from SeaweedFS - OpenSearch only, no file creation.
    
    Args:
        mp3_file_path: Path to MP3 file in SeaweedFS (e.g., "Emily_Interview/interview-14-07-2025.mp3")
        withSpeakerAssignment: Whether to perform speaker diarization
        hw: Hardware configuration
    """
    print(f"🎧 [START] Processing: {mp3_file_path}")
    process_start_time = time.time()
    
    # Extract base name for identification
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    
    # Extract podcast name from ORIGINAL SeaweedFS path for better podcast matching
    podcast_name_from_path = extract_podcast_name_from_path(mp3_file_path)
    print(f"📁 [PATH] Extracted podcast name: '{podcast_name_from_path}'")
    
    # Download MP3 file to temporary location for processing
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        
        print(f"📥 [DOWNLOAD] Downloading MP3 from SeaweedFS...")
        download_start = time.time()
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            print(f"❌ [ERROR] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        download_time = time.time() - download_start
        print(f"✅ [DOWNLOAD] MP3 downloaded to temporary location ({len(mp3_content)} bytes) in {download_time:.2f}s")
        
        # Continue with metadata extraction - PASS ORIGINAL PATH, NOT LOCAL PATH
        print("🔍 [METADATA] Loading podcast metadata...")
        metadata_start = time.time()
        
        # Use original SeaweedFS path for podcast name extraction, local path for audio analysis
        metadata = extract_metadata_with_original_path(local_mp3_path, mp3_file_path)
        
        # If album is still generic, prefer the path-derived name
        if metadata.album in ["Unknown Album", "", "tmpp6sdf56n"]:
            metadata.album = podcast_name_from_path
            print(f"🔧 [METADATA] Ensured album uses path-derived name: '{metadata.album}'")
        
        # Try to find podcast entry using the album name (which now contains the path-derived podcast name)
        podcast = find_podcast_entry(metadata.album)
        metadata_time = time.time() - metadata_start
        print(f"✅ [METADATA] Metadata extraction completed in {metadata_time:.2f}s")
        
        # Create fallback podcast entry if none found
        if not podcast:
            print(f"⚠️ [WARNING] No podcast configuration found for album: '{metadata.album}'")
            print(f"🔧 [FALLBACK] Creating fallback podcast entry using path-derived name: '{podcast_name_from_path}'")
            
            # Create a minimal fallback podcast entry using the path-derived podcast name
            from typesavtey import PodcastEntry, Speaker
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path,  # Use path-derived name as fallback
                description=f"Auto-generated entry for {podcast_name_from_path}",
                language="de",  # Default language
                banner="",  # No banner
                default_speakers=[]  # No predefined speakers
            )
            # Disable speaker assignment since we have no reference speakers
            if withSpeakerAssignment:
                print("🔧 [FALLBACK] Disabling speaker assignment (no reference speakers available)")
                withSpeakerAssignment = False
        
        # Generate unique episode ID
        episode_id = generate_episode_id(mp3_file_path, metadata)
        print(f"🆔 [ID] Generated episode ID: {episode_id}")
        
        # Check if episode already exists in OpenSearch
        print(f"🔍 [CHECK] Checking if episode exists in OpenSearch...")
        check_start = time.time()
        exists = check_episode_exists(episode_id)
        check_time = time.time() - check_start
        
        if exists:
            print(f"⏭️ [SKIP] Episode already exists in OpenSearch (checked in {check_time:.2f}s)")
            print(f"   Episode ID: {episode_id}")
            print(f"   File: {mp3_file_path}")
            return
        
        print(f"✅ [CHECK] Episode not found, proceeding with processing ({check_time:.2f}s)")
        
        # Run word-for-word transcription (no LLM modifications)
        print(f"🎙️ [TRANSCRIPTION] Starting word-for-word transcription pipeline...")
        transcription_start = time.time()
        
        # Get audio duration for performance tracking
        import whisperx
        temp_audio = whisperx.load_audio(local_mp3_path)
        audio_duration = len(temp_audio) / 16000
        del temp_audio  # Free memory
        
        print(f"📊 [AUDIO] Duration: {audio_duration:.1f}s ({audio_duration/60:.1f} minutes)")
        print(f"📝 [MODE] Word-for-word transcription (preserving exact WhisperX output)")
        
        # Run word-for-word transcription (no LLM post-processing)
        transcript = runTranscribe(
            local_mp3_path, 
            withSpeakerAssignment, 
            local_output_dir, 
            hw, 
            enable_post_processing=False  # Disable LLM modifications
        )
        
        transcription_time = time.time() - transcription_start
        realtime_factor = transcription_time / audio_duration
        print(f"✅ [TRANSCRIPTION] Word-for-word pipeline completed in {transcription_time:.2f}s ({realtime_factor:.2f}x realtime)")
        print(f"   📝 Result: Exact WhisperX output with speaker assignments")
        
        # For speaker assignment, we need to handle voice samples from SeaweedFS
        speaker_mapping = {}
        if withSpeakerAssignment and podcast and podcast.default_speakers:
            print(f"🔊 [VOICE SAMPLES] Processing voice samples for {len(podcast.default_speakers)} speakers...")
            # Download voice samples temporarily for processing
            for speaker in podcast.default_speakers:
                if speaker.voice_sample_segment and speaker.voice_sample_segment.file:
                    vs_file = speaker.voice_sample_segment.file
                    vs_base = os.path.splitext(os.path.basename(vs_file))[0]
                    seaweed_vs_path = f"output/{vs_base}/{vs_file}"
                    
                    # Check if voice sample exists in SeaweedFS
                    if storage.file_exists(seaweed_vs_path):
                        # Download to temp location
                        local_vs_dir = os.path.join(temp_dir, "output", vs_base)
                        os.makedirs(local_vs_dir, exist_ok=True)
                        local_vs_path = os.path.join(local_vs_dir, vs_file)
                        
                        vs_content = storage.read_file(seaweed_vs_path)
                        if vs_content:
                            with open(local_vs_path, 'wb') as f:
                                f.write(vs_content)
                            print(f"📥 [DOWNLOAD] Voice sample downloaded: {vs_file}")
                    else:
                        print(f"⚠️ [WARNING] Voice sample not found in SeaweedFS: {seaweed_vs_path}")
            
            # Perform speaker assignment
            print("🎭 [SPEAKER ASSIGNMENT] Starting speaker identification...")
            speaker_start = time.time()
            speaker_mapping = assign_speakers_by_voice_sample(transcript, podcast.default_speakers)
            speaker_time = time.time() - speaker_start
            print(f"✅ [SPEAKER ASSIGNMENT] Completed in {speaker_time:.2f}s")
            print(f"   📊 Speaker mapping: {speaker_mapping}")
        elif withSpeakerAssignment:
            # Still do basic speaker assignment even without reference speakers
            print("🎭 [SPEAKER ASSIGNMENT] Basic speaker diarization (no reference speakers)")
            speaker_start = time.time()
            # Create basic speaker mapping from detected speakers
            segments = transcript.get("segments", [])
            detected_speakers = set(seg.get("speaker") for seg in segments if seg.get("speaker"))
            speaker_mapping = {speaker_id: f"Speaker {speaker_id}" for speaker_id in detected_speakers if speaker_id}
            speaker_time = time.time() - speaker_start
            print(f"✅ [SPEAKER ASSIGNMENT] Basic assignment completed in {speaker_time:.2f}s")
            print(f"   📊 Detected speakers: {list(speaker_mapping.keys())}")
        
        # Apply post-processing cleanup with speaker merger
        print("🔧 [POST-PROCESSING] Applying final cleanup and speaker merging...")
        postprocess_start = time.time()
        transcript = apply_post_processing_cleanup(transcript, speaker_mapping)
        postprocess_time = time.time() - postprocess_start
        print(f"✅ [POST-PROCESSING] Cleanup and merging completed in {postprocess_time:.2f}s")
        
        # Continue with categorization and summarization
        print("🏷️ [CATEGORIZATION] Analyzing content with enhanced categorization...")
        categorize_start = time.time()
        
        # Use enhanced categorization with speaker merging and OpenSearch context
        categorize = categorize_podcast_enhanced(
            transcript,
            model='mistral',
            use_opensearch_context=True,    # Enable OpenSearch-aware categorization
            apply_speaker_merging=False     # Already merged in post-processing
        )
        
        categorize_time = time.time() - categorize_start
        print(f"✅ [CATEGORIZATION] Completed in {categorize_time:.2f}s")
        
        if categorize:
            print(f"   📊 Results:")
            print(f"      - Genre: {categorize.get('genre', 'unknown')}")
            topics = categorize.get('topics', [])
            print(f"      - Topics ({len(topics)}): {topics}")
            public_persons = categorize.get('public_persons', [])
            print(f"      - Public figures ({len(public_persons)}): {public_persons}")
        else:
            print("   ⚠️ Categorization failed, using defaults")
            categorize = {
                "genre": "unknown",
                "topics": [],
                "public_persons": []
            }
        
        print("📝 [SUMMARIZATION] Generating episode summary...")
        summary_start = time.time()
        episodeSummary = summarize_with_ollama(
            transcript, podcast, metadata, withSpeakerAssignment, 
            language=podcast.language if podcast else "de"
        )
        summary_time = time.time() - summary_start
        print(f"✅ [SUMMARIZATION] Episode summary completed in {summary_time:.2f}s")
        
        speakers_section = []
        if withSpeakerAssignment and speaker_mapping:
            print("👥 [SPEAKER SUMMARIES] Generating individual speaker summaries...")
            speaker_summary_start = time.time()
            speaker_summaries = summarize_speaker_opinion_from_transcript(
                transcript, speaker_mapping, episodeSummary
            )
            speaker_summary_time = time.time() - speaker_summary_start
            print(f"✅ [SPEAKER SUMMARIES] Completed in {speaker_summary_time:.2f}s")
            
            for speaker_id, speaker_name in speaker_mapping.items():
                summary = speaker_summaries.get(speaker_name, "")
                speakers_section.append({
                    "id": speaker_id,
                    "name": speaker_name,
                    "summary": summary
                })
                print(f"   👤 {speaker_name}: {len(summary)} characters")
        
        print("📦 [RESULT] Building final result structure...")
        result = Result(
            podcast=podcast,
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary),
            categorize=categorize,
            speakers=speakers_section
        )
        result_dict = asdict(result)
        
        result_dict["episode_id"] = episode_id
        result_dict["source_file"] = mp3_file_path
        
        print("🔍 [OPENSEARCH] Indexing to OpenSearch...")
        index_start = time.time()
        try:
            response = insert_segment(result_dict, episode_id)
            index_time = time.time() - index_start
            print(f"✅ [OPENSEARCH] Successfully indexed in {index_time:.2f}s")
            print(f"   Document ID: {response.get('_id', 'unknown')}")
            print(f"   Index: {response.get('_index', 'unknown')}")
            print(f"   📊 Final podcast name stored: '{podcast.podcast_name}'")
        except Exception as e:
            index_time = time.time() - index_start
            print(f"❌ [OPENSEARCH] Failed to index after {index_time:.2f}s: {e}")
            raise 
        
        total_time = time.time() - process_start_time
        print(f"🎯 [SUMMARY] Total processing time: {total_time:.2f}s")
        print(f"   📊 Breakdown:")
        print(f"      - Download: {download_time:.2f}s ({(download_time/total_time)*100:.1f}%)")
        print(f"      - Existence check: {check_time:.2f}s ({(check_time/total_time)*100:.1f}%)")
        print(f"      - Metadata: {metadata_time:.2f}s ({(metadata_time/total_time)*100:.1f}%)")
        print(f"      - Transcription: {transcription_time:.2f}s ({(transcription_time/total_time)*100:.1f}%)")
        if withSpeakerAssignment and 'speaker_time' in locals():
            print(f"      - Speaker assignment: {speaker_time:.2f}s ({(speaker_time/total_time)*100:.1f}%)")
        print(f"      - Post-processing: {postprocess_time:.2f}s ({(postprocess_time/total_time)*100:.1f}%)")
        print(f"      - Categorization: {categorize_time:.2f}s ({(categorize_time/total_time)*100:.1f}%)")
        print(f"      - Summarization: {summary_time:.2f}s ({(summary_time/total_time)*100:.1f}%)")
        print(f"      - OpenSearch indexing: {index_time:.2f}s ({(index_time/total_time)*100:.1f}%)")
        
        print(f"🎧 [END] Finished processing: {mp3_file_path}")
        print(f"📊 [RESULT] Episode indexed with ID: {episode_id}")
        print(f"📊 [PODCAST] Podcast name: '{podcast.podcast_name}' (for episode fetching)")



def process_all_mp3s_from_seaweed_recursive(bucket="yakhack", input_prefix="", withSpeakerAssignment=True, hw=any):
    """
    Recursively process all MP3 files from SeaweedFS including subdirectories.
    Only creates OpenSearch entries, no file storage.
    
    Args:
        bucket: SeaweedFS bucket/directory name
        input_prefix: Subdirectory within bucket to scan (empty = scan entire bucket)
        withSpeakerAssignment: Whether to perform speaker diarization
        hw: Hardware configuration
    """
    print(f"🌊 [SEAWEED] Scanning bucket '{bucket}' for MP3 files...")
    if input_prefix:
        print(f"   Starting from subdirectory: '{input_prefix}'")
    
    # Test connection first
    print(f"🔗 [TEST] Testing SeaweedFS connection...")
    test_entries = storage.list_files_s3("")
    if not test_entries and input_prefix == "":
        print(f"❌ [ERROR] Cannot connect to SeaweedFS or bucket is empty")
        print(f"   URL: {storage.filer_url}")
        print(f"   Bucket: {storage.bucket}")
        return
    
    # Find all MP3 files recursively
    print(f"🔍 [SCAN] Starting recursive scan...")
    scan_start = time.time()
    mp3_files = storage.find_files_recursive(
        dir_path=input_prefix, 
        file_extensions=['.mp3']
    )
    scan_time = time.time() - scan_start
    
    if not mp3_files:
        print(f"❌ No MP3 files found in SeaweedFS bucket '{bucket}' after {scan_time:.2f}s scan")
        if input_prefix:
            print(f"   Searched in subdirectory: '{input_prefix}'")
        
        # Show what we did find
        all_files = storage.find_files_recursive(dir_path=input_prefix)
        if all_files:
            print(f"📋 Found {len(all_files)} total files:")
            for file_info in all_files[:10]:  # Show first 10
                print(f"   📄 {file_info['path']}")
        return
    
    print(f"📋 Found {len(mp3_files)} MP3 files in {scan_time:.2f}s:")
    
    # Display found files with details
    total_size = 0
    for i, file_info in enumerate(mp3_files, 1):
        size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
        total_size += file_info['size']
        print(f"   {i:2d}. {file_info['path']} ({size_mb:.1f} MB)")
    
    total_size_mb = total_size / (1024 * 1024)
    print(f"📊 Total size: {total_size_mb:.1f} MB")
    print(f"🎯 Processing mode: OpenSearch indexing only (no file creation)")
    print()
    
    # Process each MP3 file
    processed_count = 0
    failed_count = 0
    skipped_count = 0
    total_processing_time = 0
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        file_name = file_info['name']
        
        print(f"🎵 [{i}/{len(mp3_files)}] Processing: {file_path}")
        file_start_time = time.time()
        
        try:
            # Use the file path from SeaweedFS
            process(file_path, withSpeakerAssignment=withSpeakerAssignment, hw=hw)
            file_time = time.time() - file_start_time
            total_processing_time += file_time
            processed_count += 1
            print(f"✅ Successfully processed: {file_name} in {file_time:.2f}s")
            
        except Exception as e:
            file_time = time.time() - file_start_time
            total_processing_time += file_time
            
            # Check if this was a "skip" (already exists) vs real error
            if "already exists" in str(e).lower() or "skip" in str(e).lower():
                skipped_count += 1
                print(f"⏭️ Skipped (already exists): {file_name} in {file_time:.2f}s")
            else:
                failed_count += 1
                logger.error(f"❌ Error processing {file_name} after {file_time:.2f}s: {e}", exc_info=True)
    
    # Final summary
    avg_time = total_processing_time / len(mp3_files) if mp3_files else 0
    print()
    print(f"📊 Processing Summary:")
    print(f"   ✅ Successfully processed: {processed_count}")
    print(f"   ⏭️ Skipped (already exist): {skipped_count}")
    print(f"   ❌ Failed: {failed_count}")
    print(f"   ⏱️  Total time: {total_processing_time:.2f}s")
    print(f"   📊 Average time per file: {avg_time:.2f}s")
    print(f"   📁 Bucket: {bucket}")
    print(f"   🎯 Mode: OpenSearch indexing only")
    if input_prefix:
        print(f"   📂 Subdirectory: {input_prefix}")


def test_seaweed_connection():
    """Test SeaweedFS connection and JWT authentication."""
    print("🧪 [TEST] Testing SeaweedFS connection and authentication...")
    
    # Test connection
    try:
        test_start = time.time()
        entries = storage.list_files_s3("")
        test_time = time.time() - test_start
        print(f"✅ [TEST] Connection successful in {test_time:.2f}s, found {len(entries)} entries")
        
        # Show some entries
        for entry in entries[:3]:
            name = entry.get("Name", "Unknown")
            is_dir = entry.get("Attributes", {}).get("IsDirectory", False)
            print(f"   {'📁' if is_dir else '📄'} {name}")
        
        return True
        
    except Exception as e:
        test_time = time.time() - test_start if 'test_start' in locals() else 0
        print(f"❌ [TEST] Connection failed after {test_time:.2f}s: {e}")
        return False


if __name__ == "__main__":
    print("🚀 Streamlined YakHack Processor - OpenSearch Only")
    print("=" * 55)
    print("🎯 Mode: Direct OpenSearch indexing (no file storage)")
    print("✅ Features: Duplicate detection, speaker merging, enhanced categorization")
    
    # Test OpenSearch connection first
    print("\n🔍 Testing OpenSearch connection...")
    opensearch_ok, opensearch_msg = test_opensearch_connection()
    if not opensearch_ok:
        print("❌ Cannot connect to OpenSearch. Please check:")
        print("   1. OpenSearch is running and accessible")
        print("   2. Credentials are correct in .env file")
        print("   3. Network connectivity")
        print(f"   Error: {opensearch_msg}")
        exit(1)
    
    # Test SeaweedFS connection
    print("\n🌊 Testing SeaweedFS connection...")
    if not test_seaweed_connection():
        print("❌ Cannot connect to SeaweedFS. Please check:")
        print("   1. SeaweedFS is running")
        print("   2. JWT secret key is correct")
        print("   3. Network connectivity")
        exit(1)
    
    # Check Ollama
    print("\n🤖 Testing Ollama connection...")
    ollama_start = time.time()
    ollamaRunning = check_ollama_and_models()
    ollama_time = time.time() - ollama_start
    if not ollamaRunning:
        print(f"❌ Ollama check failed after {ollama_time:.2f}s")
        exit(1)
    else:
        print(f"✅ Ollama ready in {ollama_time:.2f}s")
    
    # Detect hardware
    print("\n🔧 Detecting hardware...")
    hw_start = time.time()
    hw = detect_hardware()
    hw_time = time.time() - hw_start
    print(f"✅ Hardware detection completed in {hw_time:.2f}s")
    
    # Process MP3 files
    print("\n🎵 Starting streamlined MP3 processing...")
    print(f"   Hardware: {hw.device}")
    print(f"   Batch size: {hw.batch_size}")
    print(f"   Compute type: {hw.compute_type}")
    print(f"   Speaker assignment: Enabled")
    print(f"   🔗 Speaker merging: Enabled")
    print(f"   💾 File storage: Disabled")
    print(f"   🔍 OpenSearch only: Enabled")
    print(f"   ✅ Duplicate detection: Enabled")
    print()
    
    processing_start = time.time()
    process_all_mp3s_from_seaweed_recursive(
        bucket="yakhack",
        input_prefix="",  # Empty = scan entire bucket
        withSpeakerAssignment=True,
        hw=hw
    )
    total_processing_time = time.time() - processing_start
    print(f"\n🎯 All processing completed in {total_processing_time:.2f}s")