from __future__ import annotations

from dataclasses import replace
import os
import sys
import threading
from typing import Any, Callable, Dict, List, Optional, TypeVar

from runner.models import HardwareConfig

T = TypeVar("T")


class HardwareManager:
    def __init__(self) -> None:
        self._config: Optional[HardwareConfig] = None
        self._cache: Dict[str, Any] = {}
        self._lock = threading.RLock()

    def _detect_cpu_cores(self) -> int:
        return max(1, os.cpu_count() or 1)

    def _detect_ram_gb(self) -> float:
        try:
            page_size = os.sysconf("SC_PAGE_SIZE")
            page_count = os.sysconf("SC_PHYS_PAGES")
            return round((page_size * page_count) / (1024 ** 3), 2)
        except (AttributeError, OSError, ValueError):
            return 0.0

    def _environment_override(self) -> Optional[HardwareConfig]:
        device = os.getenv("YAKHACK_DEVICE")
        accelerator_kind = os.getenv("YAKHACK_ACCELERATOR_KIND")
        accelerator_backend = os.getenv("YAKHACK_ACCELERATOR_BACKEND")
        accelerator_name = os.getenv("YAKHACK_ACCELERATOR_NAME")

        if not any((device, accelerator_kind, accelerator_backend, accelerator_name)):
            return None

        selected_device = (device or "cpu").strip().lower()
        selected_kind = (accelerator_kind or selected_device).strip().lower()
        selected_backend = (accelerator_backend or selected_device).strip().lower()
        selected_name = (accelerator_name or selected_kind.upper()).strip()

        batch_size_text = os.getenv("YAKHACK_BATCH_SIZE")
        gpu_memory_text = os.getenv("YAKHACK_GPU_MEMORY_GB")

        try:
            batch_size = int(batch_size_text) if batch_size_text else (16 if selected_device == "cuda" else 4)
        except ValueError:
            batch_size = 4

        compute_type = os.getenv("YAKHACK_COMPUTE_TYPE", "float16" if selected_device == "cuda" else "float32").strip()

        try:
            gpu_memory_gb = float(gpu_memory_text) if gpu_memory_text else None
        except ValueError:
            gpu_memory_gb = None

        return HardwareConfig(
            device=selected_device,
            batch_size=batch_size,
            compute_type=compute_type,
            gpu_memory_gb=gpu_memory_gb,
            accelerator_kind=selected_kind,
            accelerator_backend=selected_backend,
            accelerator_name=selected_name,
            cpu_cores=self._detect_cpu_cores(),
            ram_gb=self._detect_ram_gb(),
        )

    def _detect_cuda(self) -> tuple[bool, Optional[float], Optional[str], Optional[str], Optional[str]]:
        try:
            import torch

            if not torch.cuda.is_available():
                return False, None, None, None, None

            index = torch.cuda.current_device()
            props = torch.cuda.get_device_properties(index)
            accelerator_name = getattr(props, "name", "CUDA GPU")
            backend = "rocm" if getattr(torch.version, "hip", None) else "cuda"
            kind = "amd" if backend == "rocm" else "nvidia"
            return True, round(props.total_memory / (1024 ** 3), 2), accelerator_name, backend, kind
        except Exception:
            return False, None, None, None, None

    def _detect_xpu(self) -> tuple[bool, Optional[str], Optional[str]]:
        try:
            import torch

            if not hasattr(torch, "xpu") or not torch.xpu.is_available():
                return False, None, None

            accelerator_name = "XPU"
            if hasattr(torch.xpu, "get_device_name"):
                accelerator_name = torch.xpu.get_device_name(torch.xpu.current_device())
            return True, accelerator_name, "xpu"
        except Exception:
            return False, None, None

    def _detect_npu(self) -> tuple[bool, Optional[str], Optional[str]]:
        device_name = os.getenv("YAKHACK_NPU_NAME")
        device_backend = os.getenv("YAKHACK_NPU_BACKEND")
        if device_name or device_backend:
            return True, device_name or "NPU", device_backend or "npu"

        for candidate in ("/dev/accel", "/sys/class/accel", "/sys/class/apex"):
            if os.path.exists(candidate):
                return True, "NPU", "npu"
        return False, None, None

    def get_config(self) -> HardwareConfig:
        with self._lock:
            if self._config is not None:
                return self._config

            override = self._environment_override()
            if override is not None:
                self._config = override
                return self._config

            has_cuda, gpu_memory_gb, accelerator_name, accelerator_backend, accelerator_kind = self._detect_cuda()
            if has_cuda:
                device = "cuda"
                compute_type = "float16"
                batch_size = 16
            else:
                has_xpu, xpu_name, xpu_backend = self._detect_xpu()
                if has_xpu:
                    device = "xpu"
                    compute_type = "float16"
                    batch_size = 8
                    accelerator_name = xpu_name or "XPU"
                    accelerator_backend = xpu_backend or "xpu"
                    accelerator_kind = "npu"
                    gpu_memory_gb = None
                else:
                    has_npu, npu_name, npu_backend = self._detect_npu()
                    if has_npu:
                        device = "npu"
                        compute_type = "float16"
                        batch_size = 8
                        accelerator_name = npu_name or "NPU"
                        accelerator_backend = npu_backend or "npu"
                        accelerator_kind = "npu"
                        gpu_memory_gb = None
                    else:
                        device = "cpu"
                        compute_type = "float32"
                        batch_size = 4
                        accelerator_name = "CPU"
                        accelerator_backend = "cpu"
                        accelerator_kind = "cpu"

            self._config = HardwareConfig(
                device=device,
                batch_size=batch_size,
                compute_type=compute_type,
                gpu_memory_gb=gpu_memory_gb,
                accelerator_kind=accelerator_kind or device,
                accelerator_backend=accelerator_backend or device,
                accelerator_name=accelerator_name or device.upper(),
                cpu_cores=self._detect_cpu_cores(),
                ram_gb=self._detect_ram_gb(),
            )
            return self._config

    def override(self, **changes: Any) -> HardwareConfig:
        with self._lock:
            self._config = replace(self.get_config(), **changes)
            return self._config

    def get_or_load(self, key: str, loader: Callable[[], T]) -> T:
        with self._lock:
            if key not in self._cache:
                self._cache[key] = loader()
            return self._cache[key]

    def release(self, *prefixes: str, keep: str = "") -> List[str]:
        """
        Drop cached models whose key starts with one of the prefixes (except `keep`), so
        their memory can be returned. Speech engines cache several GB each; keeping
        Whisper, its alignment model and Parakeet all at once got the process killed
        on a 30 GB machine (#59). ASR_KEEP_MODELS=on keeps everything (faster switching
        where memory is plentiful).
        """
        if (os.getenv("ASR_KEEP_MODELS") or "").strip().lower() in ("1", "on", "true", "yes"):
            return []
        with self._lock:
            gone = [k for k in self._cache if k != keep and any(k.startswith(p) for p in prefixes)]
            for key in gone:
                del self._cache[key]
        if gone:
            import gc

            gc.collect()
            torch = sys.modules.get("torch")
            if torch is not None and getattr(torch, "cuda", None) is not None and torch.cuda.is_available():
                torch.cuda.empty_cache()
        return gone

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()


hardware_manager = HardwareManager()
