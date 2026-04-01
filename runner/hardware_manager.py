from __future__ import annotations

from dataclasses import replace
import os
import threading
from typing import Any, Callable, Dict, Optional, TypeVar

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

    def _detect_cuda(self) -> tuple[bool, Optional[float]]:
        try:
            import torch

            if not torch.cuda.is_available():
                return False, None

            index = torch.cuda.current_device()
            props = torch.cuda.get_device_properties(index)
            return True, round(props.total_memory / (1024 ** 3), 2)
        except Exception:
            return False, None

    def get_config(self) -> HardwareConfig:
        with self._lock:
            if self._config is not None:
                return self._config

            has_cuda, gpu_memory_gb = self._detect_cuda()
            device = "cuda" if has_cuda else "cpu"
            compute_type = "float16" if has_cuda else "float32"
            batch_size = 16 if has_cuda else 4

            self._config = HardwareConfig(
                device=device,
                batch_size=batch_size,
                compute_type=compute_type,
                gpu_memory_gb=gpu_memory_gb,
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

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()


hardware_manager = HardwareManager()
