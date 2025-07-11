import whisperx
from whisperx.diarize import DiarizationPipeline
import os
import json
from config import HUGGING_FACE_TOKEN, OUTPUT_DIR
from audio_utils import mp3_to_wav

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
    model = whisperx.load_model("large-v2", hw.device, compute_type=hw.compute_type, language=language)
    print("✅ [STEP] Model loaded.")

    print(f"🔊 [STEP] Loading audio file: {audio_file}")
    # audio already loaded above
    print(f"✅ [STEP] Audio loaded. [DEBUG] Audio dtype: {type(audio)}, shape: {getattr(audio, 'shape', 'N/A')}")

    # --- CHUNKED TRANSCRIPTION ---
    print("📝 [STEP] Running chunked transcription...")
    chunk_length_sec = 60
    audio_chunks = chunk_audio(audio, sample_rate=sample_rate, chunk_length_sec=chunk_length_sec)
    all_segments = []
    for idx, chunk in enumerate(audio_chunks):
        print(f"🔄 [PROGRESS] Transcribing chunk {idx+1}/{len(audio_chunks)} ({len(chunk)/sample_rate:.1f}s)")
        chunk_result = model.transcribe(chunk, batch_size=hw.batch_size)
        # Offset segment times for each chunk
        offset = idx * chunk_length_sec
        for seg in chunk_result['segments']:
            seg['start'] += offset
            seg['end'] += offset
        all_segments.extend(chunk_result['segments'])
    print("✅ [STEP] Chunked transcription complete.")

    # Reconstruct result dict for downstream compatibility
    result = {"segments": all_segments}

    print(f"🔗 [STEP] Loading alignment model for language: {language}")
    model_a, metadata = whisperx.load_align_model(language_code=language, device=hw.device)
    print("✅ [STEP] Alignment model loaded.")

    print("🔗 [STEP] Aligning transcription segments...")
    result = whisperx.align(result["segments"], model_a, metadata, audio, hw.device, return_char_alignments=False)
    print(f"✅ [STEP] Alignment complete. [DEBUG] Result keys: {list(result.keys())}")

    return audio, result

def transcribeWithSpeakerAssignment(audio_file, hw):
    print(f"📝 [START] Transcribing with speaker assignment: {audio_file}")
    audio, plainTranscribe = transcribe(audio_file, hw)
    print(f"✅ [STEP] Base transcription complete. [DEBUG] Segments: {len(plainTranscribe.get('segments', []))}")

    print("🔄 [STEP] Initializing diarization pipeline...")
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw.device)
    print("✅ [STEP] Diarization pipeline initialized.")

    print("🔄 [STEP] Running diarization...")
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    print(f"✅ [STEP] Diarization complete. [DEBUG] Segments found: {len(diarize_segments)}")

    print("🔄 [STEP] Assigning speakers to words...")
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    print(f"✅ [STEP] Speaker assignment complete. [DEBUG] Result keys: {list(result.keys())}")

    return result

def runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw):
    mp3_to_wav(mp3_file, fullPath)
    if withSpeakerAssignment:
        output_path = f"{fullPath}/transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"🗣️ [MODE] Running with speaker assignment for: {mp3_file}")
        result = transcribeWithSpeakerAssignment(mp3_file, hw)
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
        _, result = transcribe(mp3_file, hw)
        print(f"✅ [DONE] Plain transcription complete for: {mp3_file}")
        return result
