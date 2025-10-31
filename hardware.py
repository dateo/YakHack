import torch
import ollama
from typing import Dict, Any, List
from typesavtey import HardwareConfig
from config import OLLAMA_ENDPOINT
from logger import logger

def detect_hardware() -> HardwareConfig:
    """
    Detects available hardware and returns appropriate parameters for speech-to-text models.
    Falls back to CPU if CUDA is unavailable or initialization fails.
    """
    logger.info("🔍 [START] Advanced hardware detection running...")

    try:
        import torch
        logger.info("📦 [STEP] torch successfully imported.")

        if torch.cuda.is_available():
            logger.info("🎮 [STEP] CUDA reports availability, testing GPU...")

            try:
                device = torch.device("cuda:0")
                _ = torch.cuda.current_device()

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
                logger.info(f"✅ [END] GPU config: {config}")
                return config

            except Exception as e:
                logger.warning(f"⚠️ [STEP] GPU init/test failed: {e}, falling back to CPU.")

        else:
            logger.warning("🛑 [STEP] No CUDA GPU found, using CPU.")

    except ImportError:
        logger.warning("❌ [ERROR] torch not available, using CPU fallback.")
    except Exception as e:
        logger.warning(f"❌ [ERROR] Hardware detection error: {e}, using CPU fallback.")

    config = HardwareConfig(device="cpu", batch_size=4, compute_type="float32")
    logger.info(f"🖥️ [END] CPU fallback: {config}")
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
            return _pull_model_with_progress(ollama_client, model_name)
            
    except Exception as e:
        logger.error(f"❌ [ERROR] Failed to connect to Ollama: {e}")
        return False

def _pull_model_with_progress(ollama_client: ollama.Client, model_name: str) -> bool:
    """
    Pull a model with real-time progress tracking in CLI.
    Args:
        ollama_client: Configured Ollama client
        model_name: Name of model to pull
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"📥 [STEP] Starting download of '{model_name}'...")
        
        # Track layers to show consolidated progress
        layers_status = {}
        last_update = 0
        
        for progress in ollama_client.pull(model_name, stream=True):
            status = progress.get('status', '')
            
            if status == 'pulling manifest':
                print("\n📋 Pulling manifest...", flush=True)
            
            elif status.startswith('pulling'):
                digest = progress.get('digest', '')
                total = progress.get('total')
                completed = progress.get('completed')
                
                # Only show progress if we have valid data
                if digest and total is not None and completed is not None and total > 0:
                    # Update layer status
                    layers_status[digest] = {
                        'total': total,
                        'completed': completed
                    }
                    
                    # Calculate overall progress
                    total_bytes = sum(layer['total'] for layer in layers_status.values())
                    completed_bytes = sum(layer['completed'] for layer in layers_status.values())
                    
                    if total_bytes > 0:
                        percentage = (completed_bytes / total_bytes) * 100
                        bar_length = 40
                        filled = int(bar_length * completed_bytes / total_bytes)
                        bar = '█' * filled + '░' * (bar_length - filled)
                        
                        completed_mb = completed_bytes / (1024 * 1024)
                        total_mb = total_bytes / (1024 * 1024)
                        
                        # Update progress bar (limit updates for performance)
                        import time
                        current_time = time.time()
                        if current_time - last_update > 0.1:  # Update every 100ms max
                            print(f"\r📥 Downloading: [{bar}] {percentage:.1f}% ({completed_mb:.1f}/{total_mb:.1f} MB) - {len(layers_status)} layers", end='', flush=True)
                            last_update = current_time
            
            elif status == 'verifying sha256 digest':
                print("\n🔐 Verifying integrity...", flush=True)
            
            elif status == 'writing manifest':
                print("📝 Writing manifest...", flush=True)
            
            elif status == 'removing any unused layers':
                print("🧹 Cleaning up unused layers...", flush=True)
            
            elif status == 'success':
                print("\n✅ Download complete!", flush=True)
                logger.info(f"✅ [SUCCESS] Model '{model_name}' downloaded successfully!")
                return True
        
        # Fallback success if loop completes
        print()
        logger.info(f"✅ [END] Model '{model_name}' pull completed.")
        return True
        
    except Exception as pull_error:
        print()  
        logger.error(f"❌ [ERROR] Failed to pull model '{model_name}': {pull_error}")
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
        logger.info(f"🔍 [TEST] Testing Ollama connection to {OLLAMA_ENDPOINT}...")
        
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
            check_ollama_and_models()
            return True, message
            
    except Exception as e:
        message = f"Failed to connect to Ollama at {OLLAMA_ENDPOINT}: {str(e)}"
        logger.error(f"❌ [TEST] {message}")
        return False, message