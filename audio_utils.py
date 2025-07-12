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

def analyze_speaker_changes_in_segment(
    segment: Dict[str, Any],
    encoder: VoiceEncoder,
    audio_file_path: str,
    chunk_duration: float = 2.0
) -> List[Dict[str, Any]]:
    """
    Analyze a segment for potential speaker changes by splitting it into chunks.
    
    Args:
        segment: Segment dictionary with start, end, text, words
        encoder: VoiceEncoder instance
        audio_file_path: Path to audio file
        chunk_duration: Duration in seconds for analysis chunks
        
    Returns:
        List of sub-segments with speaker assignments
    """
    start_time = float(segment.get("start", 0))
    end_time = float(segment.get("end", 0))
    duration = end_time - start_time
    
    # If segment is short, return as-is
    if duration < chunk_duration * 2:
        return [segment]
    
    print(f"🔍 [SPEAKER ANALYSIS] Analyzing segment {start_time:.1f}-{end_time:.1f}s for speaker changes...")
    
    try:
        # Load audio segment
        from audio_utils import load_audio_segment
        audio_samples, sample_rate = load_audio_segment(audio_file_path, int(start_time), int(end_time))
        
        # Split into chunks for analysis
        chunk_samples = int(chunk_duration * sample_rate)
        chunks = []
        embeddings = []
        
        for i in range(0, len(audio_samples), chunk_samples):
            chunk = audio_samples[i:i + chunk_samples]
            if len(chunk) < sample_rate * 0.5:  # Skip chunks shorter than 0.5 seconds
                continue
                
            chunk_start = start_time + (i / sample_rate)
            chunk_end = min(start_time + ((i + len(chunk)) / sample_rate), end_time)
            
            # Get embedding for this chunk
            try:
                embedding = encoder.embed_utterance(chunk)
                chunks.append({
                    "start": chunk_start,
                    "end": chunk_end,
                    "embedding": embedding,
                    "audio": chunk
                })
                embeddings.append(embedding)
            except Exception as e:
                print(f"⚠️ [SPEAKER ANALYSIS] Failed to embed chunk {chunk_start:.1f}s: {e}")
                continue
        
        if len(chunks) < 2:
            return [segment]
        
        # Analyze similarity between consecutive chunks
        speaker_changes = []
        similarity_threshold = 0.8  # Adjust based on testing
        
        for i in range(len(chunks) - 1):
            similarity = float(np.dot(embeddings[i], embeddings[i + 1]))
            print(f"   📊 Chunk {i} -> {i+1}: similarity = {similarity:.3f}")
            
            if similarity < similarity_threshold:
                speaker_changes.append(chunks[i + 1]["start"])
                print(f"   🔄 Potential speaker change at {chunks[i + 1]['start']:.1f}s")
        
        # If no speaker changes detected, return original segment
        if not speaker_changes:
            print(f"   ✅ No speaker changes detected")
            return [segment]
        
        # Split segment at detected speaker changes
        sub_segments = []
        current_start = start_time
        
        for change_point in speaker_changes:
            if change_point > current_start:
                sub_segments.append({
                    "start": current_start,
                    "end": change_point,
                    "text": "",  # Will be filled later
                    "speaker": None,  # Will be assigned later
                    "words": []  # Will be filled later
                })
                current_start = change_point
        
        # Add final segment
        sub_segments.append({
            "start": current_start,
            "end": end_time,
            "text": "",
            "speaker": None,
            "words": []
        })
        
        # Distribute words across sub-segments
        words = segment.get("words", [])
        for word in words:
            word_start = float(word.get("start", 0))
            
            # Find which sub-segment this word belongs to
            for sub_seg in sub_segments:
                if sub_seg["start"] <= word_start < sub_seg["end"]:
                    sub_seg["words"].append(word)
                    break
        
        # Generate text for each sub-segment
        for sub_seg in sub_segments:
            sub_seg["text"] = " ".join(word.get("word", "") for word in sub_seg["words"]).strip()
        
        # Remove empty sub-segments
        sub_segments = [seg for seg in sub_segments if seg["text"]]
        
        print(f"   🔄 Split into {len(sub_segments)} sub-segments")
        for i, sub_seg in enumerate(sub_segments):
            print(f"      {i+1}. {sub_seg['start']:.1f}-{sub_seg['end']:.1f}s: '{sub_seg['text'][:50]}...'")
        
        return sub_segments
        
    except Exception as e:
        print(f"❌ [SPEAKER ANALYSIS] Error analyzing segment: {e}")
        return [segment]

def improved_assign_speakers_by_voice_sample(
    diarized_segments: Dict[str, Any],
    default_speakers: List[Speaker],
    encoder: Optional[VoiceEncoder] = None,
    use_seaweed: bool = True,
    enable_segment_analysis: bool = True
) -> Tuple[Dict[Any, str], Dict[str, Any]]:
    """
    Improved speaker assignment with segment analysis for mixed-speaker segments.
    
    Args:
        diarized_segments: Segments with speaker IDs
        default_speakers: List of known speakers with voice samples
        encoder: Optional pre-initialized VoiceEncoder
        use_seaweed: Whether to look for files in SeaweedFS
        enable_segment_analysis: Whether to analyze segments for speaker changes
        
    Returns:
        Tuple of (speaker mapping, updated segments)
    """
    print("🔍 Starting improved speaker assignment with segment analysis...")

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
            from audio_utils import load_audio_segment
            wav, sr = load_audio_segment(file_path, int(vs.start), int(vs.end))
            emb = encoder.embed_utterance(wav)
            reference_embeddings[speaker.name] = emb
            print(f"✅ Embedded reference for {speaker.name}")
        except Exception as e:
            print(f"❌ Failed to load voice sample for {speaker.name}: {e}")

    if not reference_embeddings:
        print("❌ No reference embeddings available")
        return {}, diarized_segments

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
        return {}, diarized_segments

    # Process segments with potential splitting
    updated_segments = []
    speaker_id_to_name: Dict[Any, str] = {}
    processed_speakers: set = set()
    
    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get('speaker')
        segment_duration = float(seg.get('end', 0)) - float(seg.get('start', 0))
        
        print(f"🎙️ Processing segment {speaker_id} [{seg['start']:.1f}s - {seg['end']:.1f}s] duration: {segment_duration:.1f}s")
        
        # For longer segments (>10s), check for potential speaker changes
        if enable_segment_analysis and segment_duration > 10.0:
            print(f"🔍 Long segment detected, analyzing for speaker changes...")
            sub_segments = analyze_speaker_changes_in_segment(seg, encoder, audio_file_path)
            
            # Assign speakers to each sub-segment
            for i, sub_seg in enumerate(sub_segments):
                try:
                    from audio_utils import load_audio_segment
                    wav, sr = load_audio_segment(audio_file_path, int(sub_seg['start']), int(sub_seg['end']))
                    seg_emb = encoder.embed_utterance(wav)
                    
                    similarities = {
                        name: float(np.dot(seg_emb, ref_emb))
                        for name, ref_emb in reference_embeddings.items()
                    }
                    
                    best_speaker = max(similarities, key=similarities.get)
                    best_similarity = similarities[best_speaker]
                    
                    # Create new speaker ID for sub-segments
                    sub_speaker_id = f"{speaker_id}_{i}" if len(sub_segments) > 1 else speaker_id
                    
                    sub_seg['speaker'] = sub_speaker_id
                    speaker_id_to_name[sub_speaker_id] = best_speaker
                    
                    print(f"   📍 Sub-segment {i+1}: {best_speaker} (similarity: {best_similarity:.3f})")
                    
                    updated_segments.append(sub_seg)
                    
                except Exception as e:
                    print(f"❌ Failed to process sub-segment {i}: {e}")
                    sub_seg['speaker'] = speaker_id
                    speaker_id_to_name[speaker_id] = "Unbekannt"
                    updated_segments.append(sub_seg)
        else:
            # Process segment normally
            try:
                from audio_utils import load_audio_segment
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
                
                updated_segments.append(seg)
                processed_speakers.add(speaker_id)
                
            except Exception as e:
                print(f"❌ Failed to process segment {speaker_id}: {e}")
                speaker_id_to_name[speaker_id] = "Unbekannt"
                updated_segments.append(seg)
                processed_speakers.add(speaker_id)

    # Update the segments in the original structure
    updated_diarized_segments = diarized_segments.copy()
    updated_diarized_segments["segments"] = updated_segments
    
    print("✅ Improved speaker assignment complete.")
    print(f"📊 Results: {len(updated_segments)} segments, {len(speaker_id_to_name)} speaker assignments")
    
    return speaker_id_to_name, updated_diarized_segments

def debug_speaker_assignment_quality(
    segments: List[Dict[str, Any]], 
    speaker_mapping: Dict[Any, str]
) -> Dict[str, Any]:
    """
    Debug and analyze the quality of speaker assignments.
    
    Args:
        segments: List of segments with speaker assignments
        speaker_mapping: Mapping of speaker IDs to names
        
    Returns:
        Quality analysis dictionary
    """
    print("🔍 [DEBUG] Analyzing speaker assignment quality...")
    
    analysis = {
        "total_segments": len(segments),
        "speakers_found": len(set(seg.get("speaker") for seg in segments if seg.get("speaker"))),
        "speaker_distribution": {},
        "potential_issues": [],
        "segment_lengths": [],
        "speaker_transitions": []
    }
    
    # Analyze speaker distribution
    for seg in segments:
        speaker_id = seg.get("speaker")
        speaker_name = speaker_mapping.get(speaker_id, "Unknown")
        duration = float(seg.get("end", 0)) - float(seg.get("start", 0))
        
        if speaker_name not in analysis["speaker_distribution"]:
            analysis["speaker_distribution"][speaker_name] = {
                "segments": 0,
                "total_duration": 0,
                "avg_duration": 0
            }
        
        analysis["speaker_distribution"][speaker_name]["segments"] += 1
        analysis["speaker_distribution"][speaker_name]["total_duration"] += duration
        analysis["segment_lengths"].append(duration)
    
    # Calculate averages
    for speaker_data in analysis["speaker_distribution"].values():
        if speaker_data["segments"] > 0:
            speaker_data["avg_duration"] = speaker_data["total_duration"] / speaker_data["segments"]
    
    # Check for potential issues
    for i, seg in enumerate(segments):
        duration = float(seg.get("end", 0)) - float(seg.get("start", 0))
        text = seg.get("text", "")
        
        # Very long segments might contain multiple speakers
        if duration > 20.0:
            analysis["potential_issues"].append({
                "type": "long_segment",
                "segment_index": i,
                "duration": duration,
                "text_preview": text[:100] + "..." if len(text) > 100 else text
            })
        
        # Segments with multiple greetings
        greetings = ["guten morgen", "hallo", "schönen guten", "guten tag"]
        greeting_count = sum(1 for greeting in greetings if greeting in text.lower())
        if greeting_count > 1:
            analysis["potential_issues"].append({
                "type": "multiple_greetings",
                "segment_index": i,
                "greeting_count": greeting_count,
                "text_preview": text[:100] + "..." if len(text) > 100 else text
            })
    
    # Analyze speaker transitions
    prev_speaker = None
    for seg in segments:
        current_speaker = speaker_mapping.get(seg.get("speaker"), "Unknown")
        if prev_speaker and prev_speaker != current_speaker:
            analysis["speaker_transitions"].append({
                "from": prev_speaker,
                "to": current_speaker,
                "time": seg.get("start", 0)
            })
        prev_speaker = current_speaker
    
    # Print analysis
    print(f"📊 [DEBUG] Quality Analysis Results:")
    print(f"   Total segments: {analysis['total_segments']}")
    print(f"   Speakers identified: {analysis['speakers_found']}")
    print(f"   Speaker distribution:")
    for speaker, data in analysis["speaker_distribution"].items():
        print(f"      {speaker}: {data['segments']} segments, {data['total_duration']:.1f}s total, {data['avg_duration']:.1f}s avg")
    
    if analysis["potential_issues"]:
        print(f"   ⚠️ Potential issues found: {len(analysis['potential_issues'])}")
        for issue in analysis["potential_issues"][:3]:  # Show first 3
            print(f"      {issue['type']}: {issue}")
    
    return analysis