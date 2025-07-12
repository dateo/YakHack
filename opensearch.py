from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer
from config import HUGGING_FACE_TOKEN, OPENSEARCH_INITIAL_ADMIN_PASSWORD, OPENSEARCH_ENDPOINT

def test_opensearch_connection():
    """Test OpenSearch connection and return status."""
    print("🔍 [TEST] Testing OpenSearch connection...")
    
    try:
        client = OpenSearch(
            hosts=[{"host": OPENSEARCH_ENDPOINT, "port": 9200}],
            http_compress=True,
            use_ssl=True,
            verify_certs=False,
            http_auth=("admin", OPENSEARCH_INITIAL_ADMIN_PASSWORD),
            timeout=10  # Add timeout
        )
        
        # Test basic connectivity
        health = client.cluster.health()
        print(f"✅ [TEST] OpenSearch cluster status: {health.get('status', 'unknown')}")
        print(f"   Cluster name: {health.get('cluster_name', 'unknown')}")
        print(f"   Number of nodes: {health.get('number_of_nodes', 0)}")
        
        # Test if we can list indices
        indices = client.indices.get_alias()
        print(f"   Existing indices: {len(indices)}")
        
        return True, "OpenSearch connection successful"
        
    except Exception as e:
        print(f"❌ [TEST] OpenSearch connection failed: {e}")
        return False, str(e)

def init_open_search():
    """Initialize OpenSearch with connection validation."""
    print("🔧 [INIT] Initializing OpenSearch...")
    
    client = OpenSearch(
        hosts=[{"host": OPENSEARCH_ENDPOINT, "port": 9200}],
        http_compress=True,
        use_ssl=True,
        verify_certs=False,
        http_auth=("admin", OPENSEARCH_INITIAL_ADMIN_PASSWORD)
    )

    print("🤖 [INIT] Loading SentenceTransformer model...")
    # Fix the deprecated warning by removing use_auth_token if None
    if HUGGING_FACE_TOKEN:
        model = SentenceTransformer("all-MiniLM-L6-v2", token=HUGGING_FACE_TOKEN)
    else:
        model = SentenceTransformer("all-MiniLM-L6-v2")
    
    embedding_dim = model.get_sentence_embedding_dimension()
    print(f"✅ [INIT] SentenceTransformer loaded with embedding dimension: {embedding_dim}")

    index_name = "yakhack_index"
    index_body = {
        "settings": {
            "index": {
                "knn": True,
                "number_of_shards": 1,
                "number_of_replicas": 0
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
        print(f"✅ [INIT] Index '{index_name}' already exists.")
    else:
        print(f"🔨 [INIT] Creating index '{index_name}'...")
        client.indices.create(index=index_name, body=index_body)
        print(f"✅ [INIT] Index '{index_name}' created successfully.")
        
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
        
        # Try to get the document by ID
        response = client.get(index=index_name, id=episode_id)
        return True
        
    except Exception as e:
        # Document doesn't exist or other error
        if "not_found" in str(e).lower():
            return False
        else:
            print(f"⚠️ [OPENSEARCH] Error checking episode existence: {e}")
            return False

def insert_segment(segment_doc, episode_id: str = None):
    """
    Inserts a segment document into the specified OpenSearch index.

    Args:
        segment_doc (dict): Document to insert (should match your index mapping).
        episode_id (str): Optional custom document ID
    Returns:
        dict: The response from OpenSearch.
    """
    print("📝 [OPENSEARCH] Inserting segment document...")
    client, model, index_name, index_body = init_open_search()

    try:
        # Use custom ID if provided, otherwise let OpenSearch generate one
        if episode_id:
            response = client.index(index=index_name, id=episode_id, body=segment_doc)
            print(f"✅ [OPENSEARCH] Document inserted with custom ID: {episode_id}")
        else:
            response = client.index(index=index_name, body=segment_doc)
            print(f"✅ [OPENSEARCH] Document inserted with auto-generated ID: {response.get('_id', 'unknown')}")
        
        return response
    except Exception as e:
        print(f"❌ [OPENSEARCH] Failed to insert document: {e}")
        raise   