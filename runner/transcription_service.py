from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from audio_utils import audio_to_wav
from config import HUGGING_FACE_TOKEN
from logger import logger
from runner.asr_engines import parakeet_result, resolve_engine
from runner.hardware_manager import hardware_manager
from runner.models import HardwareConfig
from runner.segmentation import apply_final_transcript_cleanup, split_segments_at_speaker_changes


from runner.languages import DEFAULT_LANGUAGE, normalize_language  # noqa: F401 - re-exported


_transcription_progress_lock = threading.RLock()
_transcription_progress: Dict[str, Any] = {
    "active": False,
    "phase": "idle",
    "percent": 0,
    "message": "",
    "started_at": None,
    "updated_at": None,
}


def reset_transcription_progress() -> None:
    with _transcription_progress_lock:
        _transcription_progress.update(
            {
                "active": False,
                "phase": "idle",
                "percent": 0,
                "message": "",
                "started_at": None,
                "updated_at": datetime.now().isoformat(),
            }
        )


def update_transcription_progress(phase: str, percent: int, message: str, *, active: bool = True) -> None:
    with _transcription_progress_lock:
        started_at = _transcription_progress.get("started_at")
        now = datetime.now().isoformat()
        _transcription_progress.update(
            {
                "active": active,
                "phase": phase,
                "percent": max(0, min(100, percent)),
                "message": message,
                "started_at": started_at or now,
                "updated_at": now,
            }
        )


def get_transcription_progress() -> Dict[str, Any]:
    with _transcription_progress_lock:
        return dict(_transcription_progress)


def format_seconds(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}:{minutes:02d}:{secs:02d}"


def _load_whisperx():  # type: ignore[no-untyped-def]
    import whisperx

    return whisperx


# faster-whisper (CTranslate2) runs on NVIDIA CUDA or the CPU, nothing else.
WHISPERX_DEVICES = ("cuda", "cpu")


def _model_candidates(hw: HardwareConfig) -> list[HardwareConfig]:
    """
    Configurations to try, best first. An NPU or another accelerator that
    CTranslate2 cannot use transcribes on the CPU; on the CPU int8 is much
    faster than float32 at nearly the same accuracy, so it comes first.
    """
    cpu = [
        HardwareConfig(device="cpu", batch_size=4, compute_type="int8"),
        HardwareConfig(device="cpu", batch_size=4, compute_type="float32"),
    ]
    if hw.device == "cuda":
        fallbacks = [
            hw,
            HardwareConfig(device="cuda", batch_size=max(hw.batch_size // 2, 2), compute_type="float32"),
            *cpu,
        ]
    else:
        if hw.device not in WHISPERX_DEVICES:
            logger.info("WhisperX cannot use device=%s; transcribing on the CPU", hw.device)
        fallbacks = cpu
    unique: list[HardwareConfig] = []
    seen: set[tuple[str, int, str]] = set()
    for config in fallbacks:
        key = (config.device, config.batch_size, config.compute_type)
        if key not in seen:
            seen.add(key)
            unique.append(config)
    return unique


def _is_cuda_runtime_mismatch(exc: Exception) -> bool:
    message = str(exc).lower()
    return (
        "cuda failed" in message
        or "cuda driver version is insufficient" in message
        or "cuda runtime version" in message
    )


def _load_transcription_model(config: HardwareConfig, language: str):
    """
    One large-v2 model per device and compute type, for every language: the
    language is passed to each transcribe() call (whisperx 3.8 swaps only the
    tokenizer). Caching one model per language kept a second ~3 GB copy in
    memory as soon as a podcast in another language was processed.
    """
    del language  # chosen per call in transcribe()
    whisperx = _load_whisperx()
    key = f"whisperx:model:large-v2:{config.device}:{config.compute_type}"
    return hardware_manager.get_or_load(
        key,
        lambda: whisperx.load_model("large-v2", config.device, compute_type=config.compute_type),
    )


# what each engine does not need: freed before it runs (#59)
_NOT_NEEDED_BY = {
    "parakeet": ("whisperx:model:", "whisperx:align:"),
    "whisper-npu": ("parakeet:", "whisperx:model:"),
    "whisper": ("parakeet:",),
}


def _free_other_engines(engine: str) -> None:
    gone = hardware_manager.release(*_NOT_NEEDED_BY[engine])
    if gone:
        logger.info("Freed speech models not needed by %s: %s", engine, ", ".join(gone))


def _load_alignment_model(language: str, device: str):
    whisperx = _load_whisperx()
    key = f"whisperx:align:{language}:{device}"
    hardware_manager.release("whisperx:align:", keep=key)  # one alignment model at a time (about 1 GB each)
    return hardware_manager.get_or_load(
        key,
        lambda: whisperx.load_align_model(language_code=language, device=device),
    )


# pyannote.audio 4 model used by whisperx 3.8. It is gated: the Hugging Face
# account behind HUGGING_FACE_TOKEN must accept its terms once at
# https://huggingface.co/pyannote/speaker-diarization-community-1
DIARIZATION_MODEL = os.getenv("DIARIZATION_MODEL", "pyannote/speaker-diarization-community-1")


def _load_diarization_pipeline(device: str):
    from whisperx.diarize import DiarizationPipeline

    key = f"whisperx:diarization:{DIARIZATION_MODEL}:{device}"

    def load():
        if not HUGGING_FACE_TOKEN:
            raise RuntimeError(
                f"HUGGING_FACE_TOKEN is not set, so the speaker diarization model {DIARIZATION_MODEL} cannot be "
                "downloaded. Put it in .env (next to api_server.py) or export it before starting the API."
            )
        try:
            # whisperx 3.8 / pyannote.audio 4: "token"; whisperx 3.3 called it "use_auth_token"
            return DiarizationPipeline(model_name=DIARIZATION_MODEL, token=HUGGING_FACE_TOKEN, device=device)
        except Exception as exc:
            text = str(exc)
            if "401" in text:
                raise RuntimeError(
                    f"Hugging Face did not accept HUGGING_FACE_TOKEN (401), so the speaker diarization model "
                    f"{DIARIZATION_MODEL} cannot be downloaded. The token is probably revoked, expired or mistyped: "
                    "create a Read token at https://huggingface.co/settings/tokens and put it in .env. "
                    f"({text.splitlines()[0]})"
                ) from exc
            if "gated" in text.lower() or "403" in text:
                raise RuntimeError(
                    f"The speaker diarization model {DIARIZATION_MODEL} could not be downloaded. Accept its terms at "
                    f"https://huggingface.co/{DIARIZATION_MODEL} with the account of HUGGING_FACE_TOKEN. ({exc})"
                ) from exc
            raise

    return hardware_manager.get_or_load(key, load)


PARAKEET_MODEL = "nemo-parakeet-tdt-0.6b-v3"


def _load_parakeet():
    """Parakeet v3 with Silero voice activity detection, on the CPU; loaded once per process."""
    quantization = (os.getenv("PARAKEET_QUANTIZATION") or "int8").strip().lower()
    quantization = None if quantization in ("", "fp32", "none") else quantization

    def load():
        import onnx_asr

        model = onnx_asr.load_model(PARAKEET_MODEL, quantization=quantization, providers=["CPUExecutionProvider"])
        vad = onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"])
        return model.with_vad(vad).with_timestamps()

    engine = hardware_manager.get_or_load(f"parakeet:{PARAKEET_MODEL}:{quantization or 'fp32'}", load)
    return engine, quantization or "fp32"


def _transcribe_parakeet(audio_file: str, language: str) -> Tuple[Any, Dict[str, Any], HardwareConfig]:
    whisperx = _load_whisperx()
    update_transcription_progress("loading_model", 15, "Loading Parakeet model")
    engine, quantization = _load_parakeet()
    audio = whisperx.load_audio(audio_file)
    update_transcription_progress("transcribing", 45, "Running Parakeet transcription on cpu")
    logger.info("Parakeet selected device=cpu quantization=%s", quantization)
    result = parakeet_result(engine.recognize(audio), language)
    update_transcription_progress("cleanup", 85, "Finalizing transcript segments")
    # Parakeet already gives word timestamps, so there is no separate alignment step.
    return audio, apply_final_transcript_cleanup(result), HardwareConfig(device="cpu", batch_size=1, compute_type=quantization)


def _select_transcription_model(hw: HardwareConfig, language: str):
    selected_config: HardwareConfig | None = None
    model = None
    candidates = _model_candidates(hw)
    index = 0

    while index < len(candidates):
        config = candidates[index]
        try:
            model = _load_transcription_model(config, language)
            selected_config = config
            logger.info(
                "WhisperX selected device=%s compute_type=%s batch_size=%s",
                config.device,
                config.compute_type,
                config.batch_size,
            )
            break
        except Exception as exc:
            if config.device == "cuda" and _is_cuda_runtime_mismatch(exc):
                logger.warning(
                    "WhisperX CUDA backend unavailable for device=%s compute_type=%s batch_size=%s; falling back to CPU: %s",
                    config.device,
                    config.compute_type,
                    config.batch_size,
                    exc,
                )
                candidates = [candidate for candidate in candidates if candidate.device != "cuda"]
                index = 0
                continue
            logger.warning(
                "WhisperX failed for device=%s compute_type=%s batch_size=%s",
                config.device,
                config.compute_type,
                config.batch_size,
                exc_info=True,
            )
        index += 1

    if model is None or selected_config is None:
        raise RuntimeError("Failed to load WhisperX model for all candidate configurations")

    return model, selected_config


def transcribe(
    audio_file: str,
    hw: HardwareConfig,
    language: str = DEFAULT_LANGUAGE,
    engine: str = "whisper",
) -> Tuple[Any, Dict[str, Any], HardwareConfig]:
    language = normalize_language(language)
    if engine == "parakeet":
        _free_other_engines("parakeet")
        return _transcribe_parakeet(audio_file, language)
    whisperx = _load_whisperx()
    audio = whisperx.load_audio(audio_file)
    result = None
    if engine == "whisper-npu":
        _free_other_engines("whisper-npu")
        result = _transcribe_npu(audio, language)
    if result is not None:
        engine_used = "whisper-npu"
        selected_config = HardwareConfig(device="cpu", batch_size=1, compute_type="npu")
    else:
        engine_used = "whisper"
        _free_other_engines("whisper")
        update_transcription_progress("loading_model", 15, "Loading WhisperX model")
        model, selected_config = _select_transcription_model(hw, language)
        update_transcription_progress(
            "transcribing",
            45,
            f"Running WhisperX transcription on {selected_config.device}",
        )
        result = model.transcribe(audio, batch_size=selected_config.batch_size, language=language)

    try:
        update_transcription_progress("aligning", 70, "Aligning transcript segments")
        model_a, metadata = _load_alignment_model(language, selected_config.device)
        result = whisperx.align(
            result["segments"],
            model_a,
            metadata,
            audio,
            selected_config.device,
            return_char_alignments=False,
        )
    except Exception:
        logger.warning("WhisperX alignment failed; using transcription output without alignment", exc_info=True)

    update_transcription_progress("cleanup", 85, "Finalizing transcript segments")
    result = apply_final_transcript_cleanup(result)
    result["asr_engine"] = engine_used
    return audio, result, selected_config


def _transcribe_npu(audio: Any, language: str) -> Optional[Dict[str, Any]]:
    """Whisper on the NPU through FastFlowLM; None (and a warning) when it fails, so CPU Whisper takes over."""
    from runner import flm_client

    update_transcription_progress("transcribing", 45, "Running Whisper transcription on the NPU (FastFlowLM)")
    try:
        result = flm_client.transcribe(audio, language)
    except flm_client.FlmError as exc:
        logger.warning("NPU transcription failed, using Whisper on the CPU instead: %s", exc)
        return None
    logger.info("Whisper on the NPU: %s segments", len(result["segments"]))
    return result


def transcribeWithSpeakerAssignment(
    audio_file: str,
    hw: HardwareConfig,
    language: str = DEFAULT_LANGUAGE,
    engine: str = "whisper",
) -> Dict[str, Any]:
    whisperx = _load_whisperx()
    audio_preview = whisperx.load_audio(audio_file)
    logger.info("Audio duration for diarization: %s", format_seconds(len(audio_preview) / 16000))

    audio, base_transcript, selected_config = transcribe(audio_file, hw, language, engine)
    update_transcription_progress("diarization", 90, "Performing speaker diarization")
    diarizer = _load_diarization_pipeline(selected_config.device)
    diarize_segments = diarizer(audio, min_speakers=2, max_speakers=4)
    update_transcription_progress("speaker_assignment", 95, "Assigning speakers to words")
    result = split_segments_at_speaker_changes(whisperx.assign_word_speakers(diarize_segments, base_transcript))
    update_transcription_progress("completed", 100, "WhisperX transcription completed", active=False)
    return apply_final_transcript_cleanup(result)


def runTranscribe(
    mp3_file: str,
    withSpeakerAssignment: bool,
    fullPath: str,
    hw: HardwareConfig,
    enable_post_processing: bool = False,
    language: str = DEFAULT_LANGUAGE,
    engine: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transcribe one file. `engine` is the podcast's asr_engine setting ("auto",
    "whisper" or "parakeet"); "auto" or None picks by language
    (runner/asr_engines.py). The result names the engine used in "asr_engine".
    """
    del enable_post_processing
    from runner import flm_client

    chosen = resolve_engine(engine, normalize_language(language), npu_ready=flm_client.available)
    logger.info("Speech recognition engine: %s (podcast setting %s, language %s)", chosen, engine or "auto", language)

    reset_transcription_progress()
    update_transcription_progress("preparing_audio", 5, "Preparing audio for WhisperX")

    try:
        wav_file = audio_to_wav(mp3_file, fullPath)
        output_name = "transcript.json" if withSpeakerAssignment else "raw_transcript.json"
        output_path = os.path.join(fullPath, output_name)
        if os.path.exists(output_path):
            update_transcription_progress("completed", 100, "Loaded existing transcript", active=False)
            with open(output_path, "r", encoding="utf-8") as handle:
                return json.load(handle)

        if withSpeakerAssignment:
            result = transcribeWithSpeakerAssignment(wav_file, hw, language, chosen)
        else:
            _, result, _ = transcribe(wav_file, hw, language, chosen)
            update_transcription_progress("completed", 100, "Transcription completed", active=False)
        result["asr_engine"] = result.get("asr_engine") or chosen  # whisper when the NPU failed mid-way
        return result
    except Exception:
        update_transcription_progress("failed", 100, "WhisperX transcription failed", active=False)
        raise
