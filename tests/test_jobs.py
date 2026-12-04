"""Unit tests for the in-memory processing queue (runner/jobs.py)."""
import asyncio
import itertools

import pytest

from runner.jobs import (
    KIND_REPROCESS,
    KIND_UPLOAD,
    JobFailed,
    JobQueue,
    describe_failure,
)


class Clock:
    def __init__(self):
        self.ticks = itertools.count(1)

    def __call__(self):
        return f"2026-11-28T10:00:{next(self.ticks):02d}+00:00"


def make_queue(processors=None, **kwargs):
    ids = itertools.count(1)
    calls = []

    async def ok(job):
        calls.append((job.kind, job.file_path))
        return f"ep-{job.file_path}"

    queue = JobQueue(
        processors or {KIND_UPLOAD: ok, KIND_REPROCESS: ok},
        clock=Clock(),
        id_factory=lambda: f"job{next(ids)}",
        **kwargs,
    )
    return queue, calls


def run(coro):
    return asyncio.run(coro)


def test_enqueue_assigns_positions_in_fifo_order():
    queue, _ = make_queue()
    a = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/a.mp3")
    b = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/b.mp3", "Bee")
    c = queue.enqueue(KIND_REPROCESS, "Pod", "Pod/c.mp3")

    assert [queue.position(job) for job in (a, b, c)] == [1, 2, 3]
    snapshot = queue.snapshot()
    assert [job["job_id"] for job in snapshot] == ["job3", "job2", "job1"]  # newest first
    assert [job["position"] for job in snapshot] == [3, 2, 1]
    assert snapshot[1] == {
        "job_id": "job2",
        "kind": "upload",
        "podcast_name": "Pod",
        "file_path": "Pod/b.mp3",
        "display_name": "Bee",
        "status": "queued",
        "error": None,
        "created_at": "2026-11-28T10:00:02+00:00",
        "started_at": None,
        "finished_at": None,
        "episode_id": None,
        "position": 2,
    }


def test_unknown_kind_is_rejected():
    queue, _ = make_queue()
    with pytest.raises(ValueError):
        queue.enqueue("transcode", "Pod", "Pod/a.mp3")


def test_run_next_processes_oldest_first_and_records_episode():
    queue, calls = make_queue()
    queue.enqueue(KIND_UPLOAD, "Pod", "Pod/a.mp3")
    second = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/b.mp3")

    first = run(queue.run_next())

    assert calls == [("upload", "Pod/a.mp3")]
    assert first.status == "done"
    assert first.episode_id == "ep-Pod/a.mp3"
    assert first.started_at and first.finished_at
    assert queue.job_dict(first)["position"] is None
    assert queue.position(second) == 1


def test_run_next_with_empty_queue_returns_none():
    queue, _ = make_queue()
    assert run(queue.run_next()) is None


def test_failure_is_recorded_and_next_job_still_runs():
    calls = []

    async def flaky(job):
        calls.append(job.file_path)
        if job.file_path.endswith("bad.mp3"):
            raise RuntimeError("decoder exploded")
        return "ep1"

    async def silent(job):
        raise JobFailed("Processing finished without storing the recording; see the log.")

    queue, _ = make_queue({KIND_UPLOAD: flaky, KIND_REPROCESS: silent})
    bad = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/bad.mp3")
    good = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/good.mp3")
    quiet = queue.enqueue(KIND_REPROCESS, "Pod", "Pod/old.mp3")

    run(queue.run_next())
    run(queue.run_next())
    run(queue.run_next())

    assert calls == ["Pod/bad.mp3", "Pod/good.mp3"]
    assert bad.status == "failed" and bad.error == "Processing failed: decoder exploded"
    assert good.status == "done" and good.error is None
    assert quiet.status == "failed"
    assert quiet.error == "Processing finished without storing the recording; see the log."
    assert not queue.has_pending()


def test_reprocess_kind_uses_its_own_processor():
    seen = []

    async def upload(job):
        seen.append("upload")
        return "u"

    async def reprocess(job):
        seen.append(("reprocess", job.options["episode_id"]))
        return "r"

    queue, _ = make_queue({KIND_UPLOAD: upload, KIND_REPROCESS: reprocess})
    job = queue.enqueue(KIND_REPROCESS, "Pod", "Pod/a.mp3", options={"episode_id": "abc"})

    run(queue.run_next())

    assert seen == [("reprocess", "abc")]
    assert job.kind == "reprocess" and job.episode_id == "r"


def test_missing_processor_fails_the_job():
    queue, _ = make_queue({KIND_UPLOAD: None})
    queue.processors = {}
    job = queue.enqueue(KIND_REPROCESS, "Pod", "Pod/a.mp3")
    run(queue.run_next())
    assert job.status == "failed"
    assert "reprocess" in job.error


def test_pending_for_matches_file_and_target_episode():
    queue, _ = make_queue()
    queue.enqueue(KIND_REPROCESS, "Pod", "Pod/a.mp3", options={"episode_id": "ep9"})

    assert queue.pending_for(file_path="Pod/a.mp3") is not None
    assert queue.pending_for(episode_id="ep9") is not None
    assert queue.pending_for(file_path="Pod/b.mp3", episode_id="other") is None
    assert queue.pending_for(file_path=None, episode_id=None) is None

    run(queue.run_next())
    assert queue.pending_for(file_path="Pod/a.mp3") is None


def test_history_keeps_last_finished_jobs_and_never_drops_pending():
    queue, _ = make_queue(history_limit=3)
    for name in "abcd":
        queue.enqueue(KIND_UPLOAD, "Pod", f"Pod/{name}.mp3")
    # Four pending jobs exceed the limit but none may be dropped.
    assert len(queue.snapshot()) == 4

    for _ in range(4):
        run(queue.run_next())
    files = [job["file_path"] for job in queue.snapshot()]
    assert files == ["Pod/d.mp3", "Pod/c.mp3", "Pod/b.mp3"]

    queue.enqueue(KIND_UPLOAD, "Pod", "Pod/e.mp3")
    files = [job["file_path"] for job in queue.snapshot()]
    assert files == ["Pod/e.mp3", "Pod/d.mp3", "Pod/c.mp3"]


def test_default_history_limit_is_fifty():
    queue, _ = make_queue()
    for index in range(60):
        queue.enqueue(KIND_UPLOAD, "Pod", f"Pod/{index}.mp3")
    for _ in range(60):
        run(queue.run_next())
    snapshot = queue.snapshot()
    assert len(snapshot) == 50
    assert snapshot[0]["file_path"] == "Pod/59.mp3"


def test_describe_failure_falls_back_to_exception_name():
    assert describe_failure(ValueError()) == "Processing failed: ValueError"
    assert describe_failure(JobFailed("Plain words.")) == "Plain words."


def test_worker_waits_while_busy_then_runs_in_order():
    busy = {"value": True}
    order = []

    async def ok(job):
        order.append(job.file_path)
        return "ep"

    async def scenario():
        queue, _ = make_queue(
            {KIND_UPLOAD: ok, KIND_REPROCESS: ok},
            is_busy=lambda: busy["value"],
            busy_poll_seconds=0.01,
        )
        queue.start()
        first = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/a.mp3")
        queue.enqueue(KIND_REPROCESS, "Pod", "Pod/b.mp3")
        await asyncio.sleep(0.05)
        assert order == []  # legacy processing still running
        assert first.status == "queued"

        busy["value"] = False
        for _ in range(100):
            if not queue.has_pending():
                break
            await asyncio.sleep(0.01)
        assert order == ["Pod/a.mp3", "Pod/b.mp3"]

        # The worker sleeps until the next job arrives.
        queue.enqueue(KIND_UPLOAD, "Pod", "Pod/c.mp3")
        for _ in range(100):
            if not queue.has_pending():
                break
            await asyncio.sleep(0.01)
        assert order[-1] == "Pod/c.mp3"
        await queue.stop()

    run(scenario())


def test_stop_marks_running_job_failed():
    async def slow(job):
        await asyncio.sleep(10)
        return "ep"

    async def scenario():
        queue, _ = make_queue({KIND_UPLOAD: slow, KIND_REPROCESS: slow})
        queue.start()
        job = queue.enqueue(KIND_UPLOAD, "Pod", "Pod/a.mp3")
        await asyncio.sleep(0.02)
        assert job.status == "processing"
        await queue.stop()
        assert job.status == "failed"
        assert "stopped" in job.error

    run(scenario())


def test_start_is_idempotent():
    async def scenario():
        queue, _ = make_queue()
        queue.start()
        task = queue._task
        queue.start()
        assert queue._task is task
        await queue.stop()

    run(scenario())
