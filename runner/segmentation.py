from __future__ import annotations

from typing import Any, Dict, List


def update_word_segments_after_merge(
    word_segments: List[Dict[str, Any]],
    merged_segments: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not word_segments:
        return word_segments

    speaker_timeline = [
        {
            "start": float(segment.get("start", 0.0)),
            "end": float(segment.get("end", 0.0)),
            "speaker": segment.get("speaker"),
        }
        for segment in merged_segments
    ]
    speaker_timeline.sort(key=lambda segment: segment["start"])

    updated_words: List[Dict[str, Any]] = []
    for word in word_segments:
        word_start = float(word.get("start", 0.0))
        word_end = float(word.get("end", 0.0))
        word_mid = (word_start + word_end) / 2
        updated_word = dict(word)

        for segment in speaker_timeline:
            if segment["start"] <= word_mid <= segment["end"]:
                updated_word["speaker"] = segment["speaker"]
                break

        updated_words.append(updated_word)

    return updated_words


def merge_consecutive_speaker_segments(
    transcript_data: Dict[str, Any],
    min_gap_seconds: float = 0.5,
    max_merge_duration: float = 300.0,
) -> Dict[str, Any]:
    segments = transcript_data.get("segments", [])
    word_segments = transcript_data.get("word_segments", [])
    if not segments:
        return transcript_data

    merged_segments: List[Dict[str, Any]] = []
    current_segment: Dict[str, Any] | None = None

    for segment in segments:
        speaker = segment.get("speaker")
        start_time = float(segment.get("start", 0.0))
        end_time = float(segment.get("end", 0.0))
        text = str(segment.get("text", "")).strip()
        words = list(segment.get("words", []))

        if current_segment is None or current_segment.get("speaker") != speaker or speaker is None:
            if current_segment is not None:
                merged_segments.append(current_segment)
            current_segment = {
                "start": start_time,
                "end": end_time,
                "text": text,
                "speaker": speaker,
                "words": words,
                "merged_from": 1,
            }
            continue

        gap = start_time - float(current_segment["end"])
        new_duration = end_time - float(current_segment["start"])
        if gap <= min_gap_seconds and new_duration <= max_merge_duration and text:
            current_segment["end"] = end_time
            current_segment["text"] = f"{current_segment['text']} {text}".strip()
            current_segment["words"].extend(words)
            current_segment["merged_from"] += 1
            continue

        merged_segments.append(current_segment)
        current_segment = {
            "start": start_time,
            "end": end_time,
            "text": text,
            "speaker": speaker,
            "words": words,
            "merged_from": 1,
        }

    if current_segment is not None:
        merged_segments.append(current_segment)

    cleaned = dict(transcript_data)
    cleaned["segments"] = merged_segments
    cleaned["word_segments"] = update_word_segments_after_merge(word_segments, merged_segments)
    return cleaned


def apply_final_transcript_cleanup(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = merge_consecutive_speaker_segments(transcript_data)
    segments = [
        dict(segment)
        for segment in cleaned.get("segments", [])
        if str(segment.get("text", "")).strip()
    ]
    segments.sort(key=lambda segment: float(segment.get("start", 0.0)))

    for index in range(len(segments) - 1):
        current_end = float(segments[index].get("end", 0.0))
        next_start = float(segments[index + 1].get("start", 0.0))
        if next_start < current_end:
            boundary = (current_end + next_start) / 2
            segments[index]["end"] = boundary
            segments[index + 1]["start"] = boundary

    cleaned["segments"] = segments
    return cleaned
