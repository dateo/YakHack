from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer
from datetime import datetime
from config import HUGGING_FACE_TOKEN, OPENSEARCH_INITIAL_ADMIN_PASSWORD, OPENSEARCH_ENDPOINT
from logger import logger
import json

def validate_and_clean_document(segment_doc: dict) -> dict:
    """
    Validate and clean document data before inserting into OpenSearch.
    
    Args:
        segment_doc: Document to validate and clean
        
    Returns:
        Cleaned document with valid data types
    """
    logger.info("🧹 [VALIDATION] Cleaning document for OpenSearch...")

    original_doc = json.loads(json.dumps(segment_doc))  # Deep copy for comparison
    cleaned_doc = segment_doc.copy()

    # --- Helper functions ---
    def safe_float(value, default=0.0):
        try:
            return float(value)
        except (ValueError, TypeError):
            return default

    def safe_int(value, default=0):
        try:
            return int(value)
        except (ValueError, TypeError):
            return default

    def safe_str(value, default=""):
        return default if value is None else str(value)

    def safe_list(value):
        if isinstance(value, list):
            return [str(item) for item in value if item is not None]
        return []

    # --- Episode Metadata ---
    if "episodeMetadata" in cleaned_doc:
        metadata = cleaned_doc["episodeMetadata"]

        # Fix/validate date
        if "date" in metadata:
            date_value = str(metadata["date"]).strip() if metadata["date"] else ""
            valid_date = None
            if not date_value:
                valid_date = datetime.now().strftime("%Y-%m-%d")
                logger.info(f"   📅 [DATE] Empty → '{valid_date}'")
            else:
                for fmt in [
                    "%Y-%m-%d",
                    "%Y-%m-%dT%H:%M:%S",
                    "%Y-%m-%d %H:%M:%S",
                    "%Y/%m/%d",
                    "%d.%m.%Y",
                    "%Y-%m",
                    "%Y",
                ]:
                    try:
                        parsed = datetime.strptime(date_value, fmt)
                        valid_date = parsed.strftime("%Y-%m-%d")
                        break
                    except ValueError:
                        continue
                if valid_date:
                    logger.info(f"   📅 [DATE] '{date_value}' → '{valid_date}' (validated)")
                else:
                    valid_date = datetime.now().strftime("%Y-%m-%d")
                    logger.info(f"   📅 [DATE] '{date_value}' → '{valid_date}' (invalid replaced)")
            metadata["date"] = valid_date

        # Numeric fields
        for field in ["duration_seconds", "bitrate_kbps", "sample_rate_hz", "channels"]:
            if field in metadata:
                old_val = metadata[field]
                metadata[field] = (
                    safe_float(old_val) if field == "duration_seconds" else safe_int(old_val)
                )
                if metadata[field] != old_val:
                    logger.info(f"   🔢 [NUMERIC] {field}: '{old_val}' → {metadata[field]}")

        # String fields
        for field in ["title", "artist", "album", "genre", "comment"]:
            if field in metadata:
                old_val = metadata[field]
                metadata[field] = safe_str(old_val)
                if metadata[field] != old_val:
                    logger.info(f"   📝 [STRING] {field}: '{old_val}' → '{metadata[field]}'")

    # --- Segments ---
    if "content" in cleaned_doc and "segments" in cleaned_doc["content"]:
        for segment in cleaned_doc["content"]["segments"]:
            for time_field in ["start", "end"]:
                if time_field in segment:
                    old_val = segment[time_field]
                    segment[time_field] = safe_float(old_val)
                    if segment[time_field] != old_val:
                        logger.info(f"   ⏱ [SEGMENT] {time_field}: '{old_val}' → {segment[time_field]}")
            for str_field in ["text", "speaker"]:
                if str_field in segment:
                    old_val = segment[str_field]
                    segment[str_field] = safe_str(old_val)
                    if segment[str_field] != old_val:
                        logger.info(f"   📝 [SEGMENT] {str_field}: '{old_val}' → '{segment[str_field]}'")

    # --- Word Segments ---
    if "content" in cleaned_doc and "word_segments" in cleaned_doc["content"]:
        for word in cleaned_doc["content"]["word_segments"]:
            for float_field in ["start", "end", "score"]:
                if float_field in word:
                    old_val = word[float_field]
                    word[float_field] = safe_float(old_val)
                    if word[float_field] != old_val:
                        logger.info(f"   🔢 [WORD] {float_field}: '{old_val}' → {word[float_field]}")
            for str_field in ["word", "speaker"]:
                if str_field in word:
                    old_val = word[str_field]
                    word[str_field] = safe_str(old_val)
                    if word[str_field] != old_val:
                        logger.info(f"   📝 [WORD] {str_field}: '{old_val}' → '{word[str_field]}'")

    # --- Categorize ---
    if "categorize" not in cleaned_doc or cleaned_doc["categorize"] is None:
        cleaned_doc["categorize"] = {"genre": "unknown", "topics": [], "public_persons": []}
        logger.info("   🏷 [CATEGORIZE] Added default categorize block")

    categorize = cleaned_doc["categorize"]

    # Genre
    old_val = categorize.get("genre")
    categorize["genre"] = "unknown" if old_val is None else str(old_val)
    if categorize["genre"] != old_val:
        logger.info(f"   🏷 [CATEGORIZE] genre: '{old_val}' → '{categorize['genre']}'")

    # Lists
    for list_field in ["topics", "public_persons"]:
        old_val = categorize.get(list_field)
        categorize[list_field] = safe_list(old_val)
        if categorize[list_field] != old_val:
            logger.info(f"   📚 [CATEGORIZE] {list_field}: '{old_val}' → '{categorize[list_field]}'")

    # --- Summary ---
    if original_doc != cleaned_doc:
        logger.info("📝 [VALIDATION SUMMARY] Document was cleaned. Changes applied.")
    else:
        logger.info("📝 [VALIDATION SUMMARY] No changes needed.")

    logger.info("✅ [VALIDATION] Document validation and cleaning completed")
    return cleaned_doc

def test_opensearch_connection():
    """Test OpenSearch connection and return status."""
    logger.info("🔍 [TEST] Testing OpenSearch connection...")
    
    try:
        client = OpenSearch(
            hosts=[{"host": OPENSEARCH_ENDPOINT, "port": 9200}],
            http_compress=True,
            use_ssl=True,
            verify_certs=False,
            http_auth=("admin", OPENSEARCH_INITIAL_ADMIN_PASSWORD),
            timeout=10 
        )
        
        health = client.cluster.health()
        logger.info(f"✅ [TEST] OpenSearch cluster status: {health.get('status', 'unknown')}")
        logger.info(f"   Cluster name: {health.get('cluster_name', 'unknown')}")
        logger.info(f"   Number of nodes: {health.get('number_of_nodes', 0)}")
        
        indices = client.indices.get_alias()
        logger.info(f"   Existing indices: {len(indices)}")
        
        return True, "OpenSearch connection successful"
        
    except Exception as e:
        logger.error(f"❌ [TEST] OpenSearch connection failed: {e}")
        return False, str(e)

def init_open_search():
    """Initialize OpenSearch with connection validation."""
    logger.info("🔧 [INIT] Initializing OpenSearch...")
    
    client = OpenSearch(
        hosts=[{"host": OPENSEARCH_ENDPOINT, "port": 9200}],
        http_compress=True,
        use_ssl=True,
        verify_certs=False,
        http_auth=("admin", OPENSEARCH_INITIAL_ADMIN_PASSWORD)
    )

    logger.info("🤖 [INIT] Loading SentenceTransformer model...")
    if HUGGING_FACE_TOKEN:
        model = SentenceTransformer("all-MiniLM-L6-v2", token=HUGGING_FACE_TOKEN)
    else:
        model = SentenceTransformer("all-MiniLM-L6-v2")
    
    embedding_dim = model.get_sentence_embedding_dimension()
    logger.info(f"✅ [INIT] SentenceTransformer loaded with embedding dimension: {embedding_dim}")

    index_name = "yakhack_index"
    index_body = {
        "settings": {
            "index": {
                "knn": True,
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "mapping.nested_objects.limit": 20000
            }
        },
        "mappings": {
            "properties": {
                "podcast": {
                    "properties": {
                        "podcast_name": { "type": "keyword" },
                        "description": { "type": "text" },
                        "language": { "type": "keyword" },
                        "banner": { "type": "keyword" },
                        "default_speakers": {
                            "type": "nested",
                            "properties": {
                                "name": { "type": "keyword" },
                                "description": { "type": "text" },
                                "avatar": { "type": "keyword" },
                                "voice_sample_segment": {
                                    "properties": {
                                        "file": { "type": "keyword" },
                                        "start": { "type": "integer" },
                                        "end": { "type": "integer" }
                                    }
                                }
                            }
                        }
                    }
                },
                "episodeMetadata": {
                    "properties": {
                        "title": { "type": "text" },
                        "artist": { "type": "keyword" },
                        "album": { "type": "keyword" },
                        "date": { "type": "date" },
                        "genre": { "type": "keyword" },
                        "comment": { "type": "text" },
                        "duration_seconds": { "type": "float" },
                        "bitrate_kbps": { "type": "integer" },
                        "sample_rate_hz": { "type": "integer" },
                        "channels": { "type": "integer" }
                    }
                },
                "content": {
                    "properties": {
                        "segments": {
                            "type": "nested",
                            "properties": {
                                "start": { "type": "float" },
                                "end": { "type": "float" },
                                "text": { "type": "text" },
                                "speaker": { "type": "keyword" },
                                "words": {
                                    "type": "nested",
                                    "properties": {
                                        "word": { "type": "keyword" },
                                        "start": { "type": "float" },
                                        "end": { "type": "float" },
                                        "score": { "type": "float" },
                                        "speaker": { "type": "keyword" }
                                    }
                                }
                            }
                        },
                        "word_segments": {
                            "type": "nested",
                            "properties": {
                                "word": { "type": "keyword" },
                                "start": { "type": "float" },
                                "end": { "type": "float" },
                                "score": { "type": "float" },
                                "speaker": { "type": "keyword" }
                            }
                        }
                    }
                },
                "summary": {
                    "properties": {
                        "episode": { "type": "text" }
                    }
                },
                "categorize": {
                    "properties": {
                        "genre": { "type": "keyword" },
                        "topics": { "type": "keyword" },
                        "public_persons": { "type": "keyword" }
                    }
                },
                "speakers": {
                    "type": "nested",
                    "properties": {
                        "id": { "type": "keyword" },
                        "name": { "type": "keyword" },
                        "summary": { "type": "text" }
                    }
                },
                "embedding": {
                    "type": "knn_vector",
                    "dimension": embedding_dim,         
                    "method": {
                        "name": "hnsw",
                        "engine": "faiss",
                        "space_type": "innerproduct"
                    }
                }
            }
        }
    }

    if client.indices.exists(index=index_name):
        logger.info(f"✅ [INIT] Index '{index_name}' already exists.")
    else:
        logger.info(f"🔨 [INIT] Creating index '{index_name}'...")
        client.indices.create(index=index_name, body=index_body)
        logger.info(f"✅ [INIT] Index '{index_name}' created successfully.")
        
    return client, model, index_name, index_body

def check_episode_exists(episode_id: str, index_name: str = "yakhack_index") -> bool:
    """
    Check if an episode already exists in OpenSearch.
    
    Args:
        episode_id: Unique episode identifier
        index_name: OpenSearch index name
        
    Returns:
        True if episode exists, False otherwise
    """
    try:
        client, _, _, _ = init_open_search()
        
        response = client.get(index=index_name, id=episode_id)
        return True
        
    except Exception as e:
        if "not_found" in str(e).lower():
            return False
        else:
            logger.info(f"⚠️ [OPENSEARCH] Error checking episode existence: {e}")
            return False

def insert_segment(segment_doc, episode_id: str = None):
    """
    Inserts a segment document into the specified OpenSearch index with validation.

    Args:
        segment_doc (dict): Document to insert (should match your index mapping).
        episode_id (str): Optional custom document ID
    Returns:
        dict: The response from OpenSearch.
    """
    logger.info(f"📝 [OPENSEARCH] Inserting segment document {episode_id}...")
    client, model, index_name, index_body = init_open_search()
    logger.info(f"Try to insert an Segment for the Episode with the id ID: {episode_id}")

    try:
        cleaned_doc = validate_and_clean_document(segment_doc)
        
        if episode_id:
            logger.info(f"Insert the data: {index_name} {episode_id} {cleaned_doc}")
            response = client.index(index=index_name, id=episode_id, body=cleaned_doc)
            logger.info(f"✅ [OPENSEARCH] Document inserted with custom ID: {episode_id}")
            logger.info(cleaned_doc)
        else:
            response = client.index(index=index_name, body=cleaned_doc)
            logger.info(f"✅ [OPENSEARCH] Document inserted with auto-generated ID: {response.get('_id', 'unknown')}")
        
        return response
    except Exception as e:
        logger.error(f"❌ [OPENSEARCH] Failed to insert document: {e}")
        logger.info(f"Insert the data: {index_name} {episode_id} {segment_doc}")

        if "date" in str(e):
            if isinstance(segment_doc, dict):
                date_value = segment_doc.get("episodeMetadata", {}).get("date")
                logger.info(f"🔍 [DEBUG] Problematic date value: '{date_value}' (type: {type(date_value)})")
            else:
                logger.info(f"🔍 [DEBUG] segment_doc was not a dict (type: {type(segment_doc)})")

        raise
