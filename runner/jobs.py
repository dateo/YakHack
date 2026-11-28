"""
In-memory processing queue for uploads and reprocessing from the web app.

Backs these endpoints in api_server.py:

    POST /podcasts/{podcast_name}/episodes  -> enqueue("upload", ...)
    POST /episodes/{episode_id}/reprocess   -> enqueue("reprocess", ...)
    GET  /jobs                              -> snapshot()

One worker runs the jobs one after another, oldest first, because a
transcription uses the whole GPU (or CPU). The processing itself is injected
as one async callable per job kind: it returns the episode id it stored, or
raises with a plain-English message. A failing job is recorded and the worker
moves on to the next one.

The legacy /process/* and /scan* endpoints run outside this queue. The worker
asks `is_busy` before starting a job and waits while it returns True, and
those endpoints refuse to start while `has_pending()` is True, so the two
never transcribe at the same time.

The queue lives in memory: queued jobs and the history are lost when the
server restarts. Uploaded audio stays in storage and can be processed again
with the scan endpoints.

State transitions (enqueue, mark_started, mark_done, mark_failed, prune) are
plain methods without I/O so they can be tested without an event loop.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional

from logger import logger

KIND_UPLOAD = "upload"
KIND_REPROCESS = "reprocess"
JOB_KINDS = (KIND_UPLOAD, KIND_REPROCESS)

STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
PENDING_STATUSES = (STATUS_QUEUED, STATUS_PROCESSING)

HISTORY_LIMIT = 50
BUSY_POLL_SECONDS = 2.0


def utc_now_iso() -> str:
    """Current UTC time as ISO 8601, the format segment documents use for updated_at."""
    return datetime.now(timezone.utc).isoformat()


def new_job_id() -> str:
    return uuid.uuid4().hex[:12]


class JobFailed(Exception):
    """A job could not be completed; the message is shown to the user as is."""


@dataclass
class Job:
    """One upload or reprocess request. `options` holds processing flags and is not exposed."""

    job_id: str
    kind: str
    podcast_name: str
    file_path: str
    display_name: Optional[str]
    created_at: str
    status: str = STATUS_QUEUED
    error: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    episode_id: Optional[str] = None
    options: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self, position: Optional[int] = None) -> Dict[str, Any]:
        """The job contract of the API."""
        return {
            "job_id": self.job_id,
            "kind": self.kind,
            "podcast_name": self.podcast_name,
            "file_path": self.file_path,
            "display_name": self.display_name,
            "status": self.status,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "episode_id": self.episode_id,
            "position": position if self.status == STATUS_QUEUED else None,
        }


Processor = Callable[[Job], Awaitable[Optional[str]]]


def describe_failure(exc: BaseException) -> str:
    """A plain-English error for the job list."""
    if isinstance(exc, JobFailed):
        return str(exc)
    reason = str(exc).strip() or type(exc).__name__
    return f"Processing failed: {reason}"


class JobQueue:
    """
    FIFO queue with a single worker.

    Args:
        processors: async callable per job kind; returns the stored episode id
            (or None if unknown) and raises on failure
        is_busy: True while processing outside the queue is running; the
            worker waits until it turns False
        clock: returns the current time as an ISO string
        id_factory: returns a new job id
        history_limit: jobs kept in total; the oldest finished jobs beyond
            it are dropped, queued and running jobs never are
        busy_poll_seconds: how often the worker re-checks is_busy
    """

    def __init__(
        self,
        processors: Mapping[str, Processor],
        *,
        is_busy: Callable[[], bool] = lambda: False,
        clock: Callable[[], str] = utc_now_iso,
        id_factory: Callable[[], str] = new_job_id,
        history_limit: int = HISTORY_LIMIT,
        busy_poll_seconds: float = BUSY_POLL_SECONDS,
    ) -> None:
        self.processors = dict(processors)
        self.is_busy = is_busy
        self.clock = clock
        self.id_factory = id_factory
        self.history_limit = history_limit
        self.busy_poll_seconds = busy_poll_seconds
        self._jobs: List[Job] = []  # oldest first
        self._wakeup: Optional[asyncio.Event] = None
        self._task: Optional[asyncio.Task] = None

    # --- state ---------------------------------------------------------------

    def enqueue(
        self,
        kind: str,
        podcast_name: str,
        file_path: str,
        display_name: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Job:
        """Add a job at the end of the queue and wake the worker."""
        if kind not in JOB_KINDS:
            raise ValueError(f"Unknown job kind {kind!r}.")
        job = Job(
            job_id=self.id_factory(),
            kind=kind,
            podcast_name=podcast_name,
            file_path=file_path,
            display_name=display_name,
            created_at=self.clock(),
            options=dict(options or {}),
        )
        self._jobs.append(job)
        self.prune()
        logger.info(f" [JOBS] Queued {kind} job {job.job_id} for {file_path} (position {self.position(job)})")
        if self._wakeup is not None:
            self._wakeup.set()
        return job

    def queued(self) -> List[Job]:
        """Queued jobs in the order they will run."""
        return [job for job in self._jobs if job.status == STATUS_QUEUED]

    def next_queued(self) -> Optional[Job]:
        return next((job for job in self._jobs if job.status == STATUS_QUEUED), None)

    def position(self, job: Job) -> Optional[int]:
        """1-based place in the queue while queued, else None."""
        if job.status != STATUS_QUEUED:
            return None
        for index, candidate in enumerate(self.queued(), start=1):
            if candidate is job:
                return index
        return None

    def get(self, job_id: str) -> Optional[Job]:
        return next((job for job in self._jobs if job.job_id == job_id), None)

    def job_dict(self, job: Job) -> Dict[str, Any]:
        return job.to_dict(self.position(job))

    def has_pending(self) -> bool:
        """True while any job is queued or running."""
        return any(job.status in PENDING_STATUSES for job in self._jobs)

    def pending_for(self, *, file_path: Optional[str] = None, episode_id: Optional[str] = None) -> Optional[Job]:
        """A queued or running job for this audio file or episode, if any."""
        for job in self._jobs:
            if job.status not in PENDING_STATUSES:
                continue
            if file_path and job.file_path == file_path:
                return job
            if episode_id and episode_id in (job.episode_id, job.options.get("episode_id")):
                return job
        return None

    def snapshot(self) -> List[Dict[str, Any]]:
        """All kept jobs, newest first, as API dicts."""
        positions = {id(job): index for index, job in enumerate(self.queued(), start=1)}
        return [job.to_dict(positions.get(id(job))) for job in reversed(self._jobs)]

    def mark_started(self, job: Job) -> None:
        job.status = STATUS_PROCESSING
        job.started_at = self.clock()

    def mark_done(self, job: Job, episode_id: Optional[str]) -> None:
        job.status = STATUS_DONE
        job.episode_id = episode_id
        job.error = None
        job.finished_at = self.clock()

    def mark_failed(self, job: Job, error: str) -> None:
        job.status = STATUS_FAILED
        job.error = error
        job.finished_at = self.clock()

    def prune(self) -> None:
        """Drop the oldest finished jobs while more than history_limit are kept."""
        excess = len(self._jobs) - self.history_limit
        if excess <= 0:
            return
        kept: List[Job] = []
        for job in self._jobs:
            if excess > 0 and job.status not in PENDING_STATUSES:
                excess -= 1
                continue
            kept.append(job)
        self._jobs = kept

    # --- worker --------------------------------------------------------------

    async def run_next(self) -> Optional[Job]:
        """Run the oldest queued job to completion. Returns it, or None if nothing was queued."""
        job = self.next_queued()
        if job is None:
            return None
        self.mark_started(job)
        logger.info(f" [JOBS] Started {job.kind} job {job.job_id}: {job.file_path}")
        try:
            processor = self.processors.get(job.kind)
            if processor is None:
                raise JobFailed(f"No processing is set up for {job.kind} jobs.")
            episode_id = await processor(job)
            self.mark_done(job, episode_id)
            logger.info(f" [JOBS] Finished job {job.job_id} (episode {episode_id})")
        except asyncio.CancelledError:
            self.mark_failed(job, "The server stopped while this job was running.")
            raise
        except Exception as exc:  # noqa: BLE001 - one failed job must not stop the worker
            self.mark_failed(job, describe_failure(exc))
            logger.error(f" [JOBS] Job {job.job_id} failed: {job.error}")
        finally:
            self.prune()
        return job

    async def run_forever(self) -> None:
        """Process jobs as they arrive, waiting while processing outside the queue runs."""
        if self._wakeup is None:
            self._wakeup = asyncio.Event()
        while True:
            if self.next_queued() is None:
                self._wakeup.clear()
                await self._wakeup.wait()
                continue
            if self.is_busy():
                await asyncio.sleep(self.busy_poll_seconds)
                continue
            await self.run_next()

    def start(self) -> None:
        """Start the worker on the running event loop; does nothing if it already runs."""
        if self._task is not None and not self._task.done():
            return
        self._wakeup = asyncio.Event()
        self._task = asyncio.get_running_loop().create_task(self.run_forever(), name="yakhack-job-worker")
        logger.info(" [JOBS] Worker started")

    async def stop(self) -> None:
        """Cancel the worker; a running job is marked failed."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        logger.info(" [JOBS] Worker stopped")


__all__ = [
    "HISTORY_LIMIT",
    "JOB_KINDS",
    "Job",
    "JobFailed",
    "JobQueue",
    "KIND_REPROCESS",
    "KIND_UPLOAD",
    "describe_failure",
    "utc_now_iso",
]
