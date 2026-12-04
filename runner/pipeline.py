from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, Optional

from runner.embedding import EmbeddingService
from runner.models import Content, Episode, TranscriptSegment, utc_now_iso
from runner.notifications import NotificationService
from runner.opensearch_service import OpenSearchService, open_search_service
from runner.schema_generator import SchemaGenerator
from runner.segmentation import apply_final_transcript_cleanup
from runner.transcript_updates import update_segment_text

Transcriber = Callable[..., Awaitable[Dict[str, Any]]]


class Pipeline:
    def __init__(
        self,
        *,
        transcriber: Optional[Transcriber] = None,
        embedding_service: Optional[EmbeddingService] = None,
        index_service: Optional[OpenSearchService] = None,
        schema_generator: Optional[SchemaGenerator] = None,
        notification_service: Optional[NotificationService] = None,
    ) -> None:
        self.transcriber = transcriber
        self.embedding_service = embedding_service or EmbeddingService()
        self.index_service = index_service or open_search_service
        self.schema_generator = schema_generator or SchemaGenerator()
        self.notification_service = notification_service or NotificationService()

    async def preprocess(self, episode: Episode) -> Episode:
        episode.status = "processing"
        episode.updated_at = utc_now_iso()
        return episode

    async def transcribe(
        self,
        episode: Episode,
        *,
        audio_path: Optional[str] = None,
        with_speaker_assignment: bool = True,
        hw: Any = None,
    ) -> Episode:
        if self.transcriber is None or audio_path is None:
            return episode

        transcript_data = await self.transcriber(
            audio_path=audio_path,
            with_speaker_assignment=with_speaker_assignment,
            hw=hw,
        )
        episode.content = self._content_from_transcript(transcript_data)
        episode.status = "transcribing"
        episode.updated_at = utc_now_iso()
        return episode

    async def segment(self, episode: Episode) -> Episode:
        transcript_data = {
            "segments": [self._segment_to_dict(segment) for segment in episode.content.segments],
            "word_segments": [self._word_to_dict(word) for word in episode.content.word_segments],
        }
        cleaned = await asyncio.to_thread(apply_final_transcript_cleanup, transcript_data)
        episode.content = self._content_from_transcript(cleaned)
        episode.status = "embedding"
        episode.updated_at = utc_now_iso()
        return episode

    async def embed(self, episode: Episode, *, force: bool = False) -> Episode:
        await self.embedding_service.embed_segments(
            episode.content.segments,
            force=force,
        )
        episode.updated_at = utc_now_iso()
        return episode

    async def index(self, episode: Episode) -> int:
        episode.status = "indexing"
        documents = self.index_service.build_segment_documents(episode)
        indexed = await asyncio.to_thread(self.index_service.batch_index_documents, documents)
        episode.status = "completed"
        episode.updated_at = utc_now_iso()
        return indexed

    async def process_episode(
        self,
        episode: Episode,
        *,
        audio_path: Optional[str] = None,
        with_speaker_assignment: bool = True,
        hw: Any = None,
    ) -> Dict[str, Any]:
        await self.preprocess(episode)
        await self.transcribe(
            episode,
            audio_path=audio_path,
            with_speaker_assignment=with_speaker_assignment,
            hw=hw,
        )
        await self.segment(episode)
        await self.embed(episode)
        await self.index(episode)
        self.schema_generator.write_schema(episode)
        await self.notification_service.notify(
            "transcription_completed",
            {"episode_id": episode.episode_id, "status": episode.status},
        )
        return episode.to_ui_document()

    async def update_segment(
        self,
        episode: Episode,
        segment_id: str,
        new_text: str,
        *,
        updated_by: str,
    ) -> TranscriptSegment:
        for segment in episode.content.segments:
            if segment.segment_id == segment_id:
                update_segment_text(segment, new_text, updated_by=updated_by)
                await self.embed(episode, force=False)
                self.schema_generator.write_schema(episode)
                await self.notification_service.notify(
                    "episode_updated",
                    {"episode_id": episode.episode_id, "segment_id": segment_id},
                )
                return segment
        raise KeyError(segment_id)

    def _content_from_transcript(self, transcript_data: Dict[str, Any]) -> Content:
        segments = []
        for index, segment in enumerate(transcript_data.get("segments", [])):
            segments.append(
                TranscriptSegment(
                    start=float(segment.get("start", 0.0)),
                    end=float(segment.get("end", 0.0)),
                    text=str(segment.get("text", "")),
                    speaker=str(segment.get("speaker", "")),
                    words=list(segment.get("words", [])),
                    merged_from=int(segment.get("merged_from", 1)),
                    text_original=str(segment.get("text_original", segment.get("text", ""))),
                    text_current=str(segment.get("text_current", segment.get("text", ""))),
                    updated=bool(segment.get("updated", False)),
                    updated_by=str(segment.get("updated_by", "")),
                    updated_at=str(segment.get("updated_at", "")),
                    speaker_name=str(segment.get("speaker_name", "")),
                    speaker_id=str(segment.get("speaker_id", "")),
                    embedding=segment.get("embedding"),
                    embedding_updated_at=str(segment.get("embedding_updated_at", "")),
                    segment_id=str(segment.get("segment_id", f"segment-{index}")),
                )
            )
        return Content(segments=segments, word_segments=list(transcript_data.get("word_segments", [])))

    def _segment_to_dict(self, segment: TranscriptSegment) -> Dict[str, Any]:
        return {
            "start": segment.start,
            "end": segment.end,
            "text": segment.active_text(),
            "speaker": segment.speaker,
            "words": segment.words,
            "merged_from": segment.merged_from,
            "text_original": segment.text_original,
            "text_current": segment.text_current,
            "updated": segment.updated,
            "updated_by": segment.updated_by,
            "updated_at": segment.updated_at,
            "segment_id": segment.segment_id,
        }

    def _word_to_dict(self, word: Any) -> Dict[str, Any]:
        if isinstance(word, dict):
            return word
        return {
            "word": getattr(word, "word", ""),
            "start": getattr(word, "start", 0.0),
            "end": getattr(word, "end", 0.0),
            "score": getattr(word, "score", 0.0),
            "speaker": getattr(word, "speaker", ""),
        }
