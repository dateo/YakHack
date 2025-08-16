import torch
import ollama
from typing import Dict, Any, List
from typesavtey import HardwareConfig
from config import OLLAMA_ENDPOINT
from logger import logger

def detect_hardware() -> HardwareConfig:
    """
    Detects available hardware and returns appropriate parameters for speech-to-text models.
    """
    logger.info("🔍 [START] Hardware detection running...")
    try:
        logger.info("✅ [STEP] torch successfully imported.")
        if torch.cuda.is_available():
            logger.info("🚦 [STEP] CUDA is available.")
            device = "cuda"
            total_mem = torch.cuda.get_device_properties(0).total_memory // (1024 ** 3)
            logger.info(f"💾 [STEP] GPU VRAM detected: {total_mem} GB")
            if total_mem >= 16:
                batch_size = 32
                compute_type = "float16"
            elif total_mem >= 8:
                batch_size = 16
                compute_type = "float16"
            else:
                batch_size = 8
                compute_type = "float16"
            logger.info(f"🚀 [END] GPU detected ({total_mem} GB VRAM): device={device}, batch_size={batch_size}, compute_type={compute_type}")
        else:
            logger.warning("🛑 [STEP] No CUDA GPU found, using CPU.")
            device = "cpu"
            batch_size = 4
            compute_type = "float32"
            logger.info("🖥️ [END] CPU only detected: device=cpu, batch_size=4, compute_type=float32")
    except ImportError:
        logger.exception("❌ [ERROR] torch could not be imported, fallback to CPU.")
        device = "cpu"
        batch_size = 4
        compute_type = "float32"
        logger.info("🖥️ [END] torch not installed, fallback to CPU.")
    return HardwareConfig(device=device, batch_size=batch_size, compute_type=compute_type)

def check_ollama_and_models(model_name: str = "mistral") -> bool:
    """
    Check Ollama server availability and models using configurable endpoint.
    
    Args:
        model_name: Model to check/download if not available
        
    Returns:
        True if Ollama is available and working, False otherwise
    """
    logger.info(f"🔍 [START] Checking Ollama server at {OLLAMA_ENDPOINT}...")
    
    try:
        logger.info(f"🌐 [STEP] Configuring Ollama client for endpoint: {OLLAMA_ENDPOINT}")
        
        ollama_client = ollama.Client(host=OLLAMA_ENDPOINT)
        
        logger.info("🌐 [STEP] Querying available models via ollama.list()...")
        models: List[Dict[str, Any]] = ollama_client.list().get("models", [])
        
        if models:
            logger.info("📦 [STEP] Available models found:")
            for model in models:
                logger.info(f"   - {model.get('name')}")
            logger.info("✅ [END] Ollama is ready with available models.")
            return True
        else:
            logger.warning(f"⚠️ [WARNING] No models available. Attempting to download '{model_name}'...")
            try:
                ollama_client.pull(model_name)
                logger.info(f"✅ [STEP] Successfully started downloading '{model_name}'.")
                logger.info("✅ [END] Ollama will download the model.")
                return True
            except Exception as pull_error:
                logger.exception(f"❌ [ERROR] Failed to pull model '{model_name}': {pull_error}")
                return False
                
    except Exception as e:
        logger.exception(f"❌ [ERROR] Ollama is not running or unreachable at {OLLAMA_ENDPOINT}. Exception: {e}")
        logger.exception(f"💡 [HINT] Please check:")
        logger.exception(f"   1. Ollama is running at {OLLAMA_ENDPOINT}")
        logger.exception(f"   2. Network connectivity to the endpoint")
        logger.exception(f"   3. OLLAMA_ENDPOINT environment variable is correct")
        return False

def get_ollama_client():
    """
    Get a configured Ollama client instance.
    
    Returns:
        Configured ollama.Client instance
    """
    return ollama.Client(host=OLLAMA_ENDPOINT)

def test_ollama_connection() -> tuple[bool, str]:
    """
    Test Ollama connection and return detailed status.
    
    Returns:
        Tuple of (success: bool, message: str)
    """
    try:
        logger.info(f"🧪 [TEST] Testing Ollama connection to {OLLAMA_ENDPOINT}...")
        
        client = get_ollama_client()
        models = client.list().get("models", [])
        
        if models:
            model_names = [model.get('name', 'unknown') for model in models]
            message = f"Connected to Ollama at {OLLAMA_ENDPOINT} with {len(models)} models: {', '.join(model_names[:3])}"
            if len(models) > 3:
                message += f" (and {len(models) - 3} more)"
            logger.info(f"✅ [TEST] {message}")
            return True, message
        else:
            message = f"Connected to Ollama at {OLLAMA_ENDPOINT} but no models available"
            logger.warning(f"⚠️ [TEST] {message}")
            return True, message
            
    except Exception as e:
        message = f"Failed to connect to Ollama at {OLLAMA_ENDPOINT}: {str(e)}"
        logger.exception(f"❌ [TEST] {message}")
        return False, message