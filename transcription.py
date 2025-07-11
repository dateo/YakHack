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

def estimate_transcription_time(audio_duration_sec, realtime_factor=0.5):
    """
    Estimate transcription time.
    - realtime_factor: <1 means faster than real time, >1 means slower.
    - For Whisper large-v2 on a good GPU, 0.3-0.6 is realistic.
    """
    return audio_duration_sec * realtime_factor

def chunk_audio(audio, sample_rate=16000, chunk_length_sec=60):
    chunk_size = sample_rate * chunk_length_sec
    total_samples = len(audio)
    chunks = []
    for start in range(0, total_samples, chunk_size):
        end = min(start + chunk_size, total_samples)
        chunks.append(audio[start:end])
    return chunks

class ProgressTracker:
    """Track progress for long-running operations."""
    
    def __init__(self, total_steps, operation_name="Operation"):
        self.total_steps = total_steps
        self.current_step = 0
        self.operation_name = operation_name
        self.start_time = time.time()
        self.step_times = []
    
    def update(self, step_description="", increment=1):
        self.current_step += increment
        current_time = time.time()
        elapsed = current_time - self.start_time
        self.step_times.append(elapsed)
        
        # Calculate progress percentage
        progress = (self.current_step / self.total_steps) * 100
        
        # Estimate remaining time
        if len(self.step_times) > 1:
            avg_time_per_step = elapsed / self.current_step
            remaining_steps = self.total_steps - self.current_step
            eta = remaining_steps * avg_time_per_step
            eta_str = format_seconds(eta)
        else:
            eta_str = "calculating..."
        
        print(f"🔄 [{self.operation_name}] Step {self.current_step}/{self.total_steps} ({progress:.1f}%) - {step_description}")
        print(f"   ⏱️  Elapsed: {format_seconds(elapsed)} | ETA: {eta_str}")

def transcribe(audio_file, hw):
    print(f"📝 [START] Transcribing audio: {audio_file}")

    # --- PRE-TRANSCRIPTION STATS ---
    file_size_mb = os.path.getsize(audio_file) / (1024 * 1024)
    audio = whisperx.load_audio(audio_file)
    sample_rate = 16000  # adjust if needed
    audio_duration_sec = len(audio) / sample_rate
    print(f"📊 [STATS] File size: {file_size_mb:.2f} MB")
    print(f"📊 [STATS] Audio duration: {audio_duration_sec:.1f} sec ({format_seconds(audio_duration_sec)})")

    # Estimate transcription time (adjust factor for your hardware)
    estimated_time = estimate_transcription_time(audio_duration_sec, realtime_factor=0.5)
    print(f"⏳ [ESTIMATE] Transcription will take ~{estimated_time:.1f} sec (~{format_seconds(estimated_time)}) on {hw.device}, model large-v2")

    language = "de"
    print(f"🌐 [STEP] Loading WhisperX model (large-v2) for language: {language} (device: {hw.device}, compute_type: {hw.compute_type})")
    model_start = time.time()
    model = whisperx.load_model("large-v2", hw.device, compute_type=hw.compute_type, language=language)
    model_load_time = time.time() - model_start
    print(f"✅ [STEP] Model loaded in {model_load_time:.2f} seconds.")

    print(f"🔊 [STEP] Audio file already loaded. Audio dtype: {type(audio)}, length: {len(audio)} samples")

    # --- CHUNKED TRANSCRIPTION ---
    print("📝 [STEP] Running chunked transcription...")
    chunk_length_sec = 60
    audio_chunks = chunk_audio(audio, sample_rate=sample_rate, chunk_length_sec=chunk_length_sec)
    
    # Initialize progress tracker
    total_steps = len(audio_chunks) + 2  # +2 for alignment steps
    progress = ProgressTracker(total_steps, "Transcription")
    
    all_segments = []
    transcription_start = time.time()
    
    for idx, chunk in enumerate(audio_chunks):
        chunk_start = time.time()
        chunk_duration = len(chunk) / sample_rate
        progress.update(f"Transcribing chunk {idx+1}/{len(audio_chunks)} ({chunk_duration:.1f}s)")
        
        chunk_result = model.transcribe(chunk, batch_size=hw.batch_size)
        
        # Offset segment times for each chunk
        offset = idx * chunk_length_sec
        for seg in chunk_result['segments']:
            seg['start'] += offset
            seg['end'] += offset
        all_segments.extend(chunk_result['segments'])
        
        chunk_time = time.time() - chunk_start
        realtime_factor_actual = chunk_time / chunk_duration
        print(f"   📊 Chunk {idx+1} completed in {chunk_time:.2f}s (realtime factor: {realtime_factor_actual:.2f}x)")
    
    transcription_time = time.time() - transcription_start
    total_realtime_factor = transcription_time / audio_duration_sec
    print(f"✅ [STEP] Chunked transcription complete in {transcription_time:.2f}s (overall realtime factor: {total_realtime_factor:.2f}x)")

    # Reconstruct result dict for downstream compatibility
    result = {"segments": all_segments}

    progress.update("Loading alignment model")
    print(f"🔗 [STEP] Loading alignment model for language: {language}")
    align_model_start = time.time()
    model_a, metadata = whisperx.load_align_model(language_code=language, device=hw.device)
    align_model_time = time.time() - align_model_start
    print(f"✅ [STEP] Alignment model loaded in {align_model_time:.2f} seconds.")

    progress.update("Aligning transcription segments")
    print("🔗 [STEP] Aligning transcription segments...")
    align_start = time.time()
    result = whisperx.align(result["segments"], model_a, metadata, audio, hw.device, return_char_alignments=False)
    align_time = time.time() - align_start
    print(f"✅ [STEP] Alignment complete in {align_time:.2f}s. Result keys: {list(result.keys())}")

    # Apply final cleanup and segment merging
    print("🧹 [STEP] Applying final transcript cleanup...")
    cleanup_start = time.time()
    result = apply_final_transcript_cleanup(result)
    cleanup_time = time.time() - cleanup_start
    print(f"✅ [STEP] Transcript cleanup complete in {cleanup_time:.2f}s")

    total_time = time.time() - transcription_start + model_load_time + cleanup_time
    print(f"🎯 [SUMMARY] Total transcription time: {total_time:.2f}s for {audio_duration_sec:.1f}s audio")
    print(f"   📊 Overall performance: {total_time/audio_duration_sec:.2f}x realtime")

    return audio, result

def transcribeWithSpeakerAssignment(audio_file, hw):
    print(f"📝 [START] Transcribing with speaker assignment: {audio_file}")
    
    # Get audio duration for progress estimation
    audio_temp = whisperx.load_audio(audio_file)
    audio_duration_sec = len(audio_temp) / 16000
    print(f"📊 [INFO] Audio duration: {format_seconds(audio_duration_sec)}")
    
    # Step 1: Basic transcription
    print("🎯 [PHASE 1/3] Running basic transcription...")
    transcription_start = time.time()
    audio, plainTranscribe = transcribe(audio_file, hw)
    transcription_time = time.time() - transcription_start
    print(f"✅ [PHASE 1/3] Base transcription complete in {transcription_time:.2f}s")
    print(f"   📊 Found {len(plainTranscribe.get('segments', []))} segments")

    # Step 2: Speaker diarization
    print("🎯 [PHASE 2/3] Running speaker diarization...")
    print("🔄 [STEP] Initializing diarization pipeline...")
    diarize_init_start = time.time()
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw.device)
    diarize_init_time = time.time() - diarize_init_start
    print(f"✅ [STEP] Diarization pipeline initialized in {diarize_init_time:.2f}s")

    print("🔄 [STEP] Running diarization (this may take a while)...")
    diarize_start = time.time()
    
    # Estimate diarization time (usually slower than transcription)
    estimated_diarize_time = audio_duration_sec * 0.8  # Rough estimate
    print(f"⏳ [ESTIMATE] Diarization estimated to take ~{format_seconds(estimated_diarize_time)}")
    
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    diarize_time = time.time() - diarize_start
    diarize_realtime_factor = diarize_time / audio_duration_sec
    
    print(f"✅ [STEP] Diarization complete in {diarize_time:.2f}s ({diarize_realtime_factor:.2f}x realtime)")
    print(f"   📊 Detected speakers/segments: {len(diarize_segments) if hasattr(diarize_segments, '__len__') else 'unknown'}")

    # Step 3: Speaker assignment
    print("🎯 [PHASE 3/3] Assigning speakers to words...")
    assignment_start = time.time()
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    assignment_time = time.time() - assignment_start
    print(f"✅ [PHASE 3/3] Speaker assignment complete in {assignment_time:.2f}s")
    print(f"   📊 Result structure: {list(result.keys())}")

    # Step 4: Final cleanup and segment merging
    print("🎯 [PHASE 4/4] Final transcript cleanup and segment merging...")
    cleanup_start = time.time()
    result = apply_final_transcript_cleanup(result)
    cleanup_time = time.time() - cleanup_start
    print(f"✅ [PHASE 4/4] Transcript cleanup complete in {cleanup_time:.2f}s")

    # Final summary
    total_time = transcription_time + diarize_init_time + diarize_time + assignment_time + cleanup_time
    print(f"🎯 [FINAL SUMMARY] Complete pipeline finished in {total_time:.2f}s")
    print(f"   📊 Breakdown:")
    print(f"      - Transcription: {transcription_time:.2f}s ({(transcription_time/total_time)*100:.1f}%)")
    print(f"      - Diarization setup: {diarize_init_time:.2f}s ({(diarize_init_time/total_time)*100:.1f}%)")
    print(f"      - Diarization: {diarize_time:.2f}s ({(diarize_time/total_time)*100:.1f}%)")
    print(f"      - Speaker assignment: {assignment_time:.2f}s ({(assignment_time/total_time)*100:.1f}%)")
    print(f"      - Cleanup & merging: {cleanup_time:.2f}s ({(cleanup_time/total_time)*100:.1f}%)")
    print(f"   🚀 Overall performance: {total_time/audio_duration_sec:.2f}x realtime")

    return result

def runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw):
    print(f"🎵 [START] Processing: {mp3_file}")
    print(f"   Output directory: {fullPath}")
    print(f"   Speaker assignment: {'Enabled' if withSpeakerAssignment else 'Disabled'}")
    print(f"   Hardware: {hw.device} (batch_size: {hw.batch_size}, compute_type: {hw.compute_type})")
    
    # Convert MP3 to WAV
    wav_conversion_start = time.time()
    wav_file = mp3_to_wav(mp3_file, fullPath)
    wav_conversion_time = time.time() - wav_conversion_start
    print(f"✅ [STEP] MP3 to WAV conversion completed in {wav_conversion_time:.2f}s")
    
    if withSpeakerAssignment:
        output_path = f"{fullPath}/transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"🗣️ [MODE] Running with speaker assignment for: {mp3_file}")
        result = transcribeWithSpeakerAssignment(wav_file, hw)
        print(f"✅ [DONE] Speaker assignment transcription complete for: {mp3_file}")
        return result
    else:
        output_path = f"{fullPath}/raw_transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"📝 [MODE] Running plain transcription for: {mp3_file}")
        _, result = transcribe(wav_file, hw)
        print(f"✅ [DONE] Plain transcription complete for: {mp3_file}")
        return result