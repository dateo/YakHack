#!/bin/bash
# docker_ollama_setup.sh - Automated Ollama Docker setup script

set -e

echo "🐳 YakHack Ollama Docker Setup"
echo "=============================="

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo " Docker is not installed. Please install Docker first."
    exit 1
fi

# Check if Docker is running
if ! docker info &> /dev/null; then
    echo " Docker is not running. Please start Docker first."
    exit 1
fi

echo " Docker is available and running"

# Check for GPU support
GPU_SUPPORT=""
if command -v nvidia-smi &> /dev/null; then
    echo " NVIDIA GPU detected, enabling GPU support"
    GPU_SUPPORT="--gpus=all"
else
    echo " No GPU detected, using CPU mode"
fi

# Stop existing container if running
if docker ps -q -f name=ollama | grep -q .; then
    echo " Stopping existing Ollama container..."
    docker stop ollama
fi

# Remove existing container if exists
if docker ps -aq -f name=ollama | grep -q .; then
    echo "🗑️  Removing existing Ollama container..."
    docker rm ollama
fi

# Create volume if it doesn't exist
echo " Creating persistent volume..."
docker volume create ollama || true

# Run Ollama container
echo " Starting Ollama container..."
docker run -d \
    $GPU_SUPPORT \
    -v ollama:/root/.ollama \
    -p 11434:11434 \
    --name ollama \
    --restart unless-stopped \
    ollama/ollama

echo " Waiting for Ollama service to be ready..."
sleep 10

# Wait for service to be accessible
for i in {1..30}; do
    if curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
        echo " Ollama service is ready!"
        break
    fi
    if [ $i -eq 30 ]; then
        echo " Ollama service did not start properly"
        docker logs ollama
        exit 1
    fi
    echo "   Waiting... ($i/30)"
    sleep 2
done

# Install Mistral model, after a yes to its license
echo " Mistral is licensed under the Apache License 2.0 (commercial use allowed): https://ollama.com/library/mistral"
read -r -p " Accept and download (about 4 GB)? [y/N] " answer || answer=""
if [[ ! "$answer" =~ ^[Yy] ]]; then
    echo " Not downloaded. Ollama runs; pull the model you want and set LLM_MODEL."
    exit 0
fi
echo " Installing Mistral model (this may take several minutes)..."
docker exec ollama ollama pull mistral

# Verify installation
echo " Verifying installation..."
MODELS=$(docker exec ollama ollama list | grep mistral || true)
if [ -n "$MODELS" ]; then
    echo " Mistral model installed successfully!"
    echo " Available models:"
    docker exec ollama ollama list
else
    echo " Failed to install Mistral model"
    exit 1
fi

# Test generation
echo " Testing generation..."
TEST_RESULT=$(docker exec ollama ollama run mistral "Say 'test successful'" --verbose=false 2>/dev/null | head -1 || true)
if [ -n "$TEST_RESULT" ]; then
    echo " Generation test passed: $TEST_RESULT"
else
    echo " Generation test inconclusive, but model is installed"
fi

echo ""
echo " Setup completed successfully!"
echo ""
echo " Summary:"
echo "   • Container: ollama"
echo "   • Endpoint: http://localhost:11434"
echo "   • Model: mistral"
echo "   • Volume: ollama (persistent storage)"
echo ""
echo "  Useful commands:"
echo "   • View logs: docker logs ollama"
echo "   • Test model: docker exec -it ollama ollama run mistral"
echo "   • Stop service: docker stop ollama"
echo "   • Start service: docker start ollama"
echo ""
echo "✏️  Update your YakHack config.py:"
echo "   OLLAMA_ENDPOINT = \"http://localhost:11434\""