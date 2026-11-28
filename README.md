# YakHack

## Documentation

Project documentation is organized under:

- `docs/technical` for architecture and implementation details
- `docs/user` for end-user guidance

Start with:

- `docs/technical/README.md`
- `docs/user/README.md`

<div align="center">
  <a href="https://github.com/noahzmr/YakHack">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo/yakhack-horizontal-by-dateo-dark.svg">
      <img src="docs/brand/logo/yakhack-horizontal-by-dateo-light.svg" alt="YakHack by dateo" width="360">
    </picture>
  </a>
    <br />
    <a href="https://github.com/noahzmr/YakHack/issues/new" target="_blank"><strong>Report error »</strong></a>
  <p align="center">
    Hacking through podcast yapping with AI.
    <br />
    <br />
    <a href="https://github.com/m-bain/whisperX" target="_blank">
        <img src="https://img.shields.io/badge/WhisperX-FF6F00?style=flat-square&logo=openai&logoColor=white" alt="WhisperX">
    </a>
    <a href="https://ollama.com" target="_blank">
        <img src="https://img.shields.io/badge/Ollama-FFFFFF?style=flat-square&logo=ollama&logoColor=black" alt="Ollama">
    </a>
    <a href="https://huggingface.co/pyannote/speaker-diarization-3.1" target="_blank">
        <img src="https://img.shields.io/badge/Pyannote-Diarization-6BA539?style=flat-square&logo=python&logoColor=white" alt="Pyannote">
    </a>
    <a href="https://ffmpeg.org" target="_blank">
        <img src="https://img.shields.io/badge/FFmpeg-007808?style=flat-square&logo=ffmpeg&logoColor=white" alt="FFmpeg">
    </a>
    <a href="https://developer.nvidia.com/cuda-toolkit" target="_blank">
        <img src="https://img.shields.io/badge/CUDA-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="CUDA">
    </a>
    <a href="https://www.python.org" target="_blank">
        <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
    </a>
    <a href="https://huggingface.co" target="_blank">
        <img src="https://img.shields.io/badge/HuggingFace-F8D521?style=flat-square&logo=huggingface&logoColor=black" alt="HuggingFace">
    </a>
    <a href="https://opensearch.org" target="_blank">
        <img src="https://img.shields.io/badge/OpenSearch-005EB8?style=flat-square&logo=opensearch&logoColor=white" alt="OpenSearch">
    </a>
    <a href="https://opensearch.org/docs/latest/dashboards/" target="_blank">
        <img src="https://img.shields.io/badge/OpenSearch_Dashboards-005EB8?style=flat-square&logo=opensearch&logoColor=white" alt="OpenSearch Dashboards">
    </a>
    <a href="https://www.chartjs.org" target="_blank">
        <img src="https://img.shields.io/badge/Chart.js-FF6384?style=flat-square&logo=chartdotjs&logoColor=white" alt="Chart.js">
    </a>
    <a href="https://github.com/seaweedfs/seaweedfs" target="_blank">
        <img src="https://img.shields.io/badge/SeaweedFS-00C853?style=flat-square&logo=files&logoColor=white" alt="SeaweedFS">
    </a>
  </p>
</div>

---

- [YakHack](#yakhack)
  - [YakHack: Cut Through the Podcast Noise with AI](#yakhack-cut-through-the-podcast-noise-with-ai)
    - [Why It Matters](#why-it-matters)
    - [🤔 What does YakHack mean?](#-what-does-yakhack-mean)
  - [Features](#features)
  - [Web Interface](#web-interface)
    - [1. Podcast Overview](#1-podcast-overview)
    - [2. Episode Management](#2-episode-management)
    - [3. Episode Detail View](#3-episode-detail-view)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Usage](#usage)
    - [Option 1: Manual File Upload (Recommended)](#option-1-manual-file-upload-recommended)
    - [Option 2: Directory Processing (Legacy)](#option-2-directory-processing-legacy)
    - [Code Workflow (Updated)](#code-workflow-updated)
  - [Web Interface](#web-interface-1)
    - [Interface Features:](#interface-features)
    - [1. Podcast Overview](#1-podcast-overview-1)
    - [2. Episode Management](#2-episode-management-1)
    - [3. Episode Detail View](#3-episode-detail-view-1)
    - [4. Darkmode](#4-darkmode)
    - [5. Translation](#5-translation)
  - [YakHack API Server](#yakhack-api-server)
    - [Overview](#overview)
    - [Quick Start](#quick-start)
      - [Start the Server](#start-the-server)
      - [Check Health](#check-health)
      - [View API Documentation](#view-api-documentation)
    - [Health Check Endpoints](#health-check-endpoints)
      - [Overall System Health](#overall-system-health)
      - [Component-Specific Health Checks](#component-specific-health-checks)
        - [OpenSearch Status](#opensearch-status)
        - [Ollama Status](#ollama-status)
        - [SeaweedFS Status](#seaweedfs-status)
    - [Hardware Information](#hardware-information)
    - [File Processing Endpoints](#file-processing-endpoints)
      - [Process Single File](#process-single-file)
      - [Force Process Single File](#force-process-single-file)
      - [Process All Files](#process-all-files)
    - [Scanning Endpoints](#scanning-endpoints)
      - [Scan for New Episodes](#scan-for-new-episodes)
      - [Force Scan All Episodes](#force-scan-all-episodes)
      - [Preview Scan Results](#preview-scan-results)
    - [Podcast-Specific Endpoints](#podcast-specific-endpoints)
      - [Scan Specific Podcast](#scan-specific-podcast)
      - [Force Scan Specific Podcast](#force-scan-specific-podcast)
    - [Preview Podcast Scan](#preview-podcast-scan)
    - [Status and Monitoring](#status-and-monitoring)
      - [Processing Status](#processing-status)
      - [Processing Logs](#processing-logs)
      - [Real-time Log Streaming](#real-time-log-streaming)
    - [Configuration](#configuration)
      - [Get Current Configuration](#get-current-configuration)
    - [Request/Response Models](#requestresponse-models)
      - [ProcessFileRequest](#processfilerequest)
      - [ProcessAllRequest](#processallrequest)
      - [HealthResponse](#healthresponse)
      - [ProcessingStatusResponse](#processingstatusresponse)
    - [Error Handling](#error-handling)
      - [Common HTTP Status Codes](#common-http-status-codes)
      - [Error Response Format](#error-response-format)
      - [Common Errors](#common-errors)
        - [File Not Found](#file-not-found)
        - [Processing Already in Progress](#processing-already-in-progress)
        - [Invalid JSON Format](#invalid-json-format)
    - [Use Cases \& Examples](#use-cases--examples)
      - [Process New Episodes Daily](#process-new-episodes-daily)
      - [Reprocess Podcast with Updated Algorithms](#reprocess-podcast-with-updated-algorithms)
      - [Check System Health Before Processing](#check-system-health-before-processing)
      - [Monitor Processing in Real-time](#monitor-processing-in-real-time)
    - [Advanced Configuration](#advanced-configuration)
      - [Server Startup Options](#server-startup-options)
      - [Environment Variables](#environment-variables)
    - [Performance Tips](#performance-tips)
      - [Optimal Processing Order](#optimal-processing-order)
      - [Batch Size Recommendations](#batch-size-recommendations)
      - [Hardware Optimization](#hardware-optimization)
    - [Troubleshooting](#troubleshooting)
      - [Common Issues](#common-issues)
        - ["Processing already in progress"](#processing-already-in-progress-1)
        - ["File not found"](#file-not-found-1)
        - ["OpenSearch connection failed"](#opensearch-connection-failed)
        - ["Ollama service unavailable"](#ollama-service-unavailable)
      - [Debug Mode](#debug-mode)
      - [Log Analysis](#log-analysis)
    - [API Rate Limits](#api-rate-limits)
    - [Support](#support)
  - [Data Storage](#data-storage)
    - [SeaweedFS - File Storage](#seaweedfs---file-storage)
    - [OpenSearch - Metadata \& Search](#opensearch---metadata--search)
  - [Manual Podcast Definition](#manual-podcast-definition)
      - [Example Configuration](#example-configuration)
  - [Local Development](#local-development)
    - [SeaweedFS Setup](#seaweedfs-setup)
    - [OpenSearch Setup](#opensearch-setup)
    - [Type Definitions](#type-definitions)
  - [Roadmap](#roadmap)
    - [v1.3.0 (SeaweedFS \& Enhanced UI) - COMPLETED](#v130-seaweedfs--enhanced-ui---completed)
    - [v1.4.0 (Guest Speaker Detection \& Advanced Analytics)](#v140-guest-speaker-detection--advanced-analytics)
    - [v1.5.0 (Cross-Podcast Citation Tracking)](#v150-cross-podcast-citation-tracking)
    - [v1.6.0 (Advanced Analytics \& ML)](#v160-advanced-analytics--ml)
  - [Acknowledgments](#acknowledgments)

##  YakHack: Cut Through the Podcast Noise with AI

Tired of scrubbing through hours of podcast rambling to find the good parts? YakHack is your AI-powered sidekick that:

-  Transcribes episodes with speaker detection
-  Summarizes key takeaways in seconds
-  Organizes insights with smart metadata
-  Stores data in OpenSearch for powerful analytics
-  Provides interactive web UI for exploration

Built for researchers, podcast producers, and curious minds, it turns audio yapping into structured knowledge—whether you're analyzing political debates, researching trends, or just saving time on your favorite shows.

### Why It Matters

Podcasts are exploding (over 5 million shows exist!), but finding specific insights is like searching for a needle in a haystack. YakHack automates the tedious work so you can:

- Study content at scale (e.g., track themes across episodes)
- Clip shareable highlights effortlessly
- Archive knowledge searchably
- Analyze trends across episodes with interactive dashboards

Powered by WhisperX, Ollama, pyannote, OpenSearch, and SeaweedFS, it's designed to handle everything from solo rants to multi-speaker roundtables with enterprise-grade storage and search capabilities.

### 🤔 What does YakHack mean?

The name YakHack is a playful mashup of:

- **"Yak"** → From yapping (endless chatter)
- **"Hack"** → Hacking through the noise with AI

It embodies our mission: cutting through podcast verbosity to deliver the signal in the noise. Think of it like a machete for audio jungles—turning hours of unstructured yapping into searchable, scannable insights.

##  Features

- **AI-Powered Transcription**: Convert podcast audio to text using WhisperX
- **Speaker Diarization**: Identify and separate different speakers in conversations
- **Smart Summarization**: Generate concise episode summaries using Mistral via Ollama
- **Metadata Extraction**: Automatically extract podcast and episode metadata
- **Hardware Optimization**: Automatically detects and optimizes for available hardware (CPU/GPU)
- **OpenSearch Integration**: Store and query processed content with vector search capabilities
- **SeaweedFS Storage**: Distributed file storage for audio files and media assets
- **Interactive Web UI**: Explore podcasts, episodes, and analytics through a modern interface
- **Audio Playback**: Stream episode audio directly from the web interface
- **File Management**: Upload, delete, and manage audio files through the dashboard
- **Theming Support**: Light and dark mode themes for optimal viewing experience
- **Internationalization**: Multi-language support with German and English localization

##  Web Interface

YakHack now includes a comprehensive web interface with three main views, featuring theming support and internationalization:

** Interface Features:**

- **Theming**: Toggle between light and dark modes
- **Languages**: German and English interface localization
- **Responsive Design**: Optimized for desktop and mobile devices
- **Podcast Management**: Create and configure new podcasts directly through the UI
- **File Management**: Upload audio files manually through drag-and-drop interface
- **Audio Playback**: Stream episodes directly in the browser with integrated player
- **File Operations**: Delete episodes and manage storage through the dashboard

### 1. Podcast Overview

- Browse all available podcasts with banners and descriptions
- Quick access to episode collections
- Upload new episodes via drag-and-drop interface

### 2. Episode Management

**Table View:**

- Free-text search across episodes
- Filter dropdowns for:
  - Topics
  - Genres
  - Public Figures

**Analytics Charts:**

- Genre Distribution
- Topic Popularity over time
- Public Figure Mentions
- Speaker Word Contributions
- Average Sentence Duration
- Speaking Rate (Words Per Minute)
- Word Counts per Episode
- Content Frequency Analysis

### 3. Episode Detail View

Three comprehensive tabs:

**Summary Tab:**

- Episode title and metadata
- Publication date
- Genre classification
- Artists/speakers
- Duration information

**Transcription Tab:**

- Speaker avatars with timestamps
- Interactive transcript with audio playback
- Stream audio directly from SeaweedFS storage
- Speaker-assigned dialogue with seek functionality

**Charts Tab:**

- Top Words analysis
- Average Duration metrics
- Word frequency visualizations

##  Prerequisites

Before using YakHack, ensure you have:

- NVIDIA GPU with CUDA support (recommended) or CPU
- [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads) installed (for GPU acceleration)
- [Ollama](https://ollama.com) installed and running
- [OpenSearch](https://opensearch.org) cluster running
- [SeaweedFS](https://github.com/seaweedfs/seaweedfs) cluster for file storage
- Hugging Face account with access to [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1)

##  Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/noahzmr/YakHack.git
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

4. Install prerequierments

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

5. Run DOckercompsoe

```bash
# Run GPU version (if NVIDIA drivers available)
docker-compose --profile gpu up --build

# Run CPU version (fallback)
docker-compose --profile cpu up --build
```

6. Start OpenSearch and SeaweedFS (if running locally):
   ```bash
   docker-compose up opensearch opensearch-dashboards seaweedfs
   ```

##  Usage

### Option 1: Manual File Upload (Recommended)

1. Access the web interface at `http://localhost:3000`
2. Navigate to your desired podcast or create a new one
3. Use the drag-and-drop interface to upload MP3 files
4. Files are automatically processed and stored in SeaweedFS
5. View results immediately in the dashboard

### Option 2: Directory Processing (Legacy)

1. Place your podcast MP3 files in the `input/` directory
2. Run the processing script:

   ```bash
   python main.py
   ```

3. Access the web interface at `http://localhost:3000` to explore your processed content
4. Data is automatically indexed in OpenSearch and files stored in SeaweedFS

### Code Workflow (Updated)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#FFD1DC', 'edgeLabelBackground':'#FFF'}}}%%
flowchart TD
    A([Start]) --> B[Load MP3 File]
    B --> C[Check Ollama Status]
    C -->|Ollama Running| D[Create Output Directories]
    C -->|Ollama Not Running| E[Exit with Error]
    D --> F[Convert Audoi to WAV]
    F --> G[Detect Hardware]
    G --> H{Speaker Diarization?}

    H -->|Yes| I[Transcribe with WhisperX]
    I --> J[Run Pyannote Diarization]
    J --> K[Assign Speakers to Segments]

    H -->|No| L[Fast Transcribe\nNo Speaker ID]

    K & L --> M[Extract Metadata\nID3 + Podcast.json]
    M --> N[Find Podcast Entry]
    N --> O[Generate Summary with Ollama]
    O --> P[Build Final JSON Structure]
    P --> Q[Store Audio in SeaweedFS]
    Q --> R[Index Metadata to OpenSearch]
    R --> S([End])

    %% Sub-processes
    subgraph Transcription
        I -->|Original| I1[Load WhisperX Model]
        I1 --> I2[Transcribe Audio]
        I2 --> I3[Align Segments]
    end

    subgraph Diarization
        J --> J1[Initialize Pipeline]
        J1 --> J2[Detect Speakers]
        J2 --> J3[Map to Words]
    end

    subgraph Summarization
        O --> O1[Build Prompt]
        O1 --> O2[Query LLM]
        O2 --> O3[Format Summary]
    end

    subgraph Storage
        Q --> Q1[Upload to SeaweedFS]
        Q1 --> Q2[Connect to OpenSearch]
        Q2 --> Q3[Create Index if Missing]
        Q3 --> Q4[Store Episode Metadata]
        R --> R1[Link Audio File Reference]
    end

    style C fill:#FFA07A,stroke:#333
    style F fill:#A2D9FF,stroke:#333
    style O fill:#BA55D3,stroke:#333
    style Q fill:#90EE90,stroke:#333
    style R fill:#90EE90,stroke:#333
```

##  Web Interface

###  Interface Features:

- Theming: Toggle between light and dark modes
- Languages: German and English interface localization
- Responsive Design: Optimized for desktop and mobile devices
- Podcast Management: Create and configure new podcasts directly through the UI

YakHack now includes a comprehensive web interface with three main views:

### 1. Podcast Overview

- Browse all available podcasts with banners and descriptions
- Quick access to episode collections
  ![Overview](./_docu/images/home.png)
- Create a new Podcast Entry
  ![Create](./_docu/images/create-podcast.png)

### 2. Episode Management

**Analytics Charts:**

- Genre Distribution
- Topic Popularity over time
- Public Figure Mentions
- Speaker Word Contributions
- Average Sentence Duration
- Speaking Rate (Words Per Minute)
- Word Counts per Episode
- Content Frequency Analysis

![Charts](./_docu/images/podcast-chart.png)

**Table View:**

- Free-text search across episodes
- Filter dropdowns for:
  - Topics
  - Genres
  - Public Figures

![Table](./_docu/images/podcast-table.png)

**Delete Item:**

![Delete](./_docu/images/episode-delete.png)

### 3. Episode Detail View

Five comprehensive tabs:

**Audio Player Tab**

- Episode summary
- Duration
- Audio Player for the whole Episode

![Audio Player](./_docu/images/podcast-flyout-audio-player.png)

**Summary Tab:**

- Episode title and metadata
- Publication date
- Genre classification
- Artists/speakers
- Duration information

![Summary](./_docu/images/podcast-flyout-summary.png)

**Transcription Tab:**

- Speaker avatars with timestamps
- Interactive transcript playback
- Speaker-assigned dialogue
- Audio Player for the whole Episode
- Audio Player Jumper for the Episodes

![Transcription](./_docu/images/podcast-flyout-transcript.png)

**Charts Tab:**

- Top Words analysis
- Average Duration metrics
- Word frequency visualizations

![Chart](./_docu/images/podcast-flyout-chart.png)

**Plain Tab**

- Show the Raw Episode

![Plain](./_docu/images/podcast-flyout-plain.png)

### 4. Darkmode

![Dark](./_docu/images/theme-dark.png)

### 5. Translation

![ENG](./_docu/images/language-en.png)

## YakHack API Server

### Overview

The YakHack API Server provides a RESTful interface for AI-powered podcast transcription and analysis. It supports automatic episode processing, speaker diarization, content categorization, and intelligent summarization.

**Base URL:** `http://localhost:8000`

**Features:**

-  **Speech-to-Text**: High-accuracy transcription using WhisperX
-  **Speaker Diarization**: Automatic speaker identification and separation
- ️ **Content Analysis**: AI-powered categorization and topic extraction
-  **Summarization**: Episode and speaker-specific summaries
-  **Smart Scanning**: Duplicate detection and new episode processing
-  **Distributed Storage**: SeaweedFS integration for scalable file storage
-  **Search & Analytics**: OpenSearch integration for powerful querying

---

### Quick Start

#### Start the Server

```bash
python api_server.py --host 0.0.0.0 --port 8000
```

#### Check Health

```bash
curl http://localhost:8000/health
```

#### View API Documentation

Visit: http://localhost:8000/docs

---

### Health Check Endpoints

#### Overall System Health

Check the status of all system components.

**Endpoint:** `GET /health`

```bash
curl http://localhost:8000/health
```

**Response:**

```json
{
  "status": "healthy",
  "message": "All systems operational",
  "timestamp": "2025-07-15T14:30:00",
  "details": {
    "opensearch": { "status": "ok", "message": "Connected (yakhack_index)" },
    "ollama": { "status": "ok", "message": "Connected" },
    "seaweedfs": { "status": "ok", "message": "Connected (47 files visible)" },
    "processing": { "active": false }
  }
}
```

#### Component-Specific Health Checks

##### OpenSearch Status

```bash
curl http://localhost:8000/health/opensearch
```

##### Ollama Status

```bash
curl http://localhost:8000/health/ollama
```

##### SeaweedFS Status

```bash
curl http://localhost:8000/health/seaweedfs
```

---

### Hardware Information

Get current hardware configuration and capabilities.

**Endpoint:** `GET /hardware`

```bash
curl http://localhost:8000/hardware
```

**Response:**

```json
{
  "device": "cuda",
  "accelerator_kind": "nvidia",
  "accelerator_backend": "cuda",
  "accelerator_name": "NVIDIA GPU",
  "batch_size": 16,
  "compute_type": "float16",
  "gpu_memory_gb": 24.0,
  "cpu_cores": 16,
  "ram_gb": 64.0,
  "detected_at": "2025-07-15T14:30:00"
}
```

---

### File Processing Endpoints

#### Process Single File

Process a specific MP3 file (only if not already processed).

**Endpoint:** `POST /process/file`

```bash
curl -X POST http://localhost:8000/process/file \
  -H "Content-Type: application/json" \
  -d '{
    "file_path": "Emily_Interview/interview-14-07-2025.mp3",
    "with_speaker_assignment": true
  }'
```

#### Force Process Single File

Process a file even if it already exists (overwrites existing data).

**Endpoint:** `POST /process/force`

```bash
curl -X POST http://localhost:8000/process/force \
  -H "Content-Type: application/json" \
  -d '{
    "file_path": "LANZ_PRECHT/episode-197.mp3",
    "with_speaker_assignment": true
  }'
```

#### Process All Files

Process all MP3 files found in SeaweedFS (only new ones).

**Endpoint:** `POST /process/all`

```bash
curl -X POST http://localhost:8000/process/all \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "yakhack",
    "input_prefix": "",
    "with_speaker_assignment": true
  }'
```

---

### Scanning Endpoints

#### Scan for New Episodes

Scan SeaweedFS for new episodes and process only those not already in OpenSearch.

**Endpoint:** `POST /scan`

```bash
# Basic scan
curl -X POST http://localhost:8000/scan

# With parameters
curl -X POST "http://localhost:8000/scan?bucket=yakhack&input_prefix=&with_speaker_assignment=true"
```

#### Force Scan All Episodes

Process ALL episodes, ignoring existing OpenSearch entries.

**Endpoint:** `POST /scan/force`

```bash
# Force process everything
curl -X POST http://localhost:8000/scan/force

# With parameters
curl -X POST "http://localhost:8000/scan/force?bucket=yakhack&with_speaker_assignment=true"
```

#### Preview Scan Results

See what files would be processed without actually processing them.

**Endpoint:** `GET /scan/preview`

```bash
# Preview all files
curl http://localhost:8000/scan/preview

# Preview specific directory
curl "http://localhost:8000/scan/preview?bucket=yakhack&input_prefix=LANZ_PRECHT"
```

**Response:**

```json
{
  "message": "Found 47 total files (3 new, 44 existing)",
  "bucket": "yakhack",
  "input_prefix": "",
  "summary": {
    "total_files": 47,
    "new_files": 3,
    "existing_files": 44,
    "podcasts_with_new_episodes": 2
  },
  "new_files": [
    {
      "path": "Emily_Interview/interview-14-07-2025.mp3",
      "name": "interview-14-07-2025.mp3",
      "size_mb": 58.9,
      "podcast_name": "Emily_Interview"
    }
  ],
  "new_by_podcast": {
    "Emily_Interview": [...]
  }
}
```

---

### Podcast-Specific Endpoints

#### Scan Specific Podcast

Scan only a specific podcast folder for new episodes.

**Endpoint:** `POST /scan/podcast/{podcast_name}`

```bash
# Scan Emily_Interview podcast
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview

# Scan LANZ & PRECHT podcast (URL encoded)
curl -X POST "http://localhost:8000/scan/podcast/LANZ%20%26%20PRECHT"

# With parameters
curl -X POST "http://localhost:8000/scan/podcast/Emily_Interview?bucket=yakhack&with_speaker_assignment=true"
```

#### Force Scan Specific Podcast

Process ALL episodes for a specific podcast, ignoring existing entries.

**Endpoint:** `POST /scan/podcast/{podcast_name}/force`

```bash
# Force process all Emily_Interview episodes
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview/force

# Force process LANZ & PRECHT episodes
curl -X POST "http://localhost:8000/scan/podcast/LANZ%20%26%20PRECHT/force"
```

### Preview Podcast Scan

Preview what files would be processed for a specific podcast.

**Endpoint:** `GET /scan/podcast/{podcast_name}/preview`

```bash
# Preview Emily_Interview
curl http://localhost:8000/scan/podcast/Emily_Interview/preview

# Preview with custom bucket
curl "http://localhost:8000/scan/podcast/Emily_Interview/preview?bucket=yakhack"
```

**Response:**

```json
{
  "message": "Podcast 'Emily_Interview': 5 total files (2 new, 3 existing)",
  "podcast_name": "Emily_Interview",
  "bucket": "yakhack",
  "summary": {
    "total_files": 5,
    "new_files": 2,
    "existing_files": 3,
    "total_new_size_mb": 118.3,
    "total_existing_size_mb": 267.8
  },
  "new_files": [
    {
      "path": "Emily_Interview/interview-14-07-2025.mp3",
      "name": "interview-14-07-2025.mp3",
      "size_mb": 58.9,
      "episode_title": "interview-14-07-2025"
    }
  ]
}
```

---

### Status and Monitoring

#### Processing Status

Get current processing status and progress.

**Endpoint:** `GET /status`

```bash
curl http://localhost:8000/status
```

**Response (Processing):**

```json
{
  "is_processing": true,
  "current_file": "Emily_Interview/interview-14-07-2025.mp3",
  "progress": {
    "total_files": 3,
    "processed_files": 1,
    "failed_files": 0,
    "current_stage": "processing 2/3",
    "transcription": {
      "active": true,
      "phase": "transcribing",
      "percent": 45,
      "message": "Running WhisperX transcription on cpu",
      "started_at": "2025-07-15T14:31:00",
      "updated_at": "2025-07-15T14:31:20"
    }
  },
  "start_time": "2025-07-15T14:30:00",
  "estimated_completion": "2025-07-15T16:45:00",
  "last_error": null
}
```

**Response (Idle):**

```json
{
  "is_processing": false,
  "current_file": null,
  "progress": {
    "total_files": 0,
    "processed_files": 0,
    "failed_files": 0,
    "current_stage": "idle",
    "transcription": {
      "active": false,
      "phase": "idle",
      "percent": 0,
      "message": "",
      "started_at": null,
      "updated_at": null
    }
  },
  "start_time": null,
  "estimated_completion": null,
  "last_error": null
}
```

#### Processing Logs

Get recent processing logs.

**Endpoint:** `GET /logs`

```bash
# Get last 100 logs (default)
curl http://localhost:8000/logs

# Get last 50 logs
curl "http://localhost:8000/logs?limit=50"

# Get all logs
curl "http://localhost:8000/logs?limit=0"
```

#### Real-time Log Streaming

Stream logs in real-time using Server-Sent Events.

**Endpoint:** `GET /logs/stream`

```bash
# Stream logs (use in terminal)
curl http://localhost:8000/logs/stream

# Stream logs with timestamps
curl -N http://localhost:8000/logs/stream
```

---

### Configuration

#### Get Current Configuration

View current system configuration.

**Endpoint:** `GET /config`

```bash
curl http://localhost:8000/config
```

**Response:**

```json
{
  "opensearch": {
    "endpoint": "localhost",
    "port": "9200"
  },
  "seaweedfs": {
    "filer_url": "http://10.209.11.100:8888",
    "bucket": "yakhack",
    "s3_available": true
  },
  "ai": {
    "hugging_face_configured": true
  }
}
```

---

### Request/Response Models

#### ProcessFileRequest

```json
{
  "file_path": "string",           // Required: Path to MP3 file in SeaweedFS
  "with_speaker_assignment": bool  // Optional: Enable speaker diarization (default: true)
}
```

#### ProcessAllRequest

```json
{
  "bucket": "string",              // Optional: SeaweedFS bucket (default: "yakhack")
  "input_prefix": "string",        // Optional: Directory prefix (default: "")
  "with_speaker_assignment": bool  // Optional: Enable speaker diarization (default: true)
}
```

#### HealthResponse

```json
{
  "status": "string", // "healthy", "degraded", or "error"
  "message": "string", // Human-readable status message
  "timestamp": "string", // ISO timestamp
  "details": {
    // Optional: Additional details
    "component": {
      "status": "string",
      "message": "string"
    }
  }
}
```

#### ProcessingStatusResponse

```json
{
  "is_processing": bool,
  "current_file": "string|null",
  "progress": {
    "total_files": int,
    "processed_files": int,
    "failed_files": int,
    "current_stage": "string"
  },
  "start_time": "string|null",
  "estimated_completion": "string|null",
  "last_error": "string|null"
}
```

---

### Error Handling

#### Common HTTP Status Codes

- **200 OK**: Request successful
- **400 Bad Request**: Invalid request format or parameters
- **404 Not Found**: File or resource not found
- **409 Conflict**: Processing already in progress
- **500 Internal Server Error**: Server error during processing

#### Error Response Format

```json
{
  "detail": "Error message describing what went wrong"
}
```

#### Common Errors

##### File Not Found

```bash
curl -X POST http://localhost:8000/process/file \
  -H "Content-Type: application/json" \
  -d '{"file_path": "nonexistent/file.mp3"}'
```

**Response (404):**

```json
{
  "detail": "File not found: nonexistent/file.mp3"
}
```

##### Processing Already in Progress

```bash
curl -X POST http://localhost:8000/scan
```

**Response (409):**

```json
{
  "detail": "Processing already in progress"
}
```

##### Invalid JSON Format

```bash
curl -X POST http://localhost:8000/process/file \
  -H "Content-Type: application/json" \
  -d '{"file_path": }'  # Invalid JSON
```

**Response (400):**

```json
{
  "detail": [
    {
      "type": "json_invalid",
      "loc": ["body"],
      "msg": "JSON decode error"
    }
  ]
}
```

---

### Use Cases & Examples

#### Process New Episodes Daily

```bash
#!/bin/bash
# Daily processing script

echo "Checking for new episodes..."
curl -X POST http://localhost:8000/scan

echo "Monitoring progress..."
while true; do
  status=$(curl -s http://localhost:8000/status | jq -r '.is_processing')
  if [ "$status" = "false" ]; then
    echo "Processing complete!"
    break
  fi
  echo "Still processing..."
  sleep 30
done
```

#### Reprocess Podcast with Updated Algorithms

```bash
# Force reprocess all episodes for LANZ & PRECHT
curl -X POST "http://localhost:8000/scan/podcast/LANZ%20%26%20PRECHT/force"
```

#### Check System Health Before Processing

```bash
#!/bin/bash
# Health check script

health=$(curl -s http://localhost:8000/health | jq -r '.status')
if [ "$health" = "healthy" ]; then
  echo "System healthy, starting processing..."
  curl -X POST http://localhost:8000/scan
else
  echo "System not healthy, check components:"
  curl http://localhost:8000/health | jq '.details'
fi
```

#### Monitor Processing in Real-time

```bash
# Terminal 1: Start processing
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview

# Terminal 2: Monitor logs
curl -N http://localhost:8000/logs/stream

# Terminal 3: Check status
watch -n 5 'curl -s http://localhost:8000/status | jq'
```

---

### Advanced Configuration

#### Server Startup Options

```bash
# Basic startup
python api_server.py

# Custom host and port
python api_server.py --host 0.0.0.0 --port 8080

# Debug mode with auto-reload
python api_server.py --debug

# Production with multiple workers
python api_server.py --workers 4 --host 0.0.0.0 --port 8000
```

#### Environment Variables

Create a `.env` file with:

```env
# OpenSearch Configuration
OPENSEARCH_ENDPOINT=localhost
OPENSEARCH_PORT=9200
OPENSEARCH_INITIAL_ADMIN_PASSWORD=your_password

# SeaweedFS Configuration
SEAWEED_FILER_URL=http://localhost:8888
SEAWEED_BUCKET=yakhack
SEAWEED_S3_ENDPOINT=http://localhost:8333
SEAWEED_S3_ACCESS_KEY=your_access_key
SEAWEED_S3_SECRET_KEY=your_secret_key

# AI Configuration
HUGGING_FACE_TOKEN=your_hf_token
```

---

### Performance Tips

#### Optimal Processing Order

1. **Health Check**: Always verify system health first
2. **Preview**: Use preview endpoints to understand workload
3. **Batch Processing**: Use scan endpoints for multiple files
4. **Monitor**: Watch status and logs during processing

#### Batch Size Recommendations

- **Small datasets** (< 10 files): Process individually
- **Medium datasets** (10-100 files): Use podcast-specific scans
- **Large datasets** (> 100 files): Use full scan with monitoring

#### Hardware Optimization

- **CPU-only**: Expect 2-5x realtime processing speed
- **GPU (8GB VRAM)**: Expect 0.1-0.3x realtime processing speed
- **GPU (16GB+ VRAM)**: Expect 0.05-0.15x realtime processing speed

---

### Troubleshooting

#### Common Issues

##### "Processing already in progress"

**Problem**: Another process is running
**Solution**:

```bash
# Check current status
curl http://localhost:8000/status

# Wait for completion or restart server
```

##### "File not found"

**Problem**: File doesn't exist in SeaweedFS
**Solution**:

```bash
# Check SeaweedFS status
curl http://localhost:8000/health/seaweedfs

# List available files
curl "http://localhost:8000/scan/preview?bucket=yakhack"
```

##### "OpenSearch connection failed"

**Problem**: OpenSearch is not accessible
**Solution**:

```bash
# Check OpenSearch health
curl http://localhost:8000/health/opensearch

# Verify OpenSearch is running
curl http://localhost:9200/_cluster/health
```

##### "Ollama service unavailable"

**Problem**: Ollama is not running
**Solution**:

```bash
# Check Ollama status
curl http://localhost:8000/health/ollama

# Start Ollama service
ollama serve
```

#### Debug Mode

Start the server in debug mode for detailed error information:

```bash
python api_server.py --debug
```

#### Log Analysis

```bash
# Get recent error logs
curl "http://localhost:8000/logs?limit=100" | jq '.logs[] | select(.level == "error")'

# Monitor real-time for errors
curl -N http://localhost:8000/logs/stream | grep "ERROR"
```

---

### API Rate Limits

The API server doesn't enforce rate limits by default, but processing is naturally throttled by:

- **Single processing queue**: Only one processing job at a time
- **Hardware limitations**: GPU/CPU capacity determines throughput
- **Storage I/O**: SeaweedFS and OpenSearch performance

For production deployments, consider implementing:

- Request queuing systems
- Load balancing across multiple API instances
- Processing priority queues

---

### Support

For additional help:

- **API Documentation**: http://localhost:8000/docs
- **Health Checks**: http://localhost:8000/health
- **Real-time Logs**: http://localhost:8000/logs/stream
- **Configuration**: http://localhost:8000/config

##  Data Storage

YakHack uses a hybrid storage architecture:

### SeaweedFS - File Storage

- **Audio Files**: Original MP3s and converted WAV files
- **Media Assets**: Podcast banners, speaker avatars, and other images
- **Distributed Storage**: Scalable file storage across multiple nodes
- **Direct Streaming**: Audio playback directly from storage without download

### OpenSearch - Metadata & Search

- **Episode Metadata**: Transcripts, summaries, and technical data
- **Vector Search**: Semantic search across episode content
- **Real-time Analytics**: Live dashboards and metrics
- **Cross-Episode Analysis**: Compare themes, topics, and speakers across shows

This architecture enables:

- **Fast Audio Streaming**: Direct playback from SeaweedFS
- **Powerful Search**: Full-text and semantic search via OpenSearch
- **Scalability**: Handle thousands of episodes and terabytes of audio
- **Reliability**: Distributed storage with redundancy

##  Manual Podcast Definition

The `podcast/podcast.json` file contains metadata about all podcasts you want to process. Here's how to configure it:

#### Example Configuration

```json
[
  {
    "podcast_name": "LANZ & PRECHT",
    "description": "In dem ZDF-Podcast sprechen Markus Lanz Journalist, Talkshow-Moderator und Richard David Precht Philosoph, Schriftsteller über die gesellschaftlich und politisch relevanten Themen unserer Zeit.",
    "language": "de",
    "banner": "https://example.com/banner.jpg",
    "default_speakers": [
      {
        "name": "Markus Lanz",
        "description": "Markus Lanz ist ein deutscher Journalist, Fernsehmoderator und Produzent.",
        "avatar": "https://example.com/markus-lanz.jpg",
        "voice_sample_segment": {
          "file": "207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.wav",
          "start": 23,
          "end": 43
        }
      },
      {
        "name": "Richard David Precht",
        "description": "Richard David Precht ist ein deutscher Philosoph, Publizist und Autor zahlreicher Bestseller.",
        "avatar": "https://example.com/richard-precht.jpg",
        "voice_sample_segment": {
          "file": "207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.wav",
          "start": 44,
          "end": 74
        }
      }
    ]
  }
]
```

##  Local Development

For local development, you need to set up the OpenSearch stack:

### SeaweedFS Setup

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

### OpenSearch Setup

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

### Type Definitions

TypeScript interfaces for the YakHack data structure:

| Interface            | Description                                                    |
| -------------------- | -------------------------------------------------------------- |
| `HardwareConfig`     | Hardware detection settings (device, batch size, compute type) |
| `EpisodeSummary`     | AI-generated episode summary container                         |
| `SpeakerSummary`     | Speaker identification and summary data                        |
| `Categorize`         | Episode classification (genre, topics, public figures)         |
| `WordSegment`        | Individual word with timing and speaker assignment             |
| `Segment`            | Text segment with speaker, timing, and word details            |
| `Content`            | Complete transcript with segments and word-level data          |
| `Metadata`           | Episode technical metadata (title, duration, audio specs)      |
| `VoiceSampleSegment` | Audio sample reference for speaker identification              |
| `Speaker`            | Speaker profile with avatar and voice sample                   |
| `PodcastEntry`       | Podcast metadata with default speakers and branding            |
| `PodcastEpisode`     | Complete episode data structure for OpenSearch storage         |

##  Roadmap

**Legend**

| Symbol | Meaning               |
| ------ | --------------------- |
| +      | New feature           |
| !      | Infrastructure change |
| #      | UI/Visualization      |

###  v1.3.0 (SeaweedFS & Enhanced UI) - COMPLETED

** Goal:** Distributed file storage and improved user experience

```diff
 SeaweedFS Integration:
  - Distributed file storage for audio files
  - Direct audio streaming in web interface
  - Scalable media asset management
 Enhanced UI Features:
  - Manual file upload via drag-and-drop
  - Audio playbook integrated in transcription view
  - File deletion and management capabilities
  - Improved file handling workflows
```

### v1.4.0 (Guest Speaker Detection & Advanced Analytics)

** Goal:** Automatically identify irregular participants

```diff
+ Voiceprint Analysis:
  - Compare against known speaker profiles
  - Flag potential new guests
+ Confidence Scoring:
  - Rate similarity to default speakers
+ Metadata Enrichment:
  - Auto-tag "Guest" segments in transcripts
+ Advanced Analytics:
  - Speaker similarity clustering
  - Voice pattern recognition
```

### v1.5.0 (Cross-Podcast Citation Tracking)

** Goal:** Map reference networks across shows

```diff
+ Entity Resolution:
  - Link mentioned people/orgs to knowledge base
+ Citation Graphs:
  - Visualize "who cites whom" relationships
+ Contextual Analysis:
  - Detect supportive/contrasting references
+ Advanced Search:
  - Semantic search across all content
  - Citation network exploration
```

### v1.6.0 (Advanced Analytics & ML)

** Goal:** Deep content insights and predictive analytics

```diff
+ Sentiment Analysis:
  - Track emotional tone across episodes
  - Speaker sentiment profiles
+ Topic Modeling:
  - Automatic topic discovery
  - Topic evolution tracking
+ Predictive Features:
  - Content recommendation engine
  - Trending topic detection
```

##  Acknowledgments

- WhisperX for speech recognition
- Ollama for AI summarization
- Pyannote for speaker diarization
- OpenSearch for data storage and search
- Chart.js for data visualization

> docker build --no-cache -t yakhack-runner -f docker/Dockerfile.gpu .
> docker compose --profile cpu up -d

---

Prepare for ML

https://github.com/opensearch-project/ml-commons/blob/main/docs/docker/docker-compose.yml

```
POST _plugins/_ml/models/_register
{
  "name": "huggingface/sentence-transformers/all-MiniLM-L6-v2",
  "version": "1.0.1",
  "model_format": "TORCH_SCRIPT"
}
```

```
{ "name": "huggingface/sentence-transformers/all-MiniLM-L6-v2", "version": "1.0.1", "model_format": "TORCH_SCRIPT" }
```

```
{ "task_id": "r_JHTZsB8W25RqTDMSWP", "status": "CREATED" }
```

```
GET _plugins/_ml/tasks/r_JHTZsB8W25RqTDMSWP
```

```
{
  "model_id": "xfFHTZsBn7_7RrRoMWTd",
  "task_type": "REGISTER_MODEL",
  "function_name": "TEXT_EMBEDDING",
  "state": "COMPLETED",
  "worker_node": [
    "DPQNetaHS2efyFlIXXaKKQ"
  ],
  "create_time": 1766528070030,
  "last_update_time": 1766528081552,
  "is_async": true
}
```

``` 
{
  "task_id": "ufJJTZsB8W25RqTDkSUz",
  "task_type": "DEPLOY_MODEL",
  "status": "CREATED"
}
```
