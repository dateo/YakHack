#!/usr/bin/env python3
"""
Integrated Hardware Detection System
Detects hardware and provides optimal configuration for ML workloads
"""

import ollama
from config import OLLAMA_ENDPOINT
from logger import logger
import multiprocessing
from enum import Enum
from typing import Optional, Dict, List, Any
from dataclasses import dataclass
import subprocess
import platform

import os
import warnings

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'  # 0=all, 1=INFO, 2=WARNING, 3=ERROR
os.environ["HSA_OVERRIDE_GFX_VERSION"] = "11.0.0"
os.environ["MIOPEN_FIND_MODE"] = "FAST"
os.environ["ROC_ENABLE_PRE_VEGA"] = "1"
os.environ["TF_USE_LEGACY_KERAS"] = "1"

warnings.filterwarnings('ignore', category=FutureWarning)
warnings.filterwarnings('ignore', category=UserWarning)

class GPUVendor(Enum):
    NVIDIA = "nvidia"
    # https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/install/installryz/native_linux/install-ryzen.html
    # https://www.youtube.com/watch?v=6Fn8i5xPeMQ
    # GRUB_CMDLINE_LINUX_DEFAULT="quiet splash amdgpu.ppfeaturemask=0xffffffff amd_iommu=off ttm.pages_limit=3145728 ttm.page_pool_size=3145728"
    AMD = "amd"
    INTEL = "intel"
    APPLE = "apple"
    UNKNOWN = "unknown"

@dataclass
class HardwareConfig:
    """Configuration for detected hardware."""
    device: str
    batch_size: int
    compute_type: str
    devices: Optional[List] = None
    vendor: Optional[GPUVendor] = None
    gpu_memory: Optional[float] = None
    
    def __str__(self):
        return f"Device: {self.device}, Batch: {self.batch_size}, Type: {self.compute_type}, Vendor: {self.vendor.value if self.vendor else 'N/A'}"


class HardwareDetector:
    """Detects available hardware and loads appropriate modules"""
    
    def __init__(self):
        self.cpu_info = {}
        self.gpu_info = []
        self.npu_info = []
        self.available_vendors = set()
        
        self.modules = {
            'nvidia': {'available': False, 'module': None},
            'amd': {'available': False, 'module': None},
            'intel': {'available': False, 'module': None},
        }
        
        self.hardware_config = None
        
    def detect_all(self):
        """Run all detection routines"""
        self.detect_cpu()
        self.detect_gpu()
        self.detect_npu()
        self.load_modules()
        self.hardware_config = self.detect_hardware()
        
    def detect_cpu(self):
        """Detect CPU information"""
        self.cpu_info = {
            'processor': platform.processor(),
            'architecture': platform.machine(),
            'system': platform.system(),
            'model': None,
            'cores': multiprocessing.cpu_count()
        }
        
        try:
            if platform.system() == "Windows":
                result = subprocess.run(
                    ["wmic", "cpu", "get", "name"],
                    capture_output=True, text=True, timeout=5
                )
                self.cpu_info['model'] = result.stdout.strip().split('\n')[1].strip()
                
            elif platform.system() == "Linux":
                with open("/proc/cpuinfo", "r") as f:
                    for line in f:
                        if "model name" in line:
                            self.cpu_info['model'] = line.split(':')[1].strip()
                            break
                            
            elif platform.system() == "Darwin":
                result = subprocess.run(
                    ["sysctl", "-n", "machdep.cpu.brand_string"],
                    capture_output=True, text=True, timeout=5
                )
                self.cpu_info['model'] = result.stdout.strip()
        except:
            pass
            
    def detect_gpu(self):
        """Detect GPU information and vendor"""
        self.gpu_info = []
        
        nvidia_gpus = self._detect_nvidia()
        if nvidia_gpus:
            self.gpu_info.extend(nvidia_gpus)
            self.available_vendors.add(GPUVendor.NVIDIA)
            
        amd_gpus = self._detect_amd()
        if amd_gpus:
            self.gpu_info.extend(amd_gpus)
            self.available_vendors.add(GPUVendor.AMD)
            
        intel_gpus = self._detect_intel()
        if intel_gpus:
            self.gpu_info.extend(intel_gpus)
            self.available_vendors.add(GPUVendor.INTEL)
            
        apple_gpus = self._detect_apple()
        if apple_gpus:
            self.gpu_info.extend(apple_gpus)
            self.available_vendors.add(GPUVendor.APPLE)
    
    def _detect_nvidia(self) -> List[Dict]:
        """Detect NVIDIA GPUs"""
        gpus = []
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", 
                 "--format=csv,noheader"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    parts = line.split(', ')
                    memory_str = parts[2] if len(parts) > 2 else '0 MiB'
                    memory_gb = float(memory_str.split()[0]) / 1024
                    gpus.append({
                        'vendor': GPUVendor.NVIDIA,
                        'name': parts[0] if len(parts) > 0 else 'Unknown',
                        'driver': parts[1] if len(parts) > 1 else 'Unknown',
                        'memory': memory_gb
                    })
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        return gpus
    
    def _detect_amd(self) -> List[Dict]:
        """Detect AMD GPUs"""
        gpus = []
        
        try:
            result = subprocess.run(
                ["rocm-smi", "--showproductname"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if 'GPU' in line or 'Card' in line:
                        gpus.append({
                            'vendor': GPUVendor.AMD,
                            'name': line.strip(),
                            'driver': 'ROCm',
                            'memory': None
                        })
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        
        if platform.system() == "Linux":
            try:
                result = subprocess.run(
                    ["lspci"], capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n'):
                    line_lower = line.lower()
                    if ('amd' in line_lower or 'ati' in line_lower or 'radeon' in line_lower) and \
                       ('vga' in line_lower or 'display' in line_lower or '3d' in line_lower):
                        gpus.append({
                            'vendor': GPUVendor.AMD,
                            'name': line.split(': ')[1] if ': ' in line else line,
                            'driver': 'Unknown',
                            'memory': None
                        })
            except:
                pass
                
        elif platform.system() == "Windows":
            try:
                result = subprocess.run(
                    ["wmic", "path", "win32_VideoController", "get", "name"],
                    capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n')[1:]:
                    if 'AMD' in line or 'Radeon' in line:
                        gpus.append({
                            'vendor': GPUVendor.AMD,
                            'name': line.strip(),
                            'driver': 'Unknown',
                            'memory': None
                        })
            except:
                pass
                
        return gpus
    
    def _detect_intel(self) -> List[Dict]:
        """Detect Intel GPUs"""
        gpus = []
        
        if platform.system() == "Linux":
            try:
                result = subprocess.run(
                    ["lspci"], capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n'):
                    if 'Intel' in line and ('VGA' in line or 'Display' in line):
                        gpus.append({
                            'vendor': GPUVendor.INTEL,
                            'name': line.split(': ')[1] if ': ' in line else line,
                            'driver': 'Unknown',
                            'memory': None
                        })
            except:
                pass
                
        elif platform.system() == "Windows":
            try:
                result = subprocess.run(
                    ["wmic", "path", "win32_VideoController", "get", "name"],
                    capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n')[1:]:
                    if 'Intel' in line:
                        gpus.append({
                            'vendor': GPUVendor.INTEL,
                            'name': line.strip(),
                            'driver': 'Unknown',
                            'memory': None
                        })
            except:
                pass
                
        return gpus
    
    def _detect_apple(self) -> List[Dict]:
        """Detect Apple GPUs"""
        gpus = []
        
        if platform.system() == "Darwin":
            try:
                result = subprocess.run(
                    ["system_profiler", "SPDisplaysDataType"],
                    capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n'):
                    if 'Chipset Model:' in line:
                        gpus.append({
                            'vendor': GPUVendor.APPLE,
                            'name': line.split(':')[1].strip(),
                            'driver': 'Metal',
                            'memory': None
                        })
            except:
                pass
                
        return gpus
    
    def detect_npu(self):
        """Detect NPU/AI accelerators"""
        self.npu_info = []
        
        if platform.system() == "Darwin":
            try:
                result = subprocess.run(
                    ["sysctl", "hw.optional.arm.FEAT_DIT"],
                    capture_output=True, text=True, timeout=5
                )
                if "1" in result.stdout:
                    self.npu_info.append("Apple Neural Engine")
            except:
                pass
        
        if platform.system() == "Linux":
            try:
                result = subprocess.run(
                    ["dmesg"], capture_output=True, text=True, timeout=5
                )
                if "amdxdna" in result.stdout.lower() or "ryzen ai" in result.stdout.lower():
                    self.npu_info.append("AMD Ryzen AI NPU (XDNA)")
            except:
                pass
            
            try:
                result = subprocess.run(
                    ["lspci"], capture_output=True, text=True, timeout=5
                )
                output_lower = result.stdout.lower()
                
                if "1502:1502" in result.stdout or "neural" in output_lower:
                    if "amd" in output_lower or "phoenix" in output_lower or "strix" in output_lower:
                        if "AMD Ryzen AI NPU (XDNA)" not in self.npu_info:
                            self.npu_info.append("AMD Ryzen AI NPU")
                
                if any(term in output_lower for term in ["gna", "neural", "npu"]) and "intel" in output_lower:
                    self.npu_info.append("Intel Neural Processing Unit")
                    
            except:
                pass
        
        # Windows NPU detection
        if platform.system() == "Windows":
            try:
                # Check for AMD NPU in device manager
                result = subprocess.run(
                    ["wmic", "path", "Win32_PnPEntity", "get", "Name,DeviceID"],
                    capture_output=True, text=True, timeout=5
                )
                output_lower = result.stdout.lower()
                
                if "neural" in output_lower or "npu" in output_lower:
                    if "amd" in output_lower:
                        self.npu_info.append("AMD Ryzen AI NPU")
                    elif "intel" in output_lower:
                        self.npu_info.append("Intel Neural Processing Unit")
            except:
                pass
    
    def load_modules(self):
        """Load appropriate GPU modules based on detected hardware"""
        
        if GPUVendor.NVIDIA in self.available_vendors:
            self._load_nvidia_modules()
            
        if GPUVendor.AMD in self.available_vendors:
            self._load_amd_modules()
            
        if GPUVendor.INTEL in self.available_vendors:
            self._load_intel_modules()
    
    def _load_nvidia_modules(self):
        """Load NVIDIA CUDA/cuDNN modules"""
        try:
            import torch
            if torch.cuda.is_available():
                self.modules['nvidia']['available'] = True
                self.modules['nvidia']['module'] = torch
                self.modules['nvidia']['device_count'] = torch.cuda.device_count()
                self.modules['nvidia']['framework'] = 'PyTorch'
                return
        except ImportError:
            pass
        
        try:
            import tensorflow as tf
            if not self.modules['nvidia']['available']:
                gpus = tf.config.list_physical_devices('GPU')
                if gpus:
                    self.modules['nvidia']['available'] = True
                    self.modules['nvidia']['module'] = tf
                    self.modules['nvidia']['device_count'] = len(gpus)
                    self.modules['nvidia']['framework'] = 'TensorFlow'
                    return
        except ImportError:
            pass
    
    def _load_amd_modules(self):
        """Load AMD ROCm modules"""
        try:
            import torch
            if hasattr(torch.version, 'hip') and torch.version.hip is not None:
                self.modules['amd']['available'] = True
                self.modules['amd']['module'] = torch
                self.modules['amd']['device_count'] = torch.cuda.device_count()
                self.modules['amd']['framework'] = 'PyTorch-ROCm'
                return
            elif torch.cuda.is_available():
                try:
                    device_name = torch.cuda.get_device_name(0).lower()
                    if 'amd' in device_name or 'radeon' in device_name:
                        self.modules['amd']['available'] = True
                        self.modules['amd']['module'] = torch
                        self.modules['amd']['device_count'] = torch.cuda.device_count()
                        self.modules['amd']['framework'] = 'PyTorch-ROCm'
                        return
                except:
                    pass
        except (ImportError, AttributeError):
            pass
        
        try:
            import tensorflow as tf
            gpus = tf.config.list_physical_devices('GPU')
            if gpus:
                for gpu in gpus:
                    if 'amd' in gpu.name.lower() or 'radeon' in gpu.name.lower():
                        self.modules['amd']['available'] = True
                        self.modules['amd']['module'] = tf
                        self.modules['amd']['device_count'] = len(gpus)
                        self.modules['amd']['framework'] = 'TensorFlow-ROCm'
                        return
        except ImportError:
            pass
        
        if GPUVendor.AMD in self.available_vendors:
            self.modules['amd']['available'] = True
            self.modules['amd']['framework'] = 'Hardware Detected (No ML Framework)'
    
    def _load_intel_modules(self):
        """Load Intel oneAPI/OpenVINO modules"""
        try:
            from openvino.runtime import Core
            self.modules['intel']['available'] = True
            self.modules['intel']['module'] = Core()
            self.modules['intel']['framework'] = 'OpenVINO'
            return
        except ImportError:
            pass
        
        try:
            import intel_extension_for_pytorch as ipex
            import torch
            self.modules['intel']['available'] = True
            self.modules['intel']['module'] = {'ipex': ipex, 'torch': torch}
            self.modules['intel']['framework'] = 'Intel Extension for PyTorch'
            return
        except ImportError:
            pass
        
        if GPUVendor.INTEL in self.available_vendors:
            self.modules['intel']['available'] = True
            self.modules['intel']['framework'] = 'Hardware Detected (No ML Framework)'
    
    def detect_hardware(self) -> HardwareConfig:
        """
        Detect available hardware and return optimal configuration.
        Checks for CUDA, MPS (Apple Silicon), ROCm (AMD), and falls back to CPU.
        """
        logger.info("[START] Advanced hardware detection running...")
        
        try:
            import torch
        except ImportError:
            logger.warning("torch not installed, falling back to CPU.")
            cpu_count = self.cpu_info.get('cores', multiprocessing.cpu_count())
            return HardwareConfig(
                device="cpu",
                batch_size=cpu_count,
                compute_type="float32"
            )
        
        try:
            if torch.cuda.is_available():
                num_gpus = torch.cuda.device_count()
                devices = [torch.device(f"cuda:{i}") for i in range(num_gpus)]

                # --- FIX START: Determine if this is AMD or NVIDIA ---
                # Check for HIP (AMD) specifically first
                is_amd = hasattr(torch.version, 'hip') and torch.version.hip is not None

                # If not explicitly HIP, check the device name as a fallback
                if not is_amd:
                    try:
                        device_name = torch.cuda.get_device_name(0).lower()
                        if 'amd' in device_name or 'radeon' in device_name:
                            is_amd = True
                    except:
                        pass
                    
                vendor = GPUVendor.AMD if is_amd else GPUVendor.NVIDIA
                # --- FIX END ---
                logger.info(f"Detected {num_gpus} {vendor.value.upper()} GPU(s): {[torch.cuda.get_device_name(i) for i in range(num_gpus)]}")
                try:
                    # AMD Ryzen AI GPUs (860M) highly prefer float16 for performance
                    test_tensor = torch.randn(10, 10, device=devices[0], dtype=torch.float16)
                    _ = test_tensor @ test_tensor.T
                    compute_type = "float16"
                    logger.info("FP16 compute supported")
                except Exception as e:
                    compute_type = "float32"
                    logger.info(f"FP16 not supported, using FP32: {e}")

                total_mem = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
                logger.info(f"GPU Memory: {total_mem:.2f} GB")

                # Optimal batch size for integrated Radeon 860M (usually shared memory)
                if total_mem >= 16:
                    batch_size = 32 if compute_type == "float16" else 16
                elif total_mem >= 8:
                    batch_size = 16 if compute_type == "float16" else 8
                else:
                    batch_size = 8 if compute_type == "float16" else 4

                config = HardwareConfig(
                    device="cuda",
                    batch_size=batch_size,
                    compute_type=compute_type,
                    devices=devices,
                    vendor=vendor, # Use the dynamic vendor variable
                    gpu_memory=total_mem
                )
                logger.info(f"[END] GPU config: {config}")
                return config
        except Exception as e:
            logger.warning(f"[STEP] CUDA detection failed: {e}")
        
        try:
            if (hasattr(torch.backends, "mps") and 
                torch.backends.mps.is_built() and 
                torch.backends.mps.is_available()):
                logger.info("Apple MPS / Metal GPU detected.")
                config = HardwareConfig(
                    device="mps",
                    batch_size=16,
                    compute_type="float16",
                    devices=[torch.device("mps")],
                    vendor=GPUVendor.APPLE
                )
                logger.info(f"[END] MPS config: {config}")
                return config
        except Exception as e:
            logger.warning(f"[STEP] MPS detection failed: {e}")
        
        try:
            if hasattr(torch.version, 'hip') and torch.version.hip is not None:
                logger.info("AMD ROCm GPU detected.")
                num_gpus = torch.cuda.device_count() if torch.cuda.is_available() else 1
                
                gpu_memory = None
                try:
                    gpu_memory = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
                    logger.info(f"GPU Memory: {gpu_memory:.2f} GB")
                except:
                    pass
                
                if gpu_memory and gpu_memory >= 8:
                    batch_size = 16
                elif gpu_memory and gpu_memory >= 4:
                    batch_size = 8
                else:
                    batch_size = 8
                
                config = HardwareConfig(
                    device="cuda",
                    batch_size=batch_size,
                    compute_type="float16",
                    devices=[torch.device(f"cuda:{i}") for i in range(num_gpus)],
                    vendor=GPUVendor.AMD,
                    gpu_memory=gpu_memory
                )
                logger.info(f"[END] ROCm config: {config}")
                return config
        except Exception as e:
            logger.warning(f"[STEP] ROCm detection failed: {e}")
        
        cpu_count = self.cpu_info.get('cores', multiprocessing.cpu_count())
        logger.info(f"[STEP] Falling back to CPU ({cpu_count} cores).")
        config = HardwareConfig(
            device="cpu",
            batch_size=cpu_count,
            compute_type="float32"
        )
        logger.info(f"[END] CPU fallback: {config}")
        return config
    
    def get_config(self) -> HardwareConfig:
        """Get the hardware configuration"""
        if self.hardware_config is None:
            self.hardware_config = self.detect_hardware()
        return self.hardware_config
    
    def get_available_vendors(self) -> List[GPUVendor]:
        """Get list of available GPU vendors"""
        return list(self.available_vendors)
    
    def get_module(self, vendor: str):
        """Get loaded module for specific vendor"""
        vendor = vendor.lower()
        if vendor in self.modules and self.modules[vendor]['available']:
            return self.modules[vendor]['module']
        return None
    
    def is_vendor_available(self, vendor: str) -> bool:
        """Check if vendor hardware and modules are available"""
        vendor = vendor.lower()
        return vendor in self.modules and self.modules[vendor]['available']
    
    def print_summary(self):
        """Print hardware detection summary"""
        print("=" * 60)
        print("HARDWARE DETECTION SUMMARY")
        print("=" * 60)
        
        print("\n[CPU]")
        print(f"Model: {self.cpu_info.get('model', 'Unknown')}")
        print(f"Architecture: {self.cpu_info.get('architecture', 'Unknown')}")
        print(f"Cores: {self.cpu_info.get('cores', 'Unknown')}")
        
        print("\n[GPU]")
        if self.gpu_info:
            for i, gpu in enumerate(self.gpu_info, 1):
                print(f"GPU {i}: {gpu['name']}")
                print(f"  Vendor: {gpu['vendor'].value}")
                print(f"  Driver: {gpu['driver']}")
                if gpu.get('memory'):
                    print(f"  Memory: {gpu['memory']:.2f} GB")
        else:
            print("No GPUs detected")
        
        print("\n[NPU]")
        if self.npu_info:
            for npu in self.npu_info:
                print(f"- {npu}")
        else:
            print("No NPUs detected")
        
        print("\n[LOADED MODULES]")
        for vendor, info in self.modules.items():
            status = "Available" if info['available'] else "✗ Not available"
            print(f"{vendor.upper()}: {status}")
            if info['available']:
                print(f"  Framework: {info.get('framework', 'Unknown')}")
                if 'device_count' in info:
                    print(f"  Devices: {info['device_count']}")
        
        print("\n[OPTIMAL CONFIGURATION]")
        if self.hardware_config:
            print(f"{self.hardware_config}")
        
        print("=" * 60)

def run_inference_example(detector: HardwareDetector):
    """Example function using detected hardware for inference"""
    config = detector.get_config()
    
    print(f"\n[INFERENCE EXAMPLE]")
    print(f"Running inference on: {config.device}")
    print(f"Using batch size: {config.batch_size}")
    print(f"Compute type: {config.compute_type}")
    
    if config.vendor:
        print(f"Vendor: {config.vendor.value}")
        module = detector.get_module(config.vendor.value)
        if module:
            print(f"Framework loaded: {detector.modules[config.vendor.value]['framework']}")

def manual_check():
    """Main function demonstrating usage"""
    detector = HardwareDetector()
    detector.detect_all()
    detector.print_summary()
    
    run_inference_example(detector)
    
    config = detector.get_config()
    print(f"\n[CONFIG ACCESS]")
    print(f"Device: {config.device}")
    print(f"Batch size: {config.batch_size}")
    print(f"Compute type: {config.compute_type}")


if __name__ == "__main__":
    manual_check()

def get_device_info() -> dict:
    """Get detailed information about the detected device."""
    try:
        import torch
        config = HardwareDetector.detect_all()
        
        info = {
            "device": config.device,
            "batch_size": config.batch_size,
            "compute_type": config.compute_type,
        }
        
        if config.device == "cuda" and torch.cuda.is_available():
            info["gpu_name"] = torch.cuda.get_device_name(0)
            info["gpu_count"] = torch.cuda.device_count()
            info["cuda_version"] = torch.version.cuda
            info["total_memory_gb"] = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
        elif config.device == "cpu":
            info["cpu_count"] = multiprocessing.cpu_count()
        
        return info
        
    except ImportError:
        return {
            "device": "cpu",
            "cpu_count": multiprocessing.cpu_count(),
            "note": "PyTorch not installed"
        }

def check_ollama_and_models(model_name: str = "mistral") -> bool:
    """
    Check Ollama server availability and models using configurable endpoint.
    Args:
        model_name: Model to check/download if not available
    Returns:
        True if Ollama is available and working, False otherwise
    """
    logger.info(f" [START] Checking Ollama server at {OLLAMA_ENDPOINT}...")
    
    try:
        logger.info(f" [STEP] Configuring Ollama client for endpoint: {OLLAMA_ENDPOINT}")
        ollama_client = ollama.Client(host=OLLAMA_ENDPOINT)
        
        logger.info(" [STEP] Querying available models via ollama.list()...")
        models: List[Dict[str, Any]] = ollama_client.list().get("models", [])
        
        if models:
            logger.info(" [STEP] Available models found:")
            for model in models:
                logger.info(f"   - {model.get('name')}")
            logger.info(" [END] Ollama is ready with available models.")
            return True
        else:
            logger.warning(f"[WARNING] No models available. Attempting to download '{model_name}'...")
            return _pull_model_with_progress(ollama_client, model_name)
            
    except Exception as e:
        logger.error(f" [ERROR] Failed to connect to Ollama: {e}")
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
        logger.info(f" [STEP] Starting download of '{model_name}'...")
        
        # Track layers to show consolidated progress
        layers_status = {}
        last_update = 0
        
        for progress in ollama_client.pull(model_name, stream=True):
            status = progress.get('status', '')
            
            if status == 'pulling manifest':
                print("\n Pulling manifest...", flush=True)
            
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
                            print(f"\r Downloading: [{bar}] {percentage:.1f}% ({completed_mb:.1f}/{total_mb:.1f} MB) - {len(layers_status)} layers", end='', flush=True)
                            last_update = current_time
            
            elif status == 'verifying sha256 digest':
                print("\n Verifying integrity...", flush=True)
            
            elif status == 'writing manifest':
                print(" Writing manifest...", flush=True)
            
            elif status == 'removing any unused layers':
                print("🧹 Cleaning up unused layers...", flush=True)
            
            elif status == 'success':
                print("\n Download complete!", flush=True)
                logger.info(f" [SUCCESS] Model '{model_name}' downloaded successfully!")
                return True
        
        # Fallback success if loop completes
        print()
        logger.info(f" [END] Model '{model_name}' pull completed.")
        return True
        
    except Exception as pull_error:
        print()  
        logger.error(f" [ERROR] Failed to pull model '{model_name}': {pull_error}")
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
        logger.info(f" [TEST] Testing Ollama connection to {OLLAMA_ENDPOINT}...")
        
        client = get_ollama_client()
        models = client.list().get("models", [])
        
        if models:
            model_names = [model.get('name', 'unknown') for model in models]
            message = f"Connected to Ollama at {OLLAMA_ENDPOINT} with {len(models)} models: {', '.join(model_names[:3])}"
            if len(models) > 3:
                message += f" (and {len(models) - 3} more)"
            logger.info(f" [TEST] {message}")
            return True, message
        else:
            message = f"Connected to Ollama at {OLLAMA_ENDPOINT} but no models available"
            logger.warning(f"[TEST] {message}")
            check_ollama_and_models()
            return True, message
            
    except Exception as e:
        message = f"Failed to connect to Ollama at {OLLAMA_ENDPOINT}: {str(e)}"
        logger.error(f" [TEST] {message}")
        return False, message