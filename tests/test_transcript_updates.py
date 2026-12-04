import pytest

from runner.models import Content, Episode, Metadata, PodcastEntry, TranscriptSegment
from runner.notifications import NotificationService
from runner.pipeline import Pipeline
from runner.schema_generator import SchemaGenerator


class DummyEmbeddingService:
    async def embed_segments(self, segments, *, force=False, batch_size=16):
        for segment in segments:
            segment.embedding = [float(len(segment.active_text()))]
            segment.embedding_updated_at = "2026-04-01T00:00:01+00:00"
        return list(segments)


class DummyIndexService:
    def build_segment_documents(self, episode):
        return []

    def batch_index_documents(self, documents):
        return 0


class RecordingNotificationService(NotificationService):
    def __init__(self):
        super().__init__()
        self.events = []

    async def notify(self, event_name, payload):
        self.events.append((event_name, payload))


@pytest.mark.asyncio
async def test_update_segment_preserves_original_and_marks_update(tmp_path):
    segment = TranscriptSegment(
        start=0.0,
        end=1.0,
        text="Original text",
        text_original="Original text",
        text_current="Original text",
        segment_id="seg-1",
        embedding=[1.0],
        embedding_updated_at="2026-04-01T00:00:00+00:00",
    )
    episode = Episode(
        episode_id="episode-1",
        podcast=PodcastEntry(podcast_name="YakHack"),
        metadata=Metadata(title="Demo"),
        content=Content(segments=[segment]),
    )
    notifications = RecordingNotificationService()
    pipeline = Pipeline(
        embedding_service=DummyEmbeddingService(),
        index_service=DummyIndexService(),
        schema_generator=SchemaGenerator(str(tmp_path / "schema.json")),
        notification_service=notifications,
    )

    updated = await pipeline.update_segment(
        episode,
        "seg-1",
        "Edited text",
        updated_by="tester",
    )

    assert updated.text_original == "Original text"
    assert updated.text_current == "Edited text"
    assert updated.text == "Edited text"
    assert updated.updated is True
    assert updated.updated_by == "tester"
    assert updated.embedding == [11.0]
    assert notifications.events[-1][0] == "episode_updated"

