import whisperx
from whisperx.diarize import DiarizationPipeline
import os
import json
from mutagen.mp3 import MP3
from datetime import datetime
import ffmpeg
import ollama
from dotenv import load_dotenv
from resemblyzer import VoiceEncoder
import numpy as np
from pydub import AudioSegment
import numpy as np
from opensearch import insert_segment, init_open_search

load_dotenv()

HUGGING_FACE_TOKEN=os.getenv("HUGGING_FACE_TOKEN")
OUTPUT_DIR = "output"
INPUT_DIR = "input"

def detect_hardware():
    """
    Erkennt verfügbare Hardware und gibt passende Parameter für Speech-to-Text-Modelle zurück.
    """
    print("🔍 [START] Hardware-Erkennung läuft...")
    try:
        import torch
        print("✅ [STEP] torch erfolgreich importiert.")
        if torch.cuda.is_available():
            print("🚦 [STEP] CUDA ist verfügbar.")
            device = "cuda"
            total_mem = torch.cuda.get_device_properties(0).total_memory // (1024 ** 3)
            print(f"💾 [STEP] GPU VRAM erkannt: {total_mem} GB")
            if total_mem >= 16:
                batch_size = 32
                compute_type = "float16"
            elif total_mem >= 8:
                batch_size = 16
                compute_type = "float16"
            else:
                batch_size = 8
                compute_type = "float16"
            print(f"🚀 [END] GPU erkannt ({total_mem} GB VRAM): device={device}, batch_size={batch_size}, compute_type={compute_type}")
        else:
            print("🛑 [STEP] Keine CUDA-GPU gefunden, benutze CPU.")
            device = "cpu"
            batch_size = 4
            compute_type = "float32"
            print("🖥️ [END] Nur CPU erkannt: device=cpu, batch_size=4, compute_type=float32")
    except ImportError:
        print("❌ [ERROR] torch konnte nicht importiert werden, fallback auf CPU.")
        device = "cpu"
        batch_size = 4
        compute_type = "float32"
        print("🖥️ [END] torch nicht installiert, fallback auf CPU.")
    return {
        "device": device,
        "batch_size": batch_size,
        "compute_type": compute_type
    }

def check_ollama_and_models(model_name="mistral"):
    print(f"🔍 [START] Checking Ollama server using the ollama Python module...")

    # Check if Ollama is running by listing models
    try:
        print("🌐 [STEP] Querying available models via ollama.list() ...")
        models = ollama.list().get("models", [])
        if models:
            print("📦 [STEP] Available models found:")
            for model in models:
                print(f"   - {model.get('name')}")
            print("✅ [END] Ollama is ready with available models.")
            return True
        else:
            print(f"⚠️ [WARNING] No models available. Attempting to download '{model_name}'...")
            ollama.pull(model_name)
            print(f"✅ [STEP] Successfully started downloading '{model_name}'.")
            print("✅ [END] Ollama will download the model.")
            return True
    except Exception as e:
        print(f"❌ [ERROR] Ollama is not running or unreachable. Exception: {e}")
        return False
    
def mp3_to_wav(mp3_path, outputPath):
    print(f"🎵 [START] Converting MP3 to WAV: {mp3_path}")
    if not os.path.exists(outputPath):
        print(f"🔄 [STEP] WAV file does not exist. Starting conversion to: {outputPath}")
        ffmpeg.input(mp3_path).output(
            outputPath, ar=16000, ac=1, acodec="pcm_s16le"
        ).run(overwrite_output=True, quiet=True)
        print(f"✅ [STEP] Conversion complete: {outputPath}")
    else:
        print(f"⏭️ [SKIP] WAV already exists: {outputPath}")
    print(f"🎵 [END] Returning WAV path: {outputPath}")
    return outputPath

def extract_metadata(mp3_path, podcast_entry=None):
    print(f"🔍 [START] Extracting metadata from: {mp3_path}")

    print("🔄 [STEP] Loading MP3 file...")
    audio = MP3(mp3_path)
    print("✅ [STEP] MP3 file loaded.")
    tags = audio.tags if audio.tags else {}
    print(f"🔖 [STEP] Found {len(tags)} tags in MP3 file.")

    def get_tag(tag, default=""):
        value = tags.get(tag)
        if value:
            tag_value = str(value.text[0]) if hasattr(value, "text") else str(value)
            print(f"   - [TAG] {tag}: {tag_value}")
            return tag_value
        print(f"   - [TAG] {tag}: (default: '{default}')")
        return default

    raw_date = get_tag("TDRC")
    exact_date = ""
    if raw_date:
        print(f"📅 [STEP] Parsing date tag: {raw_date}")
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m", "%Y"):
            try:
                dt = datetime.strptime(raw_date, fmt)
                if fmt == "%Y":
                    exact_date = dt.strftime("%Y")
                elif fmt == "%Y-%m":
                    exact_date = dt.strftime("%Y-%m")
                else:
                    exact_date = dt.strftime("%Y-%m-%d")
                print(f"✅ [STEP] Date parsed as: {exact_date}")
                break
            except ValueError:
                continue
        if not exact_date:
            print(f"⚠️ [WARNING] Could not parse date format, using raw: {raw_date}")
            exact_date = raw_date

    print("🔗 [STEP] Collecting audio technical metadata...")
    metadata = {
        "title": get_tag("TIT2"),
        "artist": get_tag("TPE1"),
        "album": get_tag("TALB"),
        "date": exact_date,
        "genre": get_tag("TCON"),
        "comment": get_tag("COMM::'eng'"),
        "duration_seconds": round(audio.info.length, 2),
        "bitrate_kbps": int(audio.info.bitrate / 1000),
        "sample_rate_hz": audio.info.sample_rate,
        "channels": audio.info.channels,
    }
    print("✅ [STEP] Basic metadata collected.")

    if podcast_entry:
        print("🔗 [STEP] Adding podcast entry metadata...")
        metadata["podcast_name"] = podcast_entry["podcast_name"]
        metadata["description"] = podcast_entry.get("description", "")
        metadata["language"] = podcast_entry.get("language", "")
        metadata["default_speakers"] = [
            s["name"] for s in podcast_entry.get("default_speakers", [])
        ]
        print("✅ [STEP] Podcast entry metadata added.")

    filtered_metadata = {k: v for k, v in metadata.items() if v}
    print(f"✅ [END] Metadata extraction complete. Keys: {list(filtered_metadata.keys())}")

    return filtered_metadata

def load_podcasts(json_path="podcast/podcast.json"):
    print(f"📂 [START] Loading podcasts from: {json_path}")
    with open(json_path, "r", encoding="utf-8") as f:
        podcasts = json.load(f)
    print(f"✅ [END] Loaded {len(podcasts)} podcast entries.")
    return podcasts

def find_podcast_entry(name):
    print(f"🔍 [START] Searching for podcast entry matching: '{name}'")
    podcasts = load_podcasts()
    for entry in podcasts:
        print(f"   - [CHECK] Comparing with: '{entry['podcast_name']}'")
        if entry["podcast_name"].lower() in name.lower():
            print(f"✅ [FOUND] Match found: {entry['podcast_name']}")
            return entry
    print("⚠️ [END] No matching podcast entry found.")
    return None

def transcribe(audio_file, hw):
    print(f"📝 [START] Transcribing audio: {audio_file}")
   
    language = "de"
   
    print(f"🌐 [STEP] Loading WhisperX model (large-v2) for language: {language} (device: {hw['device']}, compute_type: {hw['compute_type']})")
    model = whisperx.load_model("large-v2", hw["device"], compute_type=hw["compute_type"], language=language)
    print("✅ [STEP] Model loaded.")

    print(f"🔊 [STEP] Loading audio file: {audio_file}")
    audio = whisperx.load_audio(audio_file)
    print("✅ [STEP] Audio loaded.")

    print("📝 [STEP] Running transcription...")
    result = model.transcribe(audio, batch_size=hw["batch_size"])
    print("✅ [STEP] Transcription complete.")

    print(f"🔗 [STEP] Loading alignment model for language: {language}")
    model_a, metadata = whisperx.load_align_model(language_code=language, device=hw["device"])
    print("✅ [STEP] Alignment model loaded.")

    print("🔗 [STEP] Aligning transcription segments...")
    result = whisperx.align(result["segments"], model_a, metadata, audio, hw["device"], return_char_alignments=False)
    print("✅ [STEP] Alignment complete.")

    output_path = f"{OUTPUT_DIR}/{audio_file}/raw_transcript.json"
    print(f"💾 [STEP] Saving raw transcript to {output_path}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"✅ [END] Raw transcript saved: {output_path}")

    return audio, result

def transcribeWithSpeakerAssignment(audio_file, hw):
    print(f"📝 [START] Transcribing with speaker assignment: {audio_file}")

    print("🔄 [STEP] Running base transcription...")
    audio, plainTranscribe = transcribe(audio_file, hw)
    print("✅ [STEP] Base transcription complete.")

    print("🔄 [STEP] Initializing diarization pipeline...")
    diarize_model = DiarizationPipeline(use_auth_token=HUGGING_FACE_TOKEN, device=hw["device"])
    print("✅ [STEP] Diarization pipeline initialized.")

    print("🔄 [STEP] Running diarization...")
    diarize_segments = diarize_model(audio, min_speakers=2, max_speakers=4)
    print(f"✅ [STEP] Diarization complete. Segments found: {len(diarize_segments)}")

    print("🔄 [STEP] Assigning speakers to words...")
    result = whisperx.assign_word_speakers(diarize_segments, plainTranscribe)
    print("✅ [STEP] Speaker assignment complete.")

    output_path = f"{OUTPUT_DIR}/{audio_file}transcript.json"
    print(f"💾 [STEP] Saving result to {output_path}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"✅ [END] Transcript with speaker assignment saved: {output_path}")

def runTranscribe(mp3_file, withSpeakerAssignment, fullPath, hw):
    mp3_to_wav(mp3_file, fullPath)
    if withSpeakerAssignment:
        output_path = f"{fullPath}/transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"🗣️ [MODE] Running with speaker assignment for: {mp3_file}")
        transcribeWithSpeakerAssignment(mp3_file, hw)
        print(f"✅ [DONE] Speaker assignment transcription complete for: {mp3_file}")
    else:
        output_path = f"{fullPath}/raw_transcript.json"
        if os.path.exists(output_path):
            print(f"⏭️ [SKIP] Output file already exists: {output_path}")
            with open(output_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            return content
        print(f"📝 [MODE] Running plain transcription for: {mp3_file}")
        transcribe(mp3_file, hw)
        print(f"✅ [DONE] Plain transcription complete for: {mp3_file}")

def build_podcast_summary_prompt(podcast_info, episode_info, transcript, language, withSpeakerAssignment):
    prompt = (
        f"Erstelle eine prägnante und inhaltlich fundierte Zusammenfassung der folgenden Podcast-Episode auf {language.capitalize()}. "
        f"Gehe auf die wichtigsten Themen, Argumente und Besonderheiten der Folge ein. "
        f"Beziehe den Kontext des Podcasts sowie die Persönlichkeiten und Rollen der Sprecher mit ein, sofern diese ersichtlich sind.\n\n"
        f"{podcast_info}\n"
        f"{episode_info}\n"
    )

    if withSpeakerAssignment:
        prompt += (
            f"Das folgende Transkript enthält explizite Sprecherzuordnungen. "
            f"Nutze diese Information, um zentrale Aussagen und Perspektiven den jeweiligen Sprechern zuzuordnen. "
            f"Stelle heraus, wie die Diskussion zwischen den Beteiligten verlaufen ist und welche Standpunkte vertreten wurden.\n\n"
        )
    else:
        prompt += (
            f"Das folgende Transkript enthält keine expliziten Sprecherzuordnungen. "
            f"Fasse die wichtigsten Inhalte und Themen der Episode zusammen.\n\n"
        )

    prompt += (
        f"Transkript der Episode:\n{transcript}\n\n"
        f"Gib eine zusammenhängende, verständliche und vollständige Zusammenfassung der Episode auf {language.capitalize()} aus. "
        f"Gehe dabei auf die Kernaussagen, den Gesprächsverlauf und besondere Highlights ein."
    )
    return prompt

def summarize_with_ollama(diarized_segments, podcast, metadata,withSpeakerAssignment, model="mistral", language="deutsch"):
    print("📄 Generating summary via Ollama...")

    segments = diarized_segments.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)
    
    podcast_info = (
        f"Titel des Podcasts: {podcast.get('podcast_name', 'Unbekannt')}\n"
        f"Podcast-Beschreibung: {podcast.get('description', '')}\n"
        f"Sprache: {podcast.get('language', '')}\n"
        f"Sprecher:\n"
        + "\n".join(
            f"- {sp['name']}: {sp.get('description', '')}"
            for sp in podcast.get("default_speakers", [])
        )
    )

    episode_info = ""
    if metadata:
        episode_info = (
            f"Episoden-Metadaten: {metadata}\n"
        )

    prompt = build_podcast_summary_prompt(podcast_info, episode_info, transcript, language, withSpeakerAssignment )

    try:
        response = ollama.generate(model=model, prompt=prompt)
        return response["response"]
    except Exception as e:
        print(f"❌ Ollama summarization failed: {e}")
        return ""

def load_audio_segment(file_path, start_sec, end_sec):
    print(f"Trying to load: {file_path}")
    if not file_path:
        raise ValueError("File path is None or empty!")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File does not exist: {file_path}")
    audio = AudioSegment.from_file(file_path)
    segment = audio[start_sec * 1000:end_sec * 1000]
    samples = np.array(segment.get_array_of_samples()).astype(np.float32) / (2 ** 15)
    return samples, segment.frame_rate

def assign_speakers_by_voice_sample(diarized_segments, default_speakers, encoder=None):
    print("🔍 Starting speaker assignment using voice samples...")

    if encoder is None:
        encoder = VoiceEncoder()
        print("🟢 VoiceEncoder initialized.")

    reference_embeddings = {}
    for speaker in default_speakers:
        vs = speaker.get("voice_sample_segment")
        if not vs or not vs.get('file'):
            print(f"⚠️ No voice sample for speaker: {speaker.get('name', 'Unknown')}")
            continue
        base = os.path.splitext(os.path.basename(vs['file']))[0]
        relative_file_path = f"{OUTPUT_DIR}/{base}/{vs['file']}"
        file_path = os.path.abspath(relative_file_path)

        print(f"🔊 Loading reference sample for {speaker['name']} from {file_path} [{vs['start']}s - {vs['end']}s]")
        wav, sr = load_audio_segment(file_path, vs["start"], vs["end"])
        emb = encoder.embed_utterance(wav)
        reference_embeddings[speaker["name"]] = emb
        print(f"✅ Embedded reference for {speaker['name']}")

    speaker_id_to_name = {}
    processed_speakers = set()

    for seg in diarized_segments["segments"]:
        speaker_id = seg.get('speaker')
        if speaker_id in processed_speakers:
            continue  
        base = os.path.splitext(os.path.basename(vs['file']))[0]
        file_path = f"{OUTPUT_DIR}/{base}/{vs['file']}"
        print(f"🎙️ Processing segment {speaker_id} [{seg.get('start')}s - {seg.get('end')}s] in {file_path}")
        wav, sr = load_audio_segment(file_path, seg["start"], seg["end"])
        seg_emb = encoder.embed_utterance(wav)
        similarities = {
            name: np.dot(seg_emb, ref_emb)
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

    print("✅ Speaker assignment complete.")
    return speaker_id_to_name

def summarize_speaker_opinion(speaker_name, speaker_transcript, episode_summary, model="mistral", language="deutsch"):
    """
    Generates a summary of a speaker's opinion and key points using Ollama.
    Args:
        speaker_name (str): Name of the speaker.
        speaker_transcript (str): Transcript text attributed to this speaker.
        episode_summary (str): Overall summary of the episode for context.
        model (str): LLM model name for Ollama.
        language (str): Language for the summary.
    Returns:
        str: Summary of the speaker's opinion and key points.
    """
    print(f"📝 Generating summary for {speaker_name} via Ollama...")

    prompt = (
        f"Hier ist eine Zusammenfassung der gesamten Episode:\n{episode_summary}\n\n"
        f"Hier ist das Transkript von {speaker_name}:\n{speaker_transcript}\n\n"
        f"Fasse die Meinung und die wichtigsten Argumente von {speaker_name} in prägnanten Stichpunkten auf {language} zusammen. "
        f"Konzentriere dich auf die Kernaussagen und die Haltung des Sprechers."
    )

    try:
        response = ollama.generate(model=model, prompt=prompt)
        return response.get("response") or response.get("message", {}).get("content", "")
    except Exception as e:
        print(f"❌ Ollama summarization failed for {speaker_name}: {e}")
        return ""

def summarize_speaker_opinion_from_transcript(
    diarized_segments, speaker_mapping, episode_summary, model="mistral", language="deutsch"
):
    """
    For each speaker in the transcript, generate a summary of their opinion and key points.
    """
    speaker_texts = {}
    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get("speaker")
        text = seg.get("text", "")
        speaker_texts.setdefault(speaker_id, []).append(text)

    speaker_summaries = {}

    for speaker_id, texts in speaker_texts.items():
        speaker_name = speaker_mapping.get(speaker_id, speaker_id)
        speaker_transcript = " ".join(texts)
        summary = summarize_speaker_opinion(
            speaker_name=speaker_name,
            speaker_transcript=speaker_transcript,
            episode_summary=episode_summary,
            model=model,
            language=language
        )
        speaker_summaries[speaker_name] = summary

    return speaker_summaries

def categorize_podcast(diarized_segments, model='mistral'):
    """
    Categorize a podcast using diarized segments and an Ollama model.
    
    Args:
        diarized_segments (List[Dict]): List of segments from WhisperX with 'speaker' and 'text'.
        model (str): The Ollama model to use, e.g. 'llama3'.
        max_chars (int): Maximum number of characters from the transcript to include in the prompt.
    
    Returns:
        dict: A dictionary with genre, topics, and public persons.
    """

    segments = diarized_segments.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)
    prompt = f"""
You are a podcast classification assistant.

Analyze the transcript below and answer:

- What is the genre of the podcast?
- What are the main topics discussed?
- Which public figures or organizations are mentioned?

Use only the content in the transcript. Do not make assumptions or guesses.

If a value is missing, use "unknown" or an empty list.

Respond in valid **JSON only** with this format:
{{
  "genre": "string",
  "topics": ["topic1", "topic2"],
  "public_persons": ["name1", "name2"]
}}

Transcript:
{transcript}
"""
    
    try:
        response = ollama.chat(model=model, messages=[
            {"role": "user", "content": prompt}
        ])
        content = response['message']['content']

        return json.loads(content)

    except json.JSONDecodeError:
        print("Failed to parse JSON from Ollama's response:")
        print(content)
    except Exception as e:
        print("An error occurred while categorizing:", e)

    return None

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
    podcast = find_podcast_entry(metadata["album"])
    speaker_mapping = assign_speakers_by_voice_sample(transcript,podcast.get("default_speakers"))
    categorize = categorize_podcast(transcript)
    
    episodeSummary = summarize_with_ollama(transcript, podcast, metadata, withSpeakerAssignment, language=podcast["language"])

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

    result = {
        "podcast": podcast,
        "episodeMetadata": metadata,
        "content": transcript,
        "summary": {
            "episode": episodeSummary
        },
        "categorize": categorize,
        "speakers": speakers_section
    }

    insert_segment(result)
    output_path = f"{OUTPUT_DIR}/{base}/final.json"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2))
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