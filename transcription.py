import whisperx
from whisperx.diarize import DiarizationPipeline
import os
import json
import time
from config import HUGGING_FACE_TOKEN, OUTPUT_DIR
from audio_utils import mp3_to_wav
from speakerMerger import apply_final_transcript_cleanup

def format_seconds(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}"

def transcribe(audio_file, hw):
    print(f"📝 [START] Transcribing audio: {audio_file}")
   
    language = "de"
   
    print(f"🌐 [STEP] Loading WhisperX model (large-v2) for language: {language} (device: {hw.device}, compute_type: {hw.compute_type})")
    model = whisperx.load_model("large-v2", hw.device, compute_type=hw.compute_type, language=language)
    print("✅ [STEP] Model loaded.")

    print(f"🔊 [STEP] Loading audio file: {audio_file}")
    audio = whisperx.load_audio(audio_file)
    print("✅ [STEP] Audio loaded.")

    print("📝 [STEP] Running transcription...")
    result = model.transcribe(audio, batch_size=hw.batch_size)
    print("✅ [STEP] Transcription complete.")

    print(f"🔗 [STEP] Loading alignment model for language: {language}")
    model_a, metadata = whisperx.load_align_model(language_code=language, device=hw.device)
    print("✅ [STEP] Alignment model loaded.")

    print("🔗 [STEP] Aligning transcription segments...")
    result = whisperx.align(result["segments"], model_a, metadata, audio, hw.device, return_char_alignments=False)
    print("✅ [STEP] Alignment complete.")

    # Apply final cleanup and segment merging
    print("🧹 [STEP] Applying final transcript cleanup...")
    cleanup_start = time.time()
    result = apply_final_transcript_cleanup(result)
    cleanup_time = time.time() - cleanup_start
    print(f"✅ [STEP] Transcript cleanup complete in {cleanup_time:.2f}s")

    return audio, result

def transcribeWithSpeakerAssignment(audio_file, hw):
    print(f"📝 [START] Transcribing with speaker assignment: {audio_file}")
    
    # Get audio duration for progress estimation
    audio_temp = whisperx.load_audio(audio_file)
    audio_duration_sec = len(audio_temp) / 16000
    print(f"📊 [INFO] Audio duration: {format_seconds(audio_duration_sec)}")
    
    # Phase 1: Basic transcription
    print("🎯 [PHASE 1/4] Running basic transcription...")
    transcription_start = time.time()
    audio, plainTranscribe = transcribe(audio_file, hw)
    transcription_time = time.time() - transcription_start
    print(f"✅ [PHASE 1/4] Base transcription complete in {transcription_time:.2f}s")
    print(f"   📊 Found {len(plainTranscribe.get('segments', []))} segments")

    # Phase 2: Speaker diarization
    print("🎯 [PHASE 2/4] Speaker diarization...")
    diarization_start = time.time()
    
    print("🔄 [STEP] Initializing diarization pipeline...")
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw.device)
    print("✅ [STEP] Diarization pipeline initialized.")

    print("🔄 [STEP] Running diarization...")
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    diarization_time = time.time() - diarization_start
    diarize_realtime_factor = diarization_time / audio_duration_sec
    
    print(f"✅ [PHASE 2/4] Diarization complete in {diarization_time:.2f}s ({diarize_realtime_factor:.2f}x realtime)")
    print(f"   📊 Detected speakers/segments: {len(diarize_segments) if hasattr(diarize_segments, '__len__') else 'unknown'}")

    # Phase 3: Speaker assignment
    print("🎯 [PHASE 3/4] Assigning speakers to words...")
    assignment_start = time.time()
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    assignment_time = time.time() - assignment_start
    print(f"✅ [PHASE 3/4] Speaker assignment complete in {assignment_time:.2f}s")
    print(f"   📊 Result structure: {list(result.keys())}")

    # Phase 4: Final cleanup and segment merging
    print("🎯 [PHASE 4/4] Final transcript cleanup and segment merging...")
    cleanup_start = time.time()
    result = apply_final_transcript_cleanup(result)
    cleanup_time = time.time() - cleanup_start
    print(f"✅ [PHASE 4/4] Transcript cleanup complete in {cleanup_time:.2f}s")

    # Final summary
    total_time = transcription_time + diarization_time + assignment_time + cleanup_time
    print(f"🎯 [FINAL SUMMARY] Complete pipeline finished in {total_time:.2f}s")
    print(f"   📊 Breakdown:")
    print(f"      - Transcription: {transcription_time:.2f}s ({(transcription_time/total_time)*100:.1f}%)")
    print(f"      - Diarization: {diarization_time:.2f}s ({(diarization_time/total_time)*100:.1f}%)")
    print(f"      - Speaker assignment: {assignment_time:.2f}s ({(assignment_time/total_time)*100:.1f}%)")
    print(f"      - Cleanup & merging: {cleanup_time:.2f}s ({(cleanup_time/total_time)*100:.1f}%)")
    print(f"   🚀 Overall performance: {total_time/audio_duration_sec:.2f}x realtime")
    print(f"   📝 Result: Exact WhisperX output with speaker assignments")

    return result

def runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw, enable_post_processing=False):
    """
    Main transcription function - word-for-word output (no LLM modifications by default).
    
    Args:
        mp3_file: Input MP3 file path
        withSpeakerAssignment: Whether to perform speaker diarization
        fullPath: Output directory path
        hw: Hardware configuration
        enable_post_processing: Whether to run language model post-processing (DISABLED by default)
    """
    print(f"🎵 [START] Word-for-word processing: {mp3_file}")
    print(f"   Output directory: {fullPath}")
    print(f"   Speaker assignment: {'Enabled' if withSpeakerAssignment else 'Disabled'}")
    print(f"   Post-processing: {'Enabled (LLM modifications)' if enable_post_processing else 'Disabled (preserving exact WhisperX output)'}")
    print(f"   Hardware: {hw.device} (batch_size: {hw.batch_size}, compute_type: {hw.compute_type})")
    
    # Convert MP3 to WAV
    wav_conversion_start = time.time()
    wav_file = mp3_to_wav(mp3_file, fullPath)
    wav_conversion_time = time.time() - wav_conversion_start
    print(f"✅ [CONVERT] MP3 to WAV conversion completed in {wav_conversion_time:.2f}s")
    
    if withSpeakerAssignment:
        output_path = f"{fullPath}/transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        
        print(f"🗣️ [MODE] Running transcription with speaker assignment")
        result = transcribeWithSpeakerAssignment(wav_file, hw)
        print(f"✅ [DONE] Speaker assignment transcription complete")
        return result
    else:
        output_path = f"{fullPath}/raw_transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        
        print(f"📝 [MODE] Running basic transcription")
        _, result = transcribe(wav_file, hw)
        print(f"✅ [DONE] Basic transcription complete")
        return result