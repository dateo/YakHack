import os
import json
from opensearch import insert_segment
from transcription import runTranscribe
from metadata import extract_metadata, find_podcast_entry
from audio_utils import assign_speakers_by_voice_sample
from summarization import categorize_podcast, summarize_with_ollama, summarize_speaker_opinion_from_transcript
from hardware import check_ollama_and_models, detect_hardware
from config import OUTPUT_DIR, INPUT_DIR
from typesavtey import Result, EpisodeSummary
from dataclasses import asdict

def process(mp3_file, withSpeakerAssignment=True, hw=any):
    print(f"🎧 [START] Processing: {mp3_file}")
    print(f"📁 [PATH] Checking/creating output directory for: {mp3_file}")
    base = os.path.splitext(os.path.basename(mp3_file))[0]
    fullPath = f"{OUTPUT_DIR}/{base}"
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(fullPath, exist_ok=True)
    print(f"📁 [PATH] Output directory ready: {fullPath}")

    transcript = runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw)

    print("🔍 [START] Loading podcast metadata...")

    metadata = extract_metadata(mp3_file)
    podcast = find_podcast_entry(metadata.album)
    speaker_mapping = assign_speakers_by_voice_sample(transcript,podcast.default_speakers)
    categorize = categorize_podcast(transcript)
    
    episodeSummary = summarize_with_ollama(transcript, podcast, metadata, withSpeakerAssignment, language=podcast.language)

    speakers_section = []
    if withSpeakerAssignment:
        speaker_summaries = summarize_speaker_opinion_from_transcript(transcript,speaker_mapping, episodeSummary)
        print(speaker_summaries)
        for speaker_id, speaker_name in speaker_mapping.items():
            summary = speaker_summaries.get(speaker_name, "")
            speakers_section.append({
                "id": speaker_id,
                "name": speaker_name,
                "summary": summary
            })

    result = Result(
        podcast=podcast,
        episodeMetadata=metadata,
        content=transcript,
        summary=EpisodeSummary(episode=episodeSummary),
        categorize=categorize,
        speakers=speakers_section
    )
    result_dict = asdict(result)

    output_path = f"{OUTPUT_DIR}/{base}/final.json"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result_dict, ensure_ascii=False, indent=2))

    insert_segment(result_dict)
    print(f"🎧 [END] Finished processing: {mp3_file}")

def process_all_mp3s(input_dir=INPUT_DIR, withSpeakerAssignment=True, hw= any):
    mp3_files = [
        os.path.join(input_dir, f)
        for f in os.listdir(input_dir)
        if f.lower().endswith(".mp3")
    ]
    if not mp3_files:
        print(f"Keine MP3-Dateien im Verzeichnis {input_dir} gefunden.")
        return

    print(f"Gefundene MP3-Dateien: {mp3_files}")

    for mp3_file in mp3_files:
        try:
            process(mp3_file, withSpeakerAssignment=withSpeakerAssignment, hw=hw)
        except Exception as e:
            print(f"❌ Fehler bei der Verarbeitung von {mp3_file}: {e}")

if __name__ == "__main__":
    ollamaRunning = check_ollama_and_models()
    if ollamaRunning == False:
        exit(1)
    hw = detect_hardware()

    process_all_mp3s(INPUT_DIR, withSpeakerAssignment=True, hw=hw)