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

# Initialize SeaweedFS storage
storage = SeaweedStorage(
os.getenv("SEAWEED_MASTER_URL", "http://localhost:8888"),
"yakhack"
)

def process(mp3_file_path, withSpeakerAssignment=True, hw=any):
    """
    Process a podcast file from SeaweedFS.
    
    Args:
        mp3_file_path: Path to MP3 file in SeaweedFS (e.g., "input/podcast1.mp3")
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
        print(f"✅ [DOWNLOAD] MP3 downloaded to temporary location")
        
        # Run transcription (this will create local files)
        transcript = runTranscribe(local_mp3_path, withSpeakerAssignment, local_output_dir, hw)
        
        # Upload transcript to SeaweedFS
        transcript_filename = "transcript.json" if withSpeakerAssignment else "raw_transcript.json"
        transcript_path = f"{seaweed_output_dir}/{transcript_filename}"
        storage.save_json(transcript_path, transcript)
        print(f"📤 [UPLOAD] Transcript uploaded to SeaweedFS: {transcript_path}")
        
        # Upload WAV file if it was created
        wav_filename = f"{base}.wav"
        local_wav_path = os.path.join(local_output_dir, wav_filename)
        if os.path.exists(local_wav_path):
            seaweed_wav_path = f"{seaweed_output_dir}/{wav_filename}"
            storage.save_file_from_path(local_wav_path, seaweed_wav_path, "audio/wav")
            print(f"📤 [UPLOAD] WAV file uploaded to SeaweedFS: {seaweed_wav_path}")
        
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
        storage.save_json(final_json_path, result_dict)
        print(f"📤 [UPLOAD] Final result uploaded to SeaweedFS: {final_json_path}")
        
        # Index to OpenSearch
        insert_segment(result_dict)
        print(f"🎧 [END] Finished processing: {mp3_file_path}")

def process_all_mp3s_from_seaweed(input_prefix="input/", withSpeakerAssignment=True, hw=any):
    """
    Process all MP3 files from SeaweedFS.
    
    Args:
        input_prefix: Prefix path in SeaweedFS where MP3 files are stored
        withSpeakerAssignment: Whether to perform speaker diarization
        hw: Hardware configuration
    """
    print(f"🔍 [SCAN] Looking for MP3 files in SeaweedFS with prefix: {input_prefix}")
    
    # List all files in the input directory
    files = storage.list_files(input_prefix)
    mp3_files = [f for f in files if f.lower().endswith(".mp3")]
    
    if not mp3_files:
        print(f"❌ No MP3 files found in SeaweedFS under {input_prefix}")
        return
    
    print(f"📋 Found {len(mp3_files)} MP3 files: {mp3_files}")
    
    for mp3_file in mp3_files:
        try:
            process(mp3_file, withSpeakerAssignment=withSpeakerAssignment, hw=hw)
        except Exception as e:
            logger.error(f"❌ Error processing {mp3_file}: {e}", exc_info=True)

def upload_local_mp3s_to_seaweed(local_dir=INPUT_DIR, seaweed_prefix="input/"):
    """
    Upload MP3 files from local directory to SeaweedFS.
    
    Args:
        local_dir: Local directory containing MP3 files
        seaweed_prefix: Prefix path in SeaweedFS where files should be uploaded
    """
    if not os.path.exists(local_dir):
        print(f"❌ Local directory does not exist: {local_dir}")
        return
    
    mp3_files = [
        f for f in os.listdir(local_dir)
        if f.lower().endswith(".mp3")
    ]
    
    if not mp3_files:
        print(f"❌ No MP3 files found in {local_dir}")
        return
    
    print(f"📤 Uploading {len(mp3_files)} MP3 files to SeaweedFS...")
    
    for mp3_file in mp3_files:
        local_path = os.path.join(local_dir, mp3_file)
        seaweed_path = f"{seaweed_prefix}{mp3_file}"
        
        if storage.file_exists(seaweed_path):
            print(f"⏭️ [SKIP] Already exists in SeaweedFS: {seaweed_path}")
            continue
        
        success = storage.save_file_from_path(
            local_path, seaweed_path, "audio/mpeg",
            metadata={"source": "local_upload"}
        )
        
        if success:
            print(f"✅ [UPLOAD] {mp3_file} -> {seaweed_path}")
        else:
            print(f"❌ [ERROR] Failed to upload {mp3_file}")

if __name__ == "__main__":
    # Check Ollama
    ollamaRunning = check_ollama_and_models()
    if not ollamaRunning:
        exit(1)
    
    # Detect hardware
    hw = detect_hardware()
    
    # Option 1: Upload local MP3s to SeaweedFS first (one-time migration)
    # upload_local_mp3s_to_seaweed(INPUT_DIR, "input/")
    
    # Option 2: Process MP3s directly from SeaweedFS
    process_all_mp3s_from_seaweed("input/", withSpeakerAssignment=True, hw=hw)