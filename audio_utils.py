from pydub import AudioSegment
import ffmpeg
import os
from config import OUTPUT_DIR
from resemblyzer import VoiceEncoder
import numpy as np

def mp3_to_wav(mp3_path, outputPath):
    print(f"🎵 [START] Converting MP3 to WAV: {mp3_path}")
    if not os.path.exists(outputPath):
        print(f"🔄 [STEP] WAV file does not exist. Starting conversion to: {outputPath}")
        ffmpeg.input(mp3_path).output(
            outputPath, ar=16000, ac=1, acodec="pcm_s16le"
        ).run(overwrite_output=True, quiet=True)
        print(f"✅ [STEP] Conversion complete: {outputPath}")
    else:
        print(f"⏭️ [SKIP] WAV already exists: {outputPath}")
    print(f"🎵 [END] Returning WAV path: {outputPath}")
    return outputPath


def load_audio_segment(file_path, start_sec, end_sec):
    print(f"Trying to load: {file_path}")
    if not file_path:
        raise ValueError("File path is None or empty!")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")
    audio = AudioSegment.from_file(file_path)
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate

def assign_speakers_by_voice_sample(diarized_segments, default_speakers, encoder=None):
    print("🔍 Starting speaker assignment using voice samples...")

    if encoder is None:
        encoder = VoiceEncoder()
        print("🟢 VoiceEncoder initialized.")

    reference_embeddings = {}
    for speaker in default_speakers:
        vs = speaker.get("voice_sample_segment")
        if not vs or not vs.get('file'):
            print(f"⚠️ No voice sample for speaker: {speaker.get('name', 'Unknown')}")
            continue
        base = os.path.splitext(os.path.basename(vs['file']))[0]
        relative_file_path = f"{OUTPUT_DIR}/{base}/{vs['file']}"
        file_path = os.path.abspath(relative_file_path)

        print(f"🔊 Loading reference sample for {speaker['name']} from {file_path} [{vs['start']}s - {vs['end']}s]")
        wav, sr = load_audio_segment(file_path, vs["start"], vs["end"])
        emb = encoder.embed_utterance(wav)
        reference_embeddings[speaker["name"]] = emb
        print(f"✅ Embedded reference for {speaker['name']}")

    speaker_id_to_name = {}
    processed_speakers = set()

    for seg in diarized_segments["segments"]:
        speaker_id = seg.get('speaker')
        if speaker_id in processed_speakers:
            continue  
        base = os.path.splitext(os.path.basename(vs['file']))[0]
        file_path = f"{OUTPUT_DIR}/{base}/{vs['file']}"
        print(f"🎙️ Processing segment {speaker_id} [{seg.get('start')}s - {seg.get('end')}s] in {file_path}")
        wav, sr = load_audio_segment(file_path, seg["start"], seg["end"])
        seg_emb = encoder.embed_utterance(wav)
        similarities = {
            name: np.dot(seg_emb, ref_emb)
            for name, ref_emb in reference_embeddings.items()
        }
        for name, sim in similarities.items():
            print(f"    🔹 Similarity to {name}: {sim:.4f}")
        if similarities:
            best_speaker = max(similarities, key=similarities.get)
            speaker_id_to_name[speaker_id] = best_speaker
            print(f"➡️ Assigned {speaker_id} to: {best_speaker}")
        else:
            speaker_id_to_name[speaker_id] = "Unbekannt"
            print(f"❌ No reference speakers available for assignment for {speaker_id}.")
        processed_speakers.add(speaker_id)

    print("✅ Speaker assignment complete.")
    return speaker_id_to_name
