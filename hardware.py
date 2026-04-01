#!/usr/bin/env python3

from __future__ import annotations

import ollama

from config import OLLAMA_ENDPOINT
from runner.hardware_manager import HardwareManager, hardware_manager
from runner.models import HardwareConfig
from logger import logger


class HardwareDetector:
    def __init__(self, manager: HardwareManager | None = None) -> None:
        self._manager = manager or hardware_manager

    def detect_all(self) -> HardwareConfig:
        config = self._manager.get_config()
        logger.info(
            "Selected hardware device=%s accelerator_kind=%s backend=%s compute_type=%s batch_size=%s gpu_memory_gb=%s",
            config.device,
            config.accelerator_kind,
            config.accelerator_backend,
            config.compute_type,
            config.batch_size,
            config.gpu_memory_gb,
        )
        return config

    def detect_hardware(self) -> HardwareConfig:
        return self._manager.get_config()


def get_ollama_client() -> ollama.Client:
    return hardware_manager.get_or_load(
        f"ollama:{OLLAMA_ENDPOINT}",
        lambda: ollama.Client(host=OLLAMA_ENDPOINT),
    )


def test_ollama_connection() -> tuple[bool, str]:
    try:
        client = get_ollama_client()
        response = client.list()
        model_count = len(response.get("models", [])) if isinstance(response, dict) else 0
        return True, f"Ollama connection successful ({model_count} models available)"
    except Exception as exc:
        return False, str(exc)


__all__ = ["HardwareConfig", "HardwareDetector", "get_ollama_client", "test_ollama_connection"]
