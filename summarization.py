from typing import Dict, Any, List, Optional, Union
from typesavtey import PodcastEntry, Metadata
import ollama
import json

def build_podcast_summary_prompt(
    podcast_info: str,
    episode_info: str,
    transcript: str,
    language: str,
    withSpeakerAssignment: bool
) -> str:
    prompt = (
        f"Erstelle eine prägnante und inhaltlich fundierte Zusammenfassung der folgenden Podcast-Episode auf {language.capitalize()}. "
        f"Gehe auf die wichtigsten Themen, Argumente und Besonderheiten der Folge ein. "
        f"Beziehe den Kontext des Podcasts sowie die Persönlichkeiten und Rollen der Sprecher mit ein, sofern diese ersichtlich sind.\n\n"
        f"{podcast_info}\n"
        f"{episode_info}\n"
    )
    if withSpeakerAssignment:
        prompt += (
            "Das folgende Transkript enthält explizite Sprecherzuordnungen. "
            "Nutze diese Information, um zentrale Aussagen und Perspektiven den jeweiligen Sprechern zuzuordnen. "
            "Stelle heraus, wie die Diskussion zwischen den Beteiligten verlaufen ist und welche Standpunkte vertreten wurden.\n\n"
        )
    else:
        prompt += (
            "Das folgende Transkript enthält keine expliziten Sprecherzuordnungen. "
            "Fasse die wichtigsten Inhalte und Themen der Episode zusammen.\n\n"
        )
    prompt += (
        f"Transkript der Episode:\n{transcript}\n\n"
        f"Gib eine zusammenhängende, verständliche und vollständige Zusammenfassung der Episode auf {language.capitalize()} aus. "
        f"Gehe dabei auf die Kernaussagen, den Gesprächsverlauf und besondere Highlights ein."
    )
    return prompt

def summarize_with_ollama(
    diarized_segments: Dict[str, Any],
    podcast: PodcastEntry,
    metadata: Optional[Metadata],
    withSpeakerAssignment: bool,
    model: str = "mistral",
    language: str = "deutsch"
) -> str:
    print("📄 Generating summary via Ollama...")

    segments = diarized_segments.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)

    podcast_info = (
        f"Titel des Podcasts: {podcast.podcast_name}\n"
        f"Podcast-Beschreibung: {podcast.description}\n"
        f"Sprache: {podcast.language}\n"
        f"Sprecher:\n"
        + "\n".join(
            f"- {sp.name}: {sp.description}"
            for sp in podcast.default_speakers
        )
    )

    episode_info = ""
    if metadata:
        episode_info = (
            f"Episoden-Metadaten: {metadata}\n"
        )

    prompt = build_podcast_summary_prompt(podcast_info, episode_info, transcript, language, withSpeakerAssignment)

    try:
        response = ollama.generate(model=model, prompt=prompt)
        return response["response"]
    except Exception as e:
        print(f"❌ Ollama summarization failed: {e}")
        return ""

def summarize_speaker_opinion(
    speaker_name: str,
    speaker_transcript: str,
    episode_summary: str,
    model: str = "mistral",
    language: str = "deutsch"
) -> str:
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
    diarized_segments: Dict[str, Any],
    speaker_mapping: Dict[Any, str],
    episode_summary: str,
    model: str = "mistral",
    language: str = "deutsch"
) -> Dict[str, str]:
    speaker_texts: Dict[Any, List[str]] = {}
    for seg in diarized_segments.get("segments", []):
        speaker_id = seg.get("speaker")
        text = seg.get("text", "")
        speaker_texts.setdefault(speaker_id, []).append(text)

    speaker_summaries: Dict[str, str] = {}
    for speaker_id, texts in speaker_texts.items():
        speaker_name = speaker_mapping.get(speaker_id, str(speaker_id))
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

def categorize_podcast(
    diarized_segments: Dict[str, Any],
    model: str = 'mistral'
) -> Optional[Dict[str, Union[str, List[str]]]]:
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
