import torch
import ollama
from typing import Dict, Any, List
from typesavtey import HardwareConfig
from config import OLLAMA_ENDPOINT
from logger import logger

def detect_hardware() -> HardwareConfig:
    """
    Detects available hardware and returns appropriate parameters for speech-to-text models.
    Tests actual float16 capability before recommending it.
    Advanced hardware detection with actual capability testing.
    """
    logger.info("🔍 [START] Advanced hardware detection running...")
    
    try:
        import torch
        logger.info("✅ [STEP] torch successfully imported.")
        
        if torch.cuda.is_available():
            logger.info("🚦 [STEP] CUDA is available.")
            
            try:
                device = torch.device("cuda:0")
                
                try:
                    test_tensor = torch.randn(10, 10, device=device, dtype=torch.float16)
                    _ = test_tensor @ test_tensor.T
                    compute_type = "float16"
                    logger.info("✅ [STEP] float16 compute verified on GPU")
                except Exception:
                    compute_type = "float32"
                    logger.warning("⚠️ [STEP] float16 not supported, using float32")
                
                total_mem = torch.cuda.get_device_properties(0).total_memory // (1024 ** 3)
                logger.info(f"💾 [STEP] GPU VRAM detected: {total_mem} GB")
                
                if total_mem >= 16:
                    batch_size = 32 if compute_type == "float16" else 16
                elif total_mem >= 8:
                    batch_size = 16 if compute_type == "float16" else 8
                else:
                    batch_size = 8 if compute_type == "float16" else 4
                
                config = HardwareConfig(device="cuda", batch_size=batch_size, compute_type=compute_type)
                logger.info(f"🚀 [END] GPU config: device=cuda, batch_size={batch_size}, compute_type={compute_type}")
                return config
                
            except Exception as e:
                logger.warning(f"⚠️ [STEP] GPU testing failed: {str(e)}, falling back to CPU")
                
        else:
            logger.warning("🛑 [STEP] No CUDA GPU found, using CPU.")
            
    except ImportError:
        logger.warning("⚠️ [ERROR] torch not available, using CPU fallback.")
    except Exception as e:
        logger.warning(f"⚠️ [ERROR] Hardware detection error: {str(e)}, using CPU fallback.")
    
    config = HardwareConfig(device="cpu", batch_size=4, compute_type="float32")
    logger.info("🖥️ [END] CPU fallback: device=cpu, batch_size=4, compute_type=float32")
    return config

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
                logger.error(f"❌ [ERROR] Failed to pull model '{model_name}': {pull_error}")
                return False
                
    except Exception as e:
        logger.error(f"❌ [ERROR] Ollama is not running or unreachable at {OLLAMA_ENDPOINT}. Exception: {e}")
        logger.error(f"💡 [HINT] Please check:")
        logger.error(f"   1. Ollama is running at {OLLAMA_ENDPOINT}")
        logger.error(f"   2. Network connectivity to the endpoint")
        logger.error(f"   3. OLLAMA_ENDPOINT environment variable is correct")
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
        logger.error(f"❌ [TEST] {message}")
        return False, message