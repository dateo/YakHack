from typing import Optional, Dict, Any, List, Tuple, Union
from pydub import AudioSegment
import ffmpeg
import os
import numpy as np
from resemblyzer import VoiceEncoder
from metadata import Speaker, VoiceSampleSegment
import tempfile
import logging

logger = logging.getLogger(__name__)

def _get_storage():
    """Get SeaweedFS storage instance when needed."""
    from seaweed_storage import SeaweedStorage
    return SeaweedStorage(
        os.getenv("SEAWEED_MASTER_URL", "http://localhost:8888"),
        "yakhack"
    )

def mp3_to_wav(mp3_path: str, output_path: str) -> str:
    """
    Convert MP3 to WAV. Works with both local files and SeaweedFS paths.
    
    Args:
        mp3_path: Path to MP3 file (local or SeaweedFS)
        output_path: Output directory path (local)
        
    Returns:
        Path to the WAV file (local)
    """
    print(f"🎵 [START] Converting MP3 to WAV: {mp3_path}")
    
    base = os.path.splitext(os.path.basename(mp3_path))[0]
    wav_filename = f"{base}.wav"
    local_wav_path = os.path.join(output_path, wav_filename)
    
    if not os.path.exists(local_wav_path):
        print(f"🔄 [STEP] WAV file does not exist. Starting conversion to: {local_wav_path}")
        
        # Check if mp3_path is a SeaweedFS path
        if mp3_path.startswith("output/") or mp3_path.startswith("input/"):
            # Download from SeaweedFS to temporary file
            storage = _get_storage()
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_mp3:
                mp3_content = storage.read_file(mp3_path)
                if not mp3_content:
                    raise FileNotFoundError(f"Could not read MP3 from SeaweedFS: {mp3_path}")
                tmp_mp3.write(mp3_content)
                tmp_mp3_path = tmp_mp3.name
            
            # Convert temporary file
            ffmpeg.input(tmp_mp3_path).output(
                local_wav_path, ar=16000, ac=1, acodec="pcm_s16le"
            ).run(overwrite_output=True, quiet=True)
            
            # Clean up temporary file
            os.unlink(tmp_mp3_path)
        else:
            # Local file conversion
            ffmpeg.input(mp3_path).output(
                local_wav_path, ar=16000, ac=1, acodec="pcm_s16le"
            ).run(overwrite_output=True, quiet=True)
        
        print(f"✅ [STEP] Conversion complete: {local_wav_path}")
    else:
        print(f"⏭️ [SKIP] WAV already exists: {local_wav_path}")
    
    print(f"🎵 [END] Returning WAV path: {local_wav_path}")
    return local_wav_path

def load_audio_segment_from_seaweed(
    file_path: str, 
    start_sec: int, 
    end_sec: int
) -> Tuple[np.ndarray, int]:
    """
    Load audio segment from SeaweedFS.
    
    Args:
        file_path: Path in SeaweedFS
        start_sec: Start time in seconds
        end_sec: End time in seconds
        
    Returns:
        Tuple of (audio samples as numpy array, sample rate)
    """
    print(f"📥 Loading audio segment from SeaweedFS: {file_path}")
    
    storage = _get_storage()
    
    # Download audio file to temporary location
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(file_path)[1], delete=False) as tmp_file:
        audio_content = storage.read_file(file_path)
        if not audio_content:
            raise FileNotFoundError(f"Could not read audio from SeaweedFS: {file_path}")
        
        tmp_file.write(audio_content)
        tmp_file_path = tmp_file.name
    
    try:
        # Load audio segment from temporary file
        audio = AudioSegment.from_file(tmp_file_path)
        segment = audio[start_sec * 1000:end_sec * 1000]
        samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
        return samples, segment.frame_rate
    finally:
        # Clean up temporary file
        os.unlink(tmp_file_path)

def load_audio_segment(file_path: str, start_sec: int, end_sec: int) -> Tuple[np.ndarray, int]:
    """
    Load audio segment from local file or SeaweedFS.
    
    Args:
        file_path: Path to audio file (local or SeaweedFS)
        start_sec: Start time in seconds
        end_sec: End time in seconds
        
    Returns:
        Tuple of (audio samples as numpy array, sample rate)
    """
    print(f"Trying to load: {file_path}")
    
    if not file_path:
        raise ValueError("File path is None or empty!")
    
    # Check if it's a SeaweedFS path
    if file_path.startswith("output/") or file_path.startswith("input/"):
        return load_audio_segment_from_seaweed(file_path, start_sec, end_sec)
    
    # Local file handling
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")
    
    audio = AudioSegment.from_file(file_path)
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate

def assign_speakers_by_voice_sample(
    diarized_segments: Dict[str, Any],
    default_speakers: List[Speaker],
    encoder: Optional[VoiceEncoder] = None,
    use_seaweed: bool = True
) -> Dict[Any, str]:
    """
    Assign speakers by comparing voice samples.
    
    Args:
        diarized_segments: Segments with speaker IDs
        default_speakers: List of known speakers with voice samples
        encoder: Optional pre-initialized VoiceEncoder
        use_seaweed: Whether to look for files in SeaweedFS
        
    Returns:
        Mapping of speaker IDs to speaker names
    """
    print("🔍 Starting speaker assignment using voice samples...")

    if encoder is None:
        encoder = VoiceEncoder()
        print("🟢 VoiceEncoder initialized.")

    reference_embeddings: Dict[str, np.ndarray] = {}
    
    # Process reference voice samples
    for speaker in default_speakers:
        vs: Optional[VoiceSampleSegment] = speaker.voice_sample_segment
        if not vs or not vs.file:
            print(f"⚠️ No voice sample for speaker: {getattr(speaker, 'name', 'Unknown')}")
            continue
        
        base = os.path.splitext(os.path.basename(vs.file))[0]
        
        if use_seaweed:
            # SeaweedFS path
            file_path = f"output/{base}/{vs.file}"
            print(f"🔊 Loading reference sample for {speaker.name} from SeaweedFS: {file_path} [{vs.start}s - {vs.end}s]")
        else:
            # Local path (fallback)
            relative_file_path = f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}"
            file_path = os.path.abspath(relative_file_path)
            print(f"🔊 Loading reference sample for {speaker.name} from local: {file_path} [{vs.start}s - {vs.end}s]")
        
        try:
            wav, sr = load_audio_segment(file_path, int(vs.start), int(vs.end))
            emb = encoder.embed_utterance(wav)
            reference_embeddings[speaker.name] = emb
            print(f"✅ Embedded reference for {speaker.name}")
        except Exception as e:
            print(f"❌ Failed to load voice sample for {speaker.name}: {e}")

    speaker_id_to_name: Dict[Any, str] = {}
    processed_speakers: set = set()

    # Find the audio file path from the first segment
    audio_file_path = None
    for speaker in default_speakers:
        vs = speaker.voice_sample_segment
        if vs and vs.file:
            base = os.path.splitext(os.path.basename(vs.file))[0]
            if use_seaweed:
                audio_file_path = f"output/{base}/{vs.file}"
            else:
                audio_file_path = f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}"
            break
    
    if not audio_file_path:
        print("❌ No audio file path found for speaker assignment")
        return {}

    # Process diarized segments
    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get('speaker')
        if speaker_id in processed_speakers:
            continue
        
        print(f"🎙️ Processing segment {speaker_id} [{seg['start']}s - {seg['end']}s] in {audio_file_path}")
        
        try:
            wav, sr = load_audio_segment(audio_file_path, int(seg['start']), int(seg['end']))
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
        except Exception as e:
            print(f"❌ Failed to process segment {speaker_id}: {e}")
            speaker_id_to_name[speaker_id] = "Unbekannt"
            processed_speakers.add(speaker_id)

    print("✅ Speaker assignment complete.")
    return speaker_id_to_name