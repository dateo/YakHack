import whisperx
from whisperx.diarize import DiarizationPipeline
import os
import json
import time
from config import HUGGING_FACE_TOKEN
from audio_utils import mp3_to_wav
from speakerMerger import apply_final_transcript_cleanup
from logger import logger
from typesavtey import HardwareConfig

def format_seconds(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}"


def transcribe(audio_file, hw):
    """
    Transcribes audio with robust WhisperX error handling and multiple fallback strategies.
    """
    logger.info(f"📝 [START] Transcribing audio: {audio_file}")
    
    configs_to_try = [
        hw,  
        HardwareConfig(device=hw.device, batch_size=max(hw.batch_size // 2, 2), compute_type="float32"),
        HardwareConfig(device="cpu", batch_size=4, compute_type="float32"), 
    ]
    
    seen = set()
    unique_configs = []
    for config in configs_to_try:
        config_tuple = (config.device, config.batch_size, config.compute_type)
        if config_tuple not in seen:
            seen.add(config_tuple)
            unique_configs.append(config)
    
    language = "de"
    model = None
    current_hw = None
    
    for i, config in enumerate(unique_configs):
        try:
            logger.info(f"🔧 [ATTEMPT {i+1}/{len(unique_configs)}] Trying config: device={config.device}, compute_type={config.compute_type}, batch_size={config.batch_size}")
            
            logger.info(f"🌐 [STEP] Loading WhisperX model (large-v2) for language: {language}")
            model = whisperx.load_model("large-v2", config.device, compute_type=config.compute_type, language=language)
            current_hw = config
            logger.info(f"✅ [STEP] Model loaded successfully with config {i+1}")
            break
            
        except Exception as e:
            logger.warning(f"⚠️ [STEP] Config {i+1} failed: {str(e)}")
            if i == len(unique_configs) - 1:
                logger.error(f"❌ [ERROR] All model loading attempts failed. Last error: {str(e)}")
                raise RuntimeError(f"Failed to load WhisperX model with any configuration. Last error: {str(e)}")
    
    try:
        logger.info(f"🔊 [STEP] Loading audio file: {audio_file}")
        audio = whisperx.load_audio(audio_file)
        logger.info("✅ [STEP] Audio loaded successfully.")
        
        logger.info("📝 [STEP] Running transcription...")
        result = model.transcribe(audio, batch_size=current_hw.batch_size)
        logger.info("✅ [STEP] Transcription complete.")
        
        try:
            logger.info(f"🔗 [STEP] Loading alignment model for language: {language}")
            model_a, metadata = whisperx.load_align_model(language_code=language, device=current_hw.device)
            logger.info("✅ [STEP] Alignment model loaded.")
            
            logger.info("🔗 [STEP] Aligning transcription segments...")
            result = whisperx.align(result["segments"], model_a, metadata, audio, current_hw.device, return_char_alignments=False)
            logger.info("✅ [STEP] Alignment complete.")
            
        except Exception as e:
            logger.warning(f"⚠️ [STEP] Alignment failed: {str(e)}")
            logger.info("📝 [STEP] Continuing with transcription only (no alignment)")
        
        logger.info("🧹 [STEP] Applying final transcript cleanup...")
        cleanup_start = time.time()
        result = apply_final_transcript_cleanup(result)
        cleanup_time = time.time() - cleanup_start
        logger.info(f"✅ [STEP] Transcript cleanup complete in {cleanup_time:.2f}s")
        
        logger.info(f"🎉 [END] Transcription completed successfully for: {audio_file}")
        return audio, result
        
    except Exception as e:
        logger.error(f"❌ [ERROR] Transcription failed for {audio_file}: {str(e)}", exc_info=True)
        raise

def transcribeWithSpeakerAssignment(audio_file, hw):
    logger.info(f"📝 [START] Transcribing with speaker assignment: {audio_file}")
    
    audio_temp = whisperx.load_audio(audio_file)
    audio_duration_sec = len(audio_temp) / 16000
    logger.info(f"📊 [INFO] Audio duration: {format_seconds(audio_duration_sec)}")
    
    logger.info("🎯 [PHASE 1/4] Running basic transcription...")
    transcription_start = time.time()
    audio, plainTranscribe = transcribe(audio_file, hw)
    transcription_time = time.time() - transcription_start
    logger.info(f"✅ [PHASE 1/4] Base transcription complete in {transcription_time:.2f}s")
    logger.info(f"   📊 Found {len(plainTranscribe.get('segments', []))} segments")

    logger.info("🎯 [PHASE 2/4] Speaker diarization...")
    diarization_start = time.time()
    
    logger.info("🔄 [STEP] Initializing diarization pipeline...")
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw.device)
    logger.info("✅ [STEP] Diarization pipeline initialized.")

    logger.info("🔄 [STEP] Running diarization...")
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    diarization_time = time.time() - diarization_start
    diarize_realtime_factor = diarization_time / audio_duration_sec
    
    logger.info(f"✅ [PHASE 2/4] Diarization complete in {diarization_time:.2f}s ({diarize_realtime_factor:.2f}x realtime)")
    logger.info(f"   📊 Detected speakers/segments: {len(diarize_segments) if hasattr(diarize_segments, '__len__') else 'unknown'}")

    logger.info("🎯 [PHASE 3/4] Assigning speakers to words...")
    assignment_start = time.time()
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    assignment_time = time.time() - assignment_start
    logger.info(f"✅ [PHASE 3/4] Speaker assignment complete in {assignment_time:.2f}s")
    logger.info(f"   📊 Result structure: {list(result.keys())}")

    logger.info("🎯 [PHASE 4/4] Final transcript cleanup and segment merging...")
    cleanup_start = time.time()
    result = apply_final_transcript_cleanup(result)
    cleanup_time = time.time() - cleanup_start
    logger.info(f"✅ [PHASE 4/4] Transcript cleanup complete in {cleanup_time:.2f}s")

    total_time = transcription_time + diarization_time + assignment_time + cleanup_time
    logger.info(f"🎯 [FINAL SUMMARY] Complete pipeline finished in {total_time:.2f}s")
    logger.info(f"   📊 Breakdown:")
    logger.info(f"      - Transcription: {transcription_time:.2f}s ({(transcription_time/total_time)*100:.1f}%)")
    logger.info(f"      - Diarization: {diarization_time:.2f}s ({(diarization_time/total_time)*100:.1f}%)")
    logger.info(f"      - Speaker assignment: {assignment_time:.2f}s ({(assignment_time/total_time)*100:.1f}%)")
    logger.info(f"      - Cleanup & merging: {cleanup_time:.2f}s ({(cleanup_time/total_time)*100:.1f}%)")
    logger.info(f"   🚀 Overall performance: {total_time/audio_duration_sec:.2f}x realtime")
    logger.info(f"   📝 Result: Exact WhisperX output with speaker assignments")

    return result

def runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw, enable_post_processing=False):
    """
    Main transcription function - word-for-word output (no LLM modifications by default).
    
    Args:
        mp3_file: Input MP3 file path
        withSpeakerAssignment: Whether to perform speaker diarization
        fullPath: Output directory path
        hw: Hardware configuration
        enable_post_processing: Whether to run language model post-processing (DISABLED by default)
    """
    logger.info(f"🎵 [START] Word-for-word processing: {mp3_file}")
    logger.info(f"   Output directory: {fullPath}")
    logger.info(f"   Speaker assignment: {'Enabled' if withSpeakerAssignment else 'Disabled'}")
    logger.info(f"   Post-processing: {'Enabled (LLM modifications)' if enable_post_processing else 'Disabled (preserving exact WhisperX output)'}")
    logger.info(f"   Hardware: {hw.device} (batch_size: {hw.batch_size}, compute_type: {hw.compute_type})")
    
    wav_conversion_start = time.time()
    wav_file = mp3_to_wav(mp3_file, fullPath)
    wav_conversion_time = time.time() - wav_conversion_start
    logger.info(f"✅ [CONVERT] MP3 to WAV conversion completed in {wav_conversion_time:.2f}s")
    
    if withSpeakerAssignment:
        output_path = f"{fullPath}/transcript.json"
        if os.path.exists(output_path):
            logger.info(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        
        logger.info(f"🗣️ [MODE] Running transcription with speaker assignment")
        result = transcribeWithSpeakerAssignment(wav_file, hw)
        logger.info(f"✅ [DONE] Speaker assignment transcription complete")
        return result
    else:
        output_path = f"{fullPath}/raw_transcript.json"
        if os.path.exists(output_path):
            logger.info(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        
        logger.info(f"📝 [MODE] Running basic transcription")
        _, result = transcribe(wav_file, hw)
        logger.info(f"✅ [DONE] Basic transcription complete")
        return result