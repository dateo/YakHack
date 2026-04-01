#!/usr/bin/env python3
"""
Ollama Setup Script for YakHack
===============================

This script helps set up Ollama with the required models for YakHack processing.
"""

import time
import sys
from config import OLLAMA_ENDPOINT
from hardware import get_ollama_client, test_ollama_connection
from logger import logger

REQUIRED_MODELS = [
    {
        "name": "mistral",
        "description": "Main model for podcast summarization and categorization",
    },
]

def wait_for_ollama(max_retries=30, retry_delay=5):
    """Wait for Ollama service to become available."""
    logger.info(f" Waiting for Ollama service at {OLLAMA_ENDPOINT}...")
    
    for attempt in range(max_retries):
        try:
            success, message = test_ollama_connection()
            if success:
                logger.info(f" Ollama is ready: {message}")
                return True
            else:
                logger.info(f" Attempt {attempt + 1}/{max_retries}: {message}")
                
        except Exception as e:
            logger.info(f" Attempt {attempt + 1}/{max_retries}: Connection failed - {e}")
        
        if attempt < max_retries - 1:
            logger.info(f"   Retrying in {retry_delay} seconds...")
            time.sleep(retry_delay)
    
    logger.error(f" Failed to connect to Ollama after {max_retries} attempts")
    return False

def pull_model(model_name, description=""):
    """Pull a model from Ollama registry."""
    try:
        logger.info(f" Pulling model: {model_name}")
        if description:
            logger.info(f"   Description: {description}")
        
        client = get_ollama_client()
        
        logger.info(f"   Starting download...")
        response = client.pull(model_name)
        
        logger.info(f" Successfully pulled model: {model_name}")
        return True
        
    except Exception as e:
        logger.error(f" Failed to pull model {model_name}: {e}")
        return False

def list_available_models():
    """List currently available models."""
    try:
        client = get_ollama_client()
        models_response = client.list()
        models = models_response.get("models", [])
        
        if models:
            logger.info(f" Available models ({len(models)}):")
            for model in models:
                name = model.get("name", "unknown")
                size = model.get("size", 0)
                size_gb = size / (1024**3) if size > 0 else 0
                modified = model.get("modified_at", "unknown")
                logger.info(f"   • {name} ({size_gb:.1f} GB) - Modified: {modified}")
        else:
            logger.info(" No models currently available")
            
        return models
        
    except Exception as e:
        logger.error(f" Failed to list models: {e}")
        return []


def get_installed_model_names() -> set[str]:
    models = list_available_models()
    installed = set()
    for model in models:
        name = str(model.get("name", "")).strip()
        if not name:
            continue
        installed.add(name)
        base_name = name.split(":")[0].strip()
        if base_name:
            installed.add(base_name)
    return installed

def setup_required_models():
    """Set up the models required for YakHack."""
    required_models = REQUIRED_MODELS
    
    logger.info(f" Setting up {len(required_models)} required models for YakHack...")
    
    success_count = 0
    for model_info in required_models:
        model_name = model_info["name"]
        description = model_info.get("description", "")
        
        if pull_model(model_name, description):
            success_count += 1
    
    logger.info(f"\n Setup Summary:")
    logger.info(f"    Successfully pulled: {success_count}/{len(required_models)} models")
    
    if success_count == len(required_models):
        logger.info(" All required models are ready!")
        return True
    else:
        logger.warning(" Some models failed to download. YakHack may not work properly.")
        return False


def ensure_required_models(required_models=None):
    """Ensure required Ollama models exist locally, pulling missing ones."""
    required_models = required_models or REQUIRED_MODELS
    installed = get_installed_model_names()

    missing = [
        model_info for model_info in required_models
        if model_info["name"] not in installed and model_info["name"].split(":")[0] not in installed
    ]

    if not missing:
        logger.info(" All required Ollama models are already installed")
        return True

    logger.info(f" Missing Ollama models detected: {[model['name'] for model in missing]}")
    success = True
    for model_info in missing:
        pulled = pull_model(model_info["name"], model_info.get("description", ""))
        success = success and pulled
    return success


def ensure_ollama_ready(max_retries=30, retry_delay=5, required_models=None):
    """Wait for Ollama and ensure all required models are installed."""
    if not wait_for_ollama(max_retries=max_retries, retry_delay=retry_delay):
        return False

    return ensure_required_models(required_models=required_models)

def verify_installation():
    """Verify that the installation is working correctly."""
    logger.info(" Verifying Ollama installation...")
    
    try:
        client = get_ollama_client()
        
        logger.info(" Testing model generation...")
        response = client.generate(
            model="mistral",
            prompt="Say 'Hello from YakHack!' in exactly those words.",
            options={"num_predict": 10}
        )
        
        generated_text = response.get("response", "").strip()
        logger.info(f"   Generated: '{generated_text}'")
        
        if "YakHack" in generated_text:
            logger.info(" Model generation test passed!")
            return True
        else:
            logger.warning(" Model generation test partially successful but unexpected output")
            return True
            
    except Exception as e:
        logger.error(f" Model generation test failed: {e}")
        return False

def ollama_setup():
    """Main setup routine."""
    logger.info(" YakHack Ollama Setup")
    logger.info("=" * 40)
    logger.info(f"📍 Target endpoint: {OLLAMA_ENDPOINT}")
    
    if not wait_for_ollama():
        logger.error(" Setup failed: Cannot connect to Ollama")
        sys.exit(1)
    
    logger.info("\n Current models:")
    list_available_models()
    
    logger.info(f"\n Installing required models...")
    if setup_required_models():
        logger.info("\n Setup completed successfully!")
    else:
        logger.warning("\n Setup completed with some failures")
    
    logger.info(f"\n Verifying installation...")
    if verify_installation():
        logger.info(" Verification passed!")
        logger.info("\n YakHack is ready to use with Ollama!")
    else:
        logger.error(" Verification failed!")
        sys.exit(1)
    
    logger.info("\n Final model list:")
    list_available_models()
