import ollama
import json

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
