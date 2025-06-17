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
            "dimension": 384,         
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