from contextlib import contextmanager
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Sequence, Tuple
from pydub import AudioSegment
import ffmpeg
import os
import numpy as np
from resemblyzer import VoiceEncoder
from metadata import Speaker, VoiceSampleSegment, detect_mime_type
import tempfile
from logger import logger


def get_voice_encoder() -> VoiceEncoder:
    """
    Return the process-wide VoiceEncoder, loading its weights at most once.

    Constructing a VoiceEncoder reloads the model, so it is shared through the
    same cache the WhisperX models use rather than rebuilt per episode.
    """
    from runner.hardware_manager import hardware_manager

    return hardware_manager.get_or_load("resemblyzer:voice_encoder", VoiceEncoder)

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

def _is_seaweed_path(file_path: str) -> bool:
    return file_path.startswith("output/") or file_path.startswith("input/")


@contextmanager
def _opened_audio(file_path: str):
    """
    Decode an audio file exactly once and yield the AudioSegment.

    SeaweedFS-backed paths are downloaded to a temporary file that is removed
    when the context exits.
    """
    if not file_path:
        raise ValueError("File path is None or empty!")

    if _is_seaweed_path(file_path):
        logger.info(f" Loading audio from SeaweedFS: {file_path}")
        storage = _get_storage()

        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(file_path)[1], delete=False) as tmp_file:
            audio_content = storage.read_file(file_path)
            if not audio_content:
                raise FileNotFoundError(f"Could not read audio from SeaweedFS: {file_path}")

            tmp_file.write(audio_content)
            tmp_file_path = tmp_file.name

        try:
            yield AudioSegment.from_file(tmp_file_path)
        finally:
            os.unlink(tmp_file_path)
        return

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")

    yield AudioSegment.from_file(file_path)


def _slice_to_samples(audio: AudioSegment, start_sec: int, end_sec: int) -> Tuple[np.ndarray, int]:
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate


def load_audio_segments(
    file_path: str,
    ranges: Sequence[Tuple[int, int]],
) -> List[Tuple[np.ndarray, int]]:
    """
    Load several segments from one audio file, decoding the file only once.

    Decoding (and, for SeaweedFS paths, downloading) dominates the cost of
    segment extraction, so callers that need multiple ranges from the same
    file should use this instead of repeated load_audio_segment calls.

    Args:
        file_path: Path to audio file (local or SeaweedFS)
        ranges: Sequence of (start_sec, end_sec) pairs

    Returns:
        List of (audio samples as numpy array, sample rate), one per range
    """
    if not ranges:
        return []

    with _opened_audio(file_path) as audio:
        return [_slice_to_samples(audio, start, end) for start, end in ranges]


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
    with _opened_audio(file_path) as audio:
        return _slice_to_samples(audio, start_sec, end_sec)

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

    with _opened_audio(file_path) as audio:
        return _slice_to_samples(audio, start_sec, end_sec)

@dataclass
class SpeakerAssignment:
    """
    Outcome of matching one diarized speaker against the podcast regulars.

    name           display name: a regular's name, or "Guest N" / "Unbekannt"
    confidence     cosine similarity to the closest regular (0.0 if none)
    is_guest       True when no regular cleared the identification threshold
    closest_match  closest regular's name, even when below threshold
    """
    name: str
    confidence: float = 0.0
    is_guest: bool = False
    closest_match: Optional[str] = None


def _identify_threshold() -> float:
    from runner.speaker_profiles import load_threshold_config

    return load_threshold_config()["speaker_identify_threshold"]


def assign_speakers_by_voice_sample(
    diarized_segments: Dict[str, Any],
    default_speakers: List[Speaker],
    encoder: Optional[VoiceEncoder] = None,
    use_seaweed: bool = True
) -> Dict[Any, str]:
    """
    Assign speakers by comparing voice samples.

    Thin wrapper over assign_speakers_with_confidence that keeps the original
    speaker-id-to-name mapping for existing callers.

    Args:
        diarized_segments: Segments with speaker IDs
        default_speakers: List of known speakers with voice samples
        encoder: Optional pre-initialized VoiceEncoder
        use_seaweed: Whether to look for files in SeaweedFS

    Returns:
        Mapping of speaker IDs to speaker names
    """
    assignments = assign_speakers_with_confidence(
        diarized_segments,
        default_speakers,
        encoder=encoder,
        use_seaweed=use_seaweed,
    )
    return {speaker_id: assignment.name for speaker_id, assignment in assignments.items()}


def assign_speakers_with_confidence(
    diarized_segments: Dict[str, Any],
    default_speakers: List[Speaker],
    encoder: Optional[VoiceEncoder] = None,
    use_seaweed: bool = True,
    identify_threshold: Optional[float] = None,
) -> Dict[Any, SpeakerAssignment]:
    """
    Assign speakers by voice sample, reporting confidence and guest status.

    A diarized speaker is only given a regular's name when similarity clears
    identify_threshold. Without that floor the closest regular always won, so
    a first-time guest was silently reported as a regular.

    Args:
        diarized_segments: Segments with speaker IDs
        default_speakers: List of known speakers with voice samples
        encoder: Optional pre-initialized VoiceEncoder
        use_seaweed: Whether to look for files in SeaweedFS
        identify_threshold: Minimum similarity to accept a regular

    Returns:
        Mapping of speaker IDs to SpeakerAssignment
    """
    if identify_threshold is None:
        identify_threshold = _identify_threshold()

    logger.info(f" Starting speaker assignment using voice samples (threshold {identify_threshold:.2f})...")

    if encoder is None:
        encoder = get_voice_encoder()
        logger.info("🟢 VoiceEncoder initialized.")

    def resolve_sample_path(vs: VoiceSampleSegment) -> str:
        base = os.path.splitext(os.path.basename(vs.file))[0]
        if use_seaweed:
            return f"output/{base}/{vs.file}"
        return os.path.abspath(f"{os.environ.get('OUTPUT_DIR', 'output')}/{base}/{vs.file}")

    samples_by_file: Dict[str, List[Tuple[str, VoiceSampleSegment]]] = {}
    for speaker in default_speakers:
        vs: Optional[VoiceSampleSegment] = speaker.voice_sample_segment
        if not vs or not vs.file:
            logger.warning(f" No voice sample for speaker: {getattr(speaker, 'name', 'Unknown')}")
            continue
        samples_by_file.setdefault(resolve_sample_path(vs), []).append((speaker.name, vs))

    reference_embeddings: Dict[str, np.ndarray] = {}

    for file_path, entries in samples_by_file.items():
        for name, vs in entries:
            logger.info(f" Loading reference sample for {name}: {file_path} [{vs.start}s - {vs.end}s]")
        try:
            clips = load_audio_segments(file_path, [(int(vs.start), int(vs.end)) for _, vs in entries])
        except Exception as e:
            logger.error(f" Failed to load voice sample file {file_path}: {e}")
            continue

        for (name, _), (wav, _sr) in zip(entries, clips):
            try:
                reference_embeddings[name] = encoder.embed_utterance(wav)
                logger.info(f" Embedded reference for {name}")
            except Exception as e:
                logger.error(f" Failed to embed voice sample for {name}: {e}")

    speaker_id_to_name: Dict[Any, SpeakerAssignment] = {}

    audio_file_path = None
    for speaker in default_speakers:
        vs = speaker.voice_sample_segment
        if vs and vs.file:
            audio_file_path = resolve_sample_path(vs)
            break

    if not audio_file_path:
        logger.error(" No audio file path found for speaker assignment")
        return {}

    probe_segments: Dict[Any, Dict[str, Any]] = {}
    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get('speaker')
        if speaker_id is not None and speaker_id not in probe_segments:
            probe_segments[speaker_id] = seg

    if not probe_segments:
        logger.info(" Speaker assignment complete.")
        return speaker_id_to_name

    for speaker_id, seg in probe_segments.items():
        logger.info(f" Processing segment {speaker_id} [{seg.get('start', 0)}s - {seg.get('end', 0)}s] in {audio_file_path}")

    try:
        clips = load_audio_segments(
            audio_file_path,
            [(int(seg.get('start', 0)), int(seg.get('end', 0))) for seg in probe_segments.values()],
        )
    except Exception as e:
        logger.error(f" Failed to load audio for speaker assignment from {audio_file_path}: {e}")
        return {speaker_id: SpeakerAssignment(name="Unbekannt") for speaker_id in probe_segments}

    reference_names = list(reference_embeddings)
    reference_matrix = (
        np.asarray([reference_embeddings[name] for name in reference_names], dtype=np.float32)
        if reference_names
        else None
    )

    guest_count = 0

    for speaker_id, (wav, _sr) in zip(probe_segments, clips):
        try:
            seg_emb = encoder.embed_utterance(wav)

            if reference_matrix is None:
                guest_count += 1
                speaker_id_to_name[speaker_id] = SpeakerAssignment(
                    name=f"Guest {guest_count}", is_guest=True
                )
                logger.warning(f" No reference speakers available; treating {speaker_id} as a guest.")
                continue

            scores = reference_matrix @ np.asarray(seg_emb, dtype=np.float32)

            for name, sim in zip(reference_names, scores):
                logger.info(f"    🔹 Similarity to {name}: {float(sim):.4f}")

            best_index = int(np.argmax(scores))
            best_speaker = reference_names[best_index]
            best_score = float(scores[best_index])

            if best_score >= identify_threshold:
                speaker_id_to_name[speaker_id] = SpeakerAssignment(
                    name=best_speaker,
                    confidence=best_score,
                    is_guest=False,
                    closest_match=best_speaker,
                )
                logger.info(f"➡️ Assigned {speaker_id} to: {best_speaker} ({best_score:.4f})")
            else:
                guest_count += 1
                speaker_id_to_name[speaker_id] = SpeakerAssignment(
                    name=f"Guest {guest_count}",
                    confidence=best_score,
                    is_guest=True,
                    closest_match=best_speaker,
                )
                logger.info(
                    f"➡️ {speaker_id} is below the identification threshold "
                    f"(closest {best_speaker} at {best_score:.4f} < {identify_threshold:.2f}); "
                    f"flagged as Guest {guest_count}"
                )
        except Exception as e:
            logger.error(f" Failed to process segment {speaker_id}: {e}")
            speaker_id_to_name[speaker_id] = SpeakerAssignment(name="Unbekannt")

    logger.info(" Speaker assignment complete.")
    return speaker_id_to_name
