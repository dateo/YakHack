import json

import pytest

from runner.models import Content, Episode, Metadata, PodcastEntry, TranscriptSegment
from runner.notifications import NotificationService
from runner.pipeline import Pipeline
from runner.schema_generator import SchemaGenerator


class DummyEmbeddingService:
    async def embed_segments(self, segments, *, force=False, batch_size=16):
        for index, segment in enumerate(segments):
            segment.embedding = [float(index), float(len(segment.active_text()))]
            segment.embedding_updated_at = "2026-04-01T00:00:00+00:00"
        return list(segments)


class DummyIndexService:
    def __init__(self):
        self.indexed = []

    def build_segment_documents(self, episode):
        return [{"segment_id": segment.segment_id or str(index)} for index, segment in enumerate(episode.content.segments)]

    def batch_index_documents(self, documents):
        self.indexed.extend(documents)
        return len(documents)


class RecordingNotificationService(NotificationService):
    def __init__(self):
        super().__init__()
        self.events = []

    async def notify(self, event_name, payload):
        self.events.append((event_name, payload))


@pytest.mark.asyncio
async def test_pipeline_processes_episode_and_writes_schema(tmp_path):
    async def transcriber(*, audio_path, with_speaker_assignment, hw):
        assert audio_path == "episode.mp3"
        assert with_speaker_assignment is True
        assert hw == {"device": "cpu"}
        return {
            "segments": [
                {"start": 0.0, "end": 1.0, "text": "Hello", "speaker": "S1", "segment_id": "seg-1"},
                {"start": 1.0, "end": 2.0, "text": "world", "speaker": "S1", "segment_id": "seg-2"},
            ],
            "word_segments": [],
        }

    schema_path = tmp_path / "shared" / "contracts" / "runner_schema.json"
    index_service = DummyIndexService()
    notifications = RecordingNotificationService()
    pipeline = Pipeline(
        transcriber=transcriber,
        embedding_service=DummyEmbeddingService(),
        index_service=index_service,
        schema_generator=SchemaGenerator(str(schema_path)),
        notification_service=notifications,
    )

    episode = Episode(
        episode_id="episode-1",
        podcast=PodcastEntry(podcast_name="YakHack"),
        metadata=Metadata(title="Demo"),
        content=Content(),
    )

    document = await pipeline.process_episode(
        episode,
        audio_path="episode.mp3",
        with_speaker_assignment=True,
        hw={"device": "cpu"},
    )

    assert episode.status == "completed"
    assert len(index_service.indexed) == 1
    assert document["episode"]["episode_id"] == "episode-1"
    assert document["segment"][0]["text_current"] == "Hello world"
    assert notifications.events[-1][0] == "transcription_completed"

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["required"] == ["episode", "segment", "summary"]
    assert schema["example"]["episode"]["episode_id"] == "episode-1"

