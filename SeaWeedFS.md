# SeaweedFS Integration Guide for YakHack

## Installation

### 1. Install Required Python Packages

Add these to your `requirements.txt`:

```txt
boto3>=1.26.0
botocore>=1.29.0
requests>=2.28.0
```

Then install:

```bash
pip install boto3 botocore requests
```

### 2. Update Environment Variables

Add these to your `.env` file:

```env
# SeaweedFS Configuration
SEAWEED_MASTER_URL=http://localhost:9333
SEAWEED_FILER_URL=http://localhost:8888
SEAWEED_S3_ENDPOINT=http://localhost:8333

# S3 credentials (from your generated config)
SEAWEED_S3_ACCESS_KEY=your_access_key_here
SEAWEED_S3_SECRET_KEY=your_secret_key_here
```

### 3. Add the SeaweedStorage Module

Copy the `seaweed_storage.py` file to your project directory.

## Usage Examples

### Basic File Operations

```python
from seaweed_storage import SeaweedStorage

# Initialize storage
storage = SeaweedStorage()

# Save a file
content = b"Hello, SeaweedFS!"
storage.save_file("test/hello.txt", content, "text/plain")

# Read a file
data = storage.read_file("test/hello.txt")
print(data.decode('utf-8'))

# Save JSON data
data = {"podcast": "YakHack", "episode": 1}
storage.save_json("metadata/episode1.json", data)

# Read JSON data
json_data = storage.read_json("metadata/episode1.json")

# List files
files = storage.list_files("output/")
for file in files:
    print(file)

# Check if file exists
if storage.file_exists("output/podcast1/final.json"):
    print("File exists!")

# Delete a file
storage.delete_file("test/hello.txt")

# Get presigned URL (S3 only)
url = storage.get_file_url("output/podcast1/audio.wav", expires_in=3600)
```

### Migration Workflow

#### Option 1: One-time Migration of Existing Files

```python
# In main.py, uncomment this line to upload existing MP3s:
upload_local_mp3s_to_seaweed(INPUT_DIR, "input/")
```

This will upload all MP3 files from your local `input/` directory to SeaweedFS.

#### Option 2: Direct Upload via API

```python
# Upload a single MP3 file
storage.save_file_from_path(
    "path/to/local/podcast.mp3",
    "input/podcast.mp3",
    "audio/mpeg"
)
```

#### Option 3: Web Upload (Future Enhancement)

You can create an upload endpoint in your web interface:

```python
from flask import Flask, request
app = Flask(__name__)

@app.route('/upload', methods=['POST'])
def upload_podcast():
    file = request.files['mp3']
    filename = file.filename

    # Save to SeaweedFS
    storage.save_file(
        f"input/{filename}",
        file.read(),
        "audio/mpeg",
        metadata={"uploaded_by": "web_ui"}
    )

    return {"status": "success", "path": f"input/{filename}"}
```

### Processing Workflow

The updated `main.py` now:

1. **Lists MP3 files from SeaweedFS** instead of local directory
2. **Downloads MP3s to temporary directory** for processing
3. **Uploads all outputs back to SeaweedFS**
4. **Handles voice samples from SeaweedFS** for speaker identification

### Directory Structure in SeaweedFS

```
yakhack/
├── input/
│   ├── podcast1.mp3
│   ├── podcast2.mp3
│   └── ...
├── output/
│   ├── podcast1/
│   │   ├── podcast1.wav
│   │   ├── transcript.json
│   │   └── final.json
│   ├── podcast2/
│   │   └── ...
│   └── ...
└── metadata/
    └── podcasts.json
```

## Performance Considerations

### 1. Use S3 Interface

The S3 interface is recommended for better compatibility and features:

```python
storage = SeaweedStorage(use_s3=True)  # Default
```

### 2. Batch Operations

For multiple files, use batch operations:

```python
# Download multiple files efficiently
files_to_process = storage.list_files("input/")
for file_path in files_to_process:
    # Process in batches
    pass
```

### 3. Presigned URLs for Web UI

For the web interface, use presigned URLs to serve audio directly:

```python
# In your API endpoint
wav_url = storage.get_file_url(f"output/{episode}/audio.wav", expires_in=3600)
return {"audio_url": wav_url}
```

### 4. Caching Strategy

Consider caching frequently accessed files locally:

```python
import functools
import time

@functools.lru_cache(maxsize=128)
def get_cached_file(path, ttl_hash=None):
    del ttl_hash  # Used for cache expiration
    return storage.read_file(path)

# Use with TTL
def get_file_with_ttl(path, ttl=300):
    ttl_hash = round(time.time() / ttl)
    return get_cached_file(path, ttl_hash)
```

## Error Handling

The SeaweedStorage class includes comprehensive error handling:

```python
# Check if operation succeeded
if storage.save_file("test.txt", b"data"):
    print("Success!")
else:
    print("Failed to save file")

# Read with error handling
content = storage.read_file("test.txt")
if content is None:
    print("File not found or error occurred")
```

## Integration with Existing Components

### OpenSearch Integration

No changes needed - the final JSON is still indexed:

```python
# In main.py
result_dict = asdict(result)
storage.save_json(final_json_path, result_dict)
insert_segment(result_dict)  # Works as before
```

### Web UI Integration

Update your web backend to read from SeaweedFS:

```python
# Example Flask endpoint
@app.route('/api/episode/<episode_id>')
def get_episode(episode_id):
    # Read from SeaweedFS
    data = storage.read_json(f"output/{episode_id}/final.json")

    # Generate presigned URL for audio
    audio_url = storage.get_file_url(f"output/{episode_id}/audio.wav")

    return {
        "episode": data,
        "audio_url": audio_url
    }
```

## Monitoring and Maintenance

### Check Storage Health

```python
def check_storage_health():
    try:
        # Test write
        test_path = "health/test.txt"
        storage.save_file(test_path, b"health check")

        # Test read
        data = storage.read_file(test_path)

        # Test delete
        storage.delete_file(test_path)

        return True
    except Exception as e:
        print(f"Storage health check failed: {e}")
        return False
```

### Storage Statistics

```python
def get_storage_stats():
    stats = {
        "input_files": len(storage.list_files("input/")),
        "processed_episodes": len(storage.list_files("output/")),
        "total_files": len(storage.list_files(""))
    }
    return stats
```

## Next Steps

1. **Update Web UI** to fetch files from SeaweedFS using presigned URLs
2. **Add upload functionality** to web interface
3. **Implement backup strategy** using SeaweedFS replication
4. **Set up monitoring** for storage health
5. **Configure retention policies** for old episodes
