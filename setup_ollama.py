"""
The Ollama models YakHack's settings name: wait for Ollama and say which are missing.

Nothing is pulled at startup. scripts/models.py and the setup wizard show a model's
license first and then pull it (pull_model).
"""

import os
import time
from typing import Dict, List, Optional, Set

from config import LLM_BASE_URL, LLM_MODEL, LLM_USES_OLLAMA, OLLAMA_ENDPOINT
from hardware import get_ollama_client, test_ollama_connection
from logger import logger


def required_models() -> List[Dict[str, str]]:
    """The language model and the judge, where this Ollama serves them."""
    from runner.statements import judge_model, support_enabled

    models = {}
    if LLM_USES_OLLAMA:
        models[LLM_MODEL] = "summaries, topics and chat answers"
    judge_url = (os.getenv("SUPPORT_CHECK_URL") or LLM_BASE_URL).rstrip("/")
    if support_enabled() and judge_url.startswith(OLLAMA_ENDPOINT.rstrip("/")):
        models.setdefault(judge_model(), "checks statements against their passages")
    return [{"name": name, "description": description} for name, description in models.items()]


def installed_names() -> Optional[Set[str]]:
    """The models Ollama has, or None when it does not answer."""
    try:
        models = get_ollama_client().list().get("models", [])
    except Exception as exc:
        logger.warning(f" Ollama's models could not be listed: {exc}")
        return None
    # the client calls it "model"; older versions "name"
    return {str(m.get("model") or m.get("name") or "").strip() for m in models} - {""}


def is_installed(name: str, names: Set[str]) -> bool:
    return (name if ":" in name else f"{name}:latest") in names


def missing_models() -> List[str]:
    names = installed_names() or set()
    return [m["name"] for m in required_models() if not is_installed(m["name"], names)]


def wait_for_ollama(max_retries: int = 30, retry_delay: float = 5) -> bool:
    """Wait for Ollama service to become available."""
    for attempt in range(max_retries):
        success, message = test_ollama_connection()
        if success:
            logger.info(f" Ollama is ready: {message}")
            return True
        logger.info(f" Attempt {attempt + 1}/{max_retries}: {message}")
        if attempt < max_retries - 1:
            time.sleep(retry_delay)
    logger.error(f" Failed to connect to Ollama after {max_retries} attempts")
    return False


def ensure_ollama_ready(max_retries: int = 30, retry_delay: float = 5) -> bool:
    """Wait for Ollama; True when it answers and has every model the settings name."""
    if not wait_for_ollama(max_retries=max_retries, retry_delay=retry_delay):
        return False
    missing = missing_models()
    for name in missing:
        logger.error(f" Ollama does not have {name}. YakHack downloads no models by itself: "
                     f"python scripts/models.py download ollama:{name}")
    return not missing


def pull_model(name: str) -> bool:
    """Pull a model into Ollama. Only for callers that showed its license and got a yes."""
    print(f"  Ollama downloads {name} …")
    try:
        get_ollama_client().pull(name)
        return True
    except Exception as exc:
        print(f"  Ollama could not download {name}: {exc}")
        return False
