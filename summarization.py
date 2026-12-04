from typing import Dict, Any, List, Optional, Tuple, Union, Set
from typesavtey import PodcastEntry, Metadata 
import json
import os
import time
from opensearch import init_open_search
from speakerMerger import apply_final_transcript_cleanup
from config import LLM_BASE_URL
from runner import chunking
from runner.provenance import ANALYSIS_TEMPERATURE
from runner import statements as statements_mod
from runner.languages import output_language
from runner.public_persons import clean_public_persons
from runner.llm import get_judge_client, get_llm_client
from logger import logger

# Output caps: a reply that does not stop (seen once in 4.6 minutes) must not hold up the episode
SUMMARY_MAX_TOKENS = 1200
CATEGORIES_MAX_TOKENS = 500

# Prompt versions, recorded with every result (runner/provenance.py, #50): bump when a prompt's wording changes
SUMMARY_PROMPT_VERSION = "summary-7"            # merge step cites lead and overview sentences too
CATEGORIES_PROMPT_VERSION = "categories-3"      # transcripts of recordings, not podcasts
SPEAKER_SUMMARY_PROMPT_VERSION = "speaker-summary-4"  # recordings, not episodes

PERSONS_RULE = ("Only publicly known people mentioned by name (politicians, celebrities, researchers, authors, "
                "public officials). Not the people taking part in the conversation (hosts, guests, meeting "
                "participants), not organisations or companies, not roles.")

def analyze_speaker_patterns_from_merged_segments(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze speaker patterns using merged segments for better insights.
    
    Args:
        transcript_data: Transcript data with merged segments
        
    Returns:
        Speaker analysis statistics
    """
    logger.info(" [ANALYSIS] Analyzing speaker patterns from merged segments...")
    
    segments = transcript_data.get("segments", [])
    if not segments:
        return {}
    
    speaker_stats = {}
    total_duration = 0
    total_words = 0
    
    for segment in segments:
        speaker = segment.get("speaker")
        if not speaker:
            continue
            
        duration = segment.get("end", 0) - segment.get("start", 0)
        text = segment.get("text", "")
        word_count = len(text.split()) if text else 0
        merged_from = segment.get("merged_from", 1)
        
        if speaker not in speaker_stats:
            speaker_stats[speaker] = {
                "total_duration": 0,
                "total_words": 0,
                "segment_count": 0,
                "merged_segments": 0,
                "avg_segment_length": 0,
                "speaking_rate": 0  
            }
        
        stats = speaker_stats[speaker]
        stats["total_duration"] += duration
        stats["total_words"] += word_count
        stats["segment_count"] += 1
        if merged_from > 1:
            stats["merged_segments"] += 1
        
        total_duration += duration
        total_words += word_count
    
    for speaker, stats in speaker_stats.items():
        if stats["segment_count"] > 0:
            stats["avg_segment_length"] = stats["total_duration"] / stats["segment_count"]
        if stats["total_duration"] > 0:
            stats["speaking_rate"] = (stats["total_words"] / stats["total_duration"]) * 60
        stats["percentage_of_total_time"] = (stats["total_duration"] / total_duration) * 100 if total_duration > 0 else 0
        stats["percentage_of_total_words"] = (stats["total_words"] / total_words) * 100 if total_words > 0 else 0
    
    analysis = {
        "speakers": speaker_stats,
        "total_speakers": len(speaker_stats),
        "total_duration": total_duration,
        "total_words": total_words,
        "total_segments": len(segments),
        "avg_words_per_minute": (total_words / total_duration) * 60 if total_duration > 0 else 0
    }
    
    logger.info(f" [ANALYSIS] Speaker analysis completed:")
    logger.info(f"    {len(speaker_stats)} speakers identified")
    logger.info(f"    {len(segments)} merged segments analyzed")
    for speaker, stats in speaker_stats.items():
        logger.info(f"    {speaker}: {stats['total_duration']:.1f}s ({stats['percentage_of_total_time']:.1f}%), "
              f"{stats['total_words']} words, {stats['speaking_rate']:.1f} wpm")
    
    return analysis

def get_existing_categories_from_opensearch(index_name: str = "yakhack_index") -> Dict[str, Set[str]]:
    """
    Retrieve existing genres, topics, and public persons from OpenSearch to maintain consistency.
    
    Returns:
        Dict with 'genres', 'topics', and 'public_persons' sets
    """
    logger.info(" [CATEGORIZATION] Retrieving existing categories from OpenSearch...")
    
    try:
        client, _, _, _ = init_open_search()
        
        search_body = {
            "size": 0,
            "aggs": {
                "genres": {
                    "terms": {
                        "field": "categorize.genre.keyword",
                        "size": 100,
                        "min_doc_count": 1
                    }
                },
                "topics": {
                    "terms": {
                        "field": "categorize.topics.keyword", 
                        "size": 500,
                        "min_doc_count": 1
                    }
                },
                "public_persons": {
                    "terms": {
                        "field": "categorize.public_persons.keyword",
                        "size": 1000,
                        "min_doc_count": 1
                    }
                }
            }
        }
        
        response = client.search(index=index_name, body=search_body)
        
        categories = {
            "genres": set(),
            "topics": set(), 
            "public_persons": set()
        }
        
        if "aggregations" in response:
            aggs = response["aggregations"]
            
            if "genres" in aggs and "buckets" in aggs["genres"]:
                categories["genres"] = {
                    bucket["key"] for bucket in aggs["genres"]["buckets"] 
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
            
            if "topics" in aggs and "buckets" in aggs["topics"]:
                categories["topics"] = {
                    bucket["key"] for bucket in aggs["topics"]["buckets"]
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
            
            if "public_persons" in aggs and "buckets" in aggs["public_persons"]:
                categories["public_persons"] = {
                    bucket["key"] for bucket in aggs["public_persons"]["buckets"]
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
        
        logger.info(f" [CATEGORIZATION] Retrieved {len(categories['genres'])} genres, "
              f"{len(categories['topics'])} topics, {len(categories['public_persons'])} public persons")
        
        if categories["genres"]:
            logger.info(f"    Sample genres: {list(categories['genres'])[:5]}")
        if categories["topics"]:
            logger.info(f"    Sample topics: {list(categories['topics'])[:10]}")
        if categories["public_persons"]:
            logger.info(f"    Sample public persons: {list(categories['public_persons'])[:10]}")
        
        return categories
        
    except Exception as e:
        logger.warning(f" [CATEGORIZATION] Failed to retrieve existing categories: {e}")
        logger.info("   Falling back to fresh categorization...")
        return {"genres": set(), "topics": set(), "public_persons": set()}

def find_similar_episodes(transcript_text: str, index_name: str = "yakhack_index", limit: int = 5) -> List[Dict]:
    """
    Find similar episodes using semantic search to inform categorization.
    
    Args:
        transcript_text: The transcript text to find similarities for
        index_name: OpenSearch index name
        limit: Number of similar episodes to retrieve
        
    Returns:
        List of similar episode documents with their categories
    """
    logger.info(f" [SIMILARITY] Finding {limit} similar episodes for context...")
    
    try:
        client, model, _, _ = init_open_search()
        
        sample_text = transcript_text[:1000] if len(transcript_text) > 1000 else transcript_text
        embedding = model.encode(sample_text).tolist()
        
        search_body = {
            "size": limit,
            "_source": ["categorize", "episodeMetadata.title", "podcast.podcast_name"],
            "query": {
                "script_score": {
                    "query": {"match_all": {}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                        "params": {"query_vector": embedding}
                    }
                }
            }
        }
        
        response = client.search(index=index_name, body=search_body)
        
        similar_episodes = []
        if "hits" in response and "hits" in response["hits"]:
            for hit in response["hits"]["hits"]:
                if "_source" in hit and "categorize" in hit["_source"]:
                    episode_info = {
                        "score": hit["_score"],
                        "categorize": hit["_source"]["categorize"],
                        "title": hit["_source"].get("episodeMetadata", {}).get("title", "Unknown"),
                        "podcast": hit["_source"].get("podcast", {}).get("podcast_name", "Unknown")
                    }
                    similar_episodes.append(episode_info)
        
        logger.info(f" [SIMILARITY] Found {len(similar_episodes)} similar episodes")
        for i, ep in enumerate(similar_episodes[:3], 1):
            logger.info(f"   {i}. {ep['title']} (score: {ep['score']:.3f})")
        
        return similar_episodes
        
    except Exception as e:
        logger.warning(f" [SIMILARITY] Failed to find similar episodes: {e}")
        return []

def build_enhanced_categorization_prompt(
    transcript: str,
    existing_categories: Dict[str, Set[str]],
    similar_episodes: List[Dict],
    speaker_analysis: Optional[Dict[str, Any]] = None
) -> str:
    """Build an enhanced prompt using existing OpenSearch data and speaker analysis for consistency."""
    
    existing_genres = sorted(list(existing_categories["genres"]))[:20]
    existing_topics = sorted(list(existing_categories["topics"]))[:50]
    existing_persons = sorted(list(existing_categories["public_persons"]))[:100]
    
    transcript_sample = transcript  # whole transcript, or section findings when it does not fit (#30 follow-up)
    
    prompt = f"""You are a classification system for transcripts of recordings (interviews, lectures, discussions, podcasts). Your task is to analyze the transcript and return ONLY valid JSON.

**CRITICAL: You must respond with valid JSON only. No explanations, no text before or after the JSON.**

**Response Format (EXACTLY this structure):**
{{
  "genre": "string",
  "topics": ["topic1", "topic2"],
  "public_persons": ["name1", "name2"]
}}

**Existing Categories in Database:**
"""
    
    if existing_genres:
        prompt += f"""
**Genres ({len(existing_categories['genres'])} total):**
{', '.join(existing_genres)}
"""
    
    if existing_topics:
        prompt += f"""
**Topics ({len(existing_categories['topics'])} total):**
{', '.join(existing_topics)}
"""
    
    if existing_persons:
        prompt += f"""
**Public Persons ({len(existing_categories['public_persons'])} total):**
{', '.join(existing_persons)}
"""
    
    if speaker_analysis:
        prompt += f"""
**Speaker Analysis:**
- Total speakers: {speaker_analysis.get('total_speakers', 'unknown')}
- Total duration: {speaker_analysis.get('total_duration', 0):.1f} seconds
"""
    
    if similar_episodes:
        prompt += f"""
**Similar Recordings for Context:**
"""
        for i, ep in enumerate(similar_episodes[:2], 1):  
            cat = ep["categorize"]
            prompt += f"""{i}. Genre: {cat.get('genre', 'unknown')}, Topics: {', '.join(cat.get('topics', [])[:3])}
"""
    
    prompt += f"""

**Instructions:**
1. Choose ONE genre from existing list or create new if necessary
2. Select 2-5 relevant topics (prefer existing ones)
3. public_persons: {PERSONS_RULE}
4. Use German terms if transcript is in German

**IMPORTANT: Return ONLY the JSON object. No other text.**

**Transcript to analyze:**
{transcript_sample}

**JSON Response:**"""
    
    return prompt

SECTION_FINDINGS_PROMPT = """Read this part ({index} of {count}) of the transcript of a recording and return ONLY JSON:
{{"topics": ["2-5 main subjects of this part"], "public_persons": ["names"]}}
public_persons: {rule}
Use German terms if the transcript is German.

Transcript part:
{text}

JSON:"""


def categorization_material(transcript: str, model: Optional[str] = None) -> str:
    """
    What the categorization prompt gets: the whole transcript when it fits the
    context (it used to be the first 3,000 characters, i.e. the introduction),
    otherwise the topics and people found section by section.
    """
    room = SECTION_FINDINGS_PROMPT.format(index=1, count=1, rule=PERSONS_RULE, text="") + " " * 2500  # + category lists
    if chunking.fits(transcript, room):
        return transcript
    sections = chunking.split(transcript, chunking.budget(room))
    logger.info(f" [CATEGORIZATION] Transcript too long for one request: topics and people from {len(sections)} sections")
    topics: Dict[str, int] = {}
    persons: Dict[str, int] = {}
    client = get_llm_client()
    for i, part in enumerate(sections, 1):
        try:
            found = parse_llm_json(client.chat([{"role": "user", "content": SECTION_FINDINGS_PROMPT.format(
                index=i, count=len(sections), rule=PERSONS_RULE, text=part)}], model=model,
                max_tokens=CATEGORIES_MAX_TOKENS, temperature=ANALYSIS_TEMPERATURE)) or {}
        except Exception as exc:  # one failed section must not cost the whole categorization
            logger.warning(f" [CATEGORIZATION] Section {i} failed: {exc}")
            continue
        for key, bucket in (("topics", topics), ("public_persons", persons)):
            values = found.get(key) if isinstance(found, dict) else None
            for value in values if isinstance(values, list) else []:
                name = str(value).strip()
                if name:
                    bucket[name] = bucket.get(name, 0) + 1
    ranked = lambda bucket: ", ".join(name for name, _ in sorted(bucket.items(), key=lambda kv: -kv[1]))
    return (f"[The transcript is long; these are the findings from its {len(sections)} sections, most frequent first.]\n"
            f"Topics found: {ranked(topics) or 'none'}\n"
            f"Public persons found: {ranked(persons) or 'none'}\n"
            f"Beginning of the transcript: {transcript[:1500]}")


def categorize_podcast_enhanced(
    diarized_segments: Dict[str, Any],
    model: Optional[str] = None,
    use_opensearch_context: bool = True,
    apply_speaker_merging: bool = True,
    max_retries: int = 2
) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Enhanced podcast categorization with better JSON handling and retries.
    
    Args:
        diarized_segments: Transcript segments (will be merged if apply_speaker_merging=True)
        model: model id on the language model server; None uses LLM_MODEL
        use_opensearch_context: Whether to use existing OpenSearch data for context
        apply_speaker_merging: Whether to apply speaker merging before analysis
        max_retries: Number of retry attempts for failed JSON parsing
        
    Returns:
        Categorization result with genre, topics, and public persons
    """
    logger.info(" [CATEGORIZATION] Starting enhanced podcast categorization...")
    logger.info(f" [CATEGORIZATION] Using language model at: {LLM_BASE_URL}")
    categorization_start = time.time()
    
    transcript_data = diarized_segments
    if apply_speaker_merging:
        logger.info(" [CATEGORIZATION] Applying speaker merging for better analysis...")
        merge_start = time.time()
        transcript_data = apply_final_transcript_cleanup(diarized_segments)
        merge_time = time.time() - merge_start
        logger.info(f" [CATEGORIZATION] Speaker merging completed in {merge_time:.2f}s")
    
    segments = transcript_data.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)
    
    if not transcript.strip():
        logger.warning(" [CATEGORIZATION] Empty transcript, cannot categorize")
        return None
    
    logger.info(f" [CATEGORIZATION] Transcript length: {len(transcript)} characters from {len(segments)} merged segments")
    
    speaker_analysis = analyze_speaker_patterns_from_merged_segments(transcript_data)
    
    existing_categories = {"genres": set(), "topics": set(), "public_persons": set()}
    similar_episodes = []
    
    if use_opensearch_context:
        context_start = time.time()
        existing_categories = get_existing_categories_from_opensearch()
        similar_episodes = find_similar_episodes(transcript, limit=2) 
        context_time = time.time() - context_start
        logger.info(f" [CATEGORIZATION] Context retrieval took {context_time:.2f}s")
    else:
        logger.warning(" [CATEGORIZATION] Skipping OpenSearch context (disabled)")
    
    prompt_start = time.time()
    material = categorization_material(transcript, model)
    if use_opensearch_context and (existing_categories["genres"] or existing_categories["topics"]):
        prompt = build_enhanced_categorization_prompt(
            material, 
            existing_categories, 
            similar_episodes,
            speaker_analysis
        )
        logger.info(" [CATEGORIZATION] Using enhanced prompt with OpenSearch context")
    else:
        prompt = f"""You classify transcripts of recordings (interviews, lectures, discussions, podcasts). Analyze this transcript and respond with ONLY valid JSON.

**REQUIRED FORMAT (respond with ONLY this JSON structure):**
{{
  "genre": "string",
  "topics": ["topic1", "topic2", "topic3"],
  "public_persons": ["name1", "name2"]
}}

**Rules:**
- Genre: Choose one category (e.g., "Politik", "Interview", "Gesundheit", "Bildung")
- Topics: 2-5 main subjects discussed
- Public persons: {PERSONS_RULE}
- Use German terms if transcript is German

**Transcript:**
{material}

**JSON Response:**"""
        logger.warning(" [CATEGORIZATION] Using simple prompt with explicit JSON format")
    
    prompt_time = time.time() - prompt_start
    
    client = get_llm_client()
    
    for attempt in range(max_retries + 1):
        logger.info(f" [CATEGORIZATION] Attempt {attempt + 1}/{max_retries + 1} - Querying {model} at {LLM_BASE_URL}...")
        llm_start = time.time()
        
        try:
            content = client.chat([{"role": "user", "content": prompt}], model=model, max_tokens=CATEGORIES_MAX_TOKENS,
                                  temperature=ANALYSIS_TEMPERATURE)
            llm_time = time.time() - llm_start
            
            logger.info(f" [CATEGORIZATION] LLM response received in {llm_time:.2f}s")
            logger.info(f" [CATEGORIZATION] Response length: {len(content)} characters")
            
            parse_start = time.time()
            result = parse_llm_json(content)
            parse_time = time.time() - parse_start
            
            if result:
                if not isinstance(result, dict):
                    logger.error("    Result is not a dictionary")
                    if attempt < max_retries:
                        continue
                    else:
                        break
                
                result.setdefault("genre", "unknown")
                result.setdefault("topics", [])
                result.setdefault("public_persons", [])
                
                if isinstance(result["topics"], list):
                    result["topics"] = [str(topic).strip() for topic in result["topics"] if str(topic).strip()][:8] 
                else:
                    result["topics"] = []
                    
                if isinstance(result["public_persons"], list):
                    result["public_persons"] = clean_public_persons(
                        [str(person) for person in result["public_persons"]],
                        transcript,
                        speaker_names={str(seg.get("speaker_name") or "") for seg in segments},
                        known_persons=existing_categories.get("public_persons") or (),
                        log=lambda message: logger.info(f"    {message}"),
                    )[:10]
                else:
                    result["public_persons"] = []
                
                total_time = time.time() - categorization_start
                logger.info(f" [CATEGORIZATION] Enhanced categorization completed in {total_time:.2f}s")
                logger.info(f"    Timing breakdown:")
                if apply_speaker_merging:
                    logger.info(f"      - Speaker merging: {merge_time:.2f}s")
                logger.info(f"      - Context retrieval: {context_time:.2f}s" if use_opensearch_context else "      - Context: disabled")
                logger.info(f"      - Prompt building: {prompt_time:.2f}s")
                logger.info(f"      - LLM query: {llm_time:.2f}s")
                logger.info(f"      - JSON parsing: {parse_time:.2f}s")
                logger.info(f"    Results:")
                logger.info(f"      - Genre: {result['genre']}")
                logger.info(f"      - Topics ({len(result['topics'])}): {result['topics']}")
                logger.info(f"      - Public persons ({len(result['public_persons'])}): {result['public_persons']}")
                
                return result
            else:
                logger.error(f"    Parsing failed on attempt {attempt + 1}")
                if attempt < max_retries:
                    logger.info(f"    Retrying with simplified prompt...")
                    prompt = f"""Analyze this transcript and return ONLY this JSON format:

{{"genre": "Interview", "topics": ["topic1", "topic2"], "public_persons": ["name1"]}}

Public persons: {PERSONS_RULE}

Transcript: {material}

JSON:"""
                
        except Exception as e:
            llm_time = time.time() - llm_start
            logger.error(f" [CATEGORIZATION] LLM error on attempt {attempt + 1} after {llm_time:.2f}s: {e}")
            if attempt < max_retries:
                logger.info("    Retrying...")
            
    total_time = time.time() - categorization_start
    logger.error(f" [CATEGORIZATION] All attempts failed after {total_time:.2f}s, using defaults")
    
    default_result = {
        "genre": "unknown",
        "topics": [],
        "public_persons": []
    }
    
    try:
        content_lower = transcript.lower()
        
        if any(word in content_lower for word in ['interview', 'gespräch']):
            default_result["genre"] = "Interview"
        elif any(word in content_lower for word in ['politik', 'government']):
            default_result["genre"] = "Politik"
        elif any(word in content_lower for word in ['gesundheit', 'medical', 'doctor']):
            default_result["genre"] = "Gesundheit"
        
        logger.info(f"    Default result: {default_result}")
    except Exception as e:
        logger.warning(f"    Even default analysis failed: {e}")
    
    return default_result

def build_podcast_summary_prompt(
    podcast_info: str,
    episode_info: str,
    transcript: str,
    language: str,
    withSpeakerAssignment: bool
) -> str:
    language, write_in = output_language(language)
    prompt = (
        f"Erstelle eine prägnante und inhaltlich fundierte Zusammenfassung der folgenden Aufnahme auf {language}. "
        f"Gehe auf die wichtigsten Themen, Argumente und Besonderheiten der Aufnahme ein. "
        f"Beziehe den Kontext des Projekts sowie die Persönlichkeiten und Rollen der Sprecher mit ein, sofern diese ersichtlich sind.\n\n"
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
            "Fasse die wichtigsten Inhalte und Themen der Aufnahme zusammen.\n\n"
        )
    prompt += (
        f"Transkript der Aufnahme, in nummerierten Passagen:\n{transcript}\n\n"
        f"Gib eine zusammenhängende, verständliche und vollständige Zusammenfassung der Aufnahme auf {language} aus. "
        f"Gehe dabei auf die Kernaussagen, den Gesprächsverlauf und besondere Highlights ein. "
        f"{statements_mod.CITE_INSTRUCTION_DE} {SUMMARY_FORM}\n\n{write_in}"
    )
    return prompt


SUMMARY_FORM = ("Umfang: etwa 150 bis 300 Wörter. Antworte ausschließlich mit der Zusammenfassung: "
                "keine Einleitung wie „Hier ist …“ oder „Here is …“, keine Rückfragen, keine Angebote. "
                "Gib nur wieder, was im Transkript steht; erfinde keine Namen, Zahlen oder Zusammenhänge.")


def summary_section_prompt(header: str, text: str, index: int, count: int, language: str) -> str:
    language, write_in = output_language(language)
    return (f"{header}\nDies ist Abschnitt {index} von {count} des Transkripts einer Aufnahme.\n\n"
            f"Abschnitt, in nummerierten Passagen:\n{text}\n\n"
            f"Fasse diesen Abschnitt auf {language} in etwa 100 bis 200 Wörtern zusammen: Themen, "
            f"Kernaussagen, wer was vertritt. Antworte nur mit der Zusammenfassung des Abschnitts; "
            f"erfinde nichts dazu. {statements_mod.CITE_INSTRUCTION_DE}\n\n{write_in}")


def summary_combine_prompt(header: str, parts: List[str], language: str) -> str:
    language, write_in = output_language(language)
    joined = "\n\n".join(f"Abschnitt {i}:\n{p}" for i, p in enumerate(parts, 1))
    return (f"{header}\nHier sind Zusammenfassungen aufeinanderfolgender Abschnitte derselben Aufnahme.\n\n"
            f"{joined}\n\n"
            f"Fasse sie auf {language} zu einer zusammenhängenden Zusammenfassung der gesamten Aufnahme "
            f"zusammen, in der Reihenfolge des Gesprächs. Erwähne keine Abschnitte oder Teile: die Zusammenfassung "
            f"soll sich lesen, als wäre sie aus dem ganzen Transkript entstanden. {statements_mod.KEEP_CITATIONS_DE} "
            f"{SUMMARY_FORM}\n\n{write_in}")

def summarize_episode(
    diarized_segments: Dict[str, Any],
    podcast: PodcastEntry,
    metadata: Optional[Metadata],
    withSpeakerAssignment: bool,
    model: Optional[str] = None,
    language: str = "deutsch"
) -> str:
    """The episode summary as people read it (without passage numbers); see summarize_episode_with_statements."""
    text, _ = summarize_episode_with_statements(diarized_segments, podcast, metadata, withSpeakerAssignment,
                                                model=model, language=language)
    return text


def summarize_episode_with_statements(
    diarized_segments: Dict[str, Any],
    podcast: PodcastEntry,
    metadata: Optional[Metadata],
    withSpeakerAssignment: bool,
    model: Optional[str] = None,
    language: str = "deutsch",
) -> Tuple[str, List[Dict[str, Any]]]:
    """
    The summary and its statements with proof (#51): every sentence cites numbered
    passages, the quotes are cut from the transcript, and each statement is
    support-checked (SUPPORT_CHECK=off skips that).
    """
    logger.info(" Generating summary...")
    logger.info(f" Using language model at: {LLM_BASE_URL}")

    segments = diarized_segments.get("segments", [])
    transcript = statements_mod.numbered_passages(segments)

    podcast_info = (
        f"Projekt: {podcast.podcast_name}\n"
        f"Projektbeschreibung: {podcast.description}\n"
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
            f"Metadaten der Aufnahme: {metadata}\n"
        )

    header = f"{podcast_info}\n{episode_info}"
    cited = chunking.map_reduce(
        transcript,
        single=lambda text: build_podcast_summary_prompt(podcast_info, episode_info, text, language, withSpeakerAssignment),
        section=lambda text, i, n: summary_section_prompt(header, text, i, n, language),
        combine=lambda parts: summary_combine_prompt(header, parts, language),
        ask=lambda prompt: _complete(prompt, model, "Summarization"),
        log=lambda message: logger.info(f" [SUMMARY] {message}"),
        check=_checked_citations,
    )
    if not cited.strip():
        return "", []
    ask = (lambda prompt: _support(prompt, statements_mod.judge_model())) if statements_mod.support_enabled() else None
    found = statements_mod.build_statements(cited, segments, ask, titles=quotable_titles(podcast, metadata),
                                            similarity=statements_mod.embedding_similarity)
    logger.info(f" [SUMMARY] {len(found)} statements: {statements_mod.summary_counts(found)}")
    return statements_mod.strip_citations(cited), found


def _checked_citations(source: str, reply: str) -> str:
    """Citations only of passages the model was shown; a dropped leading digit is repaired when unambiguous."""
    fixed, repaired, dropped = statements_mod.fix_citations(reply, statements_mod.passage_numbers(source))
    if repaired or dropped:
        logger.info(f" [SUMMARY] citations outside the text shown: {repaired} repaired, {dropped} dropped")
    return fixed


def quotable_titles(podcast: PodcastEntry, metadata: Any) -> List[str]:
    """The podcast's and the episode's names, which a summary may put in quotation marks (not transcript quotes)."""
    titles = [podcast.podcast_name]
    if isinstance(metadata, str):  # a plain description, as in benchmarks/llm_compare.py
        titles.append(metadata)
    else:
        title = getattr(metadata, "title", None)  # Metadata.title; a str's .title is a method, hence the branch
        if isinstance(title, str):
            titles.append(title)
    return [t for t in titles if isinstance(t, str) and t.strip()]


def _support(prompt: str, model: Optional[str]) -> str:
    # SUPPORT_CHECK_URL: the judge on its own server; otherwise the summary's
    client = get_judge_client() if (os.getenv("SUPPORT_CHECK_URL") or "").strip() else get_llm_client()
    return client.complete(prompt, model=model, max_tokens=statements_mod.SUPPORT_MAX_TOKENS,
                                     temperature=ANALYSIS_TEMPERATURE)


def _complete(prompt: str, model: Optional[str], what: str) -> str:
    try:
        return get_llm_client().complete(prompt, model=model, max_tokens=SUMMARY_MAX_TOKENS,
                                         temperature=ANALYSIS_TEMPERATURE)
    except Exception as e:
        logger.error(f" {what} failed: {e}")
        return ""

def summarize_speaker_opinion(
    speaker_name: str,
    speaker_transcript: str,
    episode_summary: str,
    model: Optional[str] = None,
    language: str = "deutsch"
) -> str:
    logger.info(f" Generating summary for {speaker_name}...")
    logger.info(f" Using language model at: {LLM_BASE_URL}")
    
    language, write_in = output_language(language)
    task = (f"Fasse die Meinung und die wichtigsten Argumente von {speaker_name} in prägnanten Stichpunkten auf {language} zusammen "
            f"(höchstens 8 Stichpunkte). Konzentriere dich auf die Kernaussagen und die Haltung des Sprechers. "
            f"Antworte nur mit den Stichpunkten, ohne Rückfragen.\n\n{write_in}")
    context = f"Hier ist eine Zusammenfassung der gesamten Aufnahme:\n{episode_summary}\n\n"
    return chunking.map_reduce(
        speaker_transcript,
        single=lambda text: f"{context}Hier ist das Transkript von {speaker_name}:\n{text}\n\n{task}",
        section=lambda text, i, n: f"{context}Hier ist Teil {i} von {n} der Aussagen von {speaker_name}:\n{text}\n\n{task}",
        combine=lambda parts: (f"{context}Hier sind Stichpunkte zu {speaker_name} aus aufeinanderfolgenden Teilen der Aufnahme:\n\n"
                               + "\n\n".join(parts) + f"\n\nFühre sie zusammen, ohne Wiederholungen. {task}"),
        ask=lambda prompt: _complete(prompt, model, f"Summarization for {speaker_name}"),
        log=lambda message: logger.info(f" [SPEAKER SUMMARY] {speaker_name}: {message}"),
    )

def summarize_speaker_opinion_from_transcript(
    diarized_segments: Dict[str, Any],
    speaker_mapping: Dict[Any, str],
    episode_summary: str,
    model: Optional[str] = None,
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

def parse_llm_json(content: str) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Parse a JSON reply from the language model with multiple fallback strategies.
    
    Args:
        content: Raw reply text from the language model
        
    Returns:
        Parsed categorization dict or None if parsing fails
    """
    if not content or not content.strip():
        logger.error("    Empty reply from the language model")
        return None
    
    content = content.strip()
    
    try:
        result = json.loads(content)
        logger.info("    Direct JSON parsing successful")
        return result
    except json.JSONDecodeError:
        pass
    
    try:
        import re
        json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
        json_matches = re.findall(json_pattern, content, re.DOTALL)
        
        for match in json_matches:
            try:
                result = json.loads(match)
                logger.info("    JSON extraction from text successful")
                return result
            except json.JSONDecodeError:
                continue
    except Exception as e:
        logger.warning(f"    JSON extraction failed: {e}")
    
    try:
        result = {"genre": "unknown", "topics": [], "public_persons": []}
        
        genre_patterns = [
            r'["\']?genre["\']?\s*:\s*["\']([^"\']+)["\']',
            r'Genre:\s*([^\n,]+)',
            r'Kategorie:\s*([^\n,]+)'
        ]
        
        for pattern in genre_patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                result["genre"] = match.group(1).strip()
                break
        
        topic_patterns = [
            r'["\']?topics["\']?\s*:\s*\[([^\]]+)\]',
            r'Topics?:\s*([^\n]+)',
            r'Themen:\s*([^\n]+)'
        ]
        
        for pattern in topic_patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                topics_str = match.group(1)
                topics = [t.strip().strip('"\'') for t in topics_str.split(',')]
                result["topics"] = [t for t in topics if t and len(t) > 1]
                break
        
        person_patterns = [
            r'["\']?public_persons["\']?\s*:\s*\[([^\]]+)\]',
            r'Public Persons?:\s*([^\n]+)',
            r'Personen:\s*([^\n]+)'
        ]
        
        for pattern in person_patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                persons_str = match.group(1)
                persons = [p.strip().strip('"\'') for p in persons_str.split(',')]
                result["public_persons"] = [p for p in persons if p and len(p) > 1]
                break
        
        if result["genre"] != "unknown" or result["topics"] or result["public_persons"]:
            logger.info("    Pattern extraction successful")
            return result
            
    except Exception as e:
        logger.warning(f"    Pattern extraction failed: {e}")
    
    try:
        content_lower = content.lower()
        
        genre_keywords = {
            "politik": ["politik", "government", "election", "minister"],
            "interview": ["interview", "gespräch", "conversation"],
            "gesundheit": ["health", "medical", "doctor", "patient", "nurse"],
            "bildung": ["education", "school", "university", "learning"],
            "technologie": ["technology", "tech", "digital", "computer"],
            "sport": ["sport", "game", "team", "player"],
            "unterhaltung": ["entertainment", "show", "celebrity"]
        }
        
        detected_genre = "unknown"
        for genre, keywords in genre_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                detected_genre = genre
                break
        
        words = re.findall(r'\b[a-zA-ZäöüÄÖÜß]{4,}\b', content)
        word_freq = {}
        for word in words:
            word_lower = word.lower()
            if word_lower not in ['dass', 'auch', 'eine', 'einer', 'haben', 'sind', 'wird', 'kann', 'soll']:
                word_freq[word_lower] = word_freq.get(word_lower, 0) + 1
        
        topics = [word for word, freq in sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:5] if freq > 1]
        
        result = {
            "genre": detected_genre,
            "topics": topics[:3], 
            "public_persons": []
        }
        
        logger.warning("    Using semantic analysis fallback")
        return result
        
    except Exception as e:
        logger.error(f"    Semantic analysis fallback failed: {e}")
    
    logger.error("    All parsing strategies failed")
    return None