from typing import Dict, Any, List, Optional, Union, Set
from typesavtey import PodcastEntry, Metadata
import ollama
import json
import time
from opensearch import init_open_search
from speakerMerger import apply_final_transcript_cleanup

def analyze_speaker_patterns_from_merged_segments(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze speaker patterns using merged segments for better insights.
    
    Args:
        transcript_data: Transcript data with merged segments
        
    Returns:
        Speaker analysis statistics
    """
    print("👥 [ANALYSIS] Analyzing speaker patterns from merged segments...")
    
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
                "speaking_rate": 0  # words per minute
            }
        
        stats = speaker_stats[speaker]
        stats["total_duration"] += duration
        stats["total_words"] += word_count
        stats["segment_count"] += 1
        if merged_from > 1:
            stats["merged_segments"] += 1
        
        total_duration += duration
        total_words += word_count
    
    # Calculate derived statistics
    for speaker, stats in speaker_stats.items():
        if stats["segment_count"] > 0:
            stats["avg_segment_length"] = stats["total_duration"] / stats["segment_count"]
        if stats["total_duration"] > 0:
            stats["speaking_rate"] = (stats["total_words"] / stats["total_duration"]) * 60
        stats["percentage_of_total_time"] = (stats["total_duration"] / total_duration) * 100 if total_duration > 0 else 0
        stats["percentage_of_total_words"] = (stats["total_words"] / total_words) * 100 if total_words > 0 else 0
    
    # Overall statistics
    analysis = {
        "speakers": speaker_stats,
        "total_speakers": len(speaker_stats),
        "total_duration": total_duration,
        "total_words": total_words,
        "total_segments": len(segments),
        "avg_words_per_minute": (total_words / total_duration) * 60 if total_duration > 0 else 0
    }
    
    print(f"✅ [ANALYSIS] Speaker analysis completed:")
    print(f"   📊 {len(speaker_stats)} speakers identified")
    print(f"   📊 {len(segments)} merged segments analyzed")
    for speaker, stats in speaker_stats.items():
        print(f"   👤 {speaker}: {stats['total_duration']:.1f}s ({stats['percentage_of_total_time']:.1f}%), "
              f"{stats['total_words']} words, {stats['speaking_rate']:.1f} wpm")
    
    return analysis

def get_existing_categories_from_opensearch(index_name: str = "yakhack_index") -> Dict[str, Set[str]]:
    """
    Retrieve existing genres, topics, and public persons from OpenSearch to maintain consistency.
    
    Returns:
        Dict with 'genres', 'topics', and 'public_persons' sets
    """
    print("🔍 [CATEGORIZATION] Retrieving existing categories from OpenSearch...")
    
    try:
        client, _, _, _ = init_open_search()
        
        # Query for all existing categories using aggregations
        search_body = {
            "size": 0,  # We only want aggregations, not documents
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
        
        # Extract categories from aggregation results
        categories = {
            "genres": set(),
            "topics": set(), 
            "public_persons": set()
        }
        
        if "aggregations" in response:
            aggs = response["aggregations"]
            
            # Extract genres
            if "genres" in aggs and "buckets" in aggs["genres"]:
                categories["genres"] = {
                    bucket["key"] for bucket in aggs["genres"]["buckets"] 
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
            
            # Extract topics
            if "topics" in aggs and "buckets" in aggs["topics"]:
                categories["topics"] = {
                    bucket["key"] for bucket in aggs["topics"]["buckets"]
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
            
            # Extract public persons
            if "public_persons" in aggs and "buckets" in aggs["public_persons"]:
                categories["public_persons"] = {
                    bucket["key"] for bucket in aggs["public_persons"]["buckets"]
                    if bucket["key"] and bucket["key"].lower() != "unknown"
                }
        
        print(f"✅ [CATEGORIZATION] Retrieved {len(categories['genres'])} genres, "
              f"{len(categories['topics'])} topics, {len(categories['public_persons'])} public persons")
        
        # Log some examples for debugging
        if categories["genres"]:
            print(f"   📊 Sample genres: {list(categories['genres'])[:5]}")
        if categories["topics"]:
            print(f"   📊 Sample topics: {list(categories['topics'])[:10]}")
        if categories["public_persons"]:
            print(f"   📊 Sample public persons: {list(categories['public_persons'])[:10]}")
        
        return categories
        
    except Exception as e:
        print(f"⚠️ [CATEGORIZATION] Failed to retrieve existing categories: {e}")
        print("   Falling back to fresh categorization...")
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
    print(f"🔍 [SIMILARITY] Finding {limit} similar episodes for context...")
    
    try:
        client, model, _, _ = init_open_search()
        
        # Create embedding for the transcript
        # Use a representative sample (first 1000 chars) for efficiency
        sample_text = transcript_text[:1000] if len(transcript_text) > 1000 else transcript_text
        embedding = model.encode(sample_text).tolist()
        
        # Semantic search query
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
        
        print(f"✅ [SIMILARITY] Found {len(similar_episodes)} similar episodes")
        for i, ep in enumerate(similar_episodes[:3], 1):
            print(f"   {i}. {ep['title']} (score: {ep['score']:.3f})")
        
        return similar_episodes
        
    except Exception as e:
        print(f"⚠️ [SIMILARITY] Failed to find similar episodes: {e}")
        return []

def build_enhanced_categorization_prompt(
    transcript: str,
    existing_categories: Dict[str, Set[str]],
    similar_episodes: List[Dict],
    speaker_analysis: Optional[Dict[str, Any]] = None
) -> str:
    """Build an enhanced prompt using existing OpenSearch data and speaker analysis for consistency."""
    
    # Convert sets to sorted lists for the prompt
    existing_genres = sorted(list(existing_categories["genres"]))[:20]  # Limit for prompt size
    existing_topics = sorted(list(existing_categories["topics"]))[:50]
    existing_persons = sorted(list(existing_categories["public_persons"]))[:100]
    
    prompt = f"""You are a podcast classification assistant with access to historical categorization data and speaker analysis.

**IMPORTANT**: Maintain consistency with existing categories whenever possible. Only create new categories if the content genuinely doesn't fit existing ones.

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
    
    # Add speaker analysis if available
    if speaker_analysis:
        prompt += f"""
**Speaker Analysis:**
- Total speakers: {speaker_analysis.get('total_speakers', 'unknown')}
- Total duration: {speaker_analysis.get('total_duration', 0):.1f} seconds
- Average speaking rate: {speaker_analysis.get('avg_words_per_minute', 0):.1f} words/minute
"""
        speakers_info = speaker_analysis.get('speakers', {})
        if speakers_info:
            prompt += "- Speaker breakdown:\n"
            for speaker_id, stats in list(speakers_info.items())[:5]:  # Show top 5 speakers
                prompt += f"  * {speaker_id}: {stats.get('percentage_of_total_time', 0):.1f}% of time, {stats.get('speaking_rate', 0):.1f} wpm\n"
    
    # Add similar episodes context if available
    if similar_episodes:
        prompt += f"""
**Similar Episodes for Context:**
"""
        for i, ep in enumerate(similar_episodes[:3], 1):
            cat = ep["categorize"]
            prompt += f"""
{i}. "{ep['title']}" (Similarity: {ep['score']:.3f})
   Genre: {cat.get('genre', 'unknown')}
   Topics: {', '.join(cat.get('topics', []))}
   Public Persons: {', '.join(cat.get('public_persons', []))}
"""
    
    prompt += f"""

**Instructions:**
1. **Genre**: Choose ONE genre from the existing list above, or create a new one only if absolutely necessary
2. **Topics**: Select relevant topics from the existing list. You may add new topics if the content covers genuinely new areas
3. **Public Persons**: Identify people mentioned by name. Use consistent spelling/formatting with existing entries

**Classification Rules:**
- Prefer existing categories over creating new ones
- Use consistent naming conventions (e.g., "Politik", not "politics" if German is used)
- For public figures, use their most common public name format
- Limit topics to 3-8 most relevant items
- Limit public persons to actual people mentioned (not generic references)
- Consider the speaker analysis for context about discussion dynamics

Analyze this transcript and respond in valid **JSON only** with this exact format:
{{
  "genre": "string",
  "topics": ["topic1", "topic2"],
  "public_persons": ["name1", "name2"]
}}

**Transcript to analyze:**
{transcript}
"""
    
    return prompt

def categorize_podcast_enhanced(
    diarized_segments: Dict[str, Any],
    model: str = 'mistral',
    use_opensearch_context: bool = True,
    apply_speaker_merging: bool = True
) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Enhanced podcast categorization using merged segments and OpenSearch context.
    
    Args:
        diarized_segments: Transcript segments (will be merged if apply_speaker_merging=True)
        model: Ollama model to use
        use_opensearch_context: Whether to use existing OpenSearch data for context
        apply_speaker_merging: Whether to apply speaker merging before analysis
        
    Returns:
        Categorization result with genre, topics, and public persons
    """
    print("🏷️ [CATEGORIZATION] Starting enhanced podcast categorization with speaker merging...")
    categorization_start = time.time()
    
    # Apply speaker merging if requested
    transcript_data = diarized_segments
    if apply_speaker_merging:
        print("🔗 [CATEGORIZATION] Applying speaker merging for better analysis...")
        merge_start = time.time()
        transcript_data = apply_final_transcript_cleanup(diarized_segments)
        merge_time = time.time() - merge_start
        print(f"✅ [CATEGORIZATION] Speaker merging completed in {merge_time:.2f}s")
    
    # Extract transcript text from merged segments
    segments = transcript_data.get("segments", [])
    transcript = " ".join(seg.get("text", "") for seg in segments)
    
    if not transcript.strip():
        print("⚠️ [CATEGORIZATION] Empty transcript, cannot categorize")
        return None
    
    print(f"📊 [CATEGORIZATION] Transcript length: {len(transcript)} characters from {len(segments)} merged segments")
    
    # Analyze speaker patterns from merged segments
    speaker_analysis = analyze_speaker_patterns_from_merged_segments(transcript_data)
    
    # Get existing categories and similar episodes from OpenSearch
    existing_categories = {"genres": set(), "topics": set(), "public_persons": set()}
    similar_episodes = []
    
    if use_opensearch_context:
        # Retrieve existing categories
        context_start = time.time()
        existing_categories = get_existing_categories_from_opensearch()
        
        # Find similar episodes for additional context
        similar_episodes = find_similar_episodes(transcript, limit=3)
        context_time = time.time() - context_start
        print(f"⏱️ [CATEGORIZATION] Context retrieval took {context_time:.2f}s")
    else:
        print("⚠️ [CATEGORIZATION] Skipping OpenSearch context (disabled)")
    
    # Build enhanced prompt with context and speaker analysis
    prompt_start = time.time()
    if use_opensearch_context and (existing_categories["genres"] or existing_categories["topics"]):
        prompt = build_enhanced_categorization_prompt(
            transcript, 
            existing_categories, 
            similar_episodes,
            speaker_analysis
        )
        print("✅ [CATEGORIZATION] Using enhanced prompt with OpenSearch context and speaker analysis")
    else:
        # Fallback to basic prompt
        prompt = f"""You are a podcast classification assistant.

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
        print("⚠️ [CATEGORIZATION] Using basic prompt (no OpenSearch context available)")
    
    prompt_time = time.time() - prompt_start
    
    # Query the LLM
    print(f"🤖 [CATEGORIZATION] Querying {model} for categorization...")
    llm_start = time.time()
    
    try:
        response = ollama.chat(model=model, messages=[
            {"role": "user", "content": prompt}
        ])
        content = response['message']['content']
        llm_time = time.time() - llm_start
        
        # Parse JSON response
        parse_start = time.time()
        result = json.loads(content)
        parse_time = time.time() - parse_start
        
        # Validate and clean result
        if not isinstance(result, dict):
            raise ValueError("Response is not a dictionary")
        
        # Ensure required fields exist
        result.setdefault("genre", "unknown")
        result.setdefault("topics", [])
        result.setdefault("public_persons", [])
        
        # Clean and validate topics and public persons
        if isinstance(result["topics"], list):
            result["topics"] = [str(topic).strip() for topic in result["topics"] if str(topic).strip()]
        else:
            result["topics"] = []
            
        if isinstance(result["public_persons"], list):
            result["public_persons"] = [str(person).strip() for person in result["public_persons"] if str(person).strip()]
        else:
            result["public_persons"] = []
        
        # Log the results
        total_time = time.time() - categorization_start
        print(f"✅ [CATEGORIZATION] Enhanced categorization completed in {total_time:.2f}s")
        print(f"   📊 Timing breakdown:")
        if apply_speaker_merging:
            print(f"      - Speaker merging: {merge_time:.2f}s")
        print(f"      - Context retrieval: {context_time:.2f}s" if use_opensearch_context else "      - Context: disabled")
        print(f"      - Prompt building: {prompt_time:.2f}s")
        print(f"      - LLM query: {llm_time:.2f}s")
        print(f"      - JSON parsing: {parse_time:.2f}s")
        print(f"   📊 Results:")
        print(f"      - Genre: {result['genre']}")
        print(f"      - Topics ({len(result['topics'])}): {result['topics']}")
        print(f"      - Public persons ({len(result['public_persons'])}): {result['public_persons']}")
        
        # Check for consistency with existing categories
        if use_opensearch_context:
            genre_exists = result["genre"] in existing_categories["genres"]
            new_topics = set(result["topics"]) - existing_categories["topics"] 
            new_persons = set(result["public_persons"]) - existing_categories["public_persons"]
            
            print(f"   🔍 Consistency check:")
            print(f"      - Genre {'✅ matches existing' if genre_exists else '🆕 is new'}")
            if new_topics:
                print(f"      - New topics ({len(new_topics)}): {list(new_topics)}")
            if new_persons:
                print(f"      - New public persons ({len(new_persons)}): {list(new_persons)}")
        
        # Add speaker analysis to result for reference
        if speaker_analysis:
            result["_speaker_analysis"] = speaker_analysis
        
        return result
        
    except json.JSONDecodeError as e:
        llm_time = time.time() - llm_start
        print(f"❌ [CATEGORIZATION] Failed to parse JSON after {llm_time:.2f}s:")
        print(f"   Error: {e}")
        print(f"   Raw response: {content[:500]}...")
        return None
        
    except Exception as e:
        total_time = time.time() - categorization_start
        print(f"❌ [CATEGORIZATION] Error after {total_time:.2f}s: {e}")
        return None

# Legacy function for backward compatibility
def categorize_podcast(
    diarized_segments: Dict[str, Any],
    model: str = 'mistral',
    use_opensearch_context: bool = True
) -> Optional[Dict[str, Union[str, List[str]]]]:
    """
    Legacy categorization function - now calls enhanced version.
    """
    return categorize_podcast_enhanced(
        diarized_segments=diarized_segments,
        model=model,
        use_opensearch_context=use_opensearch_context,
        apply_speaker_merging=True  # Enable speaker merging by default
    )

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