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
- GET /podcasts - Podcasts with episode counts
- GET /podcasts/{podcast_name}/episodes - A podcast's episodes, newest first
- GET /episodes/{episode_id} - One episode with its full transcript
- POST /podcasts - Define a new podcast
- POST /podcasts/{podcast_name}/episodes - Upload an audio file and queue it for processing
- GET /jobs - Upload and reprocess jobs with the processing status
- POST /episodes/{episode_id}/reprocess - Queue an episode to be transcribed again
- DELETE /episodes/{episode_id} - Delete an episode (and optionally its audio file)

Usage:
    python api_server.py [--host 0.0.0.0] [--port 8000] [--debug]
"""

import os
import sys
import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import asdict
import asyncio
from concurrent.futures import ThreadPoolExecutor
import argparse

import tempfile
import hashlib
from runner.provenance import episode_provenance
from main import extract_metadata_with_original_path, apply_post_processing_cleanup, mark_single_speaker, speaker_identities
from runner.segment_index import index_result_segments_logged
from runner.auth import Principal, get_authenticator, require, signed_in
from runner.access import (
    Access,
    TeamPermissionError,
    TeamValidationError,
    is_visible,
    teams_for_new_podcast,
    validate_teams,
    visible_podcasts,
)
from opensearch import insert_segment
from transcription import get_transcription_progress, reset_transcription_progress, runTranscribe
from summarization import categorize_podcast_enhanced, summarize_episode_with_statements, summarize_speaker_opinion_from_transcript
from metadata import find_podcast_entry
from typesavtey import Result, EpisodeSummary, PodcastEntry
from dataclasses import asdict
from config import OLLAMA_ENDPOINT
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query, UploadFile, File, Form
from fastapi.responses import Response, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from logger import logger, log_manager, load_logs_from_file

processing_status = {
    "is_processing": False,
    "current_file": None,
    "progress": {
        "total_files": 0,
        "processed_files": 0,
        "failed_files": 0,
        "current_stage": "idle",
        "transcription": get_transcription_progress(),
    },
    "start_time": None,
    "estimated_completion": None,
    "last_error": None
}

processing_logs = []
hardware_config = None
storage = None


def get_speaker_profile_manager():
    from runner.speaker_profiles import SpeakerProfileManager

    return SpeakerProfileManager(storage=storage)

try:
    from opensearch import check_episode_exists
    from main import process, generate_episode_id
    logger.info(" All YakHack modules imported successfully")
except ImportError as e:
    logger.error(f" Failed to import YakHack modules: {e}")
    sys.exit(1)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan event handler for startup and shutdown."""
    global hardware_config, storage
    
    logger.info(" YakHack API Server starting up...")

    # Refuse to start with sign-in settings that cannot work, before anything else.
    auth = get_authenticator()
    if auth.settings.enabled:
        logger.info(f" Sign-in: Keycloak realm {auth.settings.issuer}, API client {auth.settings.audience}")
    else:
        logger.warning(" Sign-in is OFF (AUTH_MODE=off): every request acts as an admin. Only for a laptop.")

    try:
        from runner.statements import judge_hint, judge_model, total_ram_gb

        hint = judge_hint(judge_model(), total_ram_gb())
        if hint:
            logger.warning(" " + hint)
    except Exception as exc:  # a hint must never stop the server
        logger.debug(f"judge hint skipped: {exc}")
    
    try:
        from hardware import HardwareDetector
        from seaweed_storage import SeaweedStorage
        from config import show_config, validate_config, OLLAMA_ENDPOINT
        
        logger.info(" Detecting hardware configuration...")
        detector = HardwareDetector()
        hardware_config = detector.detect_all()
        logger.info(" Hardware detected: {hardware_config.device} (batch_size: {hardware_config.batch_size})")
        
        logger.info(" Initializing SeaweedFS connection...")
        storage = SeaweedStorage()
        seaweed_status = storage.validate_setup()
        if seaweed_status["bucket_ok"]:
            logger.info(" SeaweedFS storage initialized")
        else:
            # Audio storage is needed for uploads and playback, not for browsing
            # transcripts or asking questions: keep serving, and let
            # /health/seaweedfs report the problem.
            logger.warning(
                f" SeaweedFS is unavailable; uploads and audio playback will fail until it is reachable: "
                f"{'; '.join(seaweed_status['errors'])}"
            )
        
        logger.info(" Loading configuration...")
        show_config()
        config_valid = validate_config()
        if config_valid:
            logger.info(" Configuration validation passed")
        else:
            logger.warning(" Configuration has warnings")
        
        from config import LLM_BASE_URL, LLM_USES_OLLAMA
        if LLM_USES_OLLAMA:
            logger.info(f" Waiting for Ollama service at {OLLAMA_ENDPOINT}...")
            from setup_ollama import ensure_ollama_ready

            if ensure_ollama_ready(max_retries=20, retry_delay=3):
                logger.info(" Ollama is ready and has the models the settings name")
            else:
                logger.warning(" Ollama or a model is missing - summaries and questions may not work")
        else:
            from runner.llm import check_llm_connection
            reachable, message = check_llm_connection()
            if reachable:
                logger.info(f" {message} at {LLM_BASE_URL}")
            else:
                logger.warning(f" {message} - summaries and questions will not work")
        
        import model_catalog
        try:
            model_catalog.require(model_catalog.whisper_model(), model_catalog.diarization_model(), model_catalog.embedding_model())
        except model_catalog.ModelNotInstalled as exc:
            logger.warning(f" {exc}")

        job_queue.start()
        logger.info(" YakHack API Server ready!")
        
    except Exception as e:
        logger.error(f" Startup failed: {str(e)}")
        raise
    
    yield
    
    logger.info(" YakHack API Server shutting down...")
    await job_queue.stop()
    
    if processing_status["is_processing"]:
        logger.warning(" Server shutting down while processing is active")
    
    logger.info(" YakHack API Server shutdown complete")

app = FastAPI(
    title="YakHack API",
    description="AI-powered transcription and analysis of recordings for research and teaching",
    version="1.4.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# The web app reaches the API through its own origin (/api proxy); other
# browser origins must be listed. Tokens travel in the Authorization header,
# never in cookies, so credentials are not allowed cross-origin.
_cors_origins = [o.strip() for o in os.getenv("CORS_ALLOW_ORIGINS", "").split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type", "X-YakHack-Service-Token"],
    )


def _login_page_settings() -> Dict[str, Any]:
    """
    What the sign-in page shows (dateo LoginPage): the instance identity and
    the optional login notice. Public by design, so it holds nothing secret.

        YAKHACK_INSTANCE_NAME        e.g. "YakHack · Newsroom" (default "YakHack")
        AUTH_PROVIDER_NAME           e.g. "Microsoft Entra ID" (default "Keycloak")
        YAKHACK_LOGIN_NOTICE_TITLE   bold first line of the notice, e.g. "Authorized use only"
        YAKHACK_LOGIN_NOTICE         its text, at most three lines (shown only when set)
        YAKHACK_DOCS_URL             link in the footer (shown only when set)
    """
    notice_text = "\n".join(os.getenv("YAKHACK_LOGIN_NOTICE", "").strip().splitlines()[:3])[:400]
    notice_title = os.getenv("YAKHACK_LOGIN_NOTICE_TITLE", "").strip()[:80]
    return {
        "instance": {"name": os.getenv("YAKHACK_INSTANCE_NAME", "").strip()[:80] or "YakHack", "version": app.version},
        "provider": os.getenv("AUTH_PROVIDER_NAME", "").strip()[:60] or "Keycloak",
        "notice": {"title": notice_title, "text": notice_text} if (notice_title or notice_text) else None,
        "docs_url": os.getenv("YAKHACK_DOCS_URL", "").strip() or None,
    }


# Access log (runner/audit.py): changes, refusals and questions, written in the background.
from runner.audit import AuditMiddleware, get_audit_log

app.add_middleware(AuditMiddleware)



def _speaker_identity_fields(identity: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """A speaker's role and how the name came about, as main.process stores them (accuracy plan, slice 3)."""
    if not identity:
        return {}
    return {"role": identity.get("role", "regular"), "identification": identity}

@app.get("/audit", dependencies=[require("admin")])
async def list_audit_events(
    person: Optional[str] = Query(None, description="username, name or subject"),
    outcome: Optional[str] = Query(None, pattern="^(allowed|denied|failed)$"),
    action: Optional[str] = Query(None, max_length=80),
    before: Optional[str] = Query(None, description="continue after this timestamp (next_before of the last page)"),
    size: int = Query(50, ge=1, le=200),
):
    """The access log, newest first (admins only)."""
    try:
        return await asyncio.to_thread(
            get_audit_log().search, person=person, outcome=outcome, action=action, before=before, size=size
        )
    except Exception as exc:
        logger.error(f" /audit failed: {exc}")
        raise HTTPException(status_code=503, detail=f"The access log could not be loaded. {exc}")


@app.get("/auth/config")
async def auth_config():
    """What the web app needs to start a sign-in and draw the sign-in page (public: no secrets)."""
    settings = get_authenticator().settings
    page = _login_page_settings()
    if not settings.enabled:
        return {"mode": "off", **page}
    return {
        "mode": "oidc",
        "issuer": settings.issuer,
        "client_id": settings.web_client_id,
        "scope": "openid profile email",
        **page,
    }


@app.get("/auth/me")
async def auth_me(principal: Principal = signed_in()):
    """The signed-in person and their YakHack role, as the API sees them."""
    return principal.public()

processing_status = {
    "is_processing": False,
    "current_file": None,
    "progress": {
        "total_files": 0,
        "processed_files": 0,
        "failed_files": 0,
        "current_stage": "idle",
        "transcription": get_transcription_progress(),
    },
    "start_time": None,
    "estimated_completion": None,
    "last_error": None
}

processing_logs = []
hardware_config = None
storage = None

class ProcessFileRequest(BaseModel):
    file_path: str
    with_speaker_assignment: Optional[bool] = True
    with_ai_summary: Optional[bool] = True
    display_name: str

class ProcessAllRequest(BaseModel):
    bucket: str = "yakhack"
    input_prefix: str = ""
    with_speaker_assignment: Optional[bool] = True
    with_ai_summary: Optional[bool] = True
    display_name: str

class HealthResponse(BaseModel):
    status: str
    message: str
    timestamp: str
    details: Optional[Dict[str, Any]] = None

class HardwareResponse(BaseModel):
    device: str
    accelerator_kind: str
    accelerator_backend: str
    accelerator_name: str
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


class SpeakerNameUpdateRequest(BaseModel):
    name: str
    actor: str = "system"
    reason: str = "manual speaker rename"


class AssignmentReviewRequest(BaseModel):
    accepted: bool
    actor: str = "system"
    reason: str = "manual assignment review"


class SpeakerMergeRequest(BaseModel):
    primary_speaker_id: str
    secondary_speaker_id: str
    actor: str = "system"
    reason: str = "manual speaker merge"


class ReprocessRequest(BaseModel):
    actor: str = "system"
    reason: str = "manual reprocess"
    speaker_ids: Optional[List[str]] = None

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
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            return filename
            
    except Exception as e:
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
    
    logger.info(f" Checking {len(mp3_files)} files against OpenSearch...")
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        
        try:
            episode_id = generate_episode_id(file_path, None)
            
            exists = check_episode_exists(episode_id)
            
            if not exists:
                new_files.append(file_info)
                if i <= 10:
                    logger.info(f"   🆕 New file: {file_path}")
            else:
                if i <= 10:
                    logger.info(f"    Exists: {file_path}")
            
            if i % 50 == 0:
                logger.info(f"    Checked {i}/{len(mp3_files)} files...")
                
        except Exception as e:
            logger.info(f"    Error checking {file_path}: {str(e)}")
            new_files.append(file_info)
    
    logger.info(" Check complete: {len(new_files)} new files found")
    return new_files

async def run_force_file_processing(file_path: str, with_speaker_assignment: bool, display_name):
   """Run force processing for a single file (skip duplicate check)."""
   global processing_status, hardware_config
   
   processing_status.update({
       "is_processing": True,
       "current_file": file_path,
       "progress": {
           "total_files": 1,
           "processed_files": 0,
           "failed_files": 0,
           "current_stage": "force_processing"
       },
       "start_time": datetime.now().isoformat(),
       "estimated_completion": None,
       "last_error": None
   })
   
   try:
       logger.info(f" FORCE processing single file: {file_path}")
       processing_status["progress"]["current_stage"] = "processing"
       
       loop = asyncio.get_event_loop()
       with ThreadPoolExecutor() as executor:
           await loop.run_in_executor(
               executor,
               process_file_force,
               file_path,
               with_speaker_assignment,
               hardware_config,
               display_name
           )
       
       processing_status["progress"]["processed_files"] = 1
       processing_status["progress"]["current_stage"] = "completed"
       logger.info(" Successfully FORCE processed: {file_path}")
       
   except Exception as e:
       processing_status["progress"]["failed_files"] = 1
       processing_status["progress"]["current_stage"] = "failed"
       processing_status["last_error"] = str(e)
       logger.error(f" Failed to FORCE process {file_path}: {str(e)}")
   
   finally:
       processing_status["is_processing"] = False
       processing_status["current_file"] = None

def process_file_force(mp3_file_path, with_speaker_assignment, hw, display_name, episode_id=None, published_date=None):
    """
    Process a file in FORCE mode - skips duplicate checking and overwrites existing entries.
    This is a wrapper around the main process function that bypasses the existence check.

    episode_id: re-processing an existing episode keeps its id, so it is
    overwritten instead of stored a second time. (A new id is derived from the
    path, title, artist and date; without a date tag the date is the day of
    processing, so a fresh id would differ on another day.)
    published_date: the existing episode's date, kept when the file has no date tag.
    """
    logger.info(f" [FORCE] Processing: {mp3_file_path}")
    logger.warning(f" [FORCE] Skipping duplicate check - will overwrite existing entries")
       
    process_start_time = time.time()
    
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        
        logger.info(f" [FORCE] Downloading MP3 from SeaweedFS...")
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            logger.error(f" [FORCE] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        logger.info(f" [FORCE] MP3 downloaded ({len(mp3_content)} bytes)")
        
        logger.info(" [FORCE] Loading podcast metadata...")
        metadata = extract_metadata_with_original_path(local_mp3_path, mp3_file_path, display_name)
        if published_date and metadata.date == datetime.now().strftime("%Y-%m-%d"):
            # no date tag: keep the date the episode already had, not today's
            logger.info(f" [FORCE] Keeping the episode's date {published_date}")
            metadata.date = published_date
        
        logger.info(" [FORCE] Determining podcast from file path...")
        podcast_name_from_path = extract_podcast_name_from_path(mp3_file_path)
        logger.info(f" [FORCE] Extracted podcast name from path: '{podcast_name_from_path}'")
        
        podcast = find_podcast_entry(podcast_name_from_path)
        
        if not podcast and metadata.album and metadata.album != podcast_name_from_path:
            logger.warning(f" [FORCE] Podcast not found by path name, trying album metadata: '{metadata.album}'")
            podcast = find_podcast_entry(metadata.album)
        
        if not podcast:
            from typesavtey import PodcastEntry
            logger.info(f"🆕 [FORCE] Creating new podcast entry for: '{podcast_name_from_path}'")
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path,  
                description=f"Auto-generated entry for {podcast_name_from_path}",
                language="de",
                banner="",
                default_speakers=[]
            )
            with_speaker_assignment = False
            logger.warning(f" [FORCE] New podcast: speakers are separated but not named")
        else:
            logger.info(f" [FORCE] Found existing podcast: '{podcast.podcast_name}'")
        
        if episode_id:
            logger.info(f" [FORCE] Re-processing episode {episode_id} in place")
        else:
            episode_id = hashlib.sha256(f"{mp3_file_path}_{metadata.title}_{metadata.artist}_{metadata.date}".encode()).hexdigest()[:16]
            logger.info(f" [FORCE] Generated episode ID: {episode_id}")
        
        logger.warning(f" [FORCE] Skipping existence check - processing regardless")
        
        logger.info(f" [FORCE] Starting transcription...")
        separated = podcast.separate_speakers if podcast else True
        transcript = runTranscribe(local_mp3_path, separated, local_output_dir, hw, enable_post_processing=False, language=podcast.language if podcast else "de", engine=podcast.asr_engine if podcast else None)
        
        speaker_mapping = {}
        speaker_identity: Dict[str, Dict[str, Any]] = {}
        if not separated:
            mark_single_speaker(transcript)
        if separated and with_speaker_assignment and podcast and podcast.default_speakers:
            logger.info("🎭 [FORCE] Starting speaker identification...")
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, True)
        else:  # numbered, or the host of a single-speaker podcast (#33)
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, with_speaker_assignment, separated=separated)
        
        logger.info(" [FORCE] Applying cleanup...")
        transcript = apply_post_processing_cleanup(transcript, speaker_mapping)
        
        logger.info(" [FORCE] Analyzing content...")
        categorize = categorize_podcast_enhanced(transcript, use_opensearch_context=True, apply_speaker_merging=False)
        if not categorize:
            categorize = {"genre": "unknown", "topics": [], "public_persons": []}
        
        logger.info(" [FORCE] Generating summary...")
        episodeSummary, summaryStatements = summarize_episode_with_statements(transcript, podcast, metadata, bool(speaker_mapping), language=podcast.language if podcast else "de")
        
        speakers_section = []
        if speaker_mapping:
            speaker_summaries = summarize_speaker_opinion_from_transcript(transcript, speaker_mapping, episodeSummary)
            for speaker_id, speaker_name in speaker_mapping.items():
                summary = speaker_summaries.get(speaker_name, "")
                speakers_section.append({"id": speaker_id, "name": speaker_name, "summary": summary,
                                         **_speaker_identity_fields(speaker_identity.get(speaker_id))})
        
        result = Result(
            podcast=podcast,  
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary, statements=summaryStatements),
            categorize=categorize,
            speakers=speakers_section
        )
        result_dict = asdict(result)
        result_dict["episode_id"] = episode_id
        result_dict["source_file"] = mp3_file_path
        result_dict["provenance"] = episode_provenance(  # how each AI result came about (#50)
            transcript, summary=True, categories=True, speaker_summaries=bool(speaker_mapping))
        
        logger.info(" [FORCE] Indexing to OpenSearch (will overwrite existing)...")
        try:
            logger.info(f"DEBUG {mp3_file_path}", result_dict)
            response = insert_segment(result_dict, episode_id)
            index_result_segments_logged(result_dict, episode_id)
            logger.info(f" [FORCE] Successfully indexed/overwritten: {response.get('_id', 'unknown')}")
            logger.info(f" [FORCE] Podcast in OpenSearch: '{podcast.podcast_name}' (from path: '{podcast_name_from_path}')")
        except Exception as e:
            logger.error(f" [FORCE] Failed to index: {e}")
            raise
        
        total_time = time.time() - process_start_time
        logger.info(f" [FORCE] FORCE processing completed in {total_time:.2f}s")
        logger.info(f" [FORCE] Episode processed with ID: {episode_id} (overwritten if existed)")


async def run_force_podcast_scan(all_files: List[Dict], podcast_name: str, bucket: str, with_speaker_assignment: bool, display_name):
   """Run force processing of ALL episodes for a specific podcast (alternative implementation)."""
   global processing_status, hardware_config
   
   processing_status.update({
       "is_processing": True,
       "current_file": None,
       "progress": {
           "total_files": len(all_files),
           "processed_files": 0,
           "failed_files": 0,
           "current_stage": "force_podcast_scanning",
           "podcast_name": podcast_name
       },
       "start_time": datetime.now().isoformat(),
       "estimated_completion": None,
       "last_error": None
   })
   
   try:
       logger.info(f" Starting FORCE podcast processing: '{podcast_name}' ({len(all_files)} episodes)")
       processing_status["progress"]["current_stage"] = "force_processing"
       
       processed_count = 0
       failed_count = 0
       
       for i, file_info in enumerate(all_files, 1):
           file_path = file_info['path']
           file_name = file_info['name']
           
           try:
               processing_status["current_file"] = file_path
               processing_status["progress"]["current_stage"] = f"force_processing {i}/{len(all_files)} - {podcast_name}"
               
               logger.info(f" [{i}/{len(all_files)}] FORCE Processing '{podcast_name}': {file_name}")
               
               if i > 1:
                   elapsed = (datetime.now() - datetime.fromisoformat(processing_status["start_time"])).total_seconds()
                   avg_time_per_file = elapsed / (i - 1)
                   remaining_files = len(all_files) - i + 1
                   eta_seconds = remaining_files * avg_time_per_file
                   eta = datetime.now().timestamp() + eta_seconds
                   processing_status["estimated_completion"] = datetime.fromtimestamp(eta).isoformat()
               
               loop = asyncio.get_event_loop()
               with ThreadPoolExecutor() as executor:
                   await loop.run_in_executor(
                       executor,
                       process_file_force,
                       file_path,
                       with_speaker_assignment,
                       hardware_config,
                       display_name
                   )
               
               processed_count += 1
               processing_status["progress"]["processed_files"] = processed_count
               logger.info(" [{i}/{len(all_files)}] Successfully FORCE processed '{podcast_name}': {file_name}")
               
           except Exception as e:
               failed_count += 1
               processing_status["progress"]["failed_files"] = failed_count
               processing_status["last_error"] = str(e)
               logger.error(f" [{i}/{len(all_files)}] Failed to FORCE process '{podcast_name}': {file_name} - {str(e)}")
               
               continue
       
       processing_status["progress"]["current_stage"] = "completed"
       
       logger.info(f" FORCE podcast processing completed for '{podcast_name}':")
       logger.info(f"    Successfully processed: {processed_count}")
       logger.info(f"    Failed: {failed_count}")
       logger.info(f"    Success rate: {(processed_count/(processed_count+failed_count)*100):.1f}%" if (processed_count+failed_count) > 0 else "    No files processed")
       
   except Exception as e:
       processing_status["progress"]["current_stage"] = "failed"
       processing_status["last_error"] = str(e)
       logger.error(f" FORCE podcast processing failed for '{podcast_name}': {str(e)}")
   
   finally:
       processing_status["is_processing"] = False
       processing_status["current_file"] = None

def process_file_with_path_priority(mp3_file_path, with_speaker_assignment, hw, display_name):
    """
    Process a file with priority given to path-derived podcast name.
    This function should be used instead of the main process() function.
    """
    logger.info(f" [PATH-PRIORITY] Processing: {mp3_file_path}")
    
    process_start_time = time.time()
    
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        logger.info(f" [PATH-PRIORITY] Downloading MP3 from SeaweedFS...")
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            logger.error(f" [PATH-PRIORITY] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        logger.info(f" [PATH-PRIORITY] MP3 downloaded ({len(mp3_content)} bytes)")
        
        logger.info(" [PATH-PRIORITY] Loading podcast metadata...")
        metadata = extract_metadata_with_original_path(local_mp3_path, mp3_file_path, display_name)
        
        logger.info(" [PATH-PRIORITY] Determining podcast from file path...")
        podcast_name_from_path = extract_podcast_name_from_path(mp3_file_path)
        logger.info(f" [PATH-PRIORITY] Extracted podcast name from path: '{podcast_name_from_path}'")
        
        podcast = find_podcast_entry(podcast_name_from_path)
        
        if not podcast and metadata.album and metadata.album != podcast_name_from_path:
            logger.info(f" [PATH-PRIORITY] Podcast not found by path name, trying album metadata: '{metadata.album}'")
            podcast = find_podcast_entry(metadata.album)
        
        if not podcast:
            from typesavtey import PodcastEntry
            logger.info(f"🆕 [PATH-PRIORITY] Creating new podcast entry for: '{podcast_name_from_path}'")
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path,  
                description=f"Auto-generated entry for {podcast_name_from_path}",
                language="de",
                banner="",
                default_speakers=[]
            )
            with_speaker_assignment = False
            logger.warning(f" [PATH-PRIORITY] New podcast: speakers are separated but not named")
        else:
            logger.info(f" [PATH-PRIORITY] Found existing podcast: '{podcast.podcast_name}'")
        
        episode_id = hashlib.sha256(f"{mp3_file_path}_{metadata.title}_{metadata.artist}_{metadata.date}".encode()).hexdigest()[:16]
        logger.info(f" [PATH-PRIORITY] Generated episode ID: {episode_id}")
        
        if check_episode_exists(episode_id):
            logger.info(f" [PATH-PRIORITY] Episode already exists, skipping: {episode_id}")
            return
        
        logger.info(f" [PATH-PRIORITY] Starting transcription...")
        separated = podcast.separate_speakers if podcast else True
        transcript = runTranscribe(local_mp3_path, separated, local_output_dir, hw, enable_post_processing=False, language=podcast.language if podcast else "de", engine=podcast.asr_engine if podcast else None)
        
        speaker_mapping = {}
        speaker_identity: Dict[str, Dict[str, Any]] = {}
        if not separated:
            mark_single_speaker(transcript)
        if separated and with_speaker_assignment and podcast and podcast.default_speakers:
            logger.info("🎭 [PATH-PRIORITY] Starting speaker identification...")
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, True)
        else:  # numbered, or the host of a single-speaker podcast (#33)
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, with_speaker_assignment, separated=separated)
        
        logger.info(" [PATH-PRIORITY] Applying cleanup...")
        transcript = apply_post_processing_cleanup(transcript, speaker_mapping)
        
        logger.info(" [PATH-PRIORITY] Analyzing content...")
        categorize = categorize_podcast_enhanced(transcript, use_opensearch_context=True, apply_speaker_merging=False)
        if not categorize:
            categorize = {"genre": "unknown", "topics": [], "public_persons": []}
        
        logger.info(" [PATH-PRIORITY] Generating summary...")
        episodeSummary, summaryStatements = summarize_episode_with_statements(transcript, podcast, metadata, bool(speaker_mapping), language=podcast.language if podcast else "de")
        
        speakers_section = []
        if speaker_mapping:
            speaker_summaries = summarize_speaker_opinion_from_transcript(transcript, speaker_mapping, episodeSummary)
            for speaker_id, speaker_name in speaker_mapping.items():
                summary = speaker_summaries.get(speaker_name, "")
                speakers_section.append({"id": speaker_id, "name": speaker_name, "summary": summary,
                                         **_speaker_identity_fields(speaker_identity.get(speaker_id))})
        
        result = Result(
            podcast=podcast,
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary, statements=summaryStatements),
            categorize=categorize,
            speakers=speakers_section
        )
        result_dict = asdict(result)
        result_dict["episode_id"] = episode_id
        result_dict["source_file"] = mp3_file_path
        result_dict["provenance"] = episode_provenance(  # how each AI result came about (#50)
            transcript, summary=True, categories=True, speaker_summaries=bool(speaker_mapping))
        
        logger.info(" [PATH-PRIORITY] Indexing to OpenSearch...")
        try:
            logger.info(f"DEBUG {mp3_file_path}", result_dict)
            response = insert_segment(result_dict, episode_id)
            index_result_segments_logged(result_dict, episode_id)
            logger.info(f" [PATH-PRIORITY] Successfully indexed: {response.get('_id', 'unknown')}")
            logger.info(f" [PATH-PRIORITY] Podcast in OpenSearch: '{podcast.podcast_name}' (from path: '{podcast_name_from_path}')")
        except Exception as e:
            logger.error(f" [PATH-PRIORITY] Failed to index: {e}")
            raise
        
        total_time = time.time() - process_start_time
        logger.info(f" [PATH-PRIORITY] Processing completed in {total_time:.2f}s")
        logger.info(f" [PATH-PRIORITY] Episode processed with ID: {episode_id}")

async def run_new_episodes_scan(new_files: List[Dict], bucket: str, input_prefix: str, with_speaker_assignment: bool, with_ai_summary: bool, display_name: str):
    """Run scanning and processing of new episodes only - FIXED VERSION."""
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
        logger.info(f" Starting scan processing: {len(new_files)} new episodes")
        processing_status["progress"]["current_stage"] = "processing"
        
        processed_count = 0
        failed_count = 0
        
        for i, file_info in enumerate(new_files, 1):
            file_path = file_info['path']
            file_name = file_info['name']
            
            try:
                processing_status["current_file"] = file_path
                processing_status["progress"]["current_stage"] = f"processing {i}/{len(new_files)}"
                
                logger.info(f" [{i}/{len(new_files)}] Processing: {file_name}")
                
                if i > 1:
                    elapsed = (datetime.now() - datetime.fromisoformat(processing_status["start_time"])).total_seconds()
                    avg_time_per_file = elapsed / (i - 1)
                    remaining_files = len(new_files) - i + 1
                    eta_seconds = remaining_files * avg_time_per_file
                    eta = datetime.now().timestamp() + eta_seconds
                    processing_status["estimated_completion"] = datetime.fromtimestamp(eta).isoformat()
                
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor() as executor:
                    await loop.run_in_executor(
                        executor,
                        process_file_with_path_priority, 
                        file_path,
                        with_speaker_assignment,
                        hardware_config,
                        with_ai_summary,
                        display_name
                    )
                
                processed_count += 1
                processing_status["progress"]["processed_files"] = processed_count
                logger.info(" [{i}/{len(new_files)}] Successfully processed: {file_name}")
                
            except Exception as e:
                failed_count += 1
                processing_status["progress"]["failed_files"] = failed_count
                processing_status["last_error"] = str(e)
                logger.error(f" [{i}/{len(new_files)}] Failed to process {file_name}: {str(e)}")
                
                continue
        
        processing_status["progress"]["current_stage"] = "completed"
        
        logger.info(f" Scan processing completed:")
        logger.info(f"    Successfully processed: {processed_count}")
        logger.info(f"    Failed: {failed_count}")
        logger.info(f"    Success rate: {(processed_count/(processed_count+failed_count)*100):.1f}%" if (processed_count+failed_count) > 0 else "    No files processed")
        
    except Exception as e:
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        logger.error(f" Scan processing failed: {str(e)}")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Overall system health check."""
    try:
        from opensearch import test_opensearch_connection
        from hardware import test_ollama_connection
        from config import OLLAMA_ENDPOINT
        
        opensearch_ok, opensearch_msg = test_opensearch_connection()
        ollama_ok, ollama_msg = test_ollama_connection()
        
        seaweed_ok = True
        seaweed_msg = "Connected"
        try:
            seaweed_status = storage.validate_setup()
            seaweed_ok = seaweed_status["bucket_ok"]
            test_files = storage.find_files_recursive(file_extensions=['.mp3']) if seaweed_ok else []
            seaweed_msg = (
                f"Connected ({len(test_files)} MP3 files visible via {seaweed_status['connection_method']})"
                if seaweed_ok
                else "; ".join(seaweed_status["errors"])
            )
        except Exception as e:
            seaweed_ok = False
            seaweed_msg = str(e)
        
        all_ok = opensearch_ok and ollama_ok and seaweed_ok
        status = "healthy" if all_ok else "degraded"
        
        return HealthResponse(
            status=status,
            message="All systems operational" if all_ok else "Some systems have issues",
            timestamp=datetime.now().isoformat(),
            details={
                "opensearch": {"status": "ok" if opensearch_ok else "error", "message": opensearch_msg},
                "ollama": {
                    "status": "ok" if ollama_ok else "error", 
                    "message": ollama_msg,
                    "endpoint": OLLAMA_ENDPOINT
                },
                "seaweedfs": {"status": "ok" if seaweed_ok else "error", "message": seaweed_msg},
                "processing": {"active": processing_status["is_processing"]}
            }
        )
    except Exception as e:
        logger.error(f" Health check failed: {str(e)}")
        return HealthResponse(
            status="error",
            message=f"Health check failed: {str(e)}",
            timestamp=datetime.now().isoformat()
        )
    
@app.get("/health/opensearch", response_model=HealthResponse, dependencies=[require("editor", service=True)])
async def health_opensearch():
    """OpenSearch connection health check."""
    try:
        from opensearch import test_opensearch_connection, init_open_search
        
        is_healthy, message = test_opensearch_connection()
        
        details = None
        if is_healthy:
            try:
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

@app.get("/health/ollama", response_model=HealthResponse, dependencies=[require("editor", service=True)])
async def health_ollama():
    """Ollama connection health check with configurable endpoint."""
    try:
        from hardware import test_ollama_connection, get_ollama_client
        from config import OLLAMA_ENDPOINT
        from setup_ollama import missing_models, required_models
        
        is_healthy, message = test_ollama_connection()
        
        details = {
            "endpoint": OLLAMA_ENDPOINT,
            "configured_endpoint": OLLAMA_ENDPOINT
        }
        
        if is_healthy:
            try:
                client = get_ollama_client()
                models_response = client.list()
                models = models_response.get("models", [])
                
                details.update({
                    "available_models": [model.get("model") for model in models],
                    "model_count": len(models),
                    "connection_method": "Custom endpoint" if OLLAMA_ENDPOINT != "http://localhost:11434" else "Default localhost",
                    "required_models": [item["name"] for item in required_models()],
                    "missing_models": missing_models(),
                })
            except Exception as e:
                details["models_error"] = str(e)
        
        return HealthResponse(
            status="healthy" if is_healthy else "error",
            message=message,
            timestamp=datetime.now().isoformat(),
            details=details
        )
    except Exception as e:
        return HealthResponse(
            status="error",
            message=f"Ollama health check failed: {str(e)}",
            timestamp=datetime.now().isoformat(),
            details={"endpoint": OLLAMA_ENDPOINT}
        )
    
@app.get("/health/llm", response_model=HealthResponse, dependencies=[require("editor", service=True)])
async def health_llm():
    """Language model server health: any OpenAI-compatible server (Ollama by default)."""
    from config import LLM_BASE_URL, LLM_MODEL, LLM_USES_OLLAMA
    from runner.llm import LLMError, get_llm_client

    details = {"base_url": LLM_BASE_URL, "model": LLM_MODEL, "served_by_ollama": LLM_USES_OLLAMA}
    try:
        models = await asyncio.to_thread(get_llm_client().list_models)
    except LLMError as exc:
        return HealthResponse(status="error", message=str(exc), timestamp=datetime.now().isoformat(), details=details)

    available = LLM_MODEL in models or any(m.split(":")[0] == LLM_MODEL for m in models)
    details.update({"available_models": models, "model_available": available})
    return HealthResponse(
        status="healthy" if available else "warning",
        message=(
            f"Language model server reachable; model {LLM_MODEL} is available"
            if available
            else f"Language model server reachable, but model {LLM_MODEL} is not offered. Pull it or set LLM_MODEL."
        ),
        timestamp=datetime.now().isoformat(),
        details=details,
    )


class ChatTurn(BaseModel):
    question: str = Field("", max_length=4000)
    answer: str = Field("", max_length=20000)


class ChatRequest(BaseModel):
    question: str
    scope: str
    podcast_name: Optional[str] = None
    episode_id: Optional[str] = None
    top_n: int = Field(8, ge=1, le=20)
    # earlier questions and answers of this conversation, oldest first (the last 3 are used)
    history: List[ChatTurn] = Field(default_factory=list, max_length=20)
    # /chat/stream only: suggest follow-up questions after the answer
    follow_ups: bool = True


_chat_service = None


def get_chat_service():
    global _chat_service
    if _chat_service is None:
        from runner.chat_answer import ChatService

        _chat_service = ChatService()
    return _chat_service


_chat_answers = None


def get_chat_answers():
    """Saved chat answers with their checked statements (#51); None when saving is off (CHAT_SAVE=off)."""
    global _chat_answers
    if (os.getenv("CHAT_SAVE") or "on").strip().lower() in ("off", "0", "false", "no"):
        return None
    if _chat_answers is None:
        from runner.chat_answers import ChatAnswers

        _chat_answers = ChatAnswers()
    return _chat_answers


def _answer_saver(principal: Principal):
    """Saves a checked answer as the asker's; never fails the answer."""
    from runner.chat_answers import answer_doc, save_quietly

    store = get_chat_answers()
    if store is None:
        return None
    return lambda record: save_quietly(store, answer_doc(owner=principal.subject, asked_by=_actor(principal), **record))


async def _chat_questionnaires(principal: Principal, visible: Optional[set]) -> List[str]:
    """
    Questionnaires whose answers the chat may use for this person (#85, slice 4): the
    same rule as their results, so reviewers all of their podcasts', viewers the
    published ones. When they cannot be listed, the chat answers from transcripts only.
    """
    try:
        found = await asyncio.to_thread(get_questionnaires().list, None, visible)
    except Exception as exc:
        logger.warning(f" Questionnaires for the chat could not be listed: {exc}")
        return []
    return [q["questionnaire_id"] for q in found
            if q.get("answers") and (principal.has("reviewer") or q.get("results_published"))]


@app.post("/chat")
async def chat(request: ChatRequest, principal: Principal = require("viewer")):
    """
    Answer a question from the transcripts (YakHack#9).

    scope "episode" needs episode_id, "podcast" needs podcast_name, "global"
    searches every podcast. The answer cites passages as [n]; context[n-1] is
    passage n with speaker, timestamp (start, in seconds) and text.
    """
    from runner.chat_answer import ChatAnswerError
    from runner.chat_retrieval import ChatScopeError

    visible = await _visible_podcasts(principal)
    try:
        return await get_chat_service().ask(
            request.question,
            request.scope,
            podcast_name=request.podcast_name,
            episode_id=request.episode_id,
            top_n=request.top_n,
            podcast_names=visible,
            questionnaire_ids=await _chat_questionnaires(principal, visible),
            history=[turn.model_dump() for turn in request.history],
            save=_answer_saver(principal),
        )
    except (ChatScopeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ChatAnswerError as exc:
        raise HTTPException(status_code=502, detail=f"The language model could not answer. {exc}")
    except Exception as exc:
        logger.error(f" /chat failed: {exc}")
        raise HTTPException(
            status_code=503,
            detail=f"The transcripts could not be searched. {exc}",
        )


_library_service = None


def get_library_service():
    global _library_service
    if _library_service is None:
        from runner.library import LibraryService

        _library_service = LibraryService()
    return _library_service


async def _read_library(method, *args):
    """Run a blocking LibraryService call, mapping its errors to HTTP status codes."""
    from runner.library import LibraryNotFoundError, LibraryUnavailableError

    try:
        return await asyncio.to_thread(method, *args)
    except LibraryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LibraryUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"The transcripts could not be loaded. {exc}")


# --- team access (runner/access.py) --------------------------------------------


async def _visible_podcasts(principal: Principal) -> Optional[set]:
    """Names of the podcasts this person may see; None for admins and services (everything)."""
    access = Access.for_principal(principal)
    if access.everything:
        return None
    docs = await _admin_call(get_podcast_admin().podcast_definitions, unavailable="The projects could not be loaded.")
    return visible_podcasts(access, docs)


def _podcast_or_404(podcast_name: Optional[str], visible: Optional[set]) -> None:
    """Other teams' podcasts answer exactly like unknown ones."""
    if not is_visible(podcast_name, visible):
        raise HTTPException(status_code=404, detail=f"No project named {podcast_name}.")


async def _episode_or_404(episode_id: str, visible: Optional[set]) -> None:
    if visible is None:
        return
    try:
        podcast_name = await _admin_call(get_podcast_admin().episode_podcast, episode_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail=f"No recording with id {episode_id}.")
        raise
    if not is_visible(podcast_name, visible):
        raise HTTPException(status_code=404, detail=f"No recording with id {episode_id}.")


@app.get("/podcasts")
async def list_podcasts(principal: Principal = require("viewer")):
    """
    The podcasts this person may see, sorted by name, with episode count,
    latest publish date and teams.

    Podcasts defined in yakhack-podcasts without any transcribed episode are
    listed with episode_count 0.
    """
    visible = await _visible_podcasts(principal)
    result = await _read_library(get_library_service().list_podcasts)
    if visible is not None:
        result = {**result, "podcasts": [p for p in result["podcasts"] if is_visible(p.get("podcast_name"), visible)]}
    return result


@app.get("/podcasts/{podcast_name:path}/episodes")
async def list_podcast_episodes(podcast_name: str, principal: Principal = require("viewer")):
    """A podcast's episodes, newest first. 404 if the podcast is unknown or not visible."""
    _podcast_or_404(podcast_name, await _visible_podcasts(principal))
    return await _read_library(get_library_service().list_episodes, podcast_name)


@app.get("/episodes/{episode_id}")
async def get_episode(episode_id: str, principal: Principal = require("viewer")):
    """One episode with its full transcript, segments ordered by start time."""
    visible = await _visible_podcasts(principal)
    episode = await _read_library(get_library_service().get_episode, episode_id)
    if not is_visible(episode.get("podcast_name"), visible):
        raise HTTPException(status_code=404, detail=f"No recording with id {episode_id}.")
    if episode.get("summary_statements"):
        from runner.statement_review import attach, get_statement_reviews

        try:
            reviews = await asyncio.to_thread(get_statement_reviews().for_episode, episode_id)
        except Exception as exc:  # noqa: BLE001 - the episode is still worth showing without its reviews
            logger.warning(f" [REVIEW] Statement reviews of {episode_id} not loaded: {exc}")
            reviews = {}
        episode["summary_statements"] = attach(episode["summary_statements"], reviews, episode.get("segments") or [])
    return episode


class StatementReviewRequest(BaseModel):
    verdict: str
    reason: str = ""
    segment_indices: List[int] = Field(default_factory=list)


@app.put("/episodes/{episode_id}/statements/{index}/review")
async def review_statement(episode_id: str, index: int, request: StatementReviewRequest,
                           principal: Principal = require("reviewer")):
    """
    Decide on one summary statement (#53): accepted, corrected (other passages show it;
    segment_indices name them) or rejected (a reason is required). Replaces an earlier
    decision, which stays in the history. Rejected statements stay in the summary, marked.
    """
    from runner.statement_review import StatementReviewError, get_statement_reviews, review_doc, validate

    visible = await _visible_podcasts(principal)
    episode = await _read_library(get_library_service().get_episode, episode_id)
    if not is_visible(episode.get("podcast_name"), visible):
        raise HTTPException(status_code=404, detail=f"No recording with id {episode_id}.")
    statements = episode.get("summary_statements") or []
    if not 0 <= index < len(statements):
        raise HTTPException(status_code=404, detail=f"The summary has no statement {index}.")
    try:
        decision = validate(request.verdict, request.reason, request.segment_indices, len(episode.get("segments") or []))
    except StatementReviewError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    reviews = get_statement_reviews()
    try:
        previous = (await asyncio.to_thread(reviews.for_episode, episode_id)).get(index)
        doc = review_doc(episode_id, index, statements[index].get("text", ""), decision, _actor(principal), _now_iso(), previous)
        await asyncio.to_thread(reviews.put, doc)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"The review could not be saved. {exc}")
    return doc


# --- podcast administration and the processing queue -------------------------
#
# Uploads and reprocessing from the web app run through runner.jobs.JobQueue:
# one worker, one job at a time. The legacy /process/* and /scan* endpoints
# stay outside the queue but share its busy state (see _processing_busy).


class SpeakerInput(BaseModel):
    name: str
    description: str = ""


class CreatePodcastRequest(BaseModel):
    podcast_name: str
    language: str = "de"
    description: str = ""
    default_speakers: List[SpeakerInput] = Field(default_factory=list)
    teams: List[str] = Field(default_factory=list)
    asr_engine: str = "auto"
    separate_speakers: bool = True


class PodcastTeamsRequest(BaseModel):
    teams: List[str] = Field(default_factory=list)


class PodcastAsrEngineRequest(BaseModel):
    asr_engine: str


class PodcastSettingsRequest(BaseModel):
    """Only the fields sent are changed."""
    asr_engine: Optional[str] = None
    separate_speakers: Optional[bool] = None


_podcast_admin = None


def get_podcast_admin():
    global _podcast_admin
    if _podcast_admin is None:
        from runner.podcast_admin import PodcastAdmin

        _podcast_admin = PodcastAdmin(storage_factory=lambda: storage)
    return _podcast_admin


async def _admin_call(method, *args, unavailable: str = "The transcripts could not be loaded.", **kwargs):
    """Run a blocking PodcastAdmin call, mapping its errors to HTTP status codes."""
    from runner.podcast_admin import (
        AdminUnavailableError,
        PodcastConflictError,
        PodcastNotFoundError,
        PodcastValidationError,
    )

    try:
        return await asyncio.to_thread(method, *args, **kwargs)
    except PodcastValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PodcastNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PodcastConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except AdminUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"{unavailable} {exc}")


def _processing_busy() -> bool:
    """True while legacy processing runs or the queue has a queued or running job."""
    return bool(processing_status["is_processing"]) or job_queue.has_pending()


def _claim_processing() -> None:
    """
    Mark legacy processing as running as soon as its background task is
    registered, so the queue worker cannot start a job before the task does.
    """
    processing_status["is_processing"] = True


def _set_job_status(job) -> None:
    processing_status.update({
        "is_processing": True,
        "current_file": job.file_path,
        "progress": {
            "total_files": 1,
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "force_processing" if job.kind == "reprocess" else "processing",
            "job_id": job.job_id,
            "podcast_name": job.podcast_name,
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None,
    })


async def _run_job(job, run_processing, *, since: Optional[str]) -> str:
    """
    Run one job's processing in a worker thread, keep processing_status up to
    date for /status, and confirm the episode was stored.

    The processing functions log and return on some failures (download failed,
    episode already stored) instead of raising, so success is decided by
    looking the episode up by its source file afterwards.
    """
    from runner.jobs import JobFailed

    _set_job_status(job)
    try:
        await asyncio.to_thread(run_processing)
        try:
            episode_id = await asyncio.to_thread(
                get_podcast_admin().find_processed_episode, job.file_path, since
            )
        except Exception as exc:
            raise JobFailed(f"Processing finished, but the stored recording could not be checked: {exc}")
        if not episode_id:
            raise JobFailed("Processing finished without storing the recording; see the log.")
        processing_status["progress"]["processed_files"] = 1
        processing_status["progress"]["current_stage"] = "completed"
        return episode_id
    except Exception as exc:
        processing_status["progress"]["failed_files"] = 1
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(exc)
        raise
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None


def _first_set(*values):
    return next(v for v in values if v is not None)


def _name_speakers(options: Dict[str, Any]) -> bool:
    """Name speakers from voice samples? Jobs queued before #33 stored with_speaker_assignment."""
    return bool(_first_set(options.get("name_speakers"), options.get("with_speaker_assignment"), True))


async def _process_upload_job(job) -> str:
    """Normal processing (main.process) with the podcast fixed to the job's podcast."""
    options = job.options
    return await _run_job(
        job,
        lambda: process(
            job.file_path,
            _name_speakers(options),
            hardware_config,
            options.get("with_ai_summary", True),
            job.display_name or options.get("original_name", ""),
            podcast_name=job.podcast_name,
        ),
        since=None,
    )


async def _process_reprocess_job(job) -> str:
    """Force processing (process_file_force): transcribes again and overwrites the episode."""
    return await _run_job(
        job,
        lambda: process_file_force(
            job.file_path,
            _name_speakers(job.options),
            hardware_config,
            job.display_name or "",
            episode_id=job.options.get("episode_id"),
            published_date=job.options.get("published_date"),
        ),
        since=job.started_at,
    )


def _create_job_queue():
    from runner.jobs import JobQueue, KIND_REPROCESS, KIND_UPLOAD

    return JobQueue(
        {KIND_UPLOAD: _process_upload_job, KIND_REPROCESS: _process_reprocess_job},
        is_busy=lambda: bool(processing_status["is_processing"]),
    )


job_queue = _create_job_queue()


def _status_body(visible: Optional[set] = None) -> Dict[str, Any]:
    """The GET /status body; the current file is named only to people who may see its podcast."""
    snapshot = {
        **processing_status,
        "progress": {
            **processing_status["progress"],
            "transcription": get_transcription_progress(),
        },
    }
    current = snapshot.get("current_file")
    if visible is not None and current and not is_visible(extract_podcast_name_from_path(str(current)), visible):
        snapshot["current_file"] = "A recording of another team"
        snapshot["last_error"] = None
    return ProcessingStatusResponse(**snapshot).model_dump()


@app.post("/podcasts", status_code=201)
async def create_podcast(request: CreatePodcastRequest, principal: Principal = require("editor")):
    """
    Define a new podcast in yakhack-podcasts, visible to the chosen teams.

    400 for an invalid name, speakers or teams, 403 for teams the person is
    not in, 409 if a podcast with this name exists (ignoring case).
    """
    try:
        teams = teams_for_new_podcast(Access.for_principal(principal), request.teams)
    except TeamValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TeamPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return await _admin_call(
        get_podcast_admin().create_podcast,
        request.podcast_name,
        request.language,
        request.description,
        [speaker.model_dump() for speaker in request.default_speakers],
        teams,
        request.asr_engine,
        request.separate_speakers,
        unavailable="The project could not be saved.",
    )


@app.put("/podcasts/{podcast_name:path}/teams", dependencies=[require("admin")])
async def set_podcast_teams(podcast_name: str, request: PodcastTeamsRequest):
    """Replace the teams that may see a podcast (admins only). No teams: only admins see it."""
    try:
        teams = validate_teams(request.teams)
    except TeamValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await _admin_call(get_podcast_admin().set_podcast_teams, podcast_name, teams,
                             unavailable="The teams could not be saved.")


@app.patch("/podcasts/{podcast_name:path}")
async def update_podcast_settings(
    podcast_name: str, request: PodcastSettingsRequest, principal: Principal = require("editor")
):
    """
    Change how a podcast's next episodes are processed; fields left out stay.

    asr_engine: "auto" (Whisper for German, Parakeet for English), "whisper"
    or "parakeet". separate_speakers: false for single-speaker shows, which
    skips speaker separation and saves time.
    400 for an unknown value, 404 for an unknown or invisible podcast.
    """
    _podcast_or_404(podcast_name, await _visible_podcasts(principal))
    settings = request.model_dump(exclude_none=True)
    return await _admin_call(get_podcast_admin().update_podcast_settings, podcast_name, settings,
                             unavailable="The project settings could not be saved.")


@app.put("/podcasts/{podcast_name:path}/asr-engine")
async def set_podcast_asr_engine(
    podcast_name: str, request: PodcastAsrEngineRequest, principal: Principal = require("editor")
):
    """
    Choose the speech recognition for a podcast's next transcriptions: "auto"
    (by language: Whisper for German, Parakeet for English), "whisper" or
    "parakeet". 400 for an unknown engine, 404 for an unknown or invisible podcast.
    """
    _podcast_or_404(podcast_name, await _visible_podcasts(principal))
    return await _admin_call(get_podcast_admin().set_podcast_asr_engine, podcast_name, request.asr_engine,
                             unavailable="The speech recognition could not be saved.")


@app.post("/podcasts/{podcast_name:path}/episodes", status_code=202)
async def upload_episode(
    podcast_name: str,
    principal: Principal = require("editor"),
    file: UploadFile = File(...),
    display_name: Optional[str] = Form(None),
    name_speakers: Optional[bool] = Form(None),
    with_speaker_assignment: Optional[bool] = Form(None, deprecated=True),
    with_ai_summary: bool = Form(True),
):
    """
    Upload an audio file to a podcast and queue it for processing.

    Speakers are always separated. name_speakers (default true) also names
    them from the podcast's regular speakers and voice samples; off, they keep
    neutral labels. with_speaker_assignment is the old name of name_speakers.

    The file is stored at "<podcast>/<file name>" in SeaweedFS (with a short
    suffix if that name is taken) and processed by the queue worker.
    """
    from runner.jobs import KIND_UPLOAD
    from runner.podcast_admin import AUDIO_CONTENT_TYPES, PodcastValidationError, audio_extension, upload_path

    _podcast_or_404(podcast_name, await _visible_podcasts(principal))
    try:
        extension = audio_extension(file.filename)
    except PodcastValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Starlette spools uploads above 1 MB to a temporary file on disk, so
    # file.file is passed to storage as a stream rather than read into memory.
    upload = file.file
    upload.seek(0, os.SEEK_END)
    size = upload.tell()
    upload.seek(0)
    if size == 0:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    podcast = await _admin_call(get_podcast_admin().find_podcast, podcast_name)
    canonical_name = str(podcast.get("podcast_name") or podcast_name).strip()

    if storage is None:
        raise HTTPException(status_code=503, detail="Audio storage is unavailable. The file could not be saved.")
    try:
        path = await _admin_call(upload_path, canonical_name, file.filename, storage.file_exists)
        content_type = AUDIO_CONTENT_TYPES.get(extension, "application/octet-stream")
        saved = await asyncio.to_thread(storage.save_file, path, upload, content_type)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f" [UPLOAD] Storing {file.filename} failed: {exc}")
        saved = False
    if not saved:
        raise HTTPException(
            status_code=503,
            detail="Audio storage is unavailable. The file could not be saved; try again later.",
        )
    logger.info(f" [UPLOAD] Stored {file.filename} ({size} bytes) at {path}")

    display = (display_name or "").strip() or None
    job = job_queue.enqueue(
        KIND_UPLOAD,
        canonical_name,
        path,
        display,
        options={
            "name_speakers": _first_set(name_speakers, with_speaker_assignment, True),
            "with_ai_summary": with_ai_summary,
            "original_name": os.path.splitext(os.path.basename(file.filename or ""))[0],
        },
    )
    job_queue.start()
    return {"job": job_queue.job_dict(job)}


@app.get("/jobs")
async def list_jobs(principal: Principal = require("editor")):
    """Upload and reprocess jobs of visible podcasts, newest first (the last 50), with the processing status."""
    visible = await _visible_podcasts(principal)
    jobs = [job for job in job_queue.snapshot() if is_visible(job.get("podcast_name"), visible)]
    return {"jobs": jobs, "status": _status_body(visible)}


@app.post("/episodes/{episode_id}/reprocess", status_code=202)
async def reprocess_episode(episode_id: str, principal: Principal = require("editor")):
    """Queue an episode to be transcribed again from its stored audio file (force processing)."""
    from runner.jobs import KIND_REPROCESS

    await _episode_or_404(episode_id, await _visible_podcasts(principal))
    source = await _admin_call(get_podcast_admin().find_episode_source, episode_id)
    if job_queue.pending_for(file_path=source["source_file"], episode_id=episode_id):
        raise HTTPException(status_code=409, detail="This recording is already queued for processing.")
    podcast_name = source["podcast_name"] or extract_podcast_name_from_path(source["source_file"])
    job = job_queue.enqueue(
        KIND_REPROCESS,
        podcast_name,
        source["source_file"],
        source["display_name"],
        options={
            "episode_id": episode_id,
            "published_date": source.get("published_date"),
            "name_speakers": True,
        },
    )
    job_queue.start()
    return {"job": job_queue.job_dict(job)}


@app.delete("/podcasts/{podcast_name:path}", dependencies=[require("admin")])
async def delete_podcast(podcast_name: str, delete_audio: bool = Query(False, description="Also delete the episodes' audio files")):
    """
    Delete a podcast, its episodes and their transcripts, and optionally the audio files.

    409 while any of its episodes is queued or being processed.
    """
    wanted = podcast_name.strip().lower()
    busy = [
        job for job in job_queue.snapshot()
        if job["status"] in ("queued", "processing") and str(job.get("podcast_name") or "").strip().lower() == wanted
    ]
    if busy:
        raise HTTPException(
            status_code=409,
            detail=f"{len(busy)} recording(s) of this project are being processed or waiting. Delete the project once they have finished.",
        )
    return await _admin_call(get_podcast_admin().delete_podcast, podcast_name, delete_audio)


@app.delete("/episodes/{episode_id}")
async def delete_episode(
    episode_id: str,
    delete_audio: bool = Query(False, description="Also delete the audio file"),
    principal: Principal = require("editor"),
):
    """
    Delete an episode and all its segment documents, and optionally its audio file.

    409 while a queued or running job processes this episode's file.
    """
    await _episode_or_404(episode_id, await _visible_podcasts(principal))
    admin = get_podcast_admin()
    source_file = None
    try:
        source_file = (await _admin_call(admin.find_episode_source, episode_id))["source_file"]
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
    if job_queue.pending_for(file_path=source_file, episode_id=episode_id):
        raise HTTPException(
            status_code=409,
            detail="This recording is being processed or waiting to be processed. Delete it once the job has finished.",
        )
    return await _admin_call(admin.delete_episode, episode_id, delete_audio)


@app.get("/chat/answers")
async def list_chat_answers(podcast_name: Optional[str] = None, mine: bool = False,
                            principal: Principal = require("viewer")):
    """
    Saved chat answers with statements per check status (#51), newest first: every
    answer whose projects this person may see, one project's (podcast_name), or
    only their own (mine).
    """
    store = get_chat_answers()
    if store is None:
        return {"answers": [], "saving": False}
    visible = await _visible_podcasts(principal)
    answers = await _admin_call(store.list, visible, podcast_name, principal.subject if mine else None, principal.subject,
                                unavailable="Saved answers could not be loaded.")
    return {"answers": answers, "saving": True}


@app.get("/chat/answers/{answer_id}")
async def get_chat_answer(answer_id: str, principal: Principal = require("viewer")):
    """
    One saved answer with its passages, checked statements, judge and provenance;
    can_delete for this reader, and surface: the chat's A2UI messages for it.
    """
    from runner.chat_answers import ChatAnswerNotFoundError, shown
    from runner.current_quotes import mark_answer

    store = get_chat_answers()
    if store is None:
        raise HTTPException(status_code=404, detail="Chat answers are not saved on this server.")
    visible = await _visible_podcasts(principal)
    try:
        doc = await _admin_call(store.get, answer_id, visible, unavailable="The saved answer could not be loaded.")
    except ChatAnswerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    transcripts = {}
    for episode_id in {str(s["episode_id"]) for s in doc.get("sources") or [] if s.get("episode_id") and not s.get("kind")}:
        try:
            transcripts[episode_id] = (await _read_library(get_library_service().get_episode, episode_id)).get("segments") or []
        except HTTPException as exc:
            if exc.status_code == 404:  # the recording was deleted, and its words with it
                transcripts[episode_id] = []
            else:  # the answer is still worth showing, without the marks
                logger.warning(f" [CHAT] Transcript of {episode_id} not loaded: {exc.detail}")
    return shown(mark_answer(doc, transcripts), principal.subject, principal.has("editor"), visible)


@app.delete("/chat/answers/{answer_id}")
async def delete_chat_answer(answer_id: str, principal: Principal = require("viewer")):
    """The asker, or an editor of every project the answer quotes, deletes a saved answer."""
    from runner.chat_answers import ChatAnswerNotFoundError

    store = get_chat_answers()
    if store is None:
        raise HTTPException(status_code=404, detail="Chat answers are not saved on this server.")
    visible = await _visible_podcasts(principal)
    try:
        await _admin_call(store.delete, answer_id, principal.subject, principal.has("editor"), visible,
                          unavailable="The saved answer could not be deleted.")
    except ChatAnswerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"deleted": answer_id}


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, principal: Principal = require("viewer")):
    """
    The answer to a question as A2UI 1.0 messages over server-sent events.

    One surface per answer (catalog runner.a2ui.CATALOG_ID): step line, answer
    text streaming into /answer, cited passages in /passages. Scope and
    question errors are 400 before the stream starts; later failures are
    reported inside the surface.
    """
    from runner import a2ui
    from runner.chat_retrieval import ChatScopeError, resolve_scope

    if not (request.question or "").strip():
        raise HTTPException(status_code=400, detail="Ask a question first.")
    try:
        resolve_scope(request.scope, podcast_name=request.podcast_name, episode_id=request.episode_id)
    except ChatScopeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    visible = await _visible_podcasts(principal)

    async def events():
        async for message in get_chat_service().ask_stream(
            request.question,
            request.scope,
            podcast_name=request.podcast_name,
            episode_id=request.episode_id,
            top_n=request.top_n,
            podcast_names=visible,
            questionnaire_ids=await _chat_questionnaires(principal, visible),
            history=[turn.model_dump() for turn in request.history],
            follow_ups=request.follow_ups,
            save=_answer_saver(principal),
        ):
            yield a2ui.sse(message)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/health/seaweedfs", response_model=HealthResponse, dependencies=[require("editor", service=True)])
async def health_seaweedfs():
    """Audio storage health (SeaweedFS, or any S3 server with STORAGE_BACKEND=s3)."""
    name = "S3 storage" if getattr(storage, "s3_only", False) else "SeaweedFS"
    try:
        seaweed_status = await asyncio.to_thread(storage.validate_setup)
        if not seaweed_status["bucket_ok"]:
            raise RuntimeError("; ".join(seaweed_status["errors"]))

        # one listing: a bucket on a NAS can hold many files
        files = await asyncio.to_thread(storage.find_files_recursive)
        audio = [f for f in files if os.path.splitext(f.get("name", ""))[1].lower() in (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".mp4")]
        
        details = {
            "backend": seaweed_status.get("backend"),
            "total_files": len(files),
            "audio_files": len(audio),
            "connection_method": "S3 API" if storage._use_s3() else "Filer API",
            "bucket": storage.bucket,
            "filer_url": storage.filer_url or None,
            "s3_endpoint": storage.s3_endpoint,
            "setup": seaweed_status,
        }
        
        return HealthResponse(
            status="healthy",
            message=f"{name} connected: bucket {storage.bucket}, {len(audio)} audio files",
            timestamp=datetime.now().isoformat(),
            details=details
        )
    except Exception as e:
        return HealthResponse(
            status="error",
            message=f"{name} could not be reached: {str(e)}",
            timestamp=datetime.now().isoformat()
        )

@app.get("/hardware", response_model=HardwareResponse, dependencies=[require("editor", service=True)])
async def get_hardware():
    """Get hardware configuration and capabilities."""
    try:
        if not hardware_config:
            from hardware import HardwareDetector
            detector = HardwareDetector()
            hw = detector.detect_all()
        else:
            hw = hardware_config
        
        import psutil
        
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
            accelerator_kind=hw.accelerator_kind,
            accelerator_backend=hw.accelerator_backend,
            accelerator_name=hw.accelerator_name,
            batch_size=hw.batch_size,
            compute_type=hw.compute_type,
            gpu_memory_gb=gpu_memory,
            cpu_cores=psutil.cpu_count(),
            ram_gb=psutil.virtual_memory().total / (1024**3),
            detected_at=datetime.now().isoformat()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hardware detection failed: {str(e)}")
    
@app.post("/process/force", dependencies=[require("admin", service=True)])
async def force_process_file(request: ProcessFileRequest, background_tasks: BackgroundTasks):
    """
    Force process a single MP3 file, even if it already exists in OpenSearch.
    
    This endpoint will:
    - Skip duplicate checking
    - Process the file regardless of existing entries
    - Overwrite existing OpenSearch documents
    - Useful for reprocessing episodes with updated algorithms
    """
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        if not storage.file_exists(request.file_path):
            raise HTTPException(status_code=404, detail=f"File not found: {request.file_path}")
        
        background_tasks.add_task(
            run_force_file_processing,
            request.file_path,
            request.with_speaker_assignment,
            request.display_name
        )
        _claim_processing()
        
        logger.info(f" Started FORCE processing file: {request.file_path}")
        
        return {
            "message": "Force file processing started (will overwrite existing)",
            "file_path": request.file_path,
            "with_speaker_assignment": request.with_speaker_assignment,
            "force_mode": True,
            "status": "started"
        }
    except Exception as e:
        logger.error(f" Failed to start force file processing: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scan/force", dependencies=[require("admin", service=True)])
async def force_scan_for_episodes(background_tasks: BackgroundTasks,
                                 bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                                 input_prefix: str = Query("", description="Directory prefix to scan"),
                                 with_speaker_assignment: bool = Query(True, description="Name speakers from voice samples; speakers are always separated (#33)")):
    """
    Force scan and process ALL episodes, ignoring existing OpenSearch entries.
    
    This endpoint will:
    - Process ALL MP3 files found
    - Skip duplicate checking completely
    - Overwrite existing OpenSearch documents
    - Useful for bulk reprocessing or algorithm updates
    """
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        logger.info(f" Starting FORCE scan for episodes in {bucket}/{input_prefix}")
        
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
        
        logger.info(f" Found {len(mp3_files)} MP3 files for FORCE processing")
        
        background_tasks.add_task(
            run_force_episodes_scan,
            mp3_files,
            bucket,
            input_prefix,
            with_speaker_assignment
        )
        _claim_processing()
        
        return {
            "message": f"Force scan started - processing ALL {len(mp3_files)} episodes (will overwrite existing)",
            "bucket": bucket,
            "input_prefix": input_prefix,
            "total_files": len(mp3_files),
            "force_mode": True,
            "with_speaker_assignment": with_speaker_assignment,
            "status": "started"
        }
        
    except Exception as e:
        logger.error(f" Failed to start force episode scan: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scan/podcast/{podcast_name}/force", dependencies=[require("admin", service=True)])
async def force_scan_podcast(podcast_name: str,
                            background_tasks: BackgroundTasks,
                            bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                            with_speaker_assignment: bool = Query(True, description="Name speakers from voice samples; speakers are always separated (#33)"),
                            display_name: str = Query("", description="Human readable display name")):
    """
    Force scan and process ALL episodes for a specific podcast, ignoring existing entries.
    
    Args:
        podcast_name: Name of the podcast folder (e.g., "Emily_Interview", "BRANDT_WEBER")
        bucket: SeaweedFS bucket name
        with_speaker_assignment: Name speakers from voice samples (speakers are always separated)
    """
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        from urllib.parse import unquote
        decoded_podcast_name = unquote(podcast_name)
        
        logger.info(f" Starting FORCE scan for podcast: '{decoded_podcast_name}'")
        
        mp3_files = storage.find_files_recursive(
            dir_path=decoded_podcast_name,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            return {
                "message": f"No MP3 files found for podcast '{decoded_podcast_name}'",
                "podcast_name": decoded_podcast_name,
                "bucket": bucket,
                "total_files": 0,
                "status": "completed"
            }
        
        logger.info(f" Found {len(mp3_files)} MP3 files for FORCE processing of podcast '{decoded_podcast_name}'")
        
        background_tasks.add_task(
            run_force_podcast_scan,
            mp3_files,
            decoded_podcast_name,
            bucket,
            with_speaker_assignment
        )
        _claim_processing()
        
        return {
            "message": f"Force podcast scan started - processing ALL {len(mp3_files)} episodes for '{decoded_podcast_name}' (will overwrite existing)",
            "podcast_name": decoded_podcast_name,
            "bucket": bucket,
            "total_files": len(mp3_files),
            "force_mode": True,
            "with_speaker_assignment": with_speaker_assignment,
            "status": "started"
        }
        
    except Exception as e:
        logger.error(f" Failed to start force podcast scan for '{podcast_name}': {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/process/all", dependencies=[require("admin", service=True)])
async def process_all_files(request: ProcessAllRequest, background_tasks: BackgroundTasks):
    """Process all MP3 files from SeaweedFS."""
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        mp3_files = storage.find_files_recursive(
            dir_path=request.input_prefix,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            raise HTTPException(status_code=404, detail="No MP3 files found")
        
        background_tasks.add_task(
            run_batch_processing,
            request.bucket,
            request.input_prefix,
            request.with_speaker_assignment,
            request.with_ai_summary,
            request.display_name
        )
        _claim_processing()
        
        logger.info(f" Started batch processing: {len(mp3_files)} files")
        
        return {
            "message": "Batch processing started",
            "bucket": request.bucket,
            "input_prefix": request.input_prefix,
            "with_speaker_assignment": request.with_speaker_assignment,
            "with_ai_summary": request.with_ai_summary,
            "display_name": request.display_name,
            "total_files": len(mp3_files),
            "status": "started"
        }
    except Exception as e:
        logger.error(f" Failed to start batch processing: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scan", dependencies=[require("admin", service=True)])
async def scan_for_new_episodes(background_tasks: BackgroundTasks, 
                                bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                                input_prefix: str = Query("", description="Directory prefix to scan"),
                                with_speaker_assignment: bool = Query(True, description="Name speakers from voice samples; speakers are always separated (#33)"),
                                with_ai_summary: bool = Query(True, description="Enable AI Summary"),
                                display_name: str = Query("", description="The Human readable display name of the Episode")):
    """
    Scan for new episodes and process them (equivalent to running main.py).
    
    This endpoint replicates the functionality of the main.py script:
    - Scans SeaweedFS for MP3 files
    - Checks for duplicates in OpenSearch
    - Processes only new episodes
    - Provides detailed progress tracking
    """
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        logger.info(f" Starting scan for new episodes in {bucket}/{input_prefix}")
        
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
        
        logger.info(f" Found {len(mp3_files)} MP3 files in SeaweedFS")
        
        new_files = await check_for_new_episodes(mp3_files)
        
        if not new_files:
            logger.info(" No new episodes found - all files already processed")
            return {
                "message": "No new episodes found - all files already processed",
                "bucket": bucket,
                "input_prefix": input_prefix,
                "total_files": len(mp3_files),
                "new_files": 0,
                "status": "completed"
            }
        
        logger.info(f"🆕 Found {len(new_files)} new episodes to process")
        
        background_tasks.add_task(
            run_new_episodes_scan,
            new_files,
            bucket,
            input_prefix,
            with_speaker_assignment,
            with_ai_summary,
            display_name
        )
        _claim_processing()
        
        return {
            "message": f"Scan started - processing {len(new_files)} new episodes",
            "bucket": bucket,
            "input_prefix": input_prefix,
            "total_files": len(mp3_files),
            "new_files": len(new_files),
            "existing_files": len(mp3_files) - len(new_files),
            "with_speaker_assignment": with_speaker_assignment,
            "with_ai_summary": with_ai_summary,
            "display_name":display_name,
            "status": "started"
        }
        
    except Exception as e:
        logger.error(f" Failed to start episode scan: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scan/podcast/{podcast_name}", dependencies=[require("admin", service=True)])
async def scan_podcast_for_new_episodes(podcast_name: str,
                                       background_tasks: BackgroundTasks,
                                       bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                                       with_speaker_assignment: bool = Query(True, description="Name speakers from voice samples; speakers are always separated (#33)")):
    """
    Scan a specific podcast folder for new episodes.
    
    This endpoint focuses on a single podcast:
    - Scans only the specified podcast folder in SeaweedFS
    - Checks for duplicates in OpenSearch
    - Processes only new episodes from that podcast
    - More efficient than scanning all podcasts
    
    Args:
        podcast_name: Name of the podcast folder (e.g., "Emily_Interview", "BRANDT_WEBER")
        bucket: SeaweedFS bucket name
        with_speaker_assignment: Name speakers from voice samples (speakers are always separated)
    """
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        from urllib.parse import unquote
        decoded_podcast_name = unquote(podcast_name)
        
        logger.info(f" Starting scan for podcast: '{decoded_podcast_name}'")
        
        podcast_prefix = decoded_podcast_name
        
        mp3_files = storage.find_files_recursive(
            dir_path=podcast_prefix,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            return {
                "message": f"No MP3 files found for podcast '{decoded_podcast_name}'",
                "podcast_name": decoded_podcast_name,
                "bucket": bucket,
                "total_files": 0,
                "status": "completed"
            }
        
        logger.info(f" Found {len(mp3_files)} MP3 files for podcast '{decoded_podcast_name}'")
        
        new_files = await check_for_new_episodes(mp3_files)
        
        if not new_files:
            logger.info(" No new episodes found for podcast '{decoded_podcast_name}' - all files already processed")
            return {
                "message": f"No new episodes found for podcast '{decoded_podcast_name}' - all files already processed",
                "podcast_name": decoded_podcast_name,
                "bucket": bucket,
                "total_files": len(mp3_files),
                "new_files": 0,
                "status": "completed"
            }
        
        logger.info(f"🆕 Found {len(new_files)} new episodes for podcast '{decoded_podcast_name}'")
        
        background_tasks.add_task(
            run_podcast_scan,
            new_files,
            decoded_podcast_name,
            bucket,
            with_speaker_assignment
        )
        _claim_processing()
        
        return {
            "message": f"Podcast scan started - processing {len(new_files)} new episodes for '{decoded_podcast_name}'",
            "podcast_name": decoded_podcast_name,
            "bucket": bucket,
            "total_files": len(mp3_files),
            "new_files": len(new_files),
            "existing_files": len(mp3_files) - len(new_files),
            "with_speaker_assignment": with_speaker_assignment,
            "status": "started"
        }
        
    except Exception as e:
        logger.error(f" Failed to start podcast scan for '{podcast_name}': {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/scan/preview", dependencies=[require("admin", service=True)])
async def preview_scan(bucket: str = Query("yakhack", description="SeaweedFS bucket to scan"),
                      input_prefix: str = Query("", description="Directory prefix to scan")):
    """
    Preview what files would be processed in a scan without actually processing them.
    
    This is useful to see what new episodes are available before starting processing.
    """
    try:
        logger.info(f"👀 Previewing scan for {bucket}/{input_prefix}")
        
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
        
        new_files = await check_for_new_episodes(mp3_files)
        existing_files = [f for f in mp3_files if f not in new_files]
        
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
        
        new_by_podcast = {}
        for file_info in new_file_info:
            podcast = file_info['podcast_name']
            if podcast not in new_by_podcast:
                new_by_podcast[podcast] = []
            new_by_podcast[podcast].append(file_info)
        
        logger.info(f" Scan preview: {len(new_files)} new, {len(existing_files)} existing")
        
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
            "existing_files": existing_file_info[:10],
            "new_by_podcast": new_by_podcast
        }
        
    except Exception as e:
        logger.error(f" Scan preview failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/scan/podcast/{podcast_name}/preview", dependencies=[require("admin", service=True)])
async def preview_podcast_scan(podcast_name: str,
                              bucket: str = Query("yakhack", description="SeaweedFS bucket to scan")):
    """
    Preview what files would be processed for a specific podcast without actually processing them.
    
    Args:
        podcast_name: Name of the podcast folder (e.g., "Emily_Interview", "BRANDT_WEBER")
        bucket: SeaweedFS bucket name
    """
    try:
        from urllib.parse import unquote
        decoded_podcast_name = unquote(podcast_name)
        
        logger.info(f"👀 Previewing podcast scan for '{decoded_podcast_name}'")
        
        mp3_files = storage.find_files_recursive(
            dir_path=decoded_podcast_name,
            file_extensions=['.mp3']
        )
        
        if not mp3_files:
            return {
                "message": f"No MP3 files found for podcast '{decoded_podcast_name}'",
                "podcast_name": decoded_podcast_name,
                "bucket": bucket,
                "total_files": 0,
                "new_files": [],
                "existing_files": []
            }
        
        new_files = await check_for_new_episodes(mp3_files)
        existing_files = [f for f in mp3_files if f not in new_files]
        
        new_file_info = []
        for file_info in new_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            new_file_info.append({
                "path": file_info['path'],
                "name": file_info['name'],
                "size_mb": round(size_mb, 1),
                "episode_title": os.path.splitext(os.path.basename(file_info['path']))[0]
            })
        
        existing_file_info = []
        for file_info in existing_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            existing_file_info.append({
                "path": file_info['path'],
                "name": file_info['name'],
                "size_mb": round(size_mb, 1),
                "episode_title": os.path.splitext(os.path.basename(file_info['path']))[0]
            })
        
        total_new_size = sum(f['size_mb'] for f in new_file_info)
        total_existing_size = sum(f['size_mb'] for f in existing_file_info)
        
        logger.info(f" Podcast '{decoded_podcast_name}' preview: {len(new_files)} new, {len(existing_files)} existing")
        
        return {
            "message": f"Podcast '{decoded_podcast_name}': {len(mp3_files)} total files ({len(new_files)} new, {len(existing_files)} existing)",
            "podcast_name": decoded_podcast_name,
            "bucket": bucket,
            "summary": {
                "total_files": len(mp3_files),
                "new_files": len(new_files),
                "existing_files": len(existing_files),
                "total_new_size_mb": round(total_new_size, 1),
                "total_existing_size_mb": round(total_existing_size, 1)
            },
            "new_files": new_file_info,
            "existing_files": existing_file_info
        }
        
    except Exception as e:
        logger.error(f" Podcast preview failed for '{podcast_name}': {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/status", response_model=ProcessingStatusResponse)
async def get_processing_status(principal: Principal = require("editor", service=True)):
    """Get current processing status (the file is named only to people who may see its podcast)."""
    return _status_body(await _visible_podcasts(principal))


@app.get("/speakers", dependencies=[require("admin")])
async def get_speaker_profiles():
    manager = get_speaker_profile_manager()
    return {
        "profiles": manager.load_profiles(),
        "episode_speakers": manager.load_episode_speakers(),
        "audit": manager.load_audit_records(),
    }


@app.patch("/speakers/{speaker_id}", dependencies=[require("admin")])
async def update_speaker_profile_name(speaker_id: str, request: SpeakerNameUpdateRequest):
    manager = get_speaker_profile_manager()
    try:
        profile = manager.update_speaker_name(
            speaker_id,
            name=request.name,
            actor=request.actor,
            reason=request.reason,
        )
        return {"status": "ok", "profile": profile}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/speakers/merge", dependencies=[require("admin")])
async def merge_speaker_profiles(request: SpeakerMergeRequest):
    manager = get_speaker_profile_manager()
    try:
        result = manager.merge_profiles(
            request.primary_speaker_id,
            request.secondary_speaker_id,
            actor=request.actor,
            reason=request.reason,
        )
        return {"status": "ok", "result": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.patch("/speakers/episodes/{episode_id}/assignments/{assignment_index}", dependencies=[require("admin")])
async def review_speaker_assignment(episode_id: str, assignment_index: int, request: AssignmentReviewRequest):
    manager = get_speaker_profile_manager()
    try:
        assignment = manager.set_assignment_review(
            episode_id,
            assignment_index,
            accepted=request.accepted,
            actor=request.actor,
            reason=request.reason,
        )
        return {"status": "ok", "assignment": assignment}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except IndexError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/speakers/{speaker_id}/reprocess", dependencies=[require("admin")])
async def reprocess_speaker(speaker_id: str, request: ReprocessRequest):
    manager = get_speaker_profile_manager()
    try:
        entry = manager.mark_speaker_for_reprocess(
            speaker_id,
            actor=request.actor,
            reason=request.reason,
        )
        return {"status": "ok", "audit": entry}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/speakers/episodes/{episode_id}/reprocess", dependencies=[require("admin")])
async def reprocess_episode_speakers(episode_id: str, request: ReprocessRequest):
    manager = get_speaker_profile_manager()
    entry = manager.mark_episode_for_reprocess(
        episode_id,
        actor=request.actor,
        reason=request.reason,
        speaker_ids=request.speaker_ids,
    )
    return {"status": "ok", "audit": entry}

@app.get("/logs", dependencies=[require("admin")])
async def get_logs(
    limit: int = Query(100, description="Number of logs to return", ge=1, le=1000),
    offset: int = Query(0, description="Number of logs to skip", ge=0),
    level: Optional[str] = Query(None),
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    format: str = Query("json", description="Response format: json or text")
):
    logs = load_logs_from_file()

    start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00")) if start_time else None
    end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00")) if end_time else None

    if level:
        logs = [log for log in logs if log.get("level", "").upper() == level.upper()]
    if start_dt:
        logs = [log for log in logs if datetime.fromisoformat(log["timestamp"]) >= start_dt]
    if end_dt:
        logs = [log for log in logs if datetime.fromisoformat(log["timestamp"]) <= end_dt]
    if search:
        search_lower = search.lower()
        logs = [log for log in logs if search_lower in log.get("message", "").lower()]

    total_count = len(logs)

    logs = logs[::-1]  
    logs = logs[offset: offset + limit]

    response_data = {
        "logs": logs,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": total_count,
            "returned": len(logs),
        },
        "filters": {
            "level": level,
            "start_time": start_time,
            "end_time": end_time,
            "search": search,
        },
    }

    if format.lower() == "text":
        text_logs = [
            f"{log.get('timestamp')} [{log.get('level')}] {log.get('filename')}:{log.get('line_number')} - {log.get('message')}"
            for log in logs
        ]
        return {"logs_text": "\n".join(text_logs), **response_data}

    return response_data


@app.get("/logs/stream", dependencies=[require("admin")])
async def stream_logs(level: Optional[str] = None, search: Optional[str] = None):
    async def log_generator():
        last_count = 0
        yield f"data: {json.dumps({'type': 'connection', 'message': 'Connected', 'timestamp': datetime.now().isoformat()})}\n\n"

        while True:
            try:
                logs = load_logs_from_file()
                if len(logs) > last_count:
                    new_logs = logs[last_count:]
                    for log in new_logs:
                        if level and log.get("level", "").upper() != level.upper():
                            continue
                        if search and search.lower() not in log.get("message", "").lower():
                            continue
                        yield f"data: {json.dumps({'type': 'log', 'data': log})}\n\n"
                    last_count = len(logs)

                yield f"data: {json.dumps({'type': 'heartbeat', 'timestamp': datetime.now().isoformat()})}\n\n"
                await asyncio.sleep(1)

            except asyncio.CancelledError:
                break
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error','message': str(e),'timestamp': datetime.now().isoformat()})}\n\n"
                await asyncio.sleep(5)

    return StreamingResponse(log_generator(), media_type="text/event-stream")


@app.get("/logs/download", dependencies=[require("admin")])
async def download_logs(
    level: Optional[str] = Query(None, description="Filter by log level"),
    start_time: Optional[str] = Query(None, description="Start time filter"),
    end_time: Optional[str] = Query(None, description="End time filter"),
    format: str = Query("json", description="Download format: json or csv")
):
    """Download logs as a file."""
    try:
        # Parse filters
        start_dt = datetime.fromisoformat(start_time.replace('Z', '+00:00')) if start_time else None
        end_dt = datetime.fromisoformat(end_time.replace('Z', '+00:00')) if end_time else None
        
        logs, _ = log_manager.get_logs(
            limit=10000,  # Large limit for download
            level=level,
            start_time=start_dt,
            end_time=end_dt
        )
        
        if format.lower() == "csv":
            import csv
            import io
            
            output = io.StringIO()
            if logs:
                writer = csv.DictWriter(output, fieldnames=logs[0].keys())
                writer.writeheader()
                writer.writerows(logs)
            
            content = output.getvalue()
            filename = f"logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            media_type = "text/csv"
        else:
            content = json.dumps(logs, indent=2)
            filename = f"logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            media_type = "application/json"
        
        return StreamingResponse(
            io.StringIO(content),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to download logs: {str(e)}")


async def check_for_new_episodes(mp3_files: List[Dict]) -> List[Dict]:
    """
    Check which MP3 files are new (not already in OpenSearch).
    
    Args:
        mp3_files: List of MP3 file info from SeaweedFS
        
    Returns:
        List of new files that need processing
    """
    from opensearch import check_episode_exists
    from main import generate_episode_id
    
    new_files = []
    
    logger.info(f" Checking {len(mp3_files)} files against OpenSearch...")
    
    for i, file_info in enumerate(mp3_files, 1):
        file_path = file_info['path']
        
        try:
            episode_id = generate_episode_id(file_path, None)
            
            exists = check_episode_exists(episode_id)
            
            if not exists:
                new_files.append(file_info)
                if i <= 10: 
                    logger.info(f"   🆕 New file: {file_path}")
            else:
                if i <= 10:  
                    logger.info(f"    Exists: {file_path}")
            
            if i % 50 == 0:
                logger.info(f"    Checked {i}/{len(mp3_files)} files...")
                
        except Exception as e:
            logger.info(f"    Error checking {file_path}: {str(e)}")
            new_files.append(file_info)
    
    logger.info(" Check complete: {len(new_files)} new files found")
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
            filename = os.path.splitext(os.path.basename(mp3_path))[0]
            return filename
            
    except Exception as e:
        filename = os.path.splitext(os.path.basename(mp3_path))[0]
        return filename
    
async def run_single_file_processing(file_path: str, with_speaker_assignment: bool, with_ai_summary: bool, display_name: str):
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
        logger.info(f" Processing single file: {file_path}")
        processing_status["progress"]["current_stage"] = "processing"
        
        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor() as executor:
            await loop.run_in_executor(
                executor,
                process,
                file_path,
                with_speaker_assignment,
                hardware_config,
                with_ai_summary,
                display_name
            )
        
        processing_status["progress"]["processed_files"] = 1
        processing_status["progress"]["current_stage"] = "completed"
        logger.info(" Successfully processed: {file_path}")
        
    except Exception as e:
        processing_status["progress"]["failed_files"] = 1
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        logger.error(f" Failed to process {file_path}: {str(e)}")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None

async def run_batch_processing(bucket: str, input_prefix: str, with_speaker_assignment: bool, with_ai_summary:bool, display_name: str):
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
        logger.info(f" Starting batch processing from {bucket}/{input_prefix}")
        processing_status["progress"]["current_stage"] = "scanning"
        
        mp3_files = storage.find_files_recursive(
            dir_path=input_prefix,
            file_extensions=['.mp3']
        )
        
        processing_status["progress"]["total_files"] = len(mp3_files)
        
        if not mp3_files:
            logger.info(" No MP3 files found")
            processing_status["progress"]["current_stage"] = "completed"
            return
        
        logger.info(f" Found {len(mp3_files)} MP3 files to process")
        processing_status["progress"]["current_stage"] = "processing"
        
        processed_count = 0
        failed_count = 0
        
        for i, file_info in enumerate(mp3_files, 1):
            file_path = file_info['path']
            file_name = file_info['name']
            
            try:
                processing_status["current_file"] = file_path
                processing_status["progress"]["current_stage"] = f"processing {i}/{len(mp3_files)}"
                
                logger.info(f" [{i}/{len(mp3_files)}] Processing: {file_name}")
                
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor() as executor:
                    await loop.run_in_executor(
                        executor,
                        process,
                        file_path,
                        with_speaker_assignment,
                        hardware_config,
                        with_ai_summary,
                        display_name
                    )
                
                processed_count += 1
                processing_status["progress"]["processed_files"] = processed_count
                logger.info(" [{i}/{len(mp3_files)}] Successfully processed: {file_name}")
                
            except Exception as e:
                failed_count += 1
                processing_status["progress"]["failed_files"] = failed_count
                processing_status["last_error"] = str(e)
                logger.error(f" [{i}/{len(mp3_files)}] Failed to process {file_name}: {str(e)}")
                continue
        
        processing_status["progress"]["current_stage"] = "completed"
        logger.info(" Batch processing completed: {processed_count} success, {failed_count} failed")
        
    except Exception as e:
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        logger.error(f" Batch processing failed: {str(e)}")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None

@app.get("/config", dependencies=[require("admin")])
async def get_config():
    """Get current configuration."""
    try:
        from config import (
            OPENSEARCH_ENDPOINT, OPENSEARCH_PORT,
            SEAWEED_FILER_URL, SEAWEED_BUCKET,
            HUGGING_FACE_TOKEN, OLLAMA_ENDPOINT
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
                "hugging_face_configured": bool(HUGGING_FACE_TOKEN),
                "ollama_endpoint": OLLAMA_ENDPOINT,
                "ollama_configured": bool(OLLAMA_ENDPOINT)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get config: {str(e)}")
    
@app.post("/process/file", dependencies=[require("admin", service=True)])
async def process_file(request: ProcessFileRequest, background_tasks: BackgroundTasks):
    """Process a single MP3 file (only if not already processed)."""
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    try:
        logger.info(f"DEBUG: Checking file exists for: {request.file_path}")
        logger.info(f"DEBUG: Storage config: {storage}")
        
        if not storage.file_exists(request.file_path):
            raise HTTPException(status_code=404, detail=f"File not found: {request.file_path}")
        
        logger.info(f"DEBUG: Checking if use with Speaker assignment: {request.with_speaker_assignment}")
        logger.info(f"DEBUG: Checking if use with AI summary: {request.with_ai_summary}")
        print(request)
        
        background_tasks.add_task(
            run_single_file_processing,
            request.file_path,
            request.with_speaker_assignment,
            request.with_ai_summary,
            request.display_name
        )
        _claim_processing()
        
        logger.info(f" Started processing file: {request.file_path}")
        
        return {
            "message": "File processing started",
            "file_path": request.file_path,
            "with_speaker_assignment": request.with_speaker_assignment,
            "with_ai_summary": request.with_ai_summary,
            "display_name": request.display_name,
            "status": "started"
        }
    except Exception as e:
        logger.info(f"{request.file_path}")
        logger.error(f" Failed to start file processing: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/")
async def root():
    """API root endpoint with basic information."""
    return {
        "name": "YakHack API",
        "version": "1.4.0",
        "description": "AI-powered transcription and analysis of recordings for research and teaching",
        "status": "running",
        "timestamp": datetime.now().isoformat(),
        "endpoints": {
            "health": "/health",
            "hardware": "/hardware", 
            "processing": "/process/*",
            "force_processing": "/process/force",
            "scan": "/scan",
            "force_scan": "/scan/force",
            "scan_podcast": "/scan/podcast/{podcast_name}",
            "force_scan_podcast": "/scan/podcast/{podcast_name}/force",
            "status": "/status",
            "logs": "/logs",
            "docs": "/docs"
        }
    }

@app.get("/debug/metadata/{path:path}", dependencies=[require("admin")])
async def debug_metadata_extraction(path: str):
    """Debug endpoint to see what metadata is being extracted."""
    try:
        import tempfile
        from metadata import extract_metadata_with_original_path
        
        if not storage.file_exists(path):
            return {"error": f"File not found: {path}"}
        
        with tempfile.TemporaryDirectory() as temp_dir:
            local_mp3_path = os.path.join(temp_dir, os.path.basename(path))
            
            mp3_content = storage.read_file(path)
            with open(local_mp3_path, 'wb') as f:
                f.write(mp3_content)
            
            metadata = extract_metadata_with_original_path(local_mp3_path, path,"")
            
            podcast_name_from_path = extract_podcast_name_from_path(path)
            
            podcast_by_path = find_podcast_entry(podcast_name_from_path)
            podcast_by_album = find_podcast_entry(metadata.album) if metadata.album != podcast_name_from_path else None
            
            return {
                "file_path": path,
                "path_analysis": {
                    "podcast_name_from_path": podcast_name_from_path,
                    "path_parts": path.replace('\\', '/').split('/'),
                    "podcast_found_by_path": podcast_by_path is not None,
                    "podcast_by_path_name": podcast_by_path.podcast_name if podcast_by_path else None
                },
                "metadata_analysis": {
                    "title": metadata.title,
                    "artist": metadata.artist,
                    "album": metadata.album,
                    "date": metadata.date,
                    "genre": metadata.genre,
                    "podcast_found_by_album": podcast_by_album is not None,
                    "podcast_by_album_name": podcast_by_album.podcast_name if podcast_by_album else None
                },
                "decision_logic": {
                    "should_use_path": podcast_name_from_path != metadata.album,
                    "priority": "path-derived podcast name should take precedence",
                    "final_podcast_name": podcast_name_from_path  
                }
            }
            
    except Exception as e:
        return {"error": str(e), "path": path}


def process_file_with_forced_path_priority(mp3_file_path, with_speaker_assignment, hw, display_name):
    """
    Process a file with FORCED priority to path-derived podcast name.
    This version completely ignores metadata album for podcast selection.
    """
    logger.info(f" [FORCED-PATH] Processing: {mp3_file_path}")
    
    process_start_time = time.time()
    
    base = os.path.splitext(os.path.basename(mp3_file_path))[0]
    
    with tempfile.TemporaryDirectory() as temp_dir:
        local_mp3_path = os.path.join(temp_dir, os.path.basename(mp3_file_path))
        local_output_dir = os.path.join(temp_dir, "output", base)
        os.makedirs(local_output_dir, exist_ok=True)
        
        logger.info(f" [FORCED-PATH] Downloading MP3 from SeaweedFS...")
        mp3_content = storage.read_file(mp3_file_path)
        if not mp3_content:
            logger.error(f" [FORCED-PATH] Failed to download {mp3_file_path}")
            return
        
        with open(local_mp3_path, 'wb') as f:
            f.write(mp3_content)
        logger.info(f" [FORCED-PATH] MP3 downloaded ({len(mp3_content)} bytes)")
        
        logger.info(" [FORCED-PATH] Loading podcast metadata...")
        metadata = extract_metadata_with_original_path(local_mp3_path, mp3_file_path, display_name)
        
        logger.info(" [FORCED-PATH] Determining podcast from file path ONLY...")
        podcast_name_from_path = extract_podcast_name_from_path(mp3_file_path)
        logger.info(f" [FORCED-PATH] Extracted podcast name from path: '{podcast_name_from_path}'")
        logger.info(f" [FORCED-PATH] Metadata album (IGNORED): '{metadata.album}'")
        
        podcast = find_podcast_entry(podcast_name_from_path)
        
        if not podcast:
            logger.info(f"🆕 [FORCED-PATH] Creating new podcast entry for: '{podcast_name_from_path}'")
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path,
                description=f"Auto-generated entry for {podcast_name_from_path}",
                language="de",
                banner="",
                default_speakers=[]
            )
            with_speaker_assignment = False
            logger.warning(f" [FORCED-PATH] New podcast: speakers are separated but not named")
        else:
            logger.info(f" [FORCED-PATH] Found existing podcast: '{podcast.podcast_name}'")
        
        if podcast.podcast_name != podcast_name_from_path:
            logger.warning(f" [FORCED-PATH] WARNING: Podcast name mismatch!")
            logger.warning(f"   Expected: '{podcast_name_from_path}'")
            logger.warning(f"   Found: '{podcast.podcast_name}'")
            logger.warning(f"   Forcing podcast name to match path...")
            
            podcast = PodcastEntry(
                podcast_name=podcast_name_from_path,
                description=podcast.description,
                language=podcast.language,
                banner=podcast.banner,
                default_speakers=podcast.default_speakers
            )
        
        episode_id = generate_episode_id(mp3_file_path, asdict(metadata))
        logger.info(f" [FORCED-PATH] Generated episode ID: {episode_id}")
        
        if check_episode_exists(episode_id):
            logger.info(f" [FORCED-PATH] Episode already exists, skipping: {episode_id}")
            return
        
        logger.info(f" [FORCED-PATH] Starting transcription...")
        separated = podcast.separate_speakers if podcast else True
        transcript = runTranscribe(local_mp3_path, separated, local_output_dir, hw, enable_post_processing=False, language=podcast.language if podcast else "de", engine=podcast.asr_engine if podcast else None)
        
        speaker_mapping = {}
        speaker_identity: Dict[str, Dict[str, Any]] = {}
        if not separated:
            mark_single_speaker(transcript)
        if separated and with_speaker_assignment and podcast and podcast.default_speakers:
            logger.info("🎭 [FORCED-PATH] Starting speaker identification...")
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, True)
        else:  # numbered, or the host of a single-speaker podcast (#33)
            speaker_mapping, speaker_identity, _ = speaker_identities(transcript, podcast, with_speaker_assignment, separated=separated)
        
        logger.info(" [FORCED-PATH] Applying cleanup...")
        transcript = apply_post_processing_cleanup(transcript, speaker_mapping)
        
        logger.info(" [FORCED-PATH] Analyzing content...")
        categorize = categorize_podcast_enhanced(transcript, use_opensearch_context=True, apply_speaker_merging=False)
        if not categorize:
            categorize = {"genre": "unknown", "topics": [], "public_persons": []}
        
        logger.info(" [FORCED-PATH] Generating summary...")
        episodeSummary, summaryStatements = summarize_episode_with_statements(transcript, podcast, metadata, bool(speaker_mapping), language=podcast.language if podcast else "de")
        
        speakers_section = []
        if speaker_mapping:
            speaker_summaries = summarize_speaker_opinion_from_transcript(transcript, speaker_mapping, episodeSummary)
            for speaker_id, speaker_name in speaker_mapping.items():
                summary = speaker_summaries.get(speaker_name, "")
                speakers_section.append({"id": speaker_id, "name": speaker_name, "summary": summary,
                                         **_speaker_identity_fields(speaker_identity.get(speaker_id))})
        
        result = Result(
            podcast=podcast,  
            episodeMetadata=metadata,
            content=transcript,
            summary=EpisodeSummary(episode=episodeSummary, statements=summaryStatements),
            categorize=categorize,
            speakers=speakers_section
        )
        result_dict = asdict(result)
        result_dict["episode_id"] = episode_id
        result_dict["source_file"] = mp3_file_path
        result_dict["provenance"] = episode_provenance(  # how each AI result came about (#50)
            transcript, summary=True, categories=True, speaker_summaries=bool(speaker_mapping))
        
        logger.info(" [FORCED-PATH] Indexing to OpenSearch...")
        logger.info(f" [FORCED-PATH] VERIFICATION - Podcast name in result: '{result.podcast.podcast_name}'")
        logger.info(f" [FORCED-PATH] VERIFICATION - Expected podcast name: '{podcast_name_from_path}'")
        
        try:
            response = insert_segment(result_dict, episode_id)
            index_result_segments_logged(result_dict, episode_id)
            logger.info(f"DEBUG {mp3_file_path}", result_dict)
            logger.info(f" [FORCED-PATH] Successfully indexed: {response.get('_id', 'unknown')}")
            logger.info(f" [FORCED-PATH] Podcast in OpenSearch: '{podcast.podcast_name}' (FORCED from path: '{podcast_name_from_path}')")
        except Exception as e:
            logger.error(f" [FORCED-PATH] Failed to index: {e}")
            raise
        
        total_time = time.time() - process_start_time
        logger.info(f" [FORCED-PATH] Processing completed in {total_time:.2f}s")
        logger.info(f" [FORCED-PATH] Episode processed with ID: {episode_id}")
        
        logger.info(f" [FORCED-PATH] FINAL VERIFICATION:")
        logger.info(f"   File path: {mp3_file_path}")
        logger.info(f"   Path-derived podcast: '{podcast_name_from_path}'")
        logger.info(f"   Metadata album: '{metadata.album}'")
        logger.info(f"   Result podcast name: '{result.podcast.podcast_name}'")
        logger.info(f"   Episode ID: {episode_id}")


def process_file_force_fixed(mp3_file_path, with_speaker_assignment, hw):
    """
    FIXED Force processing function that completely ignores metadata album.
    """
    logger.info(f" [FORCE-FIXED] Processing: {mp3_file_path}")
    logger.warning(f" [FORCE-FIXED] Skipping duplicate check - will overwrite existing entries")
    logger.warning(f" [FORCE-FIXED] IGNORING metadata album - using PATH ONLY for podcast name")
       
    return process_file_with_forced_path_priority(mp3_file_path, with_speaker_assignment, hw)


@app.post("/debug/process/{path:path}", dependencies=[require("admin")])
async def debug_process_file(path: str, background_tasks: BackgroundTasks):
    """Debug endpoint to process a file with detailed logging."""
    if _processing_busy():
        raise HTTPException(status_code=409, detail="Processing already in progress")
    
    try:
        if not storage.file_exists(path):
            raise HTTPException(status_code=404, detail=f"File not found: {path}")
        
        background_tasks.add_task(
            debug_single_file_processing,
            path,
            True 
        )
        _claim_processing()
        
        logger.info(f" Started DEBUG processing file: {path}")
        
        return {
            "message": "Debug file processing started",
            "file_path": path,
            "debug_mode": True,
            "status": "started"
        }
    except Exception as e:
        logger.error(f" Failed to start debug file processing: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


async def debug_single_file_processing(file_path: str, with_speaker_assignment: bool):
    """Debug version of single file processing with detailed logging."""
    global processing_status, hardware_config
    
    processing_status.update({
        "is_processing": True,
        "current_file": file_path,
        "progress": {
            "total_files": 1,
            "processed_files": 0,
            "failed_files": 0,
            "current_stage": "debug_processing"
        },
        "start_time": datetime.now().isoformat(),
        "estimated_completion": None,
        "last_error": None
    })
    
    try:
        logger.info(f" DEBUG processing single file: {file_path}")
        processing_status["progress"]["current_stage"] = "debug_processing"
        
        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor() as executor:
            await loop.run_in_executor(
                executor,
                process_file_with_forced_path_priority, 
                file_path,
                with_speaker_assignment,
                hardware_config
            )
        
        processing_status["progress"]["processed_files"] = 1
        processing_status["progress"]["current_stage"] = "completed"
        logger.info(" Successfully DEBUG processed: {file_path}")
        
    except Exception as e:
        processing_status["progress"]["failed_files"] = 1
        processing_status["progress"]["current_stage"] = "failed"
        processing_status["last_error"] = str(e)
        logger.error(f" Failed to DEBUG process {file_path}: {str(e)}")
    
    finally:
        processing_status["is_processing"] = False
        processing_status["current_file"] = None


# --- analysis projects (#52) ------------------------------------------------------------


class AnalysisProjectRequest(BaseModel):
    title: str
    research_question: str
    corpus: Dict[str, Any]
    unit: str = "segment"
    context_unit: int = 1
    model: Optional[str] = None
    categories: List[Dict[str, Any]] = Field(default_factory=list)


class AnalysisSettingsRequest(BaseModel):
    revision: Optional[int] = None
    title: Optional[str] = None
    research_question: Optional[str] = None
    corpus: Optional[Dict[str, Any]] = None
    unit: Optional[str] = None
    context_unit: Optional[int] = None
    model: Optional[str] = None


class CodebookDraftRequest(BaseModel):
    revision: Optional[int] = None
    categories: List[Dict[str, Any]]


class CodebookFreezeRequest(BaseModel):
    revision: Optional[int] = None
    note: str = ""
    start_run: bool = False  # recode the corpus with the new version right away


def get_analysis_projects():
    from runner.analysis import get_analysis_projects as factory

    return factory()


def _actor(principal: Principal) -> str:
    return principal.username or principal.name or principal.subject


async def _corpus_visible_or_404(corpus: Optional[Dict[str, Any]], visible: Optional[set]) -> None:
    """Every podcast of a corpus must be one this person may see; others answer like unknown ones."""
    for name in (corpus or {}).get("podcasts") or []:
        _podcast_or_404(str(name).strip(), visible)


@app.get("/analysis/projects")
async def list_analysis_projects(principal: Principal = require("viewer")):
    """The analysis projects whose whole corpus this person may see, most recently changed first."""
    visible = await _visible_podcasts(principal)
    projects = await _admin_call(get_analysis_projects().list_projects, visible,
                                 unavailable="The analysis projects could not be loaded.")
    return {"projects": projects}


@app.post("/analysis/projects", status_code=201)
async def create_analysis_project(request: AnalysisProjectRequest, principal: Principal = require("editor")):
    """A project with research question, corpus, unit of analysis and an optional first codebook draft."""
    await _corpus_visible_or_404(request.corpus, await _visible_podcasts(principal))
    return await _admin_call(get_analysis_projects().create, request.model_dump(), _actor(principal),
                             unavailable="The project could not be saved.")


@app.get("/analysis/projects/{project_id}")
async def get_analysis_project(project_id: str, principal: Principal = require("viewer")):
    """The project with its codebook draft, every frozen version and its change history."""
    return await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                             unavailable="The project could not be loaded.")


@app.patch("/analysis/projects/{project_id}")
async def update_analysis_project(project_id: str, request: AnalysisSettingsRequest,
                                  principal: Principal = require("editor")):
    """
    Change the project's settings; fields left out stay. revision: the one you started
    from; 409 when someone else saved in between.
    """
    visible = await _visible_podcasts(principal)
    changes = request.model_dump(exclude_none=True, exclude={"revision"})
    if "corpus" in changes:
        await _corpus_visible_or_404(changes["corpus"], visible)
    return await _admin_call(get_analysis_projects().update_settings, project_id, changes, _actor(principal),
                             request.revision, visible, unavailable="The project could not be saved.")


@app.put("/analysis/projects/{project_id}/codebook")
async def save_codebook_draft(project_id: str, request: CodebookDraftRequest, principal: Principal = require("editor")):
    """Replace the codebook draft. Categories keep their id; new ones get one. Frozen versions stay as they are."""
    return await _admin_call(get_analysis_projects().put_draft, project_id, request.categories, _actor(principal),
                             request.revision, await _visible_podcasts(principal),
                             unavailable="The codebook could not be saved.")


@app.post("/analysis/projects/{project_id}/versions", status_code=201)
async def freeze_codebook(project_id: str, request: CodebookFreezeRequest, principal: Principal = require("editor")):
    """
    Freeze the draft as the next codebook version. 400 if a category has no definition,
    409 if nothing changed. start_run: also code the corpus with the new version
    (the recoding after accepted suggestions); the run is returned as started_run.
    """
    visible = await _visible_podcasts(principal)
    project = await _admin_call(get_analysis_projects().freeze, project_id, request.note, _actor(principal),
                                request.revision, visible, unavailable="The codebook could not be saved.")
    if not request.start_run:
        return project
    version = project["versions"][-1]
    runner = get_coding_runner()
    run = await _admin_call(runner.start, project, version, _actor(principal),
                            unavailable="The coding run could not be started.")
    _launch(runner.execute(project, version, run))
    return {**project, "started_run": run}


@app.delete("/analysis/projects/{project_id}")
async def delete_analysis_project(project_id: str, principal: Principal = require("editor")):
    """Delete a project with its runs, codings and suggestions. 409 while a run is active (cancel it first)."""
    visible = await _visible_podcasts(principal)
    await _admin_call(get_analysis_projects().get, project_id, visible, unavailable="The project could not be loaded.")
    runner = get_coding_runner()
    runs = await _admin_call(runner.runs, project_id, unavailable="The coding runs could not be loaded.")
    active = [r for r in runs if r["status"] in ("queued", "running")]
    if active:
        raise HTTPException(status_code=409, detail=f"Run {active[0]['run_id']} is still {active[0]['status']}; cancel it first.")
    removed = await _admin_call(runner.store.delete_project, project_id, unavailable="The codings could not be deleted.")
    await _admin_call(get_analysis_projects().delete, project_id, visible, unavailable="The project could not be deleted.")
    return {"project_id": project_id, "deleted_coding_documents": removed}


@app.get("/analysis/projects/{project_id}/versions/{version}")
async def get_codebook_version(project_id: str, version: int, principal: Principal = require("viewer")):
    return await _admin_call(get_analysis_projects().version, project_id, version, await _visible_podcasts(principal),
                             unavailable="The project could not be loaded.")


@app.get("/analysis/projects/{project_id}/diff")
async def diff_codebook(project_id: str, before: str, after: str = "draft", principal: Principal = require("viewer")):
    """What changed between two codebook states (version numbers or "draft"), category by category."""
    return await _admin_call(get_analysis_projects().diff, project_id, before, after,
                             await _visible_podcasts(principal), unavailable="The project could not be loaded.")


class CodingRunRequest(BaseModel):
    version: int


_coding_runner = None
_coding_tasks: set = set()


def get_coding_runner():
    global _coding_runner
    if _coding_runner is None:
        from runner.coding import CODING_MAX_TOKENS, CodingRunner, CodingStore
        from runner.llm import get_judge_client
        from runner.statements import judge_model

        # Coding is careful classification, like the support check: it runs where the judge runs
        # (SUPPORT_CHECK_URL, else the summary server), with the judge's model unless the project names
        # one. Of their codes in the check of 2026-12-02, about 11 of 15 were right with Gemma 3 12B, about 10 of 22 with 4B.
        def ask(prompt: str, model: Optional[str]) -> str:
            return get_judge_client().complete(prompt, model=model or judge_model(), temperature=0.0,
                                               max_tokens=CODING_MAX_TOKENS)

        _coding_runner = CodingRunner(CodingStore(), get_library_service(), ask,
                                      model_name=lambda model: model or judge_model())
    return _coding_runner


def _launch(coro) -> None:
    task = asyncio.create_task(coro)
    _coding_tasks.add(task)
    task.add_done_callback(_coding_tasks.discard)


async def _project_and_run(project_id: str, run_id: str, principal: Principal):
    project = await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                                unavailable="The project could not be loaded.")
    runs = await _admin_call(get_coding_runner().runs, project_id, unavailable="The coding runs could not be loaded.")
    run = next((r for r in runs if r["run_id"] == run_id), None)
    if run is None:
        raise HTTPException(status_code=404, detail=f"No coding run {run_id} in this analysis.")
    return project, run


@app.post("/analysis/projects/{project_id}/runs", status_code=202)
async def start_coding_run(project_id: str, request: CodingRunRequest, principal: Principal = require("editor")):
    """
    Code the corpus against a frozen codebook version, in the background. 409 while
    another run of the project is queued or running. Poll the run for its progress.
    """
    visible = await _visible_podcasts(principal)
    project = await _admin_call(get_analysis_projects().get, project_id, visible,
                                unavailable="The project could not be loaded.")
    version = await _admin_call(get_analysis_projects().version, project_id, request.version, visible,
                                unavailable="The project could not be loaded.")
    runner = get_coding_runner()
    run = await _admin_call(runner.start, project, version, _actor(principal),
                            unavailable="The coding run could not be started.")
    _launch(runner.execute(project, version, run))
    return run


@app.get("/analysis/projects/{project_id}/runs")
async def list_coding_runs(project_id: str, principal: Principal = require("viewer")):
    await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                      unavailable="The project could not be loaded.")
    return {"runs": await _admin_call(get_coding_runner().runs, project_id,
                                      unavailable="The coding runs could not be loaded.")}


@app.get("/analysis/projects/{project_id}/runs/{run_id}")
async def get_coding_run(project_id: str, run_id: str, principal: Principal = require("viewer")):
    """The run with its progress and the number of units per category."""
    _, run = await _project_and_run(project_id, run_id, principal)
    counts = await _admin_call(get_coding_runner().store.counts, run_id, unavailable="The codings could not be loaded.")
    return {**run, "category_counts": counts}


@app.get("/analysis/projects/{project_id}/runs/{run_id}/units")
async def list_coded_units(project_id: str, run_id: str, category_id: Optional[str] = None, size: int = 50,
                           offset: int = 0, principal: Principal = require("viewer")):
    """Coded units in transcript order, each with its codes (category, quote, confidence); optionally one category's."""
    await _project_and_run(project_id, run_id, principal)
    size = max(1, min(size, 500))
    return await _admin_call(get_coding_runner().store.units, run_id, category_id=category_id, size=size,
                             offset=max(0, offset), unavailable="The codings could not be loaded.")


@app.post("/analysis/projects/{project_id}/runs/{run_id}/cancel")
async def cancel_coding_run(project_id: str, run_id: str, principal: Principal = require("editor")):
    _, run = await _project_and_run(project_id, run_id, principal)
    return await _admin_call(get_coding_runner().cancel, run, unavailable="The coding run could not be changed.")


@app.post("/analysis/projects/{project_id}/runs/{run_id}/resume", status_code=202)
async def resume_coding_run(project_id: str, run_id: str, principal: Principal = require("editor")):
    """Continue an interrupted or failed run; units already coded are kept."""
    project, run = await _project_and_run(project_id, run_id, principal)
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    runner = get_coding_runner()
    run = await _admin_call(runner.resume, project, run, unavailable="The coding run could not be changed.")
    _launch(runner.execute(project, version, run))
    return run


class SuggestionAcceptRequest(BaseModel):
    revision: Optional[int] = None
    name: Optional[str] = None
    definition: Optional[str] = None
    anchor_example: Optional[str] = None
    coding_rule: Optional[str] = None


class SuggestionDiscardRequest(BaseModel):
    reason: str = ""


def _suggestions_id(run_id: str) -> str:
    return f"{run_id}:suggestions"


async def _generate_suggestions(project: Dict[str, Any], version: Dict[str, Any], run: Dict[str, Any],
                                record: Dict[str, Any], kept: List[Dict[str, Any]]) -> None:
    """Make the suggestions and store them after the decided ones kept from before."""
    from runner.llm import get_judge_client
    from runner.statements import judge_model
    from runner.suggestions import SUGGESTIONS_MAX_TOKENS, suggest

    store = get_coding_runner().store

    def ask(prompt: str) -> str:
        return get_judge_client().complete(prompt, model=project.get("model") or judge_model(), temperature=0.0,
                                           max_tokens=SUGGESTIONS_MAX_TOKENS)

    try:
        units = await asyncio.to_thread(store.all_units, run["run_id"])
        found = await asyncio.to_thread(suggest, project, project["draft"]["categories"] or version["categories"],
                                        units, ask, project.get("draft", {}).get("prompt"))
        record.update(status="done", suggestions=kept + found, finished_at=_now_iso())
    except Exception as exc:  # noqa: BLE001 - the record says why
        logger.error(f" [SUGGEST] Run {run['run_id']}: {exc}")
        record.update(status="failed", error=str(exc)[:500], finished_at=_now_iso())
    await asyncio.to_thread(store.put, _suggestions_id(run["run_id"]), record)


def _now_iso() -> str:
    from runner.coding import utc_now

    return utc_now()


@app.post("/analysis/projects/{project_id}/runs/{run_id}/suggestions", status_code=202)
async def suggest_categories(project_id: str, run_id: str, principal: Principal = require("editor")):
    """
    Propose new categories from the material the run could not code (its residual notes),
    in the background. 409 unless the run is done, or while suggestions are being made.
    Replaces earlier suggestions of the run that were neither accepted nor discarded.
    """
    from runner.statements import judge_model
    from runner.suggestions import SUGGESTIONS_PROMPT_VERSION

    project, run = await _project_and_run(project_id, run_id, principal)
    if run["status"] != "done":
        raise HTTPException(status_code=409, detail=f"Run {run_id} is {run['status']}; suggestions need a finished run.")
    store = get_coding_runner().store
    previous = await _admin_call(store.get, _suggestions_id(run_id), unavailable="The suggestions could not be loaded.")
    if previous and previous.get("status") == "generating":
        raise HTTPException(status_code=409, detail="Suggestions for this run are being made.")
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    record = {"doc_type": "suggestions", "project_id": project_id, "run_id": run_id, "status": "generating",
              "created_at": _now_iso(), "created_by": _actor(principal), "finished_at": None, "error": None,
              "model": project.get("model") or judge_model(), "prompt_version": SUGGESTIONS_PROMPT_VERSION,
              "suggestions": [s for s in (previous or {}).get("suggestions", []) if s["status"] != "open"]}
    await _admin_call(store.put, _suggestions_id(run_id), record, unavailable="The suggestions could not be saved.")
    _launch(_generate_suggestions(project, version, run, dict(record), list(record["suggestions"])))
    return record


@app.get("/analysis/projects/{project_id}/runs/{run_id}/suggestions")
async def list_suggestions(project_id: str, run_id: str, principal: Principal = require("viewer")):
    await _project_and_run(project_id, run_id, principal)
    found = await _admin_call(get_coding_runner().store.get, _suggestions_id(run_id),
                              unavailable="The suggestions could not be loaded.")
    if found is None:
        raise HTTPException(status_code=404, detail="No suggestions for this run yet.")
    return found


async def _open_suggestion(project_id: str, run_id: str, suggestion_id: str, principal: Principal):
    from runner.suggestions import find

    await _project_and_run(project_id, run_id, principal)
    record = await _admin_call(get_coding_runner().store.get, _suggestions_id(run_id),
                               unavailable="The suggestions could not be loaded.")
    suggestion = find(record, suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail=f"No suggestion {suggestion_id} for this run.")
    if suggestion["status"] != "open":
        raise HTTPException(status_code=409, detail=f"Suggestion {suggestion_id} was already {suggestion['status']}.")
    return record, suggestion


@app.post("/analysis/projects/{project_id}/runs/{run_id}/suggestions/{suggestion_id}/accept")
async def accept_suggestion(project_id: str, run_id: str, suggestion_id: str, request: SuggestionAcceptRequest,
                            principal: Principal = require("editor")):
    """
    Put a suggested category into the codebook draft, as suggested or with the fields
    given here. Freeze a new version (with start_run) to recode the corpus with it.
    """
    record, suggestion = await _open_suggestion(project_id, run_id, suggestion_id, principal)
    edits = request.model_dump(exclude_none=True, exclude={"revision"})
    category = {k: suggestion[k] for k in ("name", "definition", "anchor_example", "coding_rule")}
    category.update(edits)
    category["origin"] = "inductive"
    summary = (f"Accepted the suggested category {category['name']} ({len(suggestion['units'])} units in run {run_id})"
               + (", edited first." if edits else "."))
    project = await _admin_call(get_analysis_projects().add_category, project_id, category, _actor(principal),
                                action="suggestion.accept", summary=summary, revision=request.revision,
                                visible_podcasts=await _visible_podcasts(principal),
                                unavailable="The codebook could not be saved.")
    suggestion.update(status="accepted", decided_by=_actor(principal), decided_at=_now_iso(),
                      category_id=project["draft"]["categories"][-1]["id"])
    await _admin_call(get_coding_runner().store.put, _suggestions_id(run_id), record,
                      unavailable="The suggestions could not be saved.")
    return project


@app.post("/analysis/projects/{project_id}/runs/{run_id}/suggestions/{suggestion_id}/discard")
async def discard_suggestion(project_id: str, run_id: str, suggestion_id: str, request: SuggestionDiscardRequest,
                             principal: Principal = require("editor")):
    """Leave a suggested category out of the codebook; the project's history keeps the decision."""
    record, suggestion = await _open_suggestion(project_id, run_id, suggestion_id, principal)
    reason = request.reason.strip()[:1000]
    await _admin_call(get_analysis_projects().record_event, project_id, _actor(principal), "suggestion.discard",
                      f"Discarded the suggested category {suggestion['name']}." + (f" {reason}" if reason else ""),
                      [{"field": "suggestion", "before": None,
                        "after": {"name": suggestion["name"], "definition": suggestion["definition"]}}],
                      await _visible_podcasts(principal), unavailable="The project could not be saved.")
    suggestion.update(status="discarded", decided_by=_actor(principal), decided_at=_now_iso(), reason=reason)
    await _admin_call(get_coding_runner().store.put, _suggestions_id(run_id), record,
                      unavailable="The suggestions could not be saved.")
    return record


# Standalone: the API also serves the built web app (web/dist) on the same port, the API
# under /api as the app expects. Without a build it is the API alone (runner/web_ui.py).
from runner.web_ui import web_dist, with_web_ui  # noqa: E402

server = with_web_ui(app)


# --- agreement: people code a sample (#52 slice 5) -------------------------------------


class SampleRequest(BaseModel):
    size: int = 50
    seed: Optional[int] = None


class HumanCodingRequest(BaseModel):
    category_ids: List[str]


async def _sample(project_id: str, run_id: str, sample_id: str, principal: Principal):
    project, run = await _project_and_run(project_id, run_id, principal)
    store = get_coding_runner().store
    sample = await _admin_call(store.get, f"{run_id}:sample:{sample_id}", unavailable="The sample could not be loaded.")
    if sample is None:
        raise HTTPException(status_code=404, detail=f"No sample {sample_id} for this run.")
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    return project, run, version, sample


def _blind(unit: Dict[str, Any]) -> Dict[str, Any]:
    """What a person coding the sample sees: the unit, never the AI's codes."""
    return {k: unit.get(k) for k in ("unit_id", "episode_id", "episode_title", "podcast_name", "speaker", "start",
                                      "end", "text")}


@app.post("/analysis/projects/{project_id}/runs/{run_id}/samples", status_code=201)
async def create_sample(project_id: str, run_id: str, request: SampleRequest, principal: Principal = require("editor")):
    """
    Draw a random sample of the run's units for people to code (blind to the AI's codes).
    The seed is stored, so the sample can be drawn again. 409 unless the run is done.
    """
    import random as _random
    import uuid

    from runner.agreement import draw_sample

    _, run = await _project_and_run(project_id, run_id, principal)
    if run["status"] != "done":
        raise HTTPException(status_code=409, detail=f"Run {run_id} is {run['status']}; a sample needs a finished run.")
    store = get_coding_runner().store
    units = await _admin_call(store.all_units, run_id, unavailable="The codings could not be loaded.")
    coded = [u["unit_id"] for u in units if u.get("status") == "coded"]
    if not coded:
        raise HTTPException(status_code=409, detail="The run has no coded units to sample.")
    seed = request.seed if request.seed is not None else _random.randrange(1, 10**9)
    sample = {"doc_type": "sample", "sample_id": f"m{uuid.uuid4().hex[:10]}", "project_id": project_id,
              "run_id": run_id, "version": run["version"], "seed": seed, "created_at": _now_iso(),
              "created_by": _actor(principal), "unit_ids": draw_sample(coded, request.size, seed)}
    sample["size"] = len(sample["unit_ids"])
    await _admin_call(store.put, f"{run_id}:sample:{sample['sample_id']}", sample,
                      unavailable="The sample could not be saved.")
    return sample


@app.get("/analysis/projects/{project_id}/runs/{run_id}/samples")
async def list_samples(project_id: str, run_id: str, principal: Principal = require("viewer")):
    await _project_and_run(project_id, run_id, principal)
    return {"samples": await _admin_call(get_coding_runner().store.samples, run_id,
                                         unavailable="The samples could not be loaded.")}


@app.get("/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}")
async def get_sample(project_id: str, run_id: str, sample_id: str, principal: Principal = require("viewer")):
    """The sample's units (without the AI's codes), the codebook version, and your own codings so far."""
    _, _, version, sample = await _sample(project_id, run_id, sample_id, principal)
    store = get_coding_runner().store
    units = await _admin_call(store.units_by_id, run_id, sample["unit_ids"], unavailable="The codings could not be loaded.")
    mine = await _admin_call(store.human_codings, sample_id, _actor(principal), unavailable="The codings could not be loaded.")
    return {**sample, "categories": version["categories"],
            "units": [_blind(units[u]) for u in sample["unit_ids"] if u in units],
            "my_codings": {c["unit_id"]: c["category_ids"] for c in mine}}


@app.put("/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}/codings/{unit_id}")
async def code_sample_unit(project_id: str, run_id: str, sample_id: str, unit_id: str, request: HumanCodingRequest,
                           principal: Principal = require("reviewer")):
    """Your coding of one unit: the categories that apply (an empty list: none applies)."""
    _, _, version, sample = await _sample(project_id, run_id, sample_id, principal)
    if unit_id not in sample["unit_ids"]:
        raise HTTPException(status_code=404, detail=f"Unit {unit_id} is not in this sample.")
    known = {c["id"] for c in version["categories"]}
    unknown = [c for c in request.category_ids if c not in known]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Not categories of codebook version {version['version']}: {', '.join(unknown)}.")
    coder = _actor(principal)
    doc = {"doc_type": "human", "project_id": project_id, "run_id": run_id, "sample_id": sample_id, "coder": coder,
           "unit_id": unit_id, "category_ids": sorted(set(request.category_ids)), "coded_at": _now_iso(), "source": "web"}
    await _admin_call(get_coding_runner().store.put, f"{sample_id}:{coder}:{unit_id}", doc,
                      unavailable="The coding could not be saved.")
    return doc


@app.get("/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}/export.csv")
async def export_sample(project_id: str, run_id: str, sample_id: str, principal: Principal = require("viewer")):
    """The sample as CSV to fill in: one row per unit, one column per category; your own codings filled in."""
    from runner.agreement import export_csv

    _, _, version, sample = await _sample(project_id, run_id, sample_id, principal)
    store = get_coding_runner().store
    units = await _admin_call(store.units_by_id, run_id, sample["unit_ids"], unavailable="The codings could not be loaded.")
    mine = await _admin_call(store.human_codings, sample_id, _actor(principal), unavailable="The codings could not be loaded.")
    text = export_csv(version["categories"], [_blind(units[u]) for u in sample["unit_ids"] if u in units],
                      {c["unit_id"]: set(c["category_ids"]) for c in mine})
    return Response(content="\ufeff" + text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="sample-{sample_id}.csv"'})


@app.post("/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}/import")
async def import_sample(project_id: str, run_id: str, sample_id: str, file: UploadFile = File(...),
                        coder: Optional[str] = Form(None), principal: Principal = require("reviewer")):
    """
    Codings from a filled-in CSV (as exported). Every row in the file counts as coded:
    remove rows you did not code. coder: whose codings these are (default: you); naming
    someone else needs the editor role, e.g. for a colleague's file.
    """
    from runner.agreement import CsvError, import_csv

    _, _, version, sample = await _sample(project_id, run_id, sample_id, principal)
    name = (coder or "").strip()[:120] or _actor(principal)
    if name != _actor(principal) and not principal.has("editor"):
        raise HTTPException(status_code=403, detail="Importing another person's codings needs the editor role.")
    raw = await file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        codings = import_csv(text, version["categories"], sample["unit_ids"])
    except CsvError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    store = get_coding_runner().store
    now = _now_iso()
    for unit_id, categories in codings.items():
        await _admin_call(store.put, f"{sample_id}:{name}:{unit_id}",
                          {"doc_type": "human", "project_id": project_id, "run_id": run_id, "sample_id": sample_id,
                           "coder": name, "unit_id": unit_id, "category_ids": sorted(categories), "coded_at": now,
                           "source": "csv", "imported_by": _actor(principal)},
                          unavailable="The codings could not be saved.")
    return {"coder": name, "units": len(codings)}


@app.get("/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}/agreement")
async def sample_agreement(project_id: str, run_id: str, sample_id: str, principal: Principal = require("viewer")):
    """Cohen's kappa per category: each person against the AI, and people against each other."""
    from runner.agreement import agreement

    _, _, version, sample = await _sample(project_id, run_id, sample_id, principal)
    store = get_coding_runner().store
    units = await _admin_call(store.units_by_id, run_id, sample["unit_ids"], unavailable="The codings could not be loaded.")
    humans = await _admin_call(store.human_codings, sample_id, unavailable="The codings could not be loaded.")
    ai = {u: set(units[u].get("category_ids") or []) for u in sample["unit_ids"]
          if u in units and units[u].get("status") == "coded"}
    people: Dict[str, Dict[str, set]] = {}
    for h in humans:
        people.setdefault(h["coder"], {})[h["unit_id"]] = set(h["category_ids"])
    from runner.agreement import flag_low

    return {"sample_id": sample_id, "version": sample["version"],
            **flag_low(agreement(version["categories"], sample["unit_ids"], ai, people))}


@app.get("/analysis/projects/{project_id}/compare")
async def compare_coding_runs(project_id: str, a: str, b: str, principal: Principal = require("viewer")):
    """
    Two finished runs side by side: settings, kappa per category between them over the
    units both coded, the share coded identically, and the units whose codes changed.
    With unchanged settings the target is kappa >= 0.8 per category (#53).
    """
    from runner.agreement import compare_runs

    _, run_a = await _project_and_run(project_id, a, principal)
    _, run_b = await _project_and_run(project_id, b, principal)
    for run in (run_a, run_b):
        if run["status"] != "done":
            raise HTTPException(status_code=409, detail=f"Run {run['run_id']} is {run['status']}; compare finished runs.")
    projects = get_analysis_projects()
    version_a = await _admin_call(projects.version, project_id, run_a["version"], unavailable="The project could not be loaded.")
    version_b = await _admin_call(projects.version, project_id, run_b["version"], unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    units_a = await _admin_call(store.all_units, a, unavailable="The codings could not be loaded.")
    units_b = await _admin_call(store.all_units, b, unavailable="The codings could not be loaded.")
    return compare_runs(run_a, run_b, version_a["categories"], version_b["categories"], units_a, units_b)


# --- review queue (#53 slice 2) ------------------------------------------------------


class ReviewRequest(BaseModel):
    decisions: List[Dict[str, Any]]


@app.get("/analysis/projects/{project_id}/runs/{run_id}/review")
async def review_queue(project_id: str, run_id: str, category_id: Optional[str] = None, episode_id: Optional[str] = None,
                       state: Optional[str] = None, max_confidence: Optional[float] = None, include_uncoded: bool = False,
                       size: int = 50, offset: int = 0, principal: Principal = require("viewer")):
    """
    The run's coded units with their codes and review decisions. Filters: category,
    episode, state (open, reviewed, accepted, corrected, rejected), max_confidence
    (least certain first), include_uncoded (to find missed categories).
    """
    from runner.review import ReviewError, queue, summary

    _, run = await _project_and_run(project_id, run_id, principal)
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    units = await _admin_call(store.all_units, run_id, unavailable="The codings could not be loaded.")
    reviews = await _admin_call(store.reviews, run_id, unavailable="The reviews could not be loaded.")
    try:
        found = queue(units, reviews, category_id=category_id, episode_id=episode_id, state=state,
                      max_confidence=max_confidence, include_uncoded=include_uncoded)
    except ReviewError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    size, offset = max(1, min(size, 200)), max(0, offset)
    episodes = sorted({(u.get("episode_id"), u.get("episode_title") or u.get("episode_id")) for u in units})
    return {"total": len(found), "units": found[offset:offset + size], "summary": summary(units, reviews, version["categories"]),
            "categories": version["categories"], "episodes": [{"episode_id": e, "title": t} for e, t in episodes]}


@app.put("/analysis/projects/{project_id}/runs/{run_id}/review/{unit_id}")
async def review_unit(project_id: str, run_id: str, unit_id: str, request: ReviewRequest,
                      principal: Principal = require("reviewer")):
    """
    Decide on one unit's codes: accepted / rejected (with a reason) for the AI's codes,
    added for a category it missed. Replaces an earlier decision, which stays in the history.
    """
    from runner.review import ReviewError, review_doc, validate_decisions

    _, run = await _project_and_run(project_id, run_id, principal)
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    unit = await _admin_call(store.get, f"{run_id}:{unit_id}", unavailable="The coding could not be loaded.")
    if unit is None or unit.get("doc_type") != "unit":
        raise HTTPException(status_code=404, detail=f"No coded unit {unit_id} in this run.")
    if unit.get("status") != "coded":
        raise HTTPException(status_code=409, detail="The AI could not code this unit; there is nothing to review.")
    try:
        decisions = validate_decisions(request.decisions, unit, [c["id"] for c in version["categories"]])
    except ReviewError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    previous = await _admin_call(store.get, f"{run_id}:review:{unit_id}", unavailable="The review could not be loaded.")
    doc = review_doc(unit, decisions, _actor(principal), _now_iso(), previous)
    await _admin_call(store.put, f"{run_id}:review:{unit_id}", doc, unavailable="The review could not be saved.")
    return doc


class LearnRequest(BaseModel):
    category_id: str
    kind: str  # "example" or "counter_example"


@app.post("/analysis/projects/{project_id}/runs/{run_id}/review/{unit_id}/learn")
async def learn_from_review(project_id: str, run_id: str, unit_id: str, request: LearnRequest,
                            principal: Principal = require("editor")):
    """
    Turn a reviewed coding into an example (an accepted or added category) or a
    counter-example (a rejected one, with its reason) of that category in the codebook
    draft. It reaches the coding prompt with the next frozen version.
    """
    from runner.review import learning_example

    _, run = await _project_and_run(project_id, run_id, principal)
    store = get_coding_runner().store
    unit = await _admin_call(store.get, f"{run_id}:{unit_id}", unavailable="The coding could not be loaded.")
    review = await _admin_call(store.get, f"{run_id}:review:{unit_id}", unavailable="The review could not be loaded.")
    if unit is None or review is None:
        raise HTTPException(status_code=404, detail="Review this unit first; only reviewed codings become examples.")
    try:
        kind, example = learning_example(unit, review, request.category_id, request.kind)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return await _admin_call(get_analysis_projects().add_example, project_id, request.category_id, kind, example,
                             _actor(principal), await _visible_podcasts(principal),
                             unavailable="The codebook could not be saved.")


# --- prompt templates (#53 slice 4) ----------------------------------------------------


class PromptSettingsRequest(BaseModel):
    revision: Optional[int] = None
    coding_guidance: str = ""
    suggestion_guidance: str = ""
    language: str = ""


@app.put("/analysis/projects/{project_id}/prompt")
async def save_prompt_settings(project_id: str, request: PromptSettingsRequest, principal: Principal = require("editor")):
    """
    The adjustable parts of the project's prompts, in the codebook draft: guidance for
    coding and for suggestions, and the language of the AI's notes. Frozen with the next
    version; the evidence rules and the answer format stay fixed.
    """
    settings = request.model_dump(exclude={"revision"})
    return await _admin_call(get_analysis_projects().put_prompt, project_id, settings, _actor(principal),
                             request.revision, await _visible_podcasts(principal),
                             unavailable="The prompt settings could not be saved.")


@app.get("/analysis/projects/{project_id}/prompts")
async def show_prompts(project_id: str, version: str = "draft", principal: Principal = require("viewer")):
    """
    The prompts as the AI receives them, in parts marked fixed, guidance (adjustable) or
    material (the project's own): coding and suggestions for the draft or a frozen
    version, with a placeholder unit; and, read-only, the per-episode summary and
    fact-check prompts.
    """
    from runner.analysis import validate_prompt_settings
    from runner.coding import CODING_PROMPT_VERSION, coding_prompt_parts
    from runner.statements import SUPPORT_PROMPT_VERSION, support_prompt
    from runner.suggestions import SUGGESTIONS_PROMPT_VERSION, suggest_prompt_parts
    from summarization import SUMMARY_PROMPT_VERSION, build_podcast_summary_prompt

    project = await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                                unavailable="The project could not be loaded.")
    if version == "draft":
        categories, settings = project["draft"]["categories"], project["draft"].get("prompt")
    else:
        try:
            number = int(version)
        except ValueError:
            raise HTTPException(status_code=400, detail="version is a number or draft.")
        frozen = next((v for v in project.get("versions", []) if v["version"] == number), None)
        if frozen is None:
            raise HTTPException(status_code=404, detail=f"No codebook version {number}.")
        categories, settings = frozen["categories"], frozen.get("prompt")
    unit = {"speaker": "<speaker>", "text": "<the unit to code>"}
    context = {"before": "<the units before>", "after": "<the units after>"}
    notes = [{"n": 1, "note": "<a note from the coding: what a unit said that no category covered>"}]
    return {
        "version": version, "settings": validate_prompt_settings(settings),
        "coding": {"prompt_version": CODING_PROMPT_VERSION,
                   "parts": coding_prompt_parts(project, categories, unit, context, settings)},
        "suggestions": {"prompt_version": SUGGESTIONS_PROMPT_VERSION,
                        "parts": suggest_prompt_parts(project, categories, notes, settings)},
        "read_only": {
            "summary": {"prompt_version": SUMMARY_PROMPT_VERSION,
                        "text": build_podcast_summary_prompt("<podcast name, description, speakers>", "<episode metadata>",
                                                             "[1] <speaker>: <passage> …", "de", True)},
            "support_check": {"prompt_version": SUPPORT_PROMPT_VERSION,
                              "text": support_prompt("<a sentence of the summary>", "<its cited passages>")},
            "note": "Summaries and their fact check run per recording, not per analysis; their prompts are shown here "
                    "but set per project.",
        },
    }


# --- exports (#54) ---------------------------------------------------------------------


def _delimiter(value: str) -> str:
    if value not in ("comma", "semicolon"):
        raise HTTPException(status_code=400, detail="delimiter is comma or semicolon (for a German Excel).")
    return ";" if value == "semicolon" else ","


def _corpus_episodes(project: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The corpus' episodes as the library lists them, with their podcast: what the exports cite."""
    from runner.coding import in_period

    corpus = project["corpus"]
    wanted = set(corpus.get("episode_ids") or [])
    out = []
    for podcast in corpus["podcasts"]:
        for episode in get_library_service().list_episodes(podcast)["episodes"]:
            if (not wanted or episode["episode_id"] in wanted) and in_period(episode.get("published_at"), corpus):
                out.append({**episode, "podcast_name": podcast})
    return out


def _csv_response(text: str, name: str) -> Response:
    return Response(content=text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/analysis/projects/{project_id}/runs/{run_id}/export.csv")
async def export_codings(project_id: str, run_id: str, delimiter: str = "comma", principal: Principal = require("viewer")):
    """
    The run's codings, one row per coding: category, quote, speaker, episode, time, review
    state and reason, codebook version, model, prompt version, and a citation in the
    project's style (APA 7 or German).
    """
    from runner.export import codings_csv

    sep = _delimiter(delimiter)
    project, run = await _project_and_run(project_id, run_id, principal)
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    units = await _admin_call(store.all_units, run_id, unavailable="The codings could not be loaded.")
    reviews = await _admin_call(store.reviews, run_id, unavailable="The reviews could not be loaded.")
    episodes = {e["episode_id"]: e for e in await _read_library(_corpus_episodes, project)}
    transcripts = {}
    for episode_id in {u.get("episode_id") for u in units if u.get("status") == "coded"} & set(episodes):
        transcripts[episode_id] = (await _read_library(get_library_service().get_episode, episode_id)).get("segments") or []
    text = codings_csv(project, run, version["categories"], units, reviews, episodes, transcripts, delimiter=sep)
    return _csv_response(text, f"codings-{project_id}-{run_id}.csv")


@app.get("/analysis/projects/{project_id}/statements.csv")
async def export_statements(project_id: str, delimiter: str = "comma", principal: Principal = require("viewer")):
    """The summary statements of the corpus' episodes: check, passages, quotes, review, citation."""
    from runner.export import statements_csv
    from runner.statement_review import attach, get_statement_reviews

    sep = _delimiter(delimiter)
    project = await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                                unavailable="The project could not be loaded.")
    details = []
    for episode in await _read_library(_corpus_episodes, project):
        detail = await _read_library(get_library_service().get_episode, episode["episode_id"])
        if detail.get("summary_statements"):
            try:
                reviews = await asyncio.to_thread(get_statement_reviews().for_episode, episode["episode_id"])
            except Exception as exc:  # noqa: BLE001 - export the statements without their reviews
                logger.warning(f" [EXPORT] Statement reviews of {episode['episode_id']} not loaded: {exc}")
                reviews = {}
            detail["summary_statements"] = attach(detail["summary_statements"], reviews, detail.get("segments") or [])
        details.append({**detail, "podcast_name": episode["podcast_name"],
                        "published_at": detail.get("published_at") or episode.get("published_at")})
    text = statements_csv(details, project.get("citation_style") or "apa", delimiter=sep)
    return _csv_response(text, f"statements-{project_id}.csv")


@app.get("/analysis/projects/{project_id}/runs/{run_id}/export.qdpx")
async def export_refi_qda(project_id: str, run_id: str, principal: Principal = require("viewer")):
    """
    The run as a REFI-QDA project (.qdpx) for MAXQDA, ATLAS.ti, NVivo or QualCoder: the
    episodes as text sources, the codebook version, and the codings that count after review.
    """
    from runner.provenance import yakhack_version
    from runner.refi_qda import qdpx

    project, run = await _project_and_run(project_id, run_id, principal)
    if run["status"] != "done":
        raise HTTPException(status_code=409, detail=f"Run {run_id} is {run['status']}; export a finished run.")
    version = await _admin_call(get_analysis_projects().version, project_id, run["version"],
                                unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    units = await _admin_call(store.all_units, run_id, unavailable="The codings could not be loaded.")
    reviews = await _admin_call(store.reviews, run_id, unavailable="The reviews could not be loaded.")
    listed = {e["episode_id"]: e for e in await _read_library(_corpus_episodes, project)}
    episodes = {}
    for episode_id in {u.get("episode_id") for u in units if u.get("status") == "coded"}:
        detail = await _read_library(get_library_service().get_episode, episode_id)
        meta = listed.get(episode_id, {})
        episodes[episode_id] = {**detail, "podcast_name": meta.get("podcast_name") or detail.get("podcast_name"),
                                "published_at": detail.get("published_at") or meta.get("published_at")}
    data = await asyncio.to_thread(qdpx, project, run, version["categories"], units, reviews, episodes,
                                   yakhack_version=yakhack_version(), now=_now_iso())
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="yakhack-{project_id}-{run_id}.qdpx"'})


# --- method appendix (#54 slice 2) -----------------------------------------------------


@app.get("/analysis/projects/{project_id}/appendix.md")
async def method_appendix(project_id: str, lang: str = "en", principal: Principal = require("viewer")):
    """
    The project's method appendix as Markdown, in English or German: corpus, codebook
    versions, coding runs with models and prompt settings, reviews, agreement with people
    per category, stability between runs, the reliability of the automatic steps (engines
    and models used, with YakHack's measured figures), and the quality targets met or missed.
    """
    from datetime import date as _date

    from runner.agreement import agreement, compare_runs, flag_low
    from runner.appendix import method_appendix as build, reliability_facts, stable_pair
    from runner.provenance import yakhack_version
    from runner.review import summary as review_summary

    if lang not in ("en", "de"):
        raise HTTPException(status_code=400, detail="lang is en or de.")
    project = await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                                unavailable="The project could not be loaded.")
    runner = get_coding_runner()
    store = runner.store
    runs = await _admin_call(runner.runs, project_id, unavailable="The coding runs could not be loaded.")
    versions = {v["version"]: v for v in project.get("versions", [])}
    units_by_run: Dict[str, List[Dict[str, Any]]] = {}

    async def units(run_id: str) -> List[Dict[str, Any]]:
        if run_id not in units_by_run:
            units_by_run[run_id] = await _admin_call(store.all_units, run_id, unavailable="The codings could not be loaded.")
        return units_by_run[run_id]

    reviews, agreements = {}, []
    for run in runs:
        if run["status"] != "done" or run["version"] not in versions:
            continue
        categories = versions[run["version"]]["categories"]
        run_reviews = await _admin_call(store.reviews, run["run_id"], unavailable="The reviews could not be loaded.")
        if run_reviews:
            reviews[run["run_id"]] = review_summary(await units(run["run_id"]), run_reviews, categories)
        for sample in await _admin_call(store.samples, run["run_id"], unavailable="The samples could not be loaded."):
            humans = await _admin_call(store.human_codings, sample["sample_id"], unavailable="The codings could not be loaded.")
            by_unit = {u["unit_id"]: u for u in await units(run["run_id"])}
            ai = {u: set(by_unit[u].get("category_ids") or []) for u in sample["unit_ids"]
                  if u in by_unit and by_unit[u].get("status") == "coded"}
            people: Dict[str, Dict[str, set]] = {}
            for h in humans:
                people.setdefault(h["coder"], {})[h["unit_id"]] = set(h["category_ids"])
            agreements.append({"sample": sample, "result": flag_low(agreement(categories, sample["unit_ids"], ai, people))})
    stability = None
    pair = stable_pair(runs)
    if pair:
        older, newer = pair
        categories = versions[newer["version"]]["categories"]
        stability = compare_runs(older, newer, categories, categories, await units(older["run_id"]),
                                 await units(newer["run_id"]))
    details = [await _read_library(get_library_service().get_episode, e["episode_id"])
               for e in await _read_library(_corpus_episodes, project)]
    hypotheses = await _admin_call(store.search, [{"term": {"doc_type": "hypothesis"}}, {"term": {"project_id": project_id}}],
                                   size=1000, unavailable="The hypothesis checks could not be loaded.")
    text = build(project, runs, reviews, agreements, stability, lang=lang, yakhack_version=yakhack_version(),
                 today=_date.today().isoformat(), reliability=reliability_facts(details, hypotheses["docs"]))
    return Response(content=text, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="method-appendix-{project_id}-{lang}.md"'})


# --- hypothesis checks (#54 slice 4) ---------------------------------------------------


class HypothesisRequest(BaseModel):
    statement: str


def _hypothesis_id(project_id: str, hypothesis_id: str) -> str:
    return f"{project_id}:hypothesis:{hypothesis_id}"


async def _run_hypothesis(project: Dict[str, Any], record: Dict[str, Any], allowed_ids: set) -> None:
    from runner.chat_retrieval import SCOPE_GLOBAL
    from runner.hypothesis import PER_QUERY, Checker
    from runner.llm import get_judge_client
    from runner.statements import judge_model

    store = get_coding_runner().store
    retriever = get_chat_service().retriever
    podcasts = list(project["corpus"]["podcasts"])
    model = project.get("model") or judge_model()

    def search(query: str) -> List[Dict[str, Any]]:
        return asyncio.run(retriever.retrieve(query, SCOPE_GLOBAL, top_n=PER_QUERY, podcast_names=podcasts))

    def ask(prompt: str, max_tokens: int) -> str:
        return get_judge_client().complete(prompt, model=model, temperature=0.0, max_tokens=max_tokens)

    def progress(step: str, done: int, total: int) -> None:
        record.update(step=step, done=done, total=total)
        if step != "judging" or done % 10 == 0:
            store.put(_hypothesis_id(project["project_id"], record["hypothesis_id"]), record)

    checker = Checker(search, ask, lambda hit: hit.get("episode_id") in allowed_ids, progress)
    try:
        result = await asyncio.to_thread(checker.run, record["statement"], project.get("research_question") or "",
                                         (project.get("draft", {}).get("prompt") or {}).get("language") or "")
        record.update(status="done", finished_at=_now_iso(), step="done", **result)
    except Exception as exc:  # noqa: BLE001 - the record says why
        logger.error(f" [HYPOTHESIS] {record['hypothesis_id']} failed: {exc}")
        record.update(status="failed", finished_at=_now_iso(), error=str(exc)[:500])
    await asyncio.to_thread(store.put, _hypothesis_id(project["project_id"], record["hypothesis_id"]), record)


@app.post("/analysis/projects/{project_id}/hypotheses", status_code=202)
async def check_hypothesis(project_id: str, request: HypothesisRequest, principal: Principal = require("editor")):
    """
    Test a statement against the corpus in the background: search (about 100 passages),
    judge each (supports / contradicts / neutral, with words from the passage), count per
    episode and speaker, and summarise both sides with cited passages. No verdict.
    """
    import uuid

    from runner.hypothesis import HYPOTHESIS_PROMPT_VERSION
    from runner.statements import judge_model

    statement = " ".join(request.statement.split())
    if not 5 <= len(statement) <= 500:
        raise HTTPException(status_code=400, detail="The statement needs 5 to 500 characters.")
    project = await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                                unavailable="The project could not be loaded.")
    allowed_ids = {e["episode_id"] for e in await _read_library(_corpus_episodes, project)}
    record = {"doc_type": "hypothesis", "project_id": project_id, "hypothesis_id": f"h{uuid.uuid4().hex[:10]}",
              "statement": statement, "status": "running", "step": "queued", "done": 0, "total": 0,
              "created_at": _now_iso(), "created_by": _actor(principal), "finished_at": None, "error": None,
              "model": project.get("model") or judge_model(), "prompt_version": HYPOTHESIS_PROMPT_VERSION,
              "corpus_episodes": len(allowed_ids)}
    await _admin_call(get_coding_runner().store.put, _hypothesis_id(project_id, record["hypothesis_id"]), record,
                      unavailable="The check could not be started.")
    _launch(_run_hypothesis(project, record, allowed_ids))
    return record


@app.get("/analysis/projects/{project_id}/hypotheses")
async def list_hypotheses(project_id: str, principal: Principal = require("viewer")):
    """The project's hypothesis checks, newest first (without their passages)."""
    await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                      unavailable="The project could not be loaded.")
    store = get_coding_runner().store
    found = await _admin_call(store.search, [{"term": {"doc_type": "hypothesis"}}, {"term": {"project_id": project_id}}],
                              sort=[{"created_at": {"order": "desc"}}], size=100,
                              unavailable="The checks could not be loaded.")
    keep = ("hypothesis_id", "statement", "status", "step", "done", "total", "created_at", "created_by", "finished_at",
            "counts", "model", "error")
    return {"hypotheses": [{k: h.get(k) for k in keep} for h in found["docs"]]}


@app.get("/analysis/projects/{project_id}/hypotheses/{hypothesis_id}")
async def get_hypothesis(project_id: str, hypothesis_id: str, principal: Principal = require("viewer")):
    """One check with its queries, judged passages, counts and summary."""
    await _admin_call(get_analysis_projects().get, project_id, await _visible_podcasts(principal),
                      unavailable="The project could not be loaded.")
    found = await _admin_call(get_coding_runner().store.get, _hypothesis_id(project_id, hypothesis_id),
                              unavailable="The check could not be loaded.")
    if not found or found.get("doc_type") != "hypothesis":
        raise HTTPException(status_code=404, detail=f"No hypothesis check {hypothesis_id} in this analysis.")
    return found


# --- questionnaires per podcast (#85) -------------------------------------------------


def get_questionnaires():
    from runner.questionnaires import get_questionnaires as factory

    return factory()


class QuestionnaireRequest(BaseModel):
    podcast_name: Optional[str] = None  # on create only; a questionnaire does not move between podcasts
    revision: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    episode_ids: Optional[List[str]] = None
    questions: Optional[List[Dict[str, Any]]] = None
    results_published: Optional[bool] = None  # viewers see the results once published (#85, slice 3)


async def _episodes_of_podcast_or_400(episode_ids: Optional[List[str]], podcast_name: str) -> None:
    """Every named episode must belong to the questionnaire's podcast."""
    for episode_id in episode_ids or []:
        try:
            owner = await _admin_call(get_podcast_admin().episode_podcast, episode_id,
                                      unavailable="The recordings could not be checked.")
        except HTTPException as exc:
            if exc.status_code == 404:
                raise HTTPException(status_code=400, detail=f"No recording with id {episode_id}.")
            raise
        if owner.lower() != podcast_name.lower():
            raise HTTPException(status_code=400, detail=f"Recording {episode_id} is not a recording of {podcast_name}.")


@app.get("/questionnaires")
async def list_questionnaires(podcast: Optional[str] = None, principal: Principal = require("viewer")):
    """The questionnaires of the podcasts this person may see; podcast= limits them to one podcast."""
    visible = await _visible_podcasts(principal)
    if podcast:
        _podcast_or_404(podcast, visible)
    found = await _admin_call(get_questionnaires().list, podcast, visible,
                              unavailable="The questionnaires could not be loaded.")
    return {"questionnaires": found}


@app.post("/questionnaires", status_code=201)
async def create_questionnaire(request: QuestionnaireRequest, principal: Principal = require("editor")):
    """A questionnaire for one podcast, optionally limited to some of its episodes."""
    if not (request.podcast_name or "").strip():
        raise HTTPException(status_code=400, detail="podcast_name is missing.")
    _podcast_or_404(request.podcast_name, await _visible_podcasts(principal))
    await _episodes_of_podcast_or_400(request.episode_ids, request.podcast_name)
    data = request.model_dump(exclude={"podcast_name", "revision"})
    return await _admin_call(get_questionnaires().create, request.podcast_name.strip(), data, _actor(principal),
                             unavailable="The questionnaire could not be saved.")


@app.get("/questionnaires/{questionnaire_id}")
async def get_questionnaire(questionnaire_id: str, principal: Principal = require("viewer")):
    """The questionnaire with its current questions, earlier versions and change history."""
    return await _admin_call(get_questionnaires().get, questionnaire_id, await _visible_podcasts(principal),
                             unavailable="The questionnaire could not be loaded.")


@app.put("/questionnaires/{questionnaire_id}")
async def update_questionnaire(questionnaire_id: str, request: QuestionnaireRequest,
                               principal: Principal = require("editor")):
    """
    Change title, description, episodes or questions; fields left out stay. Changing the
    questions of a version that has answers starts a new version. revision: the one you
    started from; 409 when someone else saved in between.
    """
    visible = await _visible_podcasts(principal)
    current = await _admin_call(get_questionnaires().get, questionnaire_id, visible,
                                unavailable="The questionnaire could not be loaded.")
    if request.podcast_name and request.podcast_name.strip().lower() != current["podcast_name"].lower():
        raise HTTPException(status_code=400, detail="A questionnaire cannot move to another project.")
    await _episodes_of_podcast_or_400(request.episode_ids, current["podcast_name"])
    data = request.model_dump(exclude={"podcast_name", "revision"})
    return await _admin_call(get_questionnaires().update, questionnaire_id, data, _actor(principal),
                             request.revision, visible, unavailable="The questionnaire could not be saved.")


@app.delete("/questionnaires/{questionnaire_id}")
async def delete_questionnaire(questionnaire_id: str, principal: Principal = require("editor")):
    """Delete a questionnaire with all its answers."""
    visible = await _visible_podcasts(principal)
    await _admin_call(get_questionnaires().get, questionnaire_id, visible, unavailable="The questionnaire could not be loaded.")
    removed = await _admin_call(get_questionnaire_answers().delete_questionnaire, questionnaire_id,
                                unavailable="The answers could not be deleted.")
    await _feedback_change(lambda f: f.remove(questionnaire_id=questionnaire_id))
    await _admin_call(get_questionnaires().delete, questionnaire_id, visible,
                      unavailable="The questionnaire could not be deleted.")
    return {"questionnaire_id": questionnaire_id, "deleted": True, "deleted_answers": removed}


@app.post("/questionnaires/feedback/rebuild", dependencies=[require("admin")])
async def rebuild_questionnaire_feedback():
    """Index every free-text answer for the chat again (answers stored before slice 4, or a lost index)."""
    from runner.questionnaire_feedback import rebuild

    return await _admin_call(rebuild, get_questionnaires(), get_questionnaire_answers(), get_questionnaire_feedback(),
                             unavailable="The chat index for questionnaire answers could not be rebuilt.")


# answering (#85, slice 2): signed-in people who may see the podcast, one answer per
# person, version and episode


def get_questionnaire_answers():
    from runner.questionnaire_answers import get_questionnaire_answers as factory

    return factory()


class QuestionnaireAnswerRequest(BaseModel):
    revision: int  # the questionnaire as the form showed it; 409 when it changed since
    episode_id: Optional[str] = None
    values: Dict[str, Any]


def get_questionnaire_feedback():
    from runner.questionnaire_feedback import get_questionnaire_feedback as factory

    return factory()


async def _feedback_change(change) -> None:
    """
    Keep the chat's copy of free-text answers in step (#85, slice 4). The answer itself
    is already stored: a failure here is logged, not reported as a failed answer.
    """
    try:
        await asyncio.to_thread(change, get_questionnaire_feedback())
    except Exception as exc:
        logger.warning(f" Questionnaire answers for the chat could not be updated: {exc}")


def _respondent(principal: Principal) -> str:
    return principal.username or principal.subject


@app.put("/questionnaires/{questionnaire_id}/answer")
async def answer_questionnaire(questionnaire_id: str, request: QuestionnaireAnswerRequest,
                               principal: Principal = require("viewer")):
    """
    Answer the current version, or replace your answer to it. revision: the questionnaire
    as you saw it; when it changed since, 409: reload it and answer again.
    """
    questionnaire = await _admin_call(get_questionnaires().get, questionnaire_id, await _visible_podcasts(principal),
                                      unavailable="The questionnaire could not be loaded.")
    if request.revision != questionnaire.get("revision", 0):
        raise HTTPException(status_code=409, detail="The questionnaire changed since you opened it. Reload it and answer again.")
    saved = await _admin_call(get_questionnaire_answers().save, questionnaire, _respondent(principal), request.episode_id,
                              request.values, unavailable="The answer could not be saved.")
    await _feedback_change(lambda f: f.put(questionnaire, saved))
    return saved


@app.get("/questionnaires/{questionnaire_id}/answer")
async def own_questionnaire_answer(questionnaire_id: str, episode_id: Optional[str] = None,
                                   principal: Principal = require("viewer")):
    """Your answer to the current version (and episode), or null."""
    questionnaire = await _admin_call(get_questionnaires().get, questionnaire_id, await _visible_podcasts(principal),
                                      unavailable="The questionnaire could not be loaded.")
    found = await _admin_call(get_questionnaire_answers().own, questionnaire, _respondent(principal), episode_id,
                              unavailable="The answer could not be loaded.")
    return {"answer": found}


@app.delete("/questionnaires/{questionnaire_id}/answer")
async def withdraw_questionnaire_answer(questionnaire_id: str, episode_id: Optional[str] = None,
                                        principal: Principal = require("viewer")):
    """Withdraw your answer to the current version (and episode)."""
    questionnaire = await _admin_call(get_questionnaires().get, questionnaire_id, await _visible_podcasts(principal),
                                      unavailable="The questionnaire could not be loaded.")
    withdrawn = await _admin_call(get_questionnaire_answers().withdraw, questionnaire, _respondent(principal), episode_id,
                                  unavailable="The answer could not be withdrawn.")
    if not withdrawn:
        raise HTTPException(status_code=404, detail="You have not answered this version.")
    from runner.questionnaire_answers import answer_id

    gone = answer_id(questionnaire_id, questionnaire.get("version", 1), _respondent(principal), (episode_id or "").strip() or None)
    await _feedback_change(lambda f: f.remove(answer_id=gone))
    return {"questionnaire_id": questionnaire_id, "withdrawn": True}


# results (#85, slice 3): counts for everyone once published, single answers and CSV
# for reviewers and above


def _questions_of_version(questionnaire: Dict[str, Any], version: Optional[int]) -> tuple:
    current = questionnaire.get("version", 1)
    number = current if version is None else version
    if number == current:
        return number, questionnaire.get("questions", [])
    for v in questionnaire.get("versions", []):
        if v["version"] == number:
            return number, v["questions"]
    raise HTTPException(status_code=404, detail=f"The questionnaire has no version {number}.")


async def _answers_for(questionnaire_id: str, version: Optional[int], episode_id: Optional[str], principal: Principal):
    questionnaire = await _admin_call(get_questionnaires().get, questionnaire_id, await _visible_podcasts(principal),
                                      unavailable="The questionnaire could not be loaded.")
    number, questions = _questions_of_version(questionnaire, version)
    answers = await _admin_call(get_questionnaire_answers().answers_of, questionnaire_id, number, episode_id,
                                unavailable="The answers could not be loaded.")
    return questionnaire, number, questions, answers


@app.get("/questionnaires/{questionnaire_id}/results")
async def questionnaire_results(questionnaire_id: str, version: Optional[int] = None, episode_id: Optional[str] = None,
                                principal: Principal = require("viewer")):
    """Counts per question for one version (default: the current one); viewers only once published."""
    from runner.questionnaire_results import results

    questionnaire, number, questions, answers = await _answers_for(questionnaire_id, version, episode_id, principal)
    if not principal.has("reviewer") and not questionnaire.get("results_published"):
        raise HTTPException(status_code=403, detail="The editors have not published the results of this questionnaire yet.")
    versions = sorted({v["version"] for v in questionnaire.get("versions", [])} | {questionnaire.get("version", 1)})
    return {"questionnaire_id": questionnaire_id, "version": number, "versions": versions, "episode_id": episode_id,
            **results(questions, answers)}


@app.get("/questionnaires/{questionnaire_id}/answers")
async def questionnaire_answers(questionnaire_id: str, version: Optional[int] = None, episode_id: Optional[str] = None,
                                principal: Principal = require("reviewer")):
    """Every answer to one version, with who answered and when."""
    _, number, _, answers = await _answers_for(questionnaire_id, version, episode_id, principal)
    return {"questionnaire_id": questionnaire_id, "version": number, "answers": answers}


@app.get("/questionnaires/{questionnaire_id}/answers.csv")
async def export_questionnaire_answers(questionnaire_id: str, version: Optional[int] = None,
                                       episode_id: Optional[str] = None, delimiter: str = "comma",
                                       principal: Principal = require("reviewer")):
    """One row per answer, one column per question; for spreadsheets (comma, or semicolon for a German Excel)."""
    from runner.questionnaire_results import answers_csv

    sep = _delimiter(delimiter)
    questionnaire, number, questions, answers = await _answers_for(questionnaire_id, version, episode_id, principal)
    titles: Dict[str, str] = {}
    if questionnaire.get("episode_ids"):
        try:
            listed = await asyncio.to_thread(get_library_service().list_episodes, questionnaire["podcast_name"])
            titles = {e["episode_id"]: e.get("title") or "" for e in listed.get("episodes", [])}
        except Exception as exc:  # titles are a convenience; the ids are in the file anyway
            logger.warning(f" Episode titles for the questionnaire export could not be loaded: {exc}")
    text = answers_csv(questionnaire, number, questions, answers, titles, sep)
    return Response(content=text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="questionnaire-{questionnaire_id}-v{number}.csv"'})


def main():
    """Main CLI interface for the API server."""
    parser = argparse.ArgumentParser(description="YakHack API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    parser.add_argument("--workers", type=int, default=1, help="Number of worker processes")
    
    args = parser.parse_args()
    
    logger.info(" Starting YakHack API Server...")
    logger.info(f"   Host: {args.host}")
    logger.info(f"   Port: {args.port}")
    logger.info(f"   Debug: {args.debug}")
    logger.info(f"   Workers: {args.workers}")
    logger.info(f"")
    if web_dist():
        logger.info(f" Web app: http://{'localhost' if args.host in ('0.0.0.0', '127.0.0.1') else args.host}:{args.port}/")
    else:
        logger.info(" Web app: not built (cd web && npm ci && npm run build), so the API runs alone")
    logger.info(f" API Documentation: http://{args.host}:{args.port}/docs")
    logger.info(f" Health Check: http://{args.host}:{args.port}/health")
    logger.info(f"")
    
    uvicorn.run(
        "api_server:server",
        host=args.host,
        port=args.port,
        reload=args.debug,
        workers=args.workers if not args.debug else 1,
        log_level="debug" if args.debug else "info"
    )

if __name__ == "__main__":
    main()
