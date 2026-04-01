from __future__ import annotations

import json
import os
from typing import Any, Dict, Tuple

from audio_utils import audio_to_wav
from config import HUGGING_FACE_TOKEN
from logger import logger
from runner.hardware_manager import hardware_manager
from runner.models import HardwareConfig
from runner.segmentation import apply_final_transcript_cleanup


def format_seconds(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}:{minutes:02d}:{secs:02d}"


def _load_whisperx():  # type: ignore[no-untyped-def]
    import whisperx

    return whisperx


def _model_candidates(hw: HardwareConfig) -> list[HardwareConfig]:
    fallbacks = [
        hw,
        HardwareConfig(device=hw.device, batch_size=max(hw.batch_size // 2, 2), compute_type="float32"),
        HardwareConfig(device="cpu", batch_size=4, compute_type="float32"),
    ]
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
    whisperx = _load_whisperx()
    key = f"whisperx:model:large-v2:{language}:{config.device}:{config.compute_type}"
    return hardware_manager.get_or_load(
        key,
        lambda: whisperx.load_model(
            "large-v2",
            config.device,
            compute_type=config.compute_type,
            language=language,
        ),
    )


def _load_alignment_model(language: str, device: str):
    whisperx = _load_whisperx()
    key = f"whisperx:align:{language}:{device}"
    return hardware_manager.get_or_load(
        key,
        lambda: whisperx.load_align_model(language_code=language, device=device),
    )


def _load_diarization_pipeline(device: str):
    from whisperx.diarize import DiarizationPipeline

    key = f"whisperx:diarization:{device}"
    return hardware_manager.get_or_load(
        key,
        lambda: DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=device),
    )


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
            logger.warning(
                "WhisperX failed for device=%s compute_type=%s batch_size=%s",
                config.device,
                config.compute_type,
                config.batch_size,
                exc_info=True,
            )
            if config.device == "cuda" and _is_cuda_runtime_mismatch(exc):
                candidates = [candidate for candidate in candidates if candidate.device != "cuda"]
                index = 0
                continue
        index += 1

    if model is None or selected_config is None:
        raise RuntimeError("Failed to load WhisperX model for all candidate configurations")

    return model, selected_config


def transcribe(audio_file: str, hw: HardwareConfig) -> Tuple[Any, Dict[str, Any], HardwareConfig]:
    whisperx = _load_whisperx()
    language = "de"
    model, selected_config = _select_transcription_model(hw, language)

    audio = whisperx.load_audio(audio_file)
    result = model.transcribe(audio, batch_size=selected_config.batch_size)

    try:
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

    return audio, apply_final_transcript_cleanup(result), selected_config


def transcribeWithSpeakerAssignment(audio_file: str, hw: HardwareConfig) -> Dict[str, Any]:
    whisperx = _load_whisperx()
    audio_preview = whisperx.load_audio(audio_file)
    logger.info("Audio duration for diarization: %s", format_seconds(len(audio_preview) / 16000))

    audio, base_transcript, selected_config = transcribe(audio_file, hw)
    diarizer = _load_diarization_pipeline(selected_config.device)
    diarize_segments = diarizer(audio, min_speakers=2, max_speakers=4)
    result = whisperx.assign_word_speakers(diarize_segments, base_transcript)
    return apply_final_transcript_cleanup(result)


def runTranscribe(
    mp3_file: str,
    withSpeakerAssignment: bool,
    fullPath: str,
    hw: HardwareConfig,
    enable_post_processing: bool = False,
) -> Dict[str, Any]:
    del enable_post_processing

    wav_file = audio_to_wav(mp3_file, fullPath)
    output_name = "transcript.json" if withSpeakerAssignment else "raw_transcript.json"
    output_path = os.path.join(fullPath, output_name)
    if os.path.exists(output_path):
        with open(output_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    if withSpeakerAssignment:
        return transcribeWithSpeakerAssignment(wav_file, hw)

    _, result, _ = transcribe(wav_file, hw)
    return result
