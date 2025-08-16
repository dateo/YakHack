import os
from dotenv import load_dotenv
from logger import logger

load_dotenv()

HUGGING_FACE_TOKEN = os.getenv("HUGGING_FACE_TOKEN")

# OpenSearch Configuration
OPENSEARCH_INITIAL_ADMIN_PASSWORD = os.getenv("OPENSEARCH_INITIAL_ADMIN_PASSWORD")
OPENSEARCH_ENDPOINT = os.getenv("OPENSEARCH_ENDPOINT", "opensearch-node1")
OPENSEARCH_PORT = os.getenv("OPENSEARCH_PORT", "9200")

# SeaweedFS Configuration
SEAWEED_MASTER_URL = os.getenv("SEAWEED_MASTER_URL", "http://seaweedfs-master:9333")
SEAWEED_FILER_URL = os.getenv("SEAWEED_FILER_URL", "http://seaweedfs-filer:8888")
SEAWEED_S3_ENDPOINT = os.getenv("SEAWEED_S3_ENDPOINT", "http://seaweedfs-filer:8333")
SEAWEED_BUCKET = os.getenv("SEAWEED_BUCKET", "yakhack")

SEAWEED_JWT_SECRET_KEY = os.getenv("SEAWEED_JWT_SECRET_KEY")
SEAWEED_S3_ACCESS_KEY = os.getenv("SEAWEED_S3_ACCESS_KEY")
SEAWEED_S3_SECRET_KEY = os.getenv("SEAWEED_S3_SECRET_KEY")
SEAWEED_S3_USER_ACCESS_KEY = os.getenv("SEAWEED_S3_USER_ACCESS_KEY")
SEAWEED_S3_USER_SECRET_KEY = os.getenv("SEAWEED_S3_USER_SECRET_KEY")

# Ollama Configuration
OLLAMA_ENDPOINT = os.getenv("OLLAMA_ENDPOINT", "http://ollama:11434")

# Directory Configuration
OUTPUT_DIR = "output"
INPUT_DIR = "input"

def show_config():
    """Display current configuration loaded from .env file."""
    logger.info("🔧 Configuration loaded from .env file:")
    logger.info("=" * 50)
    
    logger.info("📊 OpenSearch:")
    logger.info(f"   Endpoint: {OPENSEARCH_ENDPOINT}:{OPENSEARCH_PORT}")
    logger.info(f"   Password: {'***' if OPENSEARCH_INITIAL_ADMIN_PASSWORD else 'Not set'}")
    
    logger.info("\n🌊 SeaweedFS:")
    logger.info(f"   Master URL: {SEAWEED_MASTER_URL}")
    logger.info(f"   Filer URL: {SEAWEED_FILER_URL}")
    logger.info(f"   S3 Endpoint: {SEAWEED_S3_ENDPOINT}")
    logger.info(f"   Bucket: {SEAWEED_BUCKET}")
    
    logger.info("\n🔑 Authentication:")
    logger.info(f"   JWT Secret: {'***' if SEAWEED_JWT_SECRET_KEY else 'Not set'}")
    logger.info(f"   S3 Access Key: {SEAWEED_S3_ACCESS_KEY if SEAWEED_S3_ACCESS_KEY else 'Not set'}")
    logger.info(f"   S3 Secret Key: {'***' if SEAWEED_S3_SECRET_KEY else 'Not set'}")
    
    logger.info("\n🤖 AI/ML:")
    logger.info(f"   Hugging Face Token: {'***' if HUGGING_FACE_TOKEN else 'Not set'}")
    logger.info(f"   Ollama Endpoint: {OLLAMA_ENDPOINT}")
    
    logger.info(f"\n📁 Directories:")
    logger.info(f"   Input: {INPUT_DIR}")
    logger.info(f"   Output: {OUTPUT_DIR}")


def validate_config():
    """Validate that required configuration is present."""
    errors = []
    warnings = []
    
    if not SEAWEED_FILER_URL:
        errors.append("SEAWEED_FILER_URL is required")
    
    if not OLLAMA_ENDPOINT:
        warnings.append("OLLAMA_ENDPOINT not set, using default 'http://localhost:11434'")
    
    if not SEAWEED_BUCKET:
        warnings.append("SEAWEED_BUCKET not set, using default 'yakhack'")
    
    if not OPENSEARCH_INITIAL_ADMIN_PASSWORD:
        warnings.append("OPENSEARCH_INITIAL_ADMIN_PASSWORD not set")
    
    if not SEAWEED_JWT_SECRET_KEY:
        warnings.append("SEAWEED_JWT_SECRET_KEY not set - JWT authentication disabled")
    
    if not SEAWEED_S3_ACCESS_KEY or not SEAWEED_S3_SECRET_KEY:
        warnings.append("S3 credentials not set - S3 API access disabled")
    
    if errors:
        logger.exception("❌ Configuration Errors:")
        for error in errors:
            logger.error(f"   • {error}")
    
    if warnings:
        logger.warning("⚠️  Configuration Warnings:")
        for warning in warnings:
            logger.warning(f"   • {warning}")
    
    if not errors and not warnings:
        logger.info("✅ Configuration is complete!")
    
    return len(errors) == 0


if __name__ == "__main__":
    show_config()
    validate_config()