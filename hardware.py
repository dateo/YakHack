import torch
import ollama
from typing import Dict, Any,  List
from dataclasses import dataclass

@dataclass
class HardwareConfig:
    device: str
    batch_size: int
    compute_type: str

def detect_hardware() -> HardwareConfig:
    """
    Erkennt verfügbare Hardware und gibt passende Parameter für Speech-to-Text-Modelle zurück.
    """
    print("🔍 [START] Hardware-Erkennung läuft...")
    try:
        print("✅ [STEP] torch erfolgreich importiert.")
        if torch.cuda.is_available():
            print("🚦 [STEP] CUDA ist verfügbar.")
            device = "cuda"
            total_mem = torch.cuda.get_device_properties(0).total_memory // (1024 ** 3)
            print(f"💾 [STEP] GPU VRAM erkannt: {total_mem} GB")
            if total_mem >= 16:
                batch_size = 32
                compute_type = "float16"
            elif total_mem >= 8:
                batch_size = 16
                compute_type = "float16"
            else:
                batch_size = 8
                compute_type = "float16"
            print(f"🚀 [END] GPU erkannt ({total_mem} GB VRAM): device={device}, batch_size={batch_size}, compute_type={compute_type}")
        else:
            print("🛑 [STEP] Keine CUDA-GPU gefunden, benutze CPU.")
            device = "cpu"
            batch_size = 4
            compute_type = "float32"
            print("🖥️ [END] Nur CPU erkannt: device=cpu, batch_size=4, compute_type=float32")
    except ImportError:
        print("❌ [ERROR] torch konnte nicht importiert werden, fallback auf CPU.")
        device = "cpu"
        batch_size = 4
        compute_type = "float32"
        print("🖥️ [END] torch nicht installiert, fallback auf CPU.")
    return HardwareConfig(device=device, batch_size=batch_size, compute_type=compute_type)

def check_ollama_and_models(model_name: str = "mistral") -> bool:
    print(f"🔍 [START] Checking Ollama server using the ollama Python module...")
    try:
        print("🌐 [STEP] Querying available models via ollama.list() ...")
        models: List[Dict[str, Any]] = ollama.list().get("models", [])
        if models:
            print("📦 [STEP] Available models found:")
            for model in models:
                print(f"   - {model.get('name')}")
            print("✅ [END] Ollama is ready with available models.")
            return True
        else:
            print(f"⚠️ [WARNING] No models available. Attempting to download '{model_name}'...")
            ollama.pull(model_name)
            print(f"✅ [STEP] Successfully started downloading '{model_name}'.")
            print("✅ [END] Ollama will download the model.")
            return True
    except Exception as e:
        print(f"❌ [ERROR] Ollama is not running or unreachable. Exception: {e}")
        return False
