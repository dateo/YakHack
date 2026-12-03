---
type: Howto
title: "How do I install and run YakHack?"
description: "Prerequisites, the Python install, generated secrets, the Docker Compose stack, processing episodes, podcast entries and a local development setup."
tags: [howto, install, deploy, docker, getting-started]
status: stable
timestamp: "2026-12-03T12:00:00Z"
generated: {by: docs-agent/1, at: "2026-12-03T12:00:00Z"}
sources:
  - requirements.txt
  - .env.example
  - docker/docker-compose.yml
  - docker/generate-config.sh
  - docker/Dockerfile.cpu
  - docker/Dockerfile.gpu
  - main.py
  - api_server.py
  - metadata.py
---

# How do I install and run YakHack?

Install the Python dependencies, generate the secrets with `docker/generate-config.sh`, start
OpenSearch, SeaweedFS and Ollama with Docker Compose, then start the API server and let it scan
SeaweedFS for episodes. This page was moved out of the README; the [architecture](architecture.md)
explains the parts, the [API reference](api.md) the requests.

# What do I need?

Before using YakHack, ensure you have:

- NVIDIA GPU with CUDA support (recommended) or CPU
- [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads) installed (for GPU acceleration)
- [Ollama](https://ollama.com) installed and running
- [OpenSearch](https://opensearch.org) cluster running
- [SeaweedFS](https://github.com/seaweedfs/seaweedfs) cluster for file storage
- Hugging Face account with access to [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1)

# How do I install it?

1. Clone the repository:

   ```bash
   git clone https://github.com/dateo/YakHack.git
   cd YakHack
   ```

2. Install Python dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Set up environment variables:

   ```bash
   cp .env.example .env
   ```

   Then edit .env with your Hugging Face token, OpenSearch configuration, and other settings.

4. Install the NVIDIA Container Toolkit (GPU only)

   ```bash
   curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg \
   && curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
     sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
     sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
   ```

   ```bash
   sudo apt-get update
   ```

   ```bash
   export NVIDIA_CONTAINER_TOOLKIT_VERSION=1.17.8-1
     sudo apt-get install -y \
         nvidia-container-toolkit=${NVIDIA_CONTAINER_TOOLKIT_VERSION} \
         nvidia-container-toolkit-base=${NVIDIA_CONTAINER_TOOLKIT_VERSION} \
         libnvidia-container-tools=${NVIDIA_CONTAINER_TOOLKIT_VERSION} \
         libnvidia-container1=${NVIDIA_CONTAINER_TOOLKIT_VERSION}
   ```

   ```bash
   sudo nvidia-ctk runtime configure --runtime=docker
   sudo systemctl restart docker
   ```

5. Generate the SeaweedFS and OpenSearch secrets

   ```bash
   cd docker
   ./generate-config.sh
   ```

   The script writes random credentials to `docker/.env` and creates
   `docker/seaweed/seaweedfs-config/s3.json` and `security.toml` from them.
   These files hold secrets: they are ignored by Git and must never be committed.

6. Run Docker Compose

   ```bash
   # Run GPU version (if NVIDIA drivers available)
   docker-compose --profile gpu up --build

   # Run CPU version (fallback)
   docker-compose --profile cpu up --build
   ```

7. Start OpenSearch and SeaweedFS (if running locally):
   ```bash
   docker-compose up opensearch opensearch-dashboards seaweedfs
   ```

## How do I build the YakHack image by hand?

```bash
docker build --no-cache -t yakhack-runner -f docker/Dockerfile.gpu .
docker compose --profile cpu up -d
```

# How do I process episodes?

YakHack reads the audio from SeaweedFS, bucket `yakhack`, one folder per podcast (for example
`Emily_Interview/interview-14-07-2025.mp3`).

## With the API server

1. Start the API server: `python api_server.py --host 0.0.0.0 --port 8000`.
2. Upload the MP3 files into the bucket, in the podcast's folder.
3. Start a scan for new episodes: `curl -X POST http://localhost:8000/scan`, or only one podcast
   with `POST /scan/podcast/{podcast_name}`. `GET /status` and `GET /logs/stream` show the progress.

The [API reference](api.md) lists all requests.

## With the command line

`python main.py` checks OpenSearch, SeaweedFS and Ollama, then processes every MP3 file in the
bucket `yakhack` (`process_all_mp3s_from_seaweed_recursive`) and counts the ones it skips.

## With the web interface

Older versions of this guide used a web interface on `http://localhost:3000` to create podcasts
and upload episodes by drag and drop. Its code is not in this repository; see
[Web interface](web-interface.md).

# How do I describe a podcast?

A podcast entry names the podcast, its language, its banner and its default speakers with a
voice sample each; YakHack uses the samples to put names on the speakers it separates. The
pipeline reads the entries from the OpenSearch index `yakhack-podcasts` (`load_podcasts` in
`metadata.py`) and creates a fallback entry when none matches. Older versions kept them in
`podcast/podcast.json`; an entry has these fields (the podcast is fictional):

## Example

```json
[
  {
    "podcast_name": "BRANDT & WEBER",
    "description": "Fiktives Beispiel: Lena Brandt, Journalistin, und Tom Weber, Philosoph, sprechen über gesellschaftliche und politische Themen der Woche.",
    "language": "de",
    "banner": "https://example.com/banner.jpg",
    "default_speakers": [
      {
        "name": "Lena Brandt",
        "description": "Lena Brandt ist Journalistin und Moderatorin (fiktives Beispiel).",
        "avatar": "https://example.com/lena-brandt.jpg",
        "voice_sample_segment": {
          "file": "episode-001.wav",
          "start": 23,
          "end": 43
        }
      },
      {
        "name": "Tom Weber",
        "description": "Tom Weber ist Philosoph und Autor (fiktives Beispiel).",
        "avatar": "https://example.com/tom-weber.jpg",
        "voice_sample_segment": {
          "file": "episode-001.wav",
          "start": 44,
          "end": 74
        }
      }
    ]
  }
]
```

# How do I set up a local development stack?

For local development, you need to set up the OpenSearch stack:

## SeaweedFS Setup

1. Install and start SeaweedFS:

   ```bash
   # Download SeaweedFS
   wget https://github.com/seaweedfs/seaweedfs/releases/download/3.xx/linux_amd64.tar.gz
   tar -xzf linux_amd64.tar.gz

   # Start master server
   ./weed master

   # Start volume server (in another terminal)
   ./weed volume -dir="./data" -max=100

   # Start filer (in another terminal)
   ./weed filer
   ```

## OpenSearch Setup

1. Pull and setup OpenSearch Dashboards:

   ```bash
   git clone https://github.com/opensearch-project/OpenSearch-Dashboards.git
   cd OpenSearch-Dashboards
   git checkout 2.19.2
   ```

2. Install Security Dashboard Plugin:

   ```bash
   git clone https://github.com/opensearch-project/security-dashboards-plugin.git
   cd security-dashboards-plugin
   git checkout 2.19.2.0
   ```

3. Start the development stack:
   ```bash
   docker-compose up -d
   ```

# Citations

1. `requirements.txt`: the pinned Python dependencies.
2. `docker/generate-config.sh`: writes `docker/.env`, `s3.json` and `security.toml`.
3. `docker/docker-compose.yml`: the services and the `cpu` and `gpu` profiles.
4. `main.py`: the `__main__` block and `process_all_mp3s_from_seaweed_recursive`.
5. `api_server.py`: `--host`, `--port`, the `/scan` routes.
6. `metadata.py`: `load_podcasts`, `find_podcast_entry`.
