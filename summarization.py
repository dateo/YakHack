from typing import Dict, Any, List, Optional, Union, Set
from typesavtey import PodcastEntry, Metadata 
import json
import time
from opensearch import init_open_search
from speakerMerger import apply_final_transcript_cleanup
from config import OLLAMA_ENDPOINT
from hardware import get_ollama_client
from logger import logger

def analyze_speaker_patterns_from_merged_segments(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze speaker patterns using merged segments for better insights.
    
    Args:
        transcript_data: Transcript data with merged segments
        
    Returns:
        Speaker analysis statistics
    """
    logger.info("👥 [ANALYSIS] Analyzing speaker patterns from merged segments...")
    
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
    
    logger.info(f"✅ [ANALYSIS] Speaker analysis completed:")
    logger.info(f"   📊 {len(speaker_stats)} speakers identified")
    logger.info(f"   📊 {len(segments)} merged segments analyzed")
    for speaker, stats in speaker_stats.items():
        logger.info(f"   👤 {speaker}: {stats['total_duration']:.1f}s ({stats['percentage_of_total_time']:.1f}%), "
              f"{stats['total_words']} words, {stats['speaking_rate']:.1f} wpm")
    
    return analysis

def get_existing_categories_from_opensearch(index_name: str = "yakhack_index") -> Dict[str, Set[str]]:
    """
    Retrieve existing genres, topics, and public persons from OpenSearch to maintain consistency.
    
    Returns:
        Dict with 'genres', 'topics', and 'public_persons' sets
    """
    logger.info("🔍 [CATEGORIZATION] Retrieving existing categories from OpenSearch...")
    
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
        
        logger.info(f"✅ [CATEGORIZATION] Retrieved {len(categories['genres'])} genres, "
              f"{len(categories['topics'])} topics, {len(categories['public_persons'])} public persons")
        
        if categories["genres"]:
            logger.info(f"   📊 Sample genres: {list(categories['genres'])[:5]}")
        if categories["topics"]:
            logger.info(f"   📊 Sample topics: {list(categories['topics'])[:10]}")
        if categories["public_persons"]:
            logger.info(f"   📊 Sample public persons: {list(categories['public_persons'])[:10]}")
        
        return categories
        
    except Exception as e:
        logger.warning(f"⚠️ [CATEGORIZATION] Failed to retrieve existing categories: {e}")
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
    logger.info(f"🔍 [SIMILARITY] Finding {limit} similar episodes for context...")
    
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
        
        logger.info(f"✅ [SIMILARITY] Found {len(similar_episodes)} similar episodes")
        for i, ep in enumerate(similar_episodes[:3], 1):
            logger.info(f"   {i}. {ep['title']} (score: {ep['score']:.3f})")
        
        return similar_episodes
        
    except Exception as e:
        logger.warning(f"⚠️ [SIMILARITY] Failed to find similar episodes: {e}")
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
    
    max_transcript_length = 3000
    if len(transcript) > max_transcript_length:
        transcript_sample = transcript[:max_transcript_length] + "... [transcript truncated for analysis]"
    else:
        transcript_sample = transcript
    
    prompt = f"""You are a podcast classification system. Your task is to analyze the transcript and return ONLY valid JSON.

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
**Similar Episodes for Context:**
"""
        for i, ep in enumerate(similar_episodes[:2], 1):  
            cat = ep["categorize"]
            prompt += f"""{i}. Genre: {cat.get('genre', 'unknown')}, Topics: {', '.join(cat.get('topics', [])[:3])}
"""
    
    prompt += f"""

**Instructions:**
1. Choose ONE genre from existing list or create new if necessary
2. Select 2-5 relevant topics (prefer existing ones)
3. List actual people mentioned by name (not roles/professions)
4. Use German terms if transcript is in German

**IMPORTANT: Return ONLY the JSON object. No other text.**

**Transcript to analyze:**
{transcript_sample}

**JSON Response:**"""
    
    return prompt

def categorize_podcast_enhanced(
    diarized_segments: Dict[str, Any],
    model: str = 'mistral',
    use_opensearch_context: bool = True,
    apply_speaker_merging: bool = True,
    max_retries: int = 2
) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Enhanced podcast categorization with better JSON handling and retries.
    
    Args:
        diarized_segments: Transcript segments (will be merged if apply_speaker_merging=True)
        model: Ollama model to use
        use_opensearch_context: Whether to use existing OpenSearch data for context
        apply_speaker_merging: Whether to apply speaker merging before analysis
        max_retries: Number of retry attempts for failed JSON parsing
        
    Returns:
        Categorization result with genre, topics, and public persons
    """
    logger.info("🏷️ [CATEGORIZATION] Starting enhanced podcast categorization...")
    logger.info(f"🔗 [CATEGORIZATION] Using Ollama endpoint: {OLLAMA_ENDPOINT}")
    categorization_start = time.time()
    
    transcript_data = diarized_segments
    if apply_speaker_merging:
        logger.info("🔗 [CATEGORIZATION] Applying speaker merging for better analysis...")
        merge_start = time.time()
        transcript_data = apply_final_transcript_cleanup(diarized_segments)
        merge_time = time.time() - merge_start
        logger.info(f"✅ [CATEGORIZATION] Speaker merging completed in {merge_time:.2f}s")
    
    segments = transcript_data.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)
    
    if not transcript.strip():
        logger.warning("⚠️ [CATEGORIZATION] Empty transcript, cannot categorize")
        return None
    
    logger.info(f"📊 [CATEGORIZATION] Transcript length: {len(transcript)} characters from {len(segments)} merged segments")
    
    speaker_analysis = analyze_speaker_patterns_from_merged_segments(transcript_data)
    
    existing_categories = {"genres": set(), "topics": set(), "public_persons": set()}
    similar_episodes = []
    
    if use_opensearch_context:
        context_start = time.time()
        existing_categories = get_existing_categories_from_opensearch()
        similar_episodes = find_similar_episodes(transcript, limit=2) 
        context_time = time.time() - context_start
        logger.info(f"⏱️ [CATEGORIZATION] Context retrieval took {context_time:.2f}s")
    else:
        logger.warning("⚠️ [CATEGORIZATION] Skipping OpenSearch context (disabled)")
    
    prompt_start = time.time()
    if use_opensearch_context and (existing_categories["genres"] or existing_categories["topics"]):
        prompt = build_enhanced_categorization_prompt(
            transcript, 
            existing_categories, 
            similar_episodes,
            speaker_analysis
        )
        logger.info("✅ [CATEGORIZATION] Using enhanced prompt with OpenSearch context")
    else:
        prompt = f"""You are a podcast classifier. Analyze this transcript and respond with ONLY valid JSON.

**REQUIRED FORMAT (respond with ONLY this JSON structure):**
{{
  "genre": "string",
  "topics": ["topic1", "topic2", "topic3"],
  "public_persons": ["name1", "name2"]
}}

**Rules:**
- Genre: Choose one category (e.g., "Politik", "Interview", "Gesundheit", "Bildung")
- Topics: 2-5 main subjects discussed
- Public persons: Real people mentioned by name (not roles like "doctor")
- Use German terms if transcript is German

**Transcript:**
{transcript[:2000]}{"... [truncated]" if len(transcript) > 2000 else ""}

**JSON Response:**"""
        logger.warning("⚠️ [CATEGORIZATION] Using simple prompt with explicit JSON format")
    
    prompt_time = time.time() - prompt_start
    
    client = get_ollama_client()
    
    for attempt in range(max_retries + 1):
        logger.info(f"🤖 [CATEGORIZATION] Attempt {attempt + 1}/{max_retries + 1} - Querying {model} at {OLLAMA_ENDPOINT}...")
        llm_start = time.time()
        
        try:
            response = client.chat(model=model, messages=[
                {"role": "user", "content": prompt}
            ])
            content = response['message']['content']
            llm_time = time.time() - llm_start
            
            logger.info(f"⏱️ [CATEGORIZATION] LLM response received in {llm_time:.2f}s")
            logger.info(f"📄 [CATEGORIZATION] Response length: {len(content)} characters")
            
            parse_start = time.time()
            result = parse_ollama_response(content)
            parse_time = time.time() - parse_start
            
            if result:
                if not isinstance(result, dict):
                    logger.exception("   ❌ Result is not a dictionary")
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
                    result["public_persons"] = [str(person).strip() for person in result["public_persons"] if str(person).strip()][:10] 
                else:
                    result["public_persons"] = []
                
                total_time = time.time() - categorization_start
                logger.info(f"✅ [CATEGORIZATION] Enhanced categorization completed in {total_time:.2f}s")
                logger.info(f"   📊 Timing breakdown:")
                if apply_speaker_merging:
                    logger.info(f"      - Speaker merging: {merge_time:.2f}s")
                logger.info(f"      - Context retrieval: {context_time:.2f}s" if use_opensearch_context else "      - Context: disabled")
                logger.info(f"      - Prompt building: {prompt_time:.2f}s")
                logger.info(f"      - LLM query: {llm_time:.2f}s")
                logger.info(f"      - JSON parsing: {parse_time:.2f}s")
                logger.info(f"   📊 Results:")
                logger.info(f"      - Genre: {result['genre']}")
                logger.info(f"      - Topics ({len(result['topics'])}): {result['topics']}")
                logger.info(f"      - Public persons ({len(result['public_persons'])}): {result['public_persons']}")
                
                return result
            else:
                logger.exception(f"   ❌ Parsing failed on attempt {attempt + 1}")
                if attempt < max_retries:
                    logger.info(f"   🔄 Retrying with simplified prompt...")
                    prompt = f"""Analyze this transcript and return ONLY this JSON format:

{{"genre": "Interview", "topics": ["topic1", "topic2"], "public_persons": ["name1"]}}

Transcript: {transcript[:1500]}

JSON:"""
                
        except Exception as e:
            llm_time = time.time() - llm_start
            logger.exception(f"❌ [CATEGORIZATION] LLM error on attempt {attempt + 1} after {llm_time:.2f}s: {e}")
            if attempt < max_retries:
                logger.info("   🔄 Retrying...")
            
    total_time = time.time() - categorization_start
    logger.exception(f"❌ [CATEGORIZATION] All attempts failed after {total_time:.2f}s, using defaults")
    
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
        
        logger.info(f"   📊 Default result: {default_result}")
    except Exception as e:
        logger.warning(f"   ⚠️ Even default analysis failed: {e}")
    
    return default_result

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
    logger.info("📄 Generating summary via Ollama...")
    logger.info(f"🔗 Using Ollama endpoint: {OLLAMA_ENDPOINT}")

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
        client = get_ollama_client()
        response = client.generate(model=model, prompt=prompt)
        return response["response"]
    except Exception as e:
        logger.exception(f"❌ Ollama summarization failed: {e}")
        return ""

def summarize_speaker_opinion(
    speaker_name: str,
    speaker_transcript: str,
    episode_summary: str,
    model: str = "mistral",
    language: str = "deutsch"
) -> str:
    logger.info(f"📝 Generating summary for {speaker_name} via Ollama...")
    logger.info(f"🔗 Using Ollama endpoint: {OLLAMA_ENDPOINT}")
    
    prompt = (
        f"Hier ist eine Zusammenfassung der gesamten Episode:\n{episode_summary}\n\n"
        f"Hier ist das Transkript von {speaker_name}:\n{speaker_transcript}\n\n"
        f"Fasse die Meinung und die wichtigsten Argumente von {speaker_name} in prägnanten Stichpunkten auf {language} zusammen. "
        f"Konzentriere dich auf die Kernaussagen und die Haltung des Sprechers."
    )
    try:
        client = get_ollama_client()
        response = client.generate(model=model, prompt=prompt)
        return response.get("response") or response.get("message", {}).get("content", "")
    except Exception as e:
        logger.exception(f"❌ Ollama summarization failed for {speaker_name}: {e}")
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

def parse_ollama_response(content: str) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Parse Ollama response with multiple fallback strategies.
    
    Args:
        content: Raw response from Ollama
        
    Returns:
        Parsed categorization dict or None if parsing fails
    """
    if not content or not content.strip():
        logger.exception("   ❌ Empty response from Ollama")
        return None
    
    content = content.strip()
    
    try:
        result = json.loads(content)
        logger.info("   ✅ Direct JSON parsing successful")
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
                logger.info("   ✅ JSON extraction from text successful")
                return result
            except json.JSONDecodeError:
                continue
    except Exception as e:
        logger.warning(f"   ⚠️ JSON extraction failed: {e}")
    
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
            logger.info("   ✅ Pattern extraction successful")
            return result
            
    except Exception as e:
        logger.warning(f"   ⚠️ Pattern extraction failed: {e}")
    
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
        
        logger.warning("   ⚠️ Using semantic analysis fallback")
        return result
        
    except Exception as e:
        logger.exception(f"   ❌ Semantic analysis fallback failed: {e}")
    
    logger.exception("   ❌ All parsing strategies failed")
    return None