---
type: Concept
title: "Architecture"
description: "How YakHack turns a podcast episode into a searchable document: SeaweedFS for audio, WhisperX and pyannote for words and speakers, Ollama for summaries and OpenSearch for the results."
tags: [architecture, pipeline, whisperx, pyannote, ollama, opensearch, seaweedfs]
status: stable
timestamp: "2026-12-03T12:00:00Z"
generated: {by: docs-agent/1, at: "2026-12-03T12:00:00Z"}
sources:
  - api_server.py
  - main.py
  - transcription.py
  - audio_utils.py
  - speakerMerger.py
  - summarization.py
  - metadata.py
  - opensearch.py
  - seaweed_storage.py
  - hardware.py
  - typesavtey.py
  - config.py
  - docker/docker-compose.yml
---

# Architecture

YakHack is a Python service. The API server (`api_server.py`, FastAPI on port 8000) finds audio
files in SeaweedFS and hands each one to the pipeline in `main.py`. The pipeline transcribes the
episode with WhisperX, separates the speakers with pyannote, summarizes and categorizes it with a
language model in Ollama, and stores one document per episode in OpenSearch. The audio stays in
SeaweedFS.

# Which parts are there?

```mermaid
flowchart LR
  client["Client<br/>curl, web interface"] -->|HTTP :8000| api["API server<br/>api_server.py (FastAPI)"]
  api --> pipe["Pipeline<br/>main.py process()"]
  pipe -->|read audio| sw[("SeaweedFS<br/>master, volume, filer + S3<br/>bucket yakhack")]
  pipe --> asr["WhisperX large-v2<br/>transcription + alignment"]
  pipe --> dia["pyannote via WhisperX<br/>speaker diarization"]
  pipe --> voice["Resemblyzer<br/>voice samples to names"]
  pipe -->|summaries, categories| ollama["Ollama<br/>mistral"]
  pipe -->|episode document| os[("OpenSearch<br/>yakhack_index,<br/>yakhack-podcasts")]
  api -->|health checks| os
  api -->|health checks| ollama
  api -->|health checks| sw
```

| Part | Where | What it does |
|---|---|---|
| API server | `api_server.py` | Health checks, hardware info, scans for new episodes, processing queue, logs, configuration ([API reference](api.md)). |
| Pipeline | `main.py` | `process()` runs every step for one file; one job at a time. |
| Hardware detection | `hardware.py` | Picks CPU or CUDA, batch size and compute type. |
| Transcription | `transcription.py` | WhisperX `large-v2`, word alignment, diarization pipeline (pyannote, needs a Hugging Face token). |
| Speaker names | `audio_utils.py`, `speakerMerger.py` | Matches speakers against the voice samples of a podcast's default speakers; merges and cleans up segments. |
| Summaries | `summarization.py` | Episode summary, per-speaker summaries and categories (genre, topics, public figures) from Ollama, model `mistral` by default. |
| Metadata | `metadata.py` | ID3 tags, the podcast entry from the OpenSearch index `yakhack-podcasts`. |
| Search store | `opensearch.py` | Creates `yakhack_index` (with a `knn_vector` field sized for `all-MiniLM-L6-v2`) and indexes the episode document. |
| Audio store | `seaweed_storage.py` | Reads and lists files in SeaweedFS through the filer and S3. |

# What happens to one episode?

```mermaid
flowchart TD
    A([Start]) --> B[Download the audio from SeaweedFS<br/>to a temporary folder]
    B --> C[Read ID3 metadata]
    C --> D[Find the podcast entry<br/>in yakhack-podcasts]
    D --> E[Detect hardware]
    E --> F{Speaker diarization?}
    F -->|Yes| G[Transcribe with WhisperX]
    G --> H[Align words]
    H --> I[Diarize with pyannote]
    I --> J[Name speakers by voice sample]
    F -->|No| K[Transcribe without speakers]
    J & K --> L[Merge and clean up segments]
    L --> M{AI summary?}
    M -->|Yes| N[Summaries and categories<br/>with Ollama]
    M -->|No| O
    N --> O[Build the episode document]
    O --> P[Index it in OpenSearch]
    P --> Q([End])
```

The episode id is a hash of the file path and metadata (`generate_episode_id`). A scan skips
files whose episode is already in OpenSearch (`check_episode_exists`); the `force` endpoints
process them again.

# Where is the data kept?

- **SeaweedFS** keeps the audio files in the bucket `yakhack` (folder per podcast) and media
  such as banners and avatars. The Compose stack runs a master, a volume server and a filer with
  the S3 gateway; their credentials come from `docker/generate-config.sh`.
- **OpenSearch** keeps the episode documents (transcript, segments, speakers, summaries,
  categories, technical metadata) in `yakhack_index` and the podcast entries in
  `yakhack-podcasts`. The Compose stack runs two data nodes and one ML node
  (`opensearch-ml`, see [OpenSearch ML](opensearch-ml.md)).

# Which data types are there?

The Python dataclasses in `typesavtey.py`:

| Type | Description |
|---|---|
| `HardwareConfig` | Hardware detection settings (device, batch size, compute type) |
| `EpisodeSummary` | AI-generated episode summary |
| `SpeakerSummary` | Speaker identification and summary |
| `Categorize` | Episode classification (genre, topics, public figures) |
| `WordSegment` | One word with timing and speaker |
| `Segment` | Text segment with speaker, timing and words |
| `Content` | Complete transcript with segments |
| `Metadata` | Technical metadata of the episode (title, duration, audio format) |
| `VoiceSampleSegment` | Audio sample reference for speaker identification |
| `Speaker` | Speaker profile with avatar and voice sample |
| `PodcastEntry` | Podcast metadata with default speakers and banner |
| `Result` | The complete episode document stored in OpenSearch |

# Citations

1. `api_server.py`: the routes, the processing queue, `uvicorn.run` on port 8000.
2. `main.py`: `process()`, `generate_episode_id()`; `api_server.py` calls `check_episode_exists()` before processing.
3. `transcription.py`: `whisperx.load_model("large-v2", …)`, `load_align_model`, `DiarizationPipeline`.
4. `audio_utils.py`: `assign_speakers_by_voice_sample` with Resemblyzer's `VoiceEncoder`.
5. `summarization.py`: `summarize_with_ollama`, `categorize_podcast_enhanced`, default model `mistral`.
6. `metadata.py`: `load_podcasts` (index `yakhack-podcasts`), `find_podcast_entry`.
7. `opensearch.py`: `init_open_search` (`yakhack_index`, `knn_vector`, `all-MiniLM-L6-v2`), `insert_segment`.
8. `config.py`: endpoints and credentials from the environment.
9. `docker/docker-compose.yml`: the services `opensearch-node1`, `opensearch-node2`, `opensearch-ml`, `seaweedfs-master`, `seaweedfs-volume`, `seaweedfs-filer`, `ollama-cpu`.
