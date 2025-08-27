from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer
from datetime import datetime
from config import HUGGING_FACE_TOKEN, OPENSEARCH_INITIAL_ADMIN_PASSWORD, OPENSEARCH_ENDPOINT
from logger import logger

def validate_and_clean_document(segment_doc: dict) -> dict:
    """
    Validate and clean document data before inserting into OpenSearch.
    
    Args:
        segment_doc: Document to validate and clean
        
    Returns:
        Cleaned document with valid data types
    """
    logger.info("🧹 [VALIDATION] Cleaning document for OpenSearch...")
    
    cleaned_doc = segment_doc.copy()
    
    if "episodeMetadata" in cleaned_doc and "date" in cleaned_doc["episodeMetadata"]:
        date_value = cleaned_doc["episodeMetadata"]["date"]
        
        if not date_value or date_value.strip() == "":
            current_date = datetime.now().strftime("%Y-%m-%d")
            cleaned_doc["episodeMetadata"]["date"] = current_date
            logger.info(f"   📅 [DATE] Empty date replaced with current date: {current_date}")
        else:
            date_str = str(date_value).strip()
            
            valid_date = None
            date_formats = [
                "%Y-%m-%d",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S", 
                "%Y/%m/%d",
                "%d.%m.%Y",
                "%Y-%m",
                "%Y"
            ]
            
            for fmt in date_formats:
                try:
                    parsed_date = datetime.strptime(date_str, fmt)
                    valid_date = parsed_date.strftime("%Y-%m-%d")
                    break
                except ValueError:
                    continue
            
            if valid_date:
                cleaned_doc["episodeMetadata"]["date"] = valid_date
                logger.info(f"   📅 [DATE] Date validated and formatted: {valid_date}")
            else:
                current_date = datetime.now().strftime("%Y-%m-%d")
                cleaned_doc["episodeMetadata"]["date"] = current_date
                logger.info(f"   📅 [DATE] Invalid date '{date_str}' replaced with current date: {current_date}")
    
    if "episodeMetadata" in cleaned_doc:
        metadata = cleaned_doc["episodeMetadata"]
        
        numeric_fields = ["duration_seconds", "bitrate_kbps", "sample_rate_hz", "channels"]
        for field in numeric_fields:
            if field in metadata:
                try:
                    if field == "duration_seconds":
                        metadata[field] = float(metadata[field]) if metadata[field] is not None else 0.0
                    else:
                        metadata[field] = int(metadata[field]) if metadata[field] is not None else 0
                except (ValueError, TypeError):
                    metadata[field] = 0.0 if field == "duration_seconds" else 0
                    logger.info(f"   🔢 [NUMERIC] Invalid {field} replaced with default")
        
        string_fields = ["title", "artist", "album", "genre", "comment"]
        for field in string_fields:
            if field in metadata:
                if metadata[field] is None:
                    metadata[field] = ""
                else:
                    metadata[field] = str(metadata[field])
    
    if "content" in cleaned_doc and "segments" in cleaned_doc["content"]:
        segments = cleaned_doc["content"]["segments"]
        for segment in segments:
            for time_field in ["start", "end"]:
                if time_field in segment:
                    try:
                        segment[time_field] = float(segment[time_field])
                    except (ValueError, TypeError):
                        segment[time_field] = 0.0
            
            if "text" in segment:
                segment["text"] = str(segment["text"]) if segment["text"] is not None else ""
            
            if "speaker" in segment:
                segment["speaker"] = str(segment["speaker"]) if segment["speaker"] is not None else ""
    
    if "content" in cleaned_doc and "word_segments" in cleaned_doc["content"]:
        word_segments = cleaned_doc["content"]["word_segments"]
        for word in word_segments:
            for float_field in ["start", "end", "score"]:
                if float_field in word:
                    try:
                        word[float_field] = float(word[float_field])
                    except (ValueError, TypeError):
                        word[float_field] = 0.0
            
            for str_field in ["word", "speaker"]:
                if str_field in word:
                    word[str_field] = str(word[str_field]) if word[str_field] is not None else ""
    
    if "categorize" in cleaned_doc:
        categorize = cleaned_doc["categorize"]
        
        if "genre" in categorize:
            categorize["genre"] = str(categorize["genre"]) if categorize["genre"] is not None else "unknown"
        
        for list_field in ["topics", "public_persons"]:
            if list_field in categorize:
                if not isinstance(categorize[list_field], list):
                    categorize[list_field] = []
                else:
                    categorize[list_field] = [str(item) for item in categorize[list_field] if item is not None]
    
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
    logger.info("📝 [OPENSEARCH] Inserting segment document...")
    client, model, index_name, index_body = init_open_search()

    try:
        cleaned_doc = validate_and_clean_document(segment_doc)
        
        if episode_id:
            response = client.index(index=index_name, id=episode_id, body=cleaned_doc)
            logger.info(f"✅ [OPENSEARCH] Document inserted with custom ID: {episode_id}")
            logger.info(cleaned_doc)
        else:
            response = client.index(index=index_name, body=cleaned_doc)
            logger.info(f"✅ [OPENSEARCH] Document inserted with auto-generated ID: {response.get('_id', 'unknown')}")
        
        return response
    except Exception as e:
        logger.error(f"❌ [OPENSEARCH] Failed to insert document: {e}")
        
        if "date" in str(e) and "episodeMetadata" in segment_doc:
            date_value = segment_doc.get("episodeMetadata", {}).get("date")
            logger.info(f"🔍 [DEBUG] Problematic date value: '{date_value}' (type: {type(date_value)})")
        
        raise