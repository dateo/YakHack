#!/usr/bin/env python3
"""
YakHack API Server
==================

RESTful API server for YakHack podcast processing with health checks and processing endpoints.

Endpoints:
- GET /health - Overall system health
- GET /health/opensearch - OpenSearch connection status
- GET /health/ollama - Ollama connection status
- GET /health/seaweedfs - SeaweedFS connection status
- GET /hardware - Hardware configuration and capabilities
- POST /process/file - Process a single file
- POST /process/all - Process all MP3s from SeaweedFS
- POST /scan - Scan for new episodes (main.py equivalent)
- GET /scan/preview - Preview scan results
- GET /status - Current processing status
- GET /logs - Recent processing logs

Usage:
    python api_server.py [--host 0.0.0.0] [--port 8000] [--debug]
"""

import os
import sys
import json
import time
import threading
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import asdict
import asyncio
from concurrent.futures import ThreadPoolExecutor

# FastAPI imports
from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

# Initialize logging first
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('yakhack_api.log')
    ]
)
logger = logging.getLogger(__name__)

# Global state (defined early to avoid import issues)
processing_status = {
    "is_processing": False,
    "current_file": None,
    "progress": {
        "total_files": 0,
        "processed_files": 0,
        "failed_files": 0,
        "current_stage": "idle"
    },
    "start_time": None,
    "estimated_completion": None,
    "last_error": None
}

processing_logs = []
hardware_config = None
storage = None

def add_log(message: str, level: str = "info"):
    """Add a log entry to the processing logs."""
    global processing_logs
    
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "level": level,
        "message": message
    }
    
    processing_logs.append(log_entry)
    
    # Keep only last 1000 log entries
    if len(processing_logs) > 1000:
        processing_logs = processing_logs[-1000:]
    
    # Also log to file
    if level == "error":
        logger.error(message)
    elif level == "warning":
        logger.warning(message)
    else:
        logger.info(message)

# Now import YakHack modules after defining add_log
try:
    from opensearch import test_opensearch_connection, init_open_search, check_episode_exists
    from hardware import detect_hardware, check_ollama_and_models
    from seaweed_storage import SeaweedStorage
    from main import process, generate_episode_id
    from config import show_config, validate_config
    add_log("✅ All YakHack modules imported successfully")
except ImportError as e:
    logger.error(f"❌ Failed to import YakHack modules: {e}")
    sys.exit(1)

# Initialize FastAPI app
app = FastAPI(
    title="YakHack API",
    description="AI-powered podcast transcription and analysis API",
    version="1.4.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state
processing_status = {
    "is_processing": False,
    "current_file": None,
    "progress": {
        "total_files": 0,
        "processed_files": 0,
        "failed_files": 0,
        "current_stage": "idle"
    },
    "start_time": None,
    "estimated_completion": None,
    "last_error": None
}

processing_logs = []
hardware_config = None
storage = None

# Pydantic models
class ProcessFileRequest(BaseModel):
    file_path: str
    with_speaker_assignment: bool = True

class ProcessAllRequest(BaseModel):
    bucket: str = "yakhack"
    input_prefix: str = ""
    with_speaker_assignment: bool = True

class HealthResponse(BaseModel):
    status: str
    message: str
    timestamp: str
    details: Optional[Dict[str, Any]] = None

class HardwareResponse(BaseModel):
    device: str
    batch_size: int
    compute_type: str
    gpu_memory_gb: Optional[float] = None
    cpu_cores: int
    ram_gb: float
    detected_at: str

class ProcessingStatusResponse(BaseModel):
    is_processing: bool
    current_file: Optional[str]
    progress: Dict[str, Any]
    start_time: Optional[str]
    estimated_completion: Optional[str]
    last_error: Optional[str]

def add_log(message: str, level: str = "info"):
    """Add a log entry to the processing logs."""
    global processing_logs
    
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "level": level,
        "message": message
    }
    
    processing_logs.append(log_entry)
    
    # Keep only last 1000 log entries
    if len(processing_logs) > 1000:
        processing_logs = processing_logs[-1000:]
    
    # Also log to file
    if level == "error":
        logger.error(message)
    elif level == "warning":
        logger.warning(message)
    else:
        logger.info(message)

@app.on_event("startup")
async def startup_event():
    """Initialize connections and hardware detection on startup."""
    global hardware_config, storage
    
    add_log("🚀 YakHack API Server starting up...")
    
    try:
        # Initialize hardware configuration
        add_log("🔧 Detecting hardware configuration...")
        hardware_config = detect_hardware()
        add_log(f"✅ Hardware detected: {hardware_config.device} (batch_size: {hardware_config.batch_size})")
        
        # Initialize SeaweedFS storage
        add_log("🌊 Initializing SeaweedFS connection...")
        storage = SeaweedStorage()
        add_log("✅ SeaweedFS storage initialized")
        
        # Show configuration
        add_log("📋 Loading configuration...")
        show_config()
        config_valid = validate_config()
        if config_valid:
            add_log("✅ Configuration validation passed")
        else:
            add_log("⚠️ Configuration has warnings", "warning")
        
        add_log("🎉 YakHack API Server ready!")
        
    except Exception as e:
        add_log(f"❌ Startup failed: {str(e)}", "error")
        raise

# Helper functions for episode scanning (moved before endpoints that use them)
def extract_podcast_name_from_path(mp3_path: str) -> str:
    """Extract podcast name from file path (moved here for API use)."""
    try:
        from urllib.parse import unquote
        path_parts = mp3_path.replace('\\', '/').split('/')
        
        if len(path_parts) >= 2:
            podcast_dir = path_parts[-2]
            decoded_name = unquote(podcast_dir)
            return decoded_name
        else:
            import os
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            return filename
            
    except Exception as e:
        import os
        filename = os.path.splitext(os.path.basename(mp3_path))[0]
        return filename

async def check_for_new_episodes(mp3_files: List[Dict]) -> List[Dict]:
    """
    Check which MP3 files are new (not already in OpenSearch).
    
    Args:
        mp3_files: List of MP3 file info from SeaweedFS
        
    Returns:
        List of new files that need processing
    """
    new_files = []
    
    add_log(f"🔍 Checking {len(mp3_files)} files against OpenSearch...")
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        
        try:
            # Generate episode ID (same logic as main.py)
            # For this we need to extract metadata, but we can do it efficiently
            
            # Option 1: Generate ID based on file path only (faster)
            episode_id = generate_episode_id(file_path, None)
            
            # Check if episode exists in OpenSearch
            exists = check_episode_exists(episode_id)
            
            if not exists:
                new_files.append(file_info)
                if i <= 10:  # Log first 10 for debugging
                    add_log(f"   🆕 New file: {file_path}")
            else:
                if i <= 10:  # Log first 10 for debugging
                    add_log(f"   ✅ Exists: {file_path}")
            
            # Progress logging
            if i % 50 == 0:
                add_log(f"   📊 Checked {i}/{len(mp3_files)} files...")
                
        except Exception as e:
            add_log(f"   ⚠️ Error checking {file_path}: {str(e)}", "warning")
            # If we can't check, assume it's new to be safe
            new_files.append(file_info)
    
    add_log(f"✅ Check complete: {len(new_files)} new files found")
    return new_files

async def run_new_episodes_scan(new_files: List[Dict], bucket: str, input_prefix: str, with_speaker_assignment: bool):
    """Run scanning and processing of new episodes only."""
    global processing_status, hardware_config
    
    processing_status.update({
        "is_processing": True,
        "current_file": None,
        "progress": {
            "total_files": len(new_files),
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "scanning"
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None
    })
    
    try:
        add_log(f"🔍 Starting scan processing: {len(new_files)} new episodes")
        processing_status["progress"]["current_stage"] = "processing"
        
        processed_count = 0
        failed_count = 0
        
        for i, file_info in enumerate(new_files, 1):
            file_path = file_info['path']
            file_name = file_info['name']
            
            try:
                # Update current file status
                processing_status["current_file"] = file_path
                processing_status["progress"]["current_stage"] = f"processing {i}/{len(new_files)}"
                
                add_log(f"🎵 [{i}/{len(new_files)}] Processing: {file_name}")
                
                # Calculate estimated completion
                if i > 1:
                    elapsed = (datetime.now() - datetime.fromisoformat(processing_status["start_time"])).total_seconds()
                    avg_time_per_file = elapsed / (i - 1)
                    remaining_files = len(new_files) - i + 1
                    eta_seconds = remaining_files * avg_time_per_file
                    eta = datetime.now().timestamp() + eta_seconds
                    processing_status["estimated_completion"] = datetime.fromtimestamp(eta).isoformat()
                
                # Process the file (run in thread to avoid blocking)
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor() as executor:
                    await loop.run_in_executor(
                        executor,
                        process,
                        file_path,
                        with_speaker_assignment,
                        hardware_config
                    )
                
                processed_count += 1
                processing_status["progress"]["processed_files"] = processed_count
                add_log(f"✅ [{i}/{len(new_files)}] Successfully processed: {file_name}")
                
            except Exception as e:
                failed_count += 1
                processing_status["progress"]["failed_files"] = failed_count
                processing_status["last_error"] = str(e)
                add_log(f"❌ [{i}/{len(new_files)}] Failed to process {file_name}: {str(e)}", "error")
                
                # Continue processing other files even if one fails
                continue
        
        # Final summary
        processing_status["progress"]["current_stage"] = "completed"
        
        add_log(f"🎯 Scan processing completed:")
        add_log(f"   ✅ Successfully processed: {processed_count}")
        add_log(f"   ❌ Failed: {failed_count}")
        add_log(f"   📊 Success rate: {(processed_count/(processed_count+failed_count)*100):.1f}%" if (processed_count+failed_count) > 0 else "   📊 No files processed")
        
    except Exception as e:
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        add_log(f"❌ Scan processing failed: {str(e)}", "error")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Overall system health check."""
    try:
        # Check all components
        opensearch_ok, opensearch_msg = test_opensearch_connection()
        ollama_ok = check_ollama_and_models()
        
        # Test SeaweedFS
        seaweed_ok = True
        seaweed_msg = "Connected"
        try:
            test_files = storage.list_files_s3("")
            seaweed_msg = f"Connected ({len(test_files)} files visible)"
        except Exception as e:
            seaweed_ok = False
            seaweed_msg = str(e)
        
        # Determine overall status
        all_ok = opensearch_ok and ollama_ok and seaweed_ok
        status = "healthy" if all_ok else "degraded"
        
        return HealthResponse(
            status=status,
            message="All systems operational" if all_ok else "Some systems have issues",
            timestamp=datetime.now().isoformat(),
            details={
                "opensearch": {"status": "ok" if opensearch_ok else "error", "message": opensearch_msg},
                "ollama": {"status": "ok" if ollama_ok else "error", "message": "Connected" if ollama_ok else "Not available"},
                "seaweedfs": {"status": "ok" if seaweed_ok else "error", "message": seaweed_msg},
                "processing": {"active": processing_status["is_processing"]}
            }
        )
    except Exception as e:
        add_log(f"❌ Health check failed: {str(e)}", "error")
        return HealthResponse(
            status="error",
            message=f"Health check failed: {str(e)}",
            timestamp=datetime.now().isoformat()
        )

@app.get("/health/opensearch", response_model=HealthResponse)
async def health_opensearch():
    """OpenSearch connection health check."""
    try:
        is_healthy, message = test_opensearch_connection()
        
        details = None
        if is_healthy:
            try:
                # Get additional OpenSearch info
                client, _, _, _ = init_open_search()
                cluster_health = client.cluster.health()
                indices_info = client.cat.indices(format="json")
                
                details = {
                    "cluster_status": cluster_health.get("status"),
                    "cluster_name": cluster_health.get("cluster_name"),
                    "number_of_nodes": cluster_health.get("number_of_nodes"),
                    "indices_count": len(indices_info) if indices_info else 0
                }
            except Exception as e:
                details = {"info_error": str(e)}
        
        return HealthResponse(
            status="healthy" if is_healthy else "error",
            message=message,
            timestamp=datetime.now().isoformat(),
            details=details
        )
    except Exception as e:
        return HealthResponse(
            status="error",
            message=f"OpenSearch health check failed: {str(e)}",
            timestamp=datetime.now().isoformat()
        )

@app.get("/health/ollama", response_model=HealthResponse)
async def health_ollama():
    """Ollama connection health check."""
    try:
        import ollama
        
        # Test Ollama connection
        is_healthy = check_ollama_and_models()
        
        details = None
        if is_healthy:
            try:
                # Get available models
                models_response = ollama.list()
                models = models_response.get("models", [])
                
                details = {
                    "available_models": [model.get("name") for model in models],
                    "model_count": len(models)
                }
            except Exception as e:
                details = {"models_error": str(e)}
        
        return HealthResponse(
            status="healthy" if is_healthy else "error",
            message="Ollama service available" if is_healthy else "Ollama service unavailable",
            timestamp=datetime.now().isoformat(),
            details=details
        )
    except Exception as e:
        return HealthResponse(
            status="error",
            message=f"Ollama health check failed: {str(e)}",
            timestamp=datetime.now().isoformat()
        )

@app.get("/health/seaweedfs", response_model=HealthResponse)
async def health_seaweedfs():
    """SeaweedFS connection health check."""
    try:
        # Test basic connectivity
        files = storage.list_files_s3("")
        
        # Get some statistics
        mp3_files = storage.find_files_recursive(file_extensions=['.mp3'])
        
        details = {
            "total_files": len(files),
            "mp3_files": len(mp3_files),
            "connection_method": "S3 API" if storage.s3_available else "Filer API",
            "bucket": storage.bucket,
            "filer_url": storage.filer_url
        }
        
        return HealthResponse(
            status="healthy",
            message=f"SeaweedFS connected ({len(files)} files, {len(mp3_files)} MP3s)",
            timestamp=datetime.now().isoformat(),
            details=details
        )
    except Exception as e:
        return HealthResponse(
            status="error",
            message=f"SeaweedFS connection failed: {str(e)}",
            timestamp=datetime.now().isoformat()
        )

# Hardware information endpoint
@app.get("/hardware", response_model=HardwareResponse)
async def get_hardware():
    """Get hardware configuration and capabilities."""
    try:
        if not hardware_config:
            hw = detect_hardware()
        else:
            hw = hardware_config
        
        # Get additional system info
        import psutil
        
        # GPU memory info
        gpu_memory = None
        if hw.device == "cuda":
            try:
                import torch
                if torch.cuda.is_available():
                    gpu_memory = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            except:
                pass
        
        return HardwareResponse(
            device=hw.device,
            batch_size=hw.batch_size,
            compute_type=hw.compute_type,
            gpu_memory_gb=gpu_memory,
            cpu_cores=psutil.cpu_count(),
            ram_gb=psutil.virtual_memory().total / (1024**3),
            detected_at=datetime.now().isoformat()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hardware detection failed: {str(e)}")

# Processing endpoints
@app.post("/process/file")
async def process_file(request: ProcessFileRequest, background_tasks: BackgroundTasks):
    """Process a single MP3 file."""
    if processing_status["is_processing"]:
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        # Validate file exists
        if not storage.file_exists(request.file_path):
            raise HTTPException(status_code=404, detail=f"File not found: {request.file_path}")
        
        # Start background processing
        background_tasks.add_task(
            run_single_file_processing,
            request.file_path,
            request.with_speaker_assignment
        )
        
        add_log(f"🎵 Started processing file: {request.file_path}")
        
        return {
            "message": "File processing started",
            "file_path": request.file_path,
            "with_speaker_assignment": request.with_speaker_assignment,
            "status": "started"
        }
    except Exception as e:
        add_log(f"❌ Failed to start file processing: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/process/all")
async def process_all_files(request: ProcessAllRequest, background_tasks: BackgroundTasks):
    """Process all MP3 files from SeaweedFS."""
    if processing_status["is_processing"]:
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        # Get file count for progress tracking
        mp3_files = storage.find_files_recursive(
            dir_path=request.input_prefix,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            raise HTTPException(status_code=404, detail="No MP3 files found")
        
        # Start background processing
        background_tasks.add_task(
            run_batch_processing,
            request.bucket,
            request.input_prefix,
            request.with_speaker_assignment
        )
        
        add_log(f"🎵 Started batch processing: {len(mp3_files)} files")
        
        return {
            "message": "Batch processing started",
            "bucket": request.bucket,
            "input_prefix": request.input_prefix,
            "with_speaker_assignment": request.with_speaker_assignment,
            "total_files": len(mp3_files),
            "status": "started"
        }
    except Exception as e:
        add_log(f"❌ Failed to start batch processing: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scan")
async def scan_for_new_episodes(background_tasks: BackgroundTasks, 
                                bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                                input_prefix: str = Query("", description="Directory prefix to scan"),
                                with_speaker_assignment: bool = Query(True, description="Enable speaker diarization")):
    """
    Scan for new episodes and process them (equivalent to running main.py).
    
    This endpoint replicates the functionality of the main.py script:
    - Scans SeaweedFS for MP3 files
    - Checks for duplicates in OpenSearch
    - Processes only new episodes
    - Provides detailed progress tracking
    """
    if processing_status["is_processing"]:
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        add_log(f"🔍 Starting scan for new episodes in {bucket}/{input_prefix}")
        
        # Get all MP3 files from SeaweedFS
        mp3_files = storage.find_files_recursive(
            dir_path=input_prefix,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            return {
                "message": "No MP3 files found in SeaweedFS",
                "bucket": bucket,
                "input_prefix": input_prefix,
                "total_files": 0,
                "status": "completed"
            }
        
        add_log(f"📋 Found {len(mp3_files)} MP3 files in SeaweedFS")
        
        # Check which files are new (not in OpenSearch)
        new_files = await check_for_new_episodes(mp3_files)
        
        if not new_files:
            add_log("✅ No new episodes found - all files already processed")
            return {
                "message": "No new episodes found - all files already processed",
                "bucket": bucket,
                "input_prefix": input_prefix,
                "total_files": len(mp3_files),
                "new_files": 0,
                "status": "completed"
            }
        
        add_log(f"🆕 Found {len(new_files)} new episodes to process")
        
        # Start background processing of only new files
        background_tasks.add_task(
            run_new_episodes_scan,
            new_files,
            bucket,
            input_prefix,
            with_speaker_assignment
        )
        
        return {
            "message": f"Scan started - processing {len(new_files)} new episodes",
            "bucket": bucket,
            "input_prefix": input_prefix,
            "total_files": len(mp3_files),
            "new_files": len(new_files),
            "existing_files": len(mp3_files) - len(new_files),
            "with_speaker_assignment": with_speaker_assignment,
            "status": "started"
        }
        
    except Exception as e:
        add_log(f"❌ Failed to start episode scan: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/scan/preview")
async def preview_scan(bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                      input_prefix: str = Query("", description="Directory prefix to scan")):
    """
    Preview what files would be processed in a scan without actually processing them.
    
    This is useful to see what new episodes are available before starting processing.
    """
    try:
        add_log(f"👀 Previewing scan for {bucket}/{input_prefix}")
        
        # Get all MP3 files from SeaweedFS
        mp3_files = storage.find_files_recursive(
            dir_path=input_prefix,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            return {
                "message": "No MP3 files found",
                "bucket": bucket,
                "input_prefix": input_prefix,
                "total_files": 0,
                "new_files": [],
                "existing_files": []
            }
        
        # Check which files are new
        new_files = await check_for_new_episodes(mp3_files)
        existing_files = [f for f in mp3_files if f not in new_files]
        
        # Format file information
        new_file_info = []
        for file_info in new_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            new_file_info.append({
                "path": file_info['path'],
                "name": file_info['name'],
                "size_mb": round(size_mb, 1),
                "podcast_name": extract_podcast_name_from_path(file_info['path'])
            })
        
        existing_file_info = []
        for file_info in existing_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            existing_file_info.append({
                "path": file_info['path'],
                "name": file_info['name'],
                "size_mb": round(size_mb, 1),
                "podcast_name": extract_podcast_name_from_path(file_info['path'])
            })
        
        # Group by podcast
        new_by_podcast = {}
        for file_info in new_file_info:
            podcast = file_info['podcast_name']
            if podcast not in new_by_podcast:
                new_by_podcast[podcast] = []
            new_by_podcast[podcast].append(file_info)
        
        add_log(f"📊 Scan preview: {len(new_files)} new, {len(existing_files)} existing")
        
        return {
            "message": f"Found {len(mp3_files)} total files ({len(new_files)} new, {len(existing_files)} existing)",
            "bucket": bucket,
            "input_prefix": input_prefix,
            "summary": {
                "total_files": len(mp3_files),
                "new_files": len(new_files),
                "existing_files": len(existing_files),
                "podcasts_with_new_episodes": len(new_by_podcast)
            },
            "new_files": new_file_info,
            "existing_files": existing_file_info[:10],  # Limit to first 10 for brevity
            "new_by_podcast": new_by_podcast
        }
        
    except Exception as e:
        add_log(f"❌ Scan preview failed: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/status", response_model=ProcessingStatusResponse)
async def get_processing_status():
    """Get current processing status."""
    return ProcessingStatusResponse(**processing_status)

@app.get("/logs")
async def get_logs(limit: int = Query(100, description="Number of recent logs to return")):
    """Get recent processing logs."""
    try:
        recent_logs = processing_logs[-limit:] if limit > 0 else processing_logs
        return {
            "logs": recent_logs,
            "total_logs": len(processing_logs),
            "limit": limit
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get logs: {str(e)}")

@app.get("/logs/stream")
async def stream_logs():
    """Stream logs in real-time using Server-Sent Events."""
    def log_generator():
        last_index = len(processing_logs)
        while True:
            # Check for new logs
            if len(processing_logs) > last_index:
                new_logs = processing_logs[last_index:]
                for log in new_logs:
                    yield f"data: {json.dumps(log)}\n\n"
                last_index = len(processing_logs)
            
            time.sleep(1)  # Check every second
    
    return StreamingResponse(log_generator(), media_type="text/plain")

# Helper functions for episode scanning
async def check_for_new_episodes(mp3_files: List[Dict]) -> List[Dict]:
    """
    Check which MP3 files are new (not already in OpenSearch).
    
    Args:
        mp3_files: List of MP3 file info from SeaweedFS
        
    Returns:
        List of new files that need processing
    """
    from opensearch import check_episode_exists
    from main import generate_episode_id, extract_metadata_with_original_path
    import tempfile
    
    new_files = []
    
    add_log(f"🔍 Checking {len(mp3_files)} files against OpenSearch...")
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        
        try:
            # Generate episode ID (same logic as main.py)
            # For this we need to extract metadata, but we can do it efficiently
            
            # Option 1: Generate ID based on file path only (faster)
            episode_id = generate_episode_id(file_path, None)
            
            # Check if episode exists in OpenSearch
            exists = check_episode_exists(episode_id)
            
            if not exists:
                new_files.append(file_info)
                if i <= 10:  # Log first 10 for debugging
                    add_log(f"   🆕 New file: {file_path}")
            else:
                if i <= 10:  # Log first 10 for debugging
                    add_log(f"   ✅ Exists: {file_path}")
            
            # Progress logging
            if i % 50 == 0:
                add_log(f"   📊 Checked {i}/{len(mp3_files)} files...")
                
        except Exception as e:
            add_log(f"   ⚠️ Error checking {file_path}: {str(e)}", "warning")
            # If we can't check, assume it's new to be safe
            new_files.append(file_info)
    
    add_log(f"✅ Check complete: {len(new_files)} new files found")
    return new_files

def extract_podcast_name_from_path(mp3_path: str) -> str:
    """Extract podcast name from file path (moved here for API use)."""
    try:
        from urllib.parse import unquote
        path_parts = mp3_path.replace('\\', '/').split('/')
        
        if len(path_parts) >= 2:
            podcast_dir = path_parts[-2]
            decoded_name = unquote(podcast_dir)
            return decoded_name
        else:
            import os
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            return filename
            
    except Exception as e:
        import os
        filename = os.path.splitext(os.path.basename(mp3_path))[0]
        return filename

async def run_new_episodes_scan(new_files: List[Dict], bucket: str, input_prefix: str, with_speaker_assignment: bool):
    """Run scanning and processing of new episodes only."""
    global processing_status, hardware_config
    
    processing_status.update({
        "is_processing": True,
        "current_file": None,
        "progress": {
            "total_files": len(new_files),
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "scanning"
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None
    })
    
    try:
        add_log(f"🔍 Starting scan processing: {len(new_files)} new episodes")
        processing_status["progress"]["current_stage"] = "processing"
        
        processed_count = 0
        failed_count = 0
        
        for i, file_info in enumerate(new_files, 1):
            file_path = file_info['path']
            file_name = file_info['name']
            
            try:
                # Update current file status
                processing_status["current_file"] = file_path
                processing_status["progress"]["current_stage"] = f"processing {i}/{len(new_files)}"
                
                add_log(f"🎵 [{i}/{len(new_files)}] Processing: {file_name}")
                
                # Calculate estimated completion
                if i > 1:
                    elapsed = (datetime.now() - datetime.fromisoformat(processing_status["start_time"])).total_seconds()
                    avg_time_per_file = elapsed / (i - 1)
                    remaining_files = len(new_files) - i + 1
                    eta_seconds = remaining_files * avg_time_per_file
                    eta = datetime.now().timestamp() + eta_seconds
                    processing_status["estimated_completion"] = datetime.fromtimestamp(eta).isoformat()
                
                # Process the file (run in thread to avoid blocking)
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor() as executor:
                    await loop.run_in_executor(
                        executor,
                        process,
                        file_path,
                        with_speaker_assignment,
                        hardware_config
                    )
                
                processed_count += 1
                processing_status["progress"]["processed_files"] = processed_count
                add_log(f"✅ [{i}/{len(new_files)}] Successfully processed: {file_name}")
                
            except Exception as e:
                failed_count += 1
                processing_status["progress"]["failed_files"] = failed_count
                processing_status["last_error"] = str(e)
                add_log(f"❌ [{i}/{len(new_files)}] Failed to process {file_name}: {str(e)}", "error")
                
                # Continue processing other files even if one fails
                continue
        
        # Final summary
        processing_status["progress"]["current_stage"] = "completed"
        
        add_log(f"🎯 Scan processing completed:")
        add_log(f"   ✅ Successfully processed: {processed_count}")
        add_log(f"   ❌ Failed: {failed_count}")
        add_log(f"   📊 Success rate: {(processed_count/(processed_count+failed_count)*100):.1f}%" if (processed_count+failed_count) > 0 else "   📊 No files processed")
        
    except Exception as e:
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        add_log(f"❌ Scan processing failed: {str(e)}", "error")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None
async def run_single_file_processing(file_path: str, with_speaker_assignment: bool):
    """Run single file processing in background."""
    global processing_status, hardware_config
    
    processing_status.update({
        "is_processing": True,
        "current_file": file_path,
        "progress": {
            "total_files": 1,
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "starting"
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None
    })
    
    try:
        add_log(f"🎵 Processing single file: {file_path}")
        processing_status["progress"]["current_stage"] = "processing"
        
        # Run in thread to avoid blocking
        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor() as executor:
            await loop.run_in_executor(
                executor,
                process,
                file_path,
                with_speaker_assignment,
                hardware_config
            )
        
        processing_status["progress"]["processed_files"] = 1
        processing_status["progress"]["current_stage"] = "completed"
        add_log(f"✅ Successfully processed: {file_path}")
        
    except Exception as e:
        processing_status["progress"]["failed_files"] = 1
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        add_log(f"❌ Failed to process {file_path}: {str(e)}", "error")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None

async def run_batch_processing(bucket: str, input_prefix: str, with_speaker_assignment: bool):
    """Run batch processing in background (simplified version)."""
    global processing_status, hardware_config
    
    processing_status.update({
        "is_processing": True,
        "current_file": None,
        "progress": {
            "total_files": 0,
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "starting"
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None
    })
    
    try:
        add_log(f"🎵 Starting batch processing from {bucket}/{input_prefix}")
        processing_status["progress"]["current_stage"] = "scanning"
        
        # Get all MP3 files
        mp3_files = storage.find_files_recursive(
            dir_path=input_prefix,
            file_extensions=['.mp3']
        )
        
        processing_status["progress"]["total_files"] = len(mp3_files)
        
        if not mp3_files:
            add_log("❌ No MP3 files found")
            processing_status["progress"]["current_stage"] = "completed"
            return
        
        add_log(f"📋 Found {len(mp3_files)} MP3 files to process")
        processing_status["progress"]["current_stage"] = "processing"
        
        processed_count = 0
        failed_count = 0
        
        # Process each file
        for i, file_info in enumerate(mp3_files, 1):
            file_path = file_info['path']
            file_name = file_info['name']
            
            try:
                processing_status["current_file"] = file_path
                processing_status["progress"]["current_stage"] = f"processing {i}/{len(mp3_files)}"
                
                add_log(f"🎵 [{i}/{len(mp3_files)}] Processing: {file_name}")
                
                # Process file in thread
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor() as executor:
                    await loop.run_in_executor(
                        executor,
                        process,
                        file_path,
                        with_speaker_assignment,
                        hardware_config
                    )
                
                processed_count += 1
                processing_status["progress"]["processed_files"] = processed_count
                add_log(f"✅ [{i}/{len(mp3_files)}] Successfully processed: {file_name}")
                
            except Exception as e:
                failed_count += 1
                processing_status["progress"]["failed_files"] = failed_count
                processing_status["last_error"] = str(e)
                add_log(f"❌ [{i}/{len(mp3_files)}] Failed to process {file_name}: {str(e)}", "error")
                continue
        
        processing_status["progress"]["current_stage"] = "completed"
        add_log(f"✅ Batch processing completed: {processed_count} success, {failed_count} failed")
        
    except Exception as e:
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        add_log(f"❌ Batch processing failed: {str(e)}", "error")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None

# Configuration endpoints
@app.get("/config")
async def get_config():
    """Get current configuration."""
    try:
        from config import (
            OPENSEARCH_ENDPOINT, OPENSEARCH_PORT,
            SEAWEED_FILER_URL, SEAWEED_BUCKET,
            HUGGING_FACE_TOKEN
        )
        
        return {
            "opensearch": {
                "endpoint": OPENSEARCH_ENDPOINT,
                "port": OPENSEARCH_PORT
            },
            "seaweedfs": {
                "filer_url": SEAWEED_FILER_URL,
                "bucket": SEAWEED_BUCKET,
                "s3_available": storage.s3_available if storage else False
            },
            "ai": {
                "hugging_face_configured": bool(HUGGING_FACE_TOKEN)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get config: {str(e)}")

# Root endpoint
@app.get("/")
async def root():
    """API root endpoint with basic information."""
    return {
        "name": "YakHack API",
        "version": "1.4.0",
        "description": "AI-powered podcast transcription and analysis",
        "status": "running",
        "timestamp": datetime.now().isoformat(),
        "endpoints": {
            "health": "/health",
            "hardware": "/hardware",
            "processing": "/process/*",
            "scan": "/scan",
            "status": "/status",
            "logs": "/logs",
            "docs": "/docs"
        }
    }

# CLI interface
def main():
    """Main CLI interface for the API server."""
    import argparse
    
    parser = argparse.ArgumentParser(description="YakHack API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    parser.add_argument("--workers", type=int, default=1, help="Number of worker processes")
    
    args = parser.parse_args()
    
    print("🚀 Starting YakHack API Server...")
    print(f"   Host: {args.host}")
    print(f"   Port: {args.port}")
    print(f"   Debug: {args.debug}")
    print(f"   Workers: {args.workers}")
    print()
    print(f"📖 API Documentation: http://{args.host}:{args.port}/docs")
    print(f"🔍 Health Check: http://{args.host}:{args.port}/health")
    print()
    
    # Run the server
    uvicorn.run(
        "api_server:app",
        host=args.host,
        port=args.port,
        reload=args.debug,
        workers=args.workers if not args.debug else 1,
        log_level="debug" if args.debug else "info"
    )

if __name__ == "__main__":
    main()