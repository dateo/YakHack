from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer
from config import HUGGING_FACE_TOKEN, OPENSEARCH_INITIAL_ADMIN_PASSWORD, OPENSEARCH_ENDPOINT

def init_open_search():
    client = OpenSearch(
        hosts=[{"host": OPENSEARCH_ENDPOINT, "port": 9200}],
        http_compress=True,
        use_ssl=True,
        verify_certs=False,
        http_auth=("admin", OPENSEARCH_INITIAL_ADMIN_PASSWORD)
    )

    model = SentenceTransformer("all-MiniLM-L6-v2", use_auth_token=HUGGING_FACE_TOKEN)
    embedding_dim = model.get_sentence_embedding_dimension()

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
        print(f"Index '{index_name}' exists.")
    else:
        print(f"Index '{index_name}' does not exist.")
        client.indices.create(index=index_name, body=index_body)
        print(f"Index '{index_name}' created.")
        
    return client, model, index_name, index_body

def insert_segment(segment_doc):
    """
    Inserts a segment document into the specified OpenSearch index.

    Args:
        segment_doc (dict): Document to insert (should match your index mapping).
    Returns:
        dict: The response from OpenSearch.
    """
    client, model, index_name, index_body = init_open_search()

    response = client.index(index=index_name, body=segment_doc)
    return response
