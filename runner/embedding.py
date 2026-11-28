from __future__ import annotations

import asyncio
from typing import List, Sequence

from config import HUGGING_FACE_TOKEN
from runner.hardware_manager import hardware_manager
from runner.models import TranscriptSegment, utc_now_iso


class EmbeddingService:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name

    def _load_model(self):  # type: ignore[no-untyped-def]
        from sentence_transformers import SentenceTransformer

        if HUGGING_FACE_TOKEN:
            return hardware_manager.get_or_load(
                f"embedding:{self.model_name}",
                lambda: SentenceTransformer(self.model_name, token=HUGGING_FACE_TOKEN),
            )
        return hardware_manager.get_or_load(
            f"embedding:{self.model_name}",
            lambda: SentenceTransformer(self.model_name),
        )

    async def embed_texts(self, texts: Sequence[str], batch_size: int = 16) -> List[List[float]]:
        """
        Encode texts as L2-normalized embedding vectors.

        The OpenSearch knn_vector field uses space_type "innerproduct", which
        only equals cosine similarity for unit-length vectors. Without
        normalization a segment's ranking depends on its vector magnitude, so
        long segments outrank shorter, more relevant ones.
        """
        if not texts:
            return []
        return await asyncio.to_thread(self.encode_texts, texts, batch_size)

    def encode_texts(self, texts: Sequence[str], batch_size: int = 16) -> List[List[float]]:
        """Blocking form of embed_texts, for synchronous processing code."""
        if not texts:
            return []
        model = self._load_model()
        return model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=True,
        ).tolist()

    def dimension(self) -> int:
        """
        Width of the vectors this service produces.

        Callers use it to assert the encoder still matches the knn_vector
        dimension configured on the index.
        """
        return int(self._load_model().get_sentence_embedding_dimension())

    async def embed_question(self, question: str) -> List[float]:
        """
        Encode a user question for k-NN retrieval.

        Uses the same model and normalization as transcript segments; a query
        encoded by a different model would not be comparable to what is stored.

        Raises:
            ValueError: if the question is empty or only whitespace.
        """
        text = (question or "").strip()
        if not text:
            raise ValueError("question must not be empty")

        vectors = await self.embed_texts([text])
        return vectors[0]

    async def embed_segments(
        self,
        segments: Sequence[TranscriptSegment],
        *,
        force: bool = False,
        batch_size: int = 16,
    ) -> List[TranscriptSegment]:
        pending: List[TranscriptSegment] = []
        for segment in segments:
            if force or self._needs_refresh(segment):
                pending.append(segment)

        if not pending:
            return list(segments)

        embeddings = await self.embed_texts(
            [segment.active_text() for segment in pending],
            batch_size=batch_size,
        )
        timestamp = utc_now_iso()
        for segment, embedding in zip(pending, embeddings):
            segment.embedding = embedding
            segment.embedding_updated_at = timestamp
            segment.text = segment.active_text()

        return list(segments)

    def _needs_refresh(self, segment: TranscriptSegment) -> bool:
        if segment.embedding is None:
            return True
        if segment.updated and not segment.embedding_updated_at:
            return True
        if segment.updated_at and segment.embedding_updated_at and segment.updated_at > segment.embedding_updated_at:
            return True
        return False
