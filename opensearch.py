from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer
import os
from dotenv import load_dotenv

load_dotenv()

HUGGING_FACE_TOKEN=os.getenv("HUGGING_FACE_TOKEN")

def init_open_search():
    client = OpenSearch(
        hosts=[{"host": "localhost", "port": 9200}],
        http_compress=True,
        use_ssl=True,
        verify_certs=False,
        http_auth=("admin", "Start123!fhuihc879U)(kh)")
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
                "podcast_name":   { "type": "keyword" },
                "episode_title":  { "type": "text" },
                "episode_date":   { "type": "keyword" },
                "segment_start":  { "type": "float" },
                "segment_end":    { "type": "float" },
                "segment_text":   { "type": "text" },
                "speaker":        { "type": "keyword" },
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
