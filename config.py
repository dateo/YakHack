import os
from dotenv import load_dotenv
from logger import logger

load_dotenv()

# YakHack downloads no models by itself (model_catalog.py): the Hugging Face libraries only
# read what is on this machine. scripts/models.py downloads, after showing the license.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

HUGGING_FACE_TOKEN = os.getenv("HUGGING_FACE_TOKEN")

# OpenSearch Configuration
OPENSEARCH_INITIAL_ADMIN_PASSWORD = os.getenv("OPENSEARCH_INITIAL_ADMIN_PASSWORD")
OPENSEARCH_ENDPOINT = os.getenv("OPENSEARCH_ENDPOINT", "opensearch-node1")
OPENSEARCH_PORT = os.getenv("OPENSEARCH_PORT", "9200")


def parse_opensearch_endpoint(endpoint: str, default_port: str = "9200") -> tuple[str, int, bool]:
    """
    Accept "host", "host:port" or a full URL ("https://host:9200") and return
    (host, port, use_ssl). Without a scheme, TLS is used, as before.
    """
    from urllib.parse import urlsplit

    raw = (endpoint or "").strip().rstrip("/")
    parts = urlsplit(raw if "://" in raw else f"https://{raw}")
    host = parts.hostname or raw
    port = parts.port or int(default_port or 9200)
    return host, port, parts.scheme != "http"


OPENSEARCH_HOST, OPENSEARCH_PORT_NUMBER, OPENSEARCH_USE_SSL = parse_opensearch_endpoint(
    OPENSEARCH_ENDPOINT, OPENSEARCH_PORT
)
OPENSEARCH_USER = os.getenv("OPENSEARCH_USER", "admin")

# SeaweedFS Configuration
SEAWEED_MASTER_URL = os.getenv("SEAWEED_MASTER_URL", "http://seaweedfs-master:9333")
SEAWEED_FILER_URL = os.getenv("SEAWEED_FILER_URL", "http://seaweedfs-filer:8888")
# Where SeaweedFS's S3 gateway keeps bucket contents on the filer (its default)
SEAWEED_BUCKETS_FOLDER = "/" + os.getenv("SEAWEED_BUCKETS_FOLDER", "/buckets").strip("/")
SEAWEED_S3_ENDPOINT = os.getenv("SEAWEED_S3_ENDPOINT", "http://seaweedfs-filer:8333")
SEAWEED_BUCKET = os.getenv("SEAWEED_BUCKET", "yakhack")

SEAWEED_JWT_SECRET_KEY = os.getenv("SEAWEED_JWT_SECRET_KEY")
SEAWEED_S3_ACCESS_KEY = os.getenv("SEAWEED_S3_ACCESS_KEY")
SEAWEED_S3_SECRET_KEY = os.getenv("SEAWEED_S3_SECRET_KEY")
SEAWEED_S3_USER_ACCESS_KEY = os.getenv("SEAWEED_S3_USER_ACCESS_KEY")
SEAWEED_S3_USER_SECRET_KEY = os.getenv("SEAWEED_S3_USER_SECRET_KEY")

# Audio storage. STORAGE_BACKEND:
#   seaweedfs (default)  SeaweedFS: S3 API, with its filer API as fallback
#   s3                   any S3-compatible server (MinIO, Garage, SeaweedFS or
#                        the S3 service on a NAS); no filer
# S3_* settings take precedence over the SEAWEED_* ones they replace.
STORAGE_BACKEND = (os.getenv("STORAGE_BACKEND") or "seaweedfs").strip().lower()
S3_ENDPOINT = os.getenv("S3_ENDPOINT") or SEAWEED_S3_ENDPOINT
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY") or SEAWEED_S3_ACCESS_KEY
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY") or SEAWEED_S3_SECRET_KEY
S3_BUCKET = os.getenv("S3_BUCKET") or SEAWEED_BUCKET
S3_REGION = os.getenv("S3_REGION") or "us-east-1"
S3_ADDRESSING_STYLE = (os.getenv("S3_ADDRESSING_STYLE") or "path").strip().lower()  # path | virtual
S3_VERIFY_TLS = (os.getenv("S3_VERIFY_TLS") or "true").strip().lower() not in ("0", "false", "no", "off")
S3_CA_BUNDLE = os.getenv("S3_CA_BUNDLE") or None  # CA certificate file, e.g. for a NAS's own certificate

# Ollama Configuration (which models it must have: setup_ollama.py)
OLLAMA_ENDPOINT = os.getenv("OLLAMA_ENDPOINT", "http://ollama:11434")

# Language model: any OpenAI-compatible server (Ollama, vLLM, llama.cpp, hosted)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", f"{OLLAMA_ENDPOINT.rstrip('/')}/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "mistral")
LLM_API_KEY = os.getenv("LLM_API_KEY") or None
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "120"))
# True when the language model is served by the configured Ollama, so startup checks
# that it has the model; any other server is only checked for reachability.
LLM_USES_OLLAMA = LLM_BASE_URL.rstrip("/").startswith(OLLAMA_ENDPOINT.rstrip("/"))

# Hardware Override Configuration
YAKHACK_DEVICE = os.getenv("YAKHACK_DEVICE")
YAKHACK_ACCELERATOR_KIND = os.getenv("YAKHACK_ACCELERATOR_KIND")
YAKHACK_ACCELERATOR_BACKEND = os.getenv("YAKHACK_ACCELERATOR_BACKEND")
YAKHACK_ACCELERATOR_NAME = os.getenv("YAKHACK_ACCELERATOR_NAME")
YAKHACK_COMPUTE_TYPE = os.getenv("YAKHACK_COMPUTE_TYPE")
YAKHACK_BATCH_SIZE = os.getenv("YAKHACK_BATCH_SIZE")
YAKHACK_GPU_MEMORY_GB = os.getenv("YAKHACK_GPU_MEMORY_GB")
YAKHACK_NPU_NAME = os.getenv("YAKHACK_NPU_NAME")
YAKHACK_NPU_BACKEND = os.getenv("YAKHACK_NPU_BACKEND")

# Directory Configuration
OUTPUT_DIR = "output"
INPUT_DIR = "input"

def show_config():
    """Display current configuration loaded from .env file."""
    logger.info(" Configuration loaded from .env file:")
    logger.info("=" * 50)
    
    logger.info(" OpenSearch:")
    logger.info(f"   Endpoint: {'https' if OPENSEARCH_USE_SSL else 'http'}://{OPENSEARCH_HOST}:{OPENSEARCH_PORT_NUMBER}")
    logger.info(f"   Password: {'***' if OPENSEARCH_INITIAL_ADMIN_PASSWORD else 'Not set'}")
    
    logger.info("\n SeaweedFS:")
    logger.info(f"   Master URL: {SEAWEED_MASTER_URL}")
    logger.info(f"   Filer URL: {SEAWEED_FILER_URL}")
    logger.info(f"   S3 Endpoint: {SEAWEED_S3_ENDPOINT}")
    logger.info(f"   Bucket: {SEAWEED_BUCKET}")
    
    logger.info("\n Authentication:")
    logger.info(f"   JWT Secret: {'***' if SEAWEED_JWT_SECRET_KEY else 'Not set'}")
    logger.info(f"   S3 Access Key: {SEAWEED_S3_ACCESS_KEY if SEAWEED_S3_ACCESS_KEY else 'Not set'}")
    logger.info(f"   S3 Secret Key: {'***' if SEAWEED_S3_SECRET_KEY else 'Not set'}")
    
    logger.info("\n AI/ML:")
    logger.info(f"   Hugging Face Token: {'***' if HUGGING_FACE_TOKEN else 'Not set'}")
    logger.info(f"   Ollama Endpoint: {OLLAMA_ENDPOINT}")
    logger.info(f"   Language model: {LLM_MODEL} at {LLM_BASE_URL} (API key {'set' if LLM_API_KEY else 'not set'})")
    logger.info("   Hardware override:")
    logger.info(f"     Device: {YAKHACK_DEVICE or 'auto'}")
    logger.info(f"     Accelerator kind: {YAKHACK_ACCELERATOR_KIND or 'auto'}")
    logger.info(f"     Accelerator backend: {YAKHACK_ACCELERATOR_BACKEND or 'auto'}")
    logger.info(f"     Accelerator name: {YAKHACK_ACCELERATOR_NAME or 'auto'}")
    logger.info(f"     Compute type: {YAKHACK_COMPUTE_TYPE or 'auto'}")
    logger.info(f"     Batch size: {YAKHACK_BATCH_SIZE or 'auto'}")
    
    logger.info(f"\n Directories:")
    logger.info(f"   Input: {INPUT_DIR}")
    logger.info(f"   Output: {OUTPUT_DIR}")


def validate_config():
    """Validate that required configuration is present."""
    errors = []
    warnings = []
    
    if STORAGE_BACKEND not in ("seaweedfs", "s3"):
        errors.append(f'STORAGE_BACKEND must be "seaweedfs" or "s3", not "{STORAGE_BACKEND}"')
    if STORAGE_BACKEND == "seaweedfs" and not SEAWEED_FILER_URL:
        errors.append("SEAWEED_FILER_URL is required with STORAGE_BACKEND=seaweedfs")
    if STORAGE_BACKEND == "s3" and not (S3_ENDPOINT and S3_ACCESS_KEY and S3_SECRET_KEY):
        errors.append("STORAGE_BACKEND=s3 needs S3_ENDPOINT, S3_ACCESS_KEY and S3_SECRET_KEY")
    if not S3_VERIFY_TLS:
        warnings.append("S3_VERIFY_TLS is off - the storage's certificate is not checked; prefer S3_CA_BUNDLE")
    
    if not OLLAMA_ENDPOINT:
        warnings.append("OLLAMA_ENDPOINT not set, using default 'http://localhost:11434'")
    
    if not SEAWEED_BUCKET:
        warnings.append("SEAWEED_BUCKET not set, using default 'yakhack'")
    
    if not OPENSEARCH_INITIAL_ADMIN_PASSWORD:
        warnings.append("OPENSEARCH_INITIAL_ADMIN_PASSWORD not set")
    
    if STORAGE_BACKEND == "seaweedfs" and not SEAWEED_JWT_SECRET_KEY:
        warnings.append("SEAWEED_JWT_SECRET_KEY not set - JWT authentication disabled")
    
    if not S3_ACCESS_KEY or not S3_SECRET_KEY:
        warnings.append("S3 credentials not set - S3 API access disabled")
    
    if errors:
        logger.error(" Configuration Errors:")
        for error in errors:
            logger.error(f"   • {error}")
    
    if warnings:
        logger.warning("  Configuration Warnings:")
        for warning in warnings:
            logger.warning(f"   • {warning}")
    
    if not errors and not warnings:
        logger.info(" Configuration is complete!")
    
    return len(errors) == 0


if __name__ == "__main__":
    show_config()
    validate_config()
