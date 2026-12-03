---
type: Reference
title: "API reference"
description: "The HTTP API of the YakHack API server on port 8000: health checks, hardware, processing and scanning, status and logs, configuration, models and errors."
tags: [reference, api, http, fastapi]
status: stable
timestamp: "2026-12-03T12:00:00Z"
generated: {by: docs-agent/1, at: "2026-12-03T12:00:00Z"}
sources:
  - api_server.py
---

# YakHack API Server

The API server (`api_server.py`) is a FastAPI application. It checks the services YakHack
depends on, finds new episodes in SeaweedFS and processes them one at a time. This reference was
moved out of the README; the interactive version is at `http://localhost:8000/docs`.

## Which routes are there?

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Name, version and links |
| GET | `/health`, `/health/opensearch`, `/health/ollama`, `/health/seaweedfs` | Health of the whole system or one service |
| GET | `/hardware` | The detected hardware |
| POST | `/process/file`, `/process/force`, `/process/all` | Process one file, again, or all files |
| POST | `/scan`, `/scan/force` | Process new (or all) episodes in the bucket |
| POST | `/scan/podcast/{podcast_name}`, `/scan/podcast/{podcast_name}/force` | The same for one podcast |
| GET | `/scan/preview`, `/scan/podcast/{podcast_name}/preview` | What a scan would process |
| GET | `/status` | The processing queue |
| GET | `/logs`, `/logs/stream`, `/logs/download` | Logs, as a page, a stream or a file |
| GET | `/config` | The current configuration |
| GET, POST | `/debug/metadata/{path}`, `/debug/process/{path}` | Debugging metadata extraction and processing |

## Overview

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

## Quick Start

### Start the Server

```bash
python api_server.py --host 0.0.0.0 --port 8000
```

### Check Health

```bash
curl http://localhost:8000/health
```

### View API Documentation

Visit: http://localhost:8000/docs

---

## Health Check Endpoints

### Overall System Health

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

### Component-Specific Health Checks

#### OpenSearch Status

```bash
curl http://localhost:8000/health/opensearch
```

#### Ollama Status

```bash
curl http://localhost:8000/health/ollama
```

#### SeaweedFS Status

```bash
curl http://localhost:8000/health/seaweedfs
```

---

## Hardware Information

Get current hardware configuration and capabilities.

**Endpoint:** `GET /hardware`

```bash
curl http://localhost:8000/hardware
```

**Response:**

```json
{
  "device": "cuda",
  "batch_size": 16,
  "compute_type": "float16",
  "gpu_memory_gb": 24.0,
  "cpu_cores": 16,
  "ram_gb": 64.0,
  "detected_at": "2025-07-15T14:30:00"
}
```

---

## File Processing Endpoints

### Process Single File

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

### Force Process Single File

Process a file even if it already exists (overwrites existing data).

**Endpoint:** `POST /process/force`

```bash
curl -X POST http://localhost:8000/process/force \
  -H "Content-Type: application/json" \
  -d '{
    "file_path": "BRANDT_WEBER/episode-197.mp3",
    "with_speaker_assignment": true
  }'
```

### Process All Files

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

## Scanning Endpoints

### Scan for New Episodes

Scan SeaweedFS for new episodes and process only those not already in OpenSearch.

**Endpoint:** `POST /scan`

```bash
# Basic scan
curl -X POST http://localhost:8000/scan

# With parameters
curl -X POST "http://localhost:8000/scan?bucket=yakhack&input_prefix=&with_speaker_assignment=true"
```

### Force Scan All Episodes

Process ALL episodes, ignoring existing OpenSearch entries.

**Endpoint:** `POST /scan/force`

```bash
# Force process everything
curl -X POST http://localhost:8000/scan/force

# With parameters
curl -X POST "http://localhost:8000/scan/force?bucket=yakhack&with_speaker_assignment=true"
```

### Preview Scan Results

See what files would be processed without actually processing them.

**Endpoint:** `GET /scan/preview`

```bash
# Preview all files
curl http://localhost:8000/scan/preview

# Preview specific directory
curl "http://localhost:8000/scan/preview?bucket=yakhack&input_prefix=BRANDT_WEBER"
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

## Podcast-Specific Endpoints

### Scan Specific Podcast

Scan only a specific podcast folder for new episodes.

**Endpoint:** `POST /scan/podcast/{podcast_name}`

```bash
# Scan Emily_Interview podcast
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview

# Scan BRANDT & WEBER podcast (URL encoded)
curl -X POST "http://localhost:8000/scan/podcast/BRANDT%20%26%20WEBER"

# With parameters
curl -X POST "http://localhost:8000/scan/podcast/Emily_Interview?bucket=yakhack&with_speaker_assignment=true"
```

### Force Scan Specific Podcast

Process ALL episodes for a specific podcast, ignoring existing entries.

**Endpoint:** `POST /scan/podcast/{podcast_name}/force`

```bash
# Force process all Emily_Interview episodes
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview/force

# Force process BRANDT & WEBER episodes
curl -X POST "http://localhost:8000/scan/podcast/BRANDT%20%26%20WEBER/force"
```

## Preview Podcast Scan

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

## Status and Monitoring

### Processing Status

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
    "current_stage": "processing 2/3"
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
    "current_stage": "idle"
  },
  "start_time": null,
  "estimated_completion": null,
  "last_error": null
}
```

### Processing Logs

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

### Real-time Log Streaming

Stream logs in real-time using Server-Sent Events.

**Endpoint:** `GET /logs/stream`

```bash
# Stream logs (use in terminal)
curl http://localhost:8000/logs/stream

# Stream logs with timestamps
curl -N http://localhost:8000/logs/stream
```

---

## Configuration

### Get Current Configuration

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

## Request/Response Models

### ProcessFileRequest

```json
{
  "file_path": "string",           // Required: Path to MP3 file in SeaweedFS
  "with_speaker_assignment": bool  // Optional: Enable speaker diarization (default: true)
}
```

### ProcessAllRequest

```json
{
  "bucket": "string",              // Optional: SeaweedFS bucket (default: "yakhack")
  "input_prefix": "string",        // Optional: Directory prefix (default: "")
  "with_speaker_assignment": bool  // Optional: Enable speaker diarization (default: true)
}
```

### HealthResponse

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

### ProcessingStatusResponse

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

## Error Handling

### Common HTTP Status Codes

- **200 OK**: Request successful
- **400 Bad Request**: Invalid request format or parameters
- **404 Not Found**: File or resource not found
- **409 Conflict**: Processing already in progress
- **500 Internal Server Error**: Server error during processing

### Error Response Format

```json
{
  "detail": "Error message describing what went wrong"
}
```

### Common Errors

#### File Not Found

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

#### Processing Already in Progress

```bash
curl -X POST http://localhost:8000/scan
```

**Response (409):**

```json
{
  "detail": "Processing already in progress"
}
```

#### Invalid JSON Format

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

## Use Cases & Examples

### Process New Episodes Daily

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

### Reprocess Podcast with Updated Algorithms

```bash
# Force reprocess all episodes for BRANDT & WEBER
curl -X POST "http://localhost:8000/scan/podcast/BRANDT%20%26%20WEBER/force"
```

### Check System Health Before Processing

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

### Monitor Processing in Real-time

```bash
# Terminal 1: Start processing
curl -X POST http://localhost:8000/scan/podcast/Emily_Interview

# Terminal 2: Monitor logs
curl -N http://localhost:8000/logs/stream

# Terminal 3: Check status
watch -n 5 'curl -s http://localhost:8000/status | jq'
```

---

## Advanced Configuration

### Server Startup Options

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

### Environment Variables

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

## Performance Tips

### Optimal Processing Order

1. **Health Check**: Always verify system health first
2. **Preview**: Use preview endpoints to understand workload
3. **Batch Processing**: Use scan endpoints for multiple files
4. **Monitor**: Watch status and logs during processing

### Batch Size Recommendations

- **Small datasets** (< 10 files): Process individually
- **Medium datasets** (10-100 files): Use podcast-specific scans
- **Large datasets** (> 100 files): Use full scan with monitoring

### Hardware Optimization

- **CPU-only**: Expect 2-5x realtime processing speed
- **GPU (8GB VRAM)**: Expect 0.1-0.3x realtime processing speed
- **GPU (16GB+ VRAM)**: Expect 0.05-0.15x realtime processing speed

---

## Troubleshooting

### Common Issues

#### "Processing already in progress"

**Problem**: Another process is running
**Solution**:

```bash
# Check current status
curl http://localhost:8000/status

# Wait for completion or restart server
```

#### "File not found"

**Problem**: File doesn't exist in SeaweedFS
**Solution**:

```bash
# Check SeaweedFS status
curl http://localhost:8000/health/seaweedfs

# List available files
curl "http://localhost:8000/scan/preview?bucket=yakhack"
```

#### "OpenSearch connection failed"

**Problem**: OpenSearch is not accessible
**Solution**:

```bash
# Check OpenSearch health
curl http://localhost:8000/health/opensearch

# Verify OpenSearch is running
curl http://localhost:9200/_cluster/health
```

#### "Ollama service unavailable"

**Problem**: Ollama is not running
**Solution**:

```bash
# Check Ollama status
curl http://localhost:8000/health/ollama

# Start Ollama service
ollama serve
```

### Debug Mode

Start the server in debug mode for detailed error information:

```bash
python api_server.py --debug
```

### Log Analysis

```bash
# Get recent error logs
curl "http://localhost:8000/logs?limit=100" | jq '.logs[] | select(.level == "error")'

# Monitor real-time for errors
curl -N http://localhost:8000/logs/stream | grep "ERROR"
```

---

## API Rate Limits

The API server doesn't enforce rate limits by default, but processing is naturally throttled by:

- **Single processing queue**: Only one processing job at a time
- **Hardware limitations**: GPU/CPU capacity determines throughput
- **Storage I/O**: SeaweedFS and OpenSearch performance

For production deployments, consider implementing:

- Request queuing systems
- Load balancing across multiple API instances
- Processing priority queues

---

## Support

For additional help:

- **API Documentation**: http://localhost:8000/docs
- **Health Checks**: http://localhost:8000/health
- **Real-time Logs**: http://localhost:8000/logs/stream
- **Configuration**: http://localhost:8000/config

# Citations

1. `api_server.py`: the routes (`@app.get`, `@app.post`), the request and response models, the `argparse` options `--host`, `--port`, `--debug`.
