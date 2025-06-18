from typing import Optional, Dict, Any, List, Tuple, Union
from pydub import AudioSegment
import ffmpeg
import os
import numpy as np
from resemblyzer import VoiceEncoder
from metadata import Speaker, VoiceSampleSegment

def mp3_to_wav(mp3_path: str, output_path: str) -> str:
    print(f"🎵 [START] Converting MP3 to WAV: {mp3_path}")
    if not os.path.exists(output_path):
        print(f"🔄 [STEP] WAV file does not exist. Starting conversion to: {output_path}")
        ffmpeg.input(mp3_path).output(
            output_path, ar=16000, ac=1, acodec="pcm_s16le"
        ).run(overwrite_output=True, quiet=True)
        print(f"✅ [STEP] Conversion complete: {output_path}")
    else:
        print(f"⏭️ [SKIP] WAV already exists: {output_path}")
    print(f"🎵 [END] Returning WAV path: {output_path}")
    return output_path

def load_audio_segment(file_path: str, start_sec: int, end_sec: int) -> Tuple[np.ndarray, int]:
    print(f"Trying to load: {file_path}")
    if not file_path:
        raise ValueError("File path is None or empty!")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")
    audio = AudioSegment.from_file(file_path)
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate

def assign_speakers_by_voice_sample(
    diarized_segments: Dict[str, Any],
    default_speakers: List[Speaker],
    encoder: Optional[VoiceEncoder] = None
) -> Dict[Any, str]:
    print("🔍 Starting speaker assignment using voice samples...")

    if encoder is None:
        encoder = VoiceEncoder()
        print("🟢 VoiceEncoder initialized.")

    reference_embeddings: Dict[str, np.ndarray] = {}
    for speaker in default_speakers:
        vs: Optional[VoiceSampleSegment] = speaker.voice_sample_segment
        if not vs or not vs.file:
            print(f"⚠️ No voice sample for speaker: {getattr(speaker, 'name', 'Unknown')}")
            continue
        base = os.path.splitext(os.path.basename(vs.file))[0]
        relative_file_path = f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}"
        file_path = os.path.abspath(relative_file_path)

        print(f"🔊 Loading reference sample for {speaker.name} from {file_path} [{vs.start}s - {vs.end}s]")
        wav, sr = load_audio_segment(file_path, int(vs.start), int(vs.end))
        emb = encoder.embed_utterance(wav)
        reference_embeddings[speaker.name] = emb
        print(f"✅ Embedded reference for {speaker.name}")

    speaker_id_to_name: Dict[Any, str] = {}
    processed_speakers: set = set()

    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get('speaker')
        if speaker_id in processed_speakers:
            continue
        for speaker in default_speakers:
            vs = speaker.voice_sample_segment
            if vs and vs.file:
                base = os.path.splitext(os.path.basename(vs.file))[0]
                file_path = f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}"
                break
        else:
            file_path = ""
        print(f"🎙️ Processing segment {speaker_id} [{seg['start']}s - {seg['end']}s] in {file_path}")
        wav, sr = load_audio_segment(file_path, int(seg['start']), int(seg['end']))
        seg_emb = encoder.embed_utterance(wav)
        similarities = {
            name: float(np.dot(seg_emb, ref_emb))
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
