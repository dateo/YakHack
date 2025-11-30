from typing import Optional, Dict, Any, List, Tuple
from pydub import AudioSegment
import ffmpeg
import os
import numpy as np
from resemblyzer import VoiceEncoder
from metadata import Speaker, VoiceSampleSegment, detect_mime_type
import tempfile
from logger import logger

def _get_storage():
    """Get SeaweedFS storage instance when needed."""
    from seaweed_storage import SeaweedStorage
    return SeaweedStorage(
        os.getenv("SEAWEED_MASTER_URL", "http://0.0.0.0:8888"),
        "yakhack"
    )

def audio_to_wav(audio_path: str, output_path: str) -> str:
    """
    Convert audio file to WAV. Supports MP3, M4A, WAV, FLAC, etc.
    
    Args:
        audio_path: Path to audio file (local or SeaweedFS)
        output_path: Output directory path (local)
        
    Returns:
        Path to the WAV file (local)
    """
    logger.info(f" [START] Converting audio to WAV: {audio_path}")
    
    base = os.path.splitext(os.path.basename(audio_path))[0]
    wav_filename = f"{base}.wav"
    local_wav_path = os.path.join(output_path, wav_filename)
    
    if os.path.exists(local_wav_path):
        logger.info(f" [SKIP] WAV already exists: {local_wav_path}")
        return local_wav_path

    local_input_path = audio_path
    if audio_path.startswith("output/") or audio_path.startswith("input/"):
        storage = _get_storage()
        with tempfile.NamedTemporaryFile(delete=False) as tmp_audio:
            content = storage.read_file(audio_path)
            if not content:
                raise FileNotFoundError(f"Could not read audio from SeaweedFS: {audio_path}")
            tmp_audio.write(content)
            local_input_path = tmp_audio.name

    mime_type = detect_mime_type(local_input_path)
    logger.info(f" [STEP] Detected content type: {mime_type}")

    SUPPORTED_AUDIO_MIME_TYPES = [
        "audio/mpeg", "audio/mp3",
        "audio/mp4", "audio/x-m4a", "video/mp4",
        "audio/wav", "audio/x-wav",
        "audio/flac", "audio/ogg", "audio/aac"
    ]

    if mime_type not in SUPPORTED_AUDIO_MIME_TYPES:
        raise ValueError(f"Unsupported audio type: {mime_type}")

    ffmpeg.input(local_input_path).output(
        local_wav_path, ar=16000, ac=1, acodec="pcm_s16le"
    ).run(overwrite_output=True, quiet=True)
    
    logger.info(f" [STEP] Conversion complete: {local_wav_path}")

    if local_input_path != audio_path:
        os.unlink(local_input_path)

    logger.info(f" [END] Returning WAV path: {local_wav_path}")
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
    logger.info(f" Loading audio segment from SeaweedFS: {file_path}")
    
    storage = _get_storage()
    
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(file_path)[1], delete=False) as tmp_file:
        audio_content = storage.read_file(file_path)
        if not audio_content:
            raise FileNotFoundError(f"Could not read audio from SeaweedFS: {file_path}")
        
        tmp_file.write(audio_content)
        tmp_file_path = tmp_file.name
    
    try:
        audio = AudioSegment.from_file(tmp_file_path)
        segment = audio[start_sec * 1000:end_sec * 1000]
        samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
        return samples, segment.frame_rate
    finally:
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
    logger.info(f"Trying to load: {file_path}")
    
    if not file_path:
        raise ValueError("File path is None or empty!")
    
    if file_path.startswith("output/") or file_path.startswith("input/"):
        return load_audio_segment_from_seaweed(file_path, start_sec, end_sec)
    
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
    logger.info(" Starting speaker assignment using voice samples...")

    if encoder is None:
        encoder = VoiceEncoder()
        logger.info("🟢 VoiceEncoder initialized.")

    reference_embeddings: Dict[str, np.ndarray] = {}
    
    for speaker in default_speakers:
        vs: Optional[VoiceSampleSegment] = speaker.voice_sample_segment
        if not vs or not vs.file:
            logger.warning(f" No voice sample for speaker: {getattr(speaker, 'name', 'Unknown')}")
            continue
        
        base = os.path.splitext(os.path.basename(vs.file))[0]
        
        if use_seaweed:
            file_path = f"output/{base}/{vs.file}"
            logger.info(f" Loading reference sample for {speaker.name} from SeaweedFS: {file_path} [{vs.start}s - {vs.end}s]")
        else:
            relative_file_path = f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}"
            file_path = os.path.abspath(relative_file_path)
            logger.info(f" Loading reference sample for {speaker.name} from local: {file_path} [{vs.start}s - {vs.end}s]")
        
        try:
            wav, sr = load_audio_segment(file_path, int(vs.start), int(vs.end))
            emb = encoder.embed_utterance(wav)
            reference_embeddings[speaker.name] = emb
            logger.info(f" Embedded reference for {speaker.name}")
        except Exception as e:
            logger.error(f" Failed to load voice sample for {speaker.name}: {e}")

    speaker_id_to_name: Dict[Any, str] = {}
    processed_speakers: set = set()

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
        logger.error(" No audio file path found for speaker assignment")
        return {}

    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get('speaker')
        if speaker_id in processed_speakers:
            continue
        
        logger.info(f" Processing segment {speaker_id} [{seg['start']}s - {seg['end']}s] in {audio_file_path}")
        
        try:
            wav, sr = load_audio_segment(audio_file_path, int(seg['start']), int(seg['end']))
            seg_emb = encoder.embed_utterance(wav)
            
            similarities = {
                name: float(np.dot(seg_emb, ref_emb))
                for name, ref_emb in reference_embeddings.items()
            }
            
            for name, sim in similarities.items():
                logger.info(f"    🔹 Similarity to {name}: {sim:.4f}")
            
            if similarities:
                best_speaker = max(similarities, key=similarities.get)
                speaker_id_to_name[speaker_id] = best_speaker
                logger.info(f"➡️ Assigned {speaker_id} to: {best_speaker}")
            else:
                speaker_id_to_name[speaker_id] = "Unbekannt"
                logger.error(f" No reference speakers available for assignment for {speaker_id}.")
            
            processed_speakers.add(speaker_id)
        except Exception as e:
            logger.error(f" Failed to process segment {speaker_id}: {e}")
            speaker_id_to_name[speaker_id] = "Unbekannt"
            processed_speakers.add(speaker_id)

    logger.info(" Speaker assignment complete.")
    return speaker_id_to_name
