from typing import Dict, List, Any, Optional
import time

def merge_consecutive_speaker_segments(
    transcript_data: Dict[str, Any],
    min_gap_seconds: float = 0.5,
    max_merge_duration: float = 300.0  # 5 minutes max per merged segment
) -> Dict[str, Any]:
    """
    Merge consecutive segments that have the same speaker to improve readability.
    
    Args:
        transcript_data: WhisperX transcript data with segments and word_segments
        min_gap_seconds: Minimum gap between segments to still consider merging
        max_merge_duration: Maximum duration for a merged segment (prevents overly long segments)
        
    Returns:
        Updated transcript data with merged segments
    """
    print("🔗 [MERGE] Starting consecutive speaker segment merging...")
    merge_start = time.time()
    
    segments = transcript_data.get("segments", [])
    word_segments = transcript_data.get("word_segments", [])
    
    if not segments:
        print("⚠️ [MERGE] No segments to merge")
        return transcript_data
    
    print(f"📊 [MERGE] Processing {len(segments)} segments, {len(word_segments)} word segments")
    
    merged_segments = []
    current_segment = None
    merge_count = 0
    
    for i, segment in enumerate(segments):
        speaker = segment.get("speaker")
        start_time = float(segment.get("start", 0))
        end_time = float(segment.get("end", 0))
        text = segment.get("text", "").strip()
        words = segment.get("words", [])
        
        # Debug logging for first few segments
        if i < 5:
            print(f"   🔍 Segment {i}: Speaker={speaker}, Time={start_time:.2f}-{end_time:.2f}s, Text='{text[:50]}...'")
        
        # If this is the first segment or speaker changed, start a new merged segment
        if (current_segment is None or 
            current_segment.get("speaker") != speaker or
            speaker is None):
            
            # Save previous merged segment if it exists
            if current_segment is not None:
                merged_segments.append(current_segment)
            
            # Start new merged segment
            current_segment = {
                "start": start_time,
                "end": end_time,
                "text": text,
                "speaker": speaker,
                "words": words.copy() if words else [],
                "merged_from": 1  # Track how many original segments were merged
            }
            
        else:
            # Same speaker - check if we should merge
            gap = start_time - current_segment["end"]
            current_duration = current_segment["end"] - current_segment["start"]
            new_duration = end_time - current_segment["start"]
            
            # Merge conditions:
            # 1. Gap is small enough
            # 2. Merged segment won't be too long
            # 3. Both segments have the same speaker (already checked above)
            if (gap <= min_gap_seconds and 
                new_duration <= max_merge_duration and
                text):  # Don't merge empty segments
                
                # Merge the segments
                current_segment["end"] = end_time
                current_segment["text"] = (current_segment["text"] + " " + text).strip()
                current_segment["words"].extend(words if words else [])
                current_segment["merged_from"] += 1
                merge_count += 1
                
                # Debug logging for merges
                if merge_count <= 10:  # Log first 10 merges
                    print(f"   ✅ Merged segment {i} (gap: {gap:.2f}s, duration: {new_duration:.2f}s)")
                
            else:
                # Gap too large or segment would be too long - start new segment
                merged_segments.append(current_segment)
                
                current_segment = {
                    "start": start_time,
                    "end": end_time,
                    "text": text,
                    "speaker": speaker,
                    "words": words.copy() if words else [],
                    "merged_from": 1
                }
                
                # Debug logging for gap decisions
                if gap > min_gap_seconds and merge_count <= 10:
                    print(f"   ⏭️ Gap too large for segment {i}: {gap:.2f}s > {min_gap_seconds}s")
                elif new_duration > max_merge_duration and merge_count <= 10:
                    print(f"   ⏭️ Merged segment too long for segment {i}: {new_duration:.2f}s > {max_merge_duration}s")
    
    # Don't forget the last segment
    if current_segment is not None:
        merged_segments.append(current_segment)
    
    # Update word-level timestamps if needed
    # Note: word_segments might need adjustment if segment boundaries change significantly
    updated_word_segments = update_word_segments_after_merge(word_segments, segments, merged_segments)
    
    # Create the updated transcript data
    updated_data = transcript_data.copy()
    updated_data["segments"] = merged_segments
    updated_data["word_segments"] = updated_word_segments
    
    # Add merge statistics
    original_count = len(segments)
    merged_count_final = len(merged_segments)
    reduction_percent = ((original_count - merged_count_final) / original_count * 100) if original_count > 0 else 0
    
    merge_time = time.time() - merge_start
    
    print(f"✅ [MERGE] Segment merging completed in {merge_time:.2f}s")
    print(f"   📊 Merge statistics:")
    print(f"      - Original segments: {original_count}")
    print(f"      - Merged segments: {merged_count_final}")
    print(f"      - Reduction: {original_count - merged_count_final} segments ({reduction_percent:.1f}%)")
    print(f"      - Merges performed: {merge_count}")
    
    # Show some examples of merged segments
    print(f"   📋 Sample merged segments:")
    for i, seg in enumerate(merged_segments[:3]):
        duration = seg["end"] - seg["start"]
        merged_from = seg.get("merged_from", 1)
        text_preview = seg["text"][:80] + "..." if len(seg["text"]) > 80 else seg["text"]
        print(f"      {i+1}. Speaker {seg['speaker']}: {duration:.1f}s (from {merged_from} segments)")
        print(f"         '{text_preview}'")
    
    return updated_data

def update_word_segments_after_merge(
    word_segments: List[Dict], 
    original_segments: List[Dict], 
    merged_segments: List[Dict]
) -> List[Dict]:
    """
    Update word-level segments to maintain consistency after segment merging.
    
    Args:
        word_segments: Original word-level segments
        original_segments: Original sentence-level segments  
        merged_segments: New merged segments
        
    Returns:
        Updated word segments
    """
    if not word_segments:
        return word_segments
    
    print(f"🔤 [WORD MERGE] Updating {len(word_segments)} word segments...")
    
    # Create a mapping from time ranges to new speakers
    speaker_timeline = []
    for seg in merged_segments:
        speaker_timeline.append({
            "start": seg["start"],
            "end": seg["end"], 
            "speaker": seg["speaker"]
        })
    
    # Sort by start time to ensure correct ordering
    speaker_timeline.sort(key=lambda x: x["start"])
    
    # Update each word segment with the correct speaker from merged segments
    updated_words = []
    updates_made = 0
    
    for word in word_segments:
        word_start = float(word.get("start", 0))
        word_end = float(word.get("end", 0))
        word_mid = (word_start + word_end) / 2  # Use midpoint for speaker assignment
        
        # Find which merged segment this word belongs to
        assigned_speaker = word.get("speaker")  # Keep original as fallback
        
        for seg in speaker_timeline:
            if seg["start"] <= word_mid <= seg["end"]:
                if assigned_speaker != seg["speaker"]:
                    updates_made += 1
                assigned_speaker = seg["speaker"]
                break
        
        # Create updated word segment
        updated_word = word.copy()
        updated_word["speaker"] = assigned_speaker
        updated_words.append(updated_word)
    
    print(f"✅ [WORD MERGE] Updated {updates_made} word speaker assignments")
    return updated_words

def apply_final_transcript_cleanup(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply final cleanup steps to the transcript including segment merging.
    This should be called as one of the last steps in the transcription pipeline.
    
    Args:
        transcript_data: Complete transcript data from WhisperX
        
    Returns:
        Cleaned and optimized transcript data
    """
    print("🧹 [CLEANUP] Applying final transcript cleanup...")
    cleanup_start = time.time()
    
    # Step 1: Merge consecutive speaker segments
    merged_data = merge_consecutive_speaker_segments(
        transcript_data,
        min_gap_seconds=0.5,    # Merge if gap is less than 0.5 seconds
        max_merge_duration=300  # Don't create segments longer than 5 minutes
    )
    
    # Step 2: Remove empty segments
    segments = merged_data.get("segments", [])
    cleaned_segments = []
    removed_empty = 0
    
    for segment in segments:
        text = segment.get("text", "").strip()
        if text and len(text) > 0:
            cleaned_segments.append(segment)
        else:
            removed_empty += 1
    
    if removed_empty > 0:
        print(f"🗑️ [CLEANUP] Removed {removed_empty} empty segments")
        merged_data["segments"] = cleaned_segments
    
    # Step 3: Sort segments by start time (should already be sorted, but ensure it)
    merged_data["segments"].sort(key=lambda x: float(x.get("start", 0)))
    
    # Step 4: Validate segment timing consistency
    segments = merged_data["segments"]
    timing_fixes = 0
    
    for i in range(len(segments) - 1):
        current_end = float(segments[i].get("end", 0))
        next_start = float(segments[i + 1].get("start", 0))
        
        # If there's overlap or segments are too close, adjust
        if next_start < current_end:
            # Small overlap - adjust the boundary
            boundary = (current_end + next_start) / 2
            segments[i]["end"] = boundary
            segments[i + 1]["start"] = boundary
            timing_fixes += 1
    
    if timing_fixes > 0:
        print(f"🔧 [CLEANUP] Fixed {timing_fixes} timing overlaps")
    
    cleanup_time = time.time() - cleanup_start
    
    # Final statistics
    final_segments = len(merged_data.get("segments", []))
    final_words = len(merged_data.get("word_segments", []))
    
    print(f"✅ [CLEANUP] Final cleanup completed in {cleanup_time:.2f}s")
    print(f"   📊 Final transcript structure:")
    print(f"      - Segments: {final_segments}")
    print(f"      - Word segments: {final_words}")
    print(f"      - Empty segments removed: {removed_empty}")
    print(f"      - Timing fixes applied: {timing_fixes}")
    
    return merged_data