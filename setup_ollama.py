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

def wait_for_ollama(max_retries=30, retry_delay=5):
    """Wait for Ollama service to become available."""
    print(f"🕐 Waiting for Ollama service at {OLLAMA_ENDPOINT}...")
    
    for attempt in range(max_retries):
        try:
            success, message = test_ollama_connection()
            if success:
                print(f"✅ Ollama is ready: {message}")
                return True
            else:
                print(f"⏳ Attempt {attempt + 1}/{max_retries}: {message}")
                
        except Exception as e:
            print(f"⏳ Attempt {attempt + 1}/{max_retries}: Connection failed - {e}")
        
        if attempt < max_retries - 1:
            print(f"   Retrying in {retry_delay} seconds...")
            time.sleep(retry_delay)
    
    print(f"❌ Failed to connect to Ollama after {max_retries} attempts")
    return False

def pull_model(model_name, description=""):
    """Pull a model from Ollama registry."""
    try:
        print(f"📥 Pulling model: {model_name}")
        if description:
            print(f"   Description: {description}")
        
        client = get_ollama_client()
        
        print(f"   Starting download...")
        response = client.pull(model_name)
        
        print(f"✅ Successfully pulled model: {model_name}")
        return True
        
    except Exception as e:
        print(f"❌ Failed to pull model {model_name}: {e}")
        return False

def list_available_models():
    """List currently available models."""
    try:
        client = get_ollama_client()
        models_response = client.list()
        models = models_response.get("models", [])
        
        if models:
            print(f"📋 Available models ({len(models)}):")
            for model in models:
                name = model.get("name", "unknown")
                size = model.get("size", 0)
                size_gb = size / (1024**3) if size > 0 else 0
                modified = model.get("modified_at", "unknown")
                print(f"   • {name} ({size_gb:.1f} GB) - Modified: {modified}")
        else:
            print("📋 No models currently available")
            
        return models
        
    except Exception as e:
        print(f"❌ Failed to list models: {e}")
        return []

def setup_required_models():
    """Set up the models required for YakHack."""
    required_models = [
        {
            "name": "mistral",
            "description": "Main model for podcast summarization and categorization"
        },
    ]
    
    print(f"🚀 Setting up {len(required_models)} required models for YakHack...")
    
    success_count = 0
    for model_info in required_models:
        model_name = model_info["name"]
        description = model_info.get("description", "")
        
        if pull_model(model_name, description):
            success_count += 1
    
    print(f"\n📊 Setup Summary:")
    print(f"   ✅ Successfully pulled: {success_count}/{len(required_models)} models")
    
    if success_count == len(required_models):
        print("🎉 All required models are ready!")
        return True
    else:
        print("⚠️ Some models failed to download. YakHack may not work properly.")
        return False

def verify_installation():
    """Verify that the installation is working correctly."""
    print("🔍 Verifying Ollama installation...")
    
    try:
        client = get_ollama_client()
        
        print("🧪 Testing model generation...")
        response = client.generate(
            model="mistral",
            prompt="Say 'Hello from YakHack!' in exactly those words.",
            options={"num_predict": 10}
        )
        
        generated_text = response.get("response", "").strip()
        print(f"   Generated: '{generated_text}'")
        
        if "YakHack" in generated_text:
            print("✅ Model generation test passed!")
            return True
        else:
            print("⚠️ Model generation test partially successful but unexpected output")
            return True
            
    except Exception as e:
        print(f"❌ Model generation test failed: {e}")
        return False

def ollama_setup():
    """Main setup routine."""
    print("🔧 YakHack Ollama Setup")
    print("=" * 40)
    print(f"📍 Target endpoint: {OLLAMA_ENDPOINT}")
    
    if not wait_for_ollama():
        print("❌ Setup failed: Cannot connect to Ollama")
        sys.exit(1)
    
    print("\n📋 Current models:")
    list_available_models()
    
    print(f"\n🚀 Installing required models...")
    if setup_required_models():
        print("\n🎉 Setup completed successfully!")
    else:
        print("\n⚠️ Setup completed with some failures")
    
    print(f"\n🔍 Verifying installation...")
    if verify_installation():
        print("✅ Verification passed!")
        print("\n🎯 YakHack is ready to use with Ollama!")
    else:
        print("❌ Verification failed!")
        sys.exit(1)
    
    print("\n📋 Final model list:")
    list_available_models()

if __name__ == "__main__":
    ollama_setup()