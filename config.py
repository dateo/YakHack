import os
from dotenv import load_dotenv

load_dotenv()

HUGGING_FACE_TOKEN = os.getenv("HUGGING_FACE_TOKEN")

OPENSEARCH_INITIAL_ADMIN_PASSWORD = os.getenv("OPENSEARCH_INITIAL_ADMIN_PASSWORD")
OPENSEARCH_ENDPOINT = os.getenv("OPENSEARCH_ENDPOINT", "localhost")
OPENSEARCH_PORT = os.getenv("OPENSEARCH_PORT", "9200")

SEAWEED_MASTER_URL = os.getenv("SEAWEED_MASTER_URL", "http://10.209.11.100:9333")
SEAWEED_FILER_URL = os.getenv("SEAWEED_FILER_URL", "http://10.209.11.100:8888")
SEAWEED_S3_ENDPOINT = os.getenv("SEAWEED_S3_ENDPOINT", "http://10.209.11.100:8333")
SEAWEED_BUCKET = os.getenv("SEAWEED_BUCKET", "yakhack")

SEAWEED_JWT_SECRET_KEY = os.getenv("SEAWEED_JWT_SECRET_KEY")
SEAWEED_S3_ACCESS_KEY = os.getenv("SEAWEED_S3_ACCESS_KEY")
SEAWEED_S3_SECRET_KEY = os.getenv("SEAWEED_S3_SECRET_KEY")
SEAWEED_S3_USER_ACCESS_KEY = os.getenv("SEAWEED_S3_USER_ACCESS_KEY")
SEAWEED_S3_USER_SECRET_KEY = os.getenv("SEAWEED_S3_USER_SECRET_KEY")

OUTPUT_DIR = "output"
INPUT_DIR = "input"

def show_config():
    """Display current configuration loaded from .env file."""
    print("🔧 Configuration loaded from .env file:")
    print("=" * 50)
    
    print("📊 OpenSearch:")
    print(f"   Endpoint: {OPENSEARCH_ENDPOINT}:{OPENSEARCH_PORT}")
    print(f"   Password: {'***' if OPENSEARCH_INITIAL_ADMIN_PASSWORD else 'Not set'}")
    
    print("\n🌊 SeaweedFS:")
    print(f"   Master URL: {SEAWEED_MASTER_URL}")
    print(f"   Filer URL: {SEAWEED_FILER_URL}")
    print(f"   S3 Endpoint: {SEAWEED_S3_ENDPOINT}")
    print(f"   Bucket: {SEAWEED_BUCKET}")
    
    print("\n🔑 Authentication:")
    print(f"   JWT Secret: {'***' if SEAWEED_JWT_SECRET_KEY else 'Not set'}")
    print(f"   S3 Access Key: {SEAWEED_S3_ACCESS_KEY if SEAWEED_S3_ACCESS_KEY else 'Not set'}")
    print(f"   S3 Secret Key: {'***' if SEAWEED_S3_SECRET_KEY else 'Not set'}")
    
    print("\n🤖 AI/ML:")
    print(f"   Hugging Face Token: {'***' if HUGGING_FACE_TOKEN else 'Not set'}")
    
    print(f"\n📁 Directories:")
    print(f"   Input: {INPUT_DIR}")
    print(f"   Output: {OUTPUT_DIR}")


def validate_config():
    """Validate that required configuration is present."""
    errors = []
    warnings = []
    
    if not SEAWEED_FILER_URL:
        errors.append("SEAWEED_FILER_URL is required")
    
    if not SEAWEED_BUCKET:
        warnings.append("SEAWEED_BUCKET not set, using default 'yakhack'")
    
    if not OPENSEARCH_INITIAL_ADMIN_PASSWORD:
        warnings.append("OPENSEARCH_INITIAL_ADMIN_PASSWORD not set")
    
    if not SEAWEED_JWT_SECRET_KEY:
        warnings.append("SEAWEED_JWT_SECRET_KEY not set - JWT authentication disabled")
    
    if not SEAWEED_S3_ACCESS_KEY or not SEAWEED_S3_SECRET_KEY:
        warnings.append("S3 credentials not set - S3 API access disabled")
    
    if errors:
        print("❌ Configuration Errors:")
        for error in errors:
            print(f"   • {error}")
    
    if warnings:
        print("⚠️  Configuration Warnings:")
        for warning in warnings:
            print(f"   • {warning}")
    
    if not errors and not warnings:
        print("✅ Configuration is complete!")
    
    return len(errors) == 0


if __name__ == "__main__":
    show_config()
    print()
    validate_config()