import os
import json
from opensearch import insert_segment
from transcription import runTranscribe
from metadata import extract_metadata, find_podcast_entry
from audio_utils import assign_speakers_by_voice_sample
from summarization import categorize_podcast, summarize_with_ollama, summarize_speaker_opinion_from_transcript
from hardware import check_ollama_and_models, detect_hardware
from config import OUTPUT_DIR, INPUT_DIR
from typesavtey import Result, EpisodeSummary
from dataclasses import asdict
from seaweed_storage import SeaweedStorage 
import tempfile
import logging

# Initialize logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize SeaweedFS storage with JWT authentication
storage = SeaweedStorage()

def process(mp3_file_path, withSpeakerAssignment=True, hw=any):
    """
    Process a podcast file from SeaweedFS.
    
    Args:
        mp3_file_path: Path to MP3 file in SeaweedFS (e.g., "LANZ_PRECHT/podcast1.mp3")
        withSpeakerAssignment: Whether to perform speaker diarization
        hw: Hardware configuration
    """
    print(f"🎧 [START] Processing: {mp3_file_path}")
    
    # Extract base name for output directory
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    seaweed_output_dir = f"output/{base}"
    
    # Create output directory in SeaweedFS
    storage.create_directory(seaweed_output_dir)
    
    # Check if already processed
    final_json_path = f"{seaweed_output_dir}/final.json"
    if storage.file_exists(final_json_path):
        print(f"⏭️ [SKIP] Already processed: {final_json_path}")
        return
    
    # Download MP3 file to temporary location for processing
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        
        print(f"📥 [DOWNLOAD] Downloading MP3 from SeaweedFS...")
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            print(f"❌ [ERROR] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        print(f"✅ [DOWNLOAD] MP3 downloaded to temporary location ({len(mp3_content)} bytes)")
        
        # Run transcription (this will create local files)
        transcript = runTranscribe(local_mp3_path, withSpeakerAssignment, local_output_dir, hw)
        
        # Upload transcript to SeaweedFS
        transcript_filename = "transcript.json" if withSpeakerAssignment else "raw_transcript.json"
        transcript_path = f"{seaweed_output_dir}/{transcript_filename}"
        if storage.save_json(transcript_path, transcript):
            print(f"📤 [UPLOAD] Transcript uploaded to SeaweedFS: {transcript_path}")
        else:
            print(f"❌ [ERROR] Failed to upload transcript: {transcript_path}")
        
        # Upload WAV file if it was created
        wav_filename = f"{base}.wav"
        local_wav_path = os.path.join(local_output_dir, wav_filename)
        if os.path.exists(local_wav_path):
            seaweed_wav_path = f"{seaweed_output_dir}/{wav_filename}"
            if storage.save_file_from_path(local_wav_path, seaweed_wav_path, "audio/wav"):
                print(f"📤 [UPLOAD] WAV file uploaded to SeaweedFS: {seaweed_wav_path}")
            else:
                print(f"❌ [ERROR] Failed to upload WAV file: {seaweed_wav_path}")
        
        # Continue with metadata extraction and processing
        print("🔍 [START] Loading podcast metadata...")
        metadata = extract_metadata(local_mp3_path)
        podcast = find_podcast_entry(metadata.album)
        
        # For speaker assignment, we need to handle voice samples from SeaweedFS
        if withSpeakerAssignment and podcast and podcast.default_speakers:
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
        
        # Perform speaker assignment
        speaker_mapping = {}
        if withSpeakerAssignment and podcast:
            speaker_mapping = assign_speakers_by_voice_sample(transcript, podcast.default_speakers)
        
        # Continue with categorization and summarization
        categorize = categorize_podcast(transcript)
        episodeSummary = summarize_with_ollama(
            transcript, podcast, metadata, withSpeakerAssignment, 
            language=podcast.language if podcast else "de"
        )
        
        speakers_section = []
        if withSpeakerAssignment and speaker_mapping:
            speaker_summaries = summarize_speaker_opinion_from_transcript(
                transcript, speaker_mapping, episodeSummary
            )
            print(speaker_summaries)
            for speaker_id, speaker_name in speaker_mapping.items():
                summary = speaker_summaries.get(speaker_name, "")
                speakers_section.append({
                    "id": speaker_id,
                    "name": speaker_name,
                    "summary": summary
                })
        
        # Build result
        result = Result(
            podcast=podcast,
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary),
            categorize=categorize,
            speakers=speakers_section
        )
        result_dict = asdict(result)
        
        # Save final result to SeaweedFS
        if storage.save_json(final_json_path, result_dict):
            print(f"📤 [UPLOAD] Final result uploaded to SeaweedFS: {final_json_path}")
        else:
            print(f"❌ [ERROR] Failed to upload final result: {final_json_path}")
        
        # Index to OpenSearch
        try:
            insert_segment(result_dict)
            print(f"🔍 [OPENSEARCH] Successfully indexed to OpenSearch")
        except Exception as e:
            print(f"❌ [OPENSEARCH] Failed to index: {e}")
        
        print(f"🎧 [END] Finished processing: {mp3_file_path}")


def process_all_mp3s_from_seaweed_recursive(bucket="yakhack", input_prefix="", withSpeakerAssignment=True, hw=any):
    """
    Recursively process all MP3 files from SeaweedFS including subdirectories.
    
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
    mp3_files = storage.find_files_recursive(
        dir_path=input_prefix, 
        file_extensions=['.mp3']
    )
    
    if not mp3_files:
        print(f"❌ No MP3 files found in SeaweedFS bucket '{bucket}'")
        if input_prefix:
            print(f"   Searched in subdirectory: '{input_prefix}'")
        
        # Show what we did find
        all_files = storage.find_files_recursive(dir_path=input_prefix)
        if all_files:
            print(f"📋 Found {len(all_files)} total files:")
            for file_info in all_files[:10]:  # Show first 10
                print(f"   📄 {file_info['path']}")
        return
    
    print(f"📋 Found {len(mp3_files)} MP3 files:")
    
    # Display found files with details
    total_size = 0
    for i, file_info in enumerate(mp3_files, 1):
        size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
        total_size += file_info['size']
        print(f"   {i:2d}. {file_info['path']} ({size_mb:.1f} MB)")
    
    total_size_mb = total_size / (1024 * 1024)
    print(f"📊 Total size: {total_size_mb:.1f} MB")
    print()
    
    # Process each MP3 file
    processed_count = 0
    failed_count = 0
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        file_name = file_info['name']
        
        print(f"🎵 [{i}/{len(mp3_files)}] Processing: {file_path}")
        
        try:
            # Use the file path from SeaweedFS
            process(file_path, withSpeakerAssignment=withSpeakerAssignment, hw=hw)
            processed_count += 1
            print(f"✅ Successfully processed: {file_name}")
            
        except Exception as e:
            failed_count += 1
            logger.error(f"❌ Error processing {file_name}: {e}", exc_info=True)
    
    print()
    print(f"📊 Processing Summary:")
    print(f"   ✅ Successfully processed: {processed_count}")
    print(f"   ❌ Failed: {failed_count}")
    print(f"   📁 Bucket: {bucket}")
    if input_prefix:
        print(f"   📂 Subdirectory: {input_prefix}")


def test_seaweed_connection():
    """Test SeaweedFS connection and JWT authentication."""
    print("🧪 [TEST] Testing SeaweedFS connection and authentication...")
    
    # Test connection
    try:
        entries = storage.list_files_s3("")
        print(f"✅ [TEST] Connection successful, found {len(entries)} entries")
        
        # Show some entries
        for entry in entries[:3]:
            name = entry.get("Name", "Unknown")
            is_dir = entry.get("Attributes", {}).get("IsDirectory", False)
            print(f"   {'📁' if is_dir else '📄'} {name}")
        
        return True
        
    except Exception as e:
        print(f"❌ [TEST] Connection failed: {e}")
        return False


if __name__ == "__main__":
    print("🚀 SeaweedFS Podcast Processor with JWT Authentication")
    print("=" * 60)
    
    # Test connection first
    if not test_seaweed_connection():
        print("❌ Cannot connect to SeaweedFS. Please check:")
        print("   1. SeaweedFS is running")
        print("   2. JWT secret key is correct")
        print("   3. Network connectivity")
        exit(1)
    
    # Check Ollama
    ollamaRunning = check_ollama_and_models()
    if not ollamaRunning:
        exit(1)
    
    # Detect hardware
    hw = detect_hardware()
    
    # Process MP3 files
    print("\n🎵 Starting MP3 processing...")
    process_all_mp3s_from_seaweed_recursive(
        bucket="yakhack",
        input_prefix="",  # Empty = scan entire bucket
        withSpeakerAssignment=True,
        hw=hw
    )