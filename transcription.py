import whisperx
from whisperx.diarize import DiarizationPipeline
import os
import json
from config import HUGGING_FACE_TOKEN, OUTPUT_DIR
from audio_utils import mp3_to_wav

def transcribe(audio_file, hw):
    print(f"📝 [START] Transcribing audio: {audio_file}")
    base = os.path.splitext(os.path.basename(audio_file))[0]
   
    language = "de"
   
    print(f"🌐 [STEP] Loading WhisperX model (large-v2) for language: {language} (device: {hw['device']}, compute_type: {hw['compute_type']})")
    model = whisperx.load_model("large-v2", hw["device"], compute_type=hw["compute_type"], language=language)
    print("✅ [STEP] Model loaded.")

    print(f"🔊 [STEP] Loading audio file: {audio_file}")
    audio = whisperx.load_audio(audio_file)
    print("✅ [STEP] Audio loaded.")

    print("📝 [STEP] Running transcription...")
    result = model.transcribe(audio, batch_size=hw["batch_size"])
    print("✅ [STEP] Transcription complete.")

    print(f"🔗 [STEP] Loading alignment model for language: {language}")
    model_a, metadata = whisperx.load_align_model(language_code=language, device=hw["device"])
    print("✅ [STEP] Alignment model loaded.")

    print("🔗 [STEP] Aligning transcription segments...")
    result = whisperx.align(result["segments"], model_a, metadata, audio, hw["device"], return_char_alignments=False)
    print("✅ [STEP] Alignment complete.")

    output_path = f"{OUTPUT_DIR}/{base}/raw_transcript.json"
    print(f"💾 [STEP] Saving raw transcript to {output_path}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"✅ [END] Raw transcript saved: {output_path}")

    return audio, result

def transcribeWithSpeakerAssignment(audio_file, hw):
    print(f"📝 [START] Transcribing with speaker assignment: {audio_file}")
    base = os.path.splitext(os.path.basename(audio_file))[0]

    print("🔄 [STEP] Running base transcription...")
    audio, plainTranscribe = transcribe(audio_file, hw)
    print("✅ [STEP] Base transcription complete.")

    print("🔄 [STEP] Initializing diarization pipeline...")
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw["device"])
    print("✅ [STEP] Diarization pipeline initialized.")

    print("🔄 [STEP] Running diarization...")
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    print(f"✅ [STEP] Diarization complete. Segments found: {len(diarize_segments)}")

    print("🔄 [STEP] Assigning speakers to words...")
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    print("✅ [STEP] Speaker assignment complete.")

    output_path = f"{OUTPUT_DIR}/{base}/transcript.json"
    print(f"💾 [STEP] Saving result to {output_path}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"✅ [END] Transcript with speaker assignment saved: {output_path}")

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
        transcribeWithSpeakerAssignment(mp3_file, hw)
        print(f"✅ [DONE] Speaker assignment transcription complete for: {mp3_file}")
    else:
        output_path = f"{fullPath}/raw_transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"📝 [MODE] Running plain transcription for: {mp3_file}")
        transcribe(mp3_file, hw)
        print(f"✅ [DONE] Plain transcription complete for: {mp3_file}")
