"""
Scope resolution and context retrieval for the podcast chatbot.

Implements the /chat request contract:

    {
      "scope": "episode" | "podcast" | "global",
      "podcast_name": "...",   # required for podcast and episode scope
      "episode_id": "...",     # required for episode scope
      "question": "..."
    }

Scope is explicit rather than inferred from which fields are absent, so a
client that forgets to send podcast_name gets an error instead of silently
searching every podcast in the system.

podcast_name is the podcast key throughout YakHack - PodcastEntry has no
separate id - while episode_id is a stable hash, unlike the renameable
episode title.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from runner.embedding import EmbeddingService
from runner.opensearch_service import OpenSearchService, open_search_service

SCOPE_EPISODE = "episode"
SCOPE_PODCAST = "podcast"
SCOPE_GLOBAL = "global"

VALID_SCOPES = (SCOPE_EPISODE, SCOPE_PODCAST, SCOPE_GLOBAL)

DEFAULT_TOP_N = 5


class ChatScopeError(ValueError):
    """A /chat request named a scope without the fields that scope requires."""


@dataclass(frozen=True)
class RetrievalFilters:
    podcast_name: Optional[str] = None
    episode_id: Optional[str] = None

    def as_kwargs(self) -> Dict[str, Optional[str]]:
        return {"podcast_name": self.podcast_name, "episode_id": self.episode_id}


def resolve_scope(
    scope: str,
    *,
    podcast_name: Optional[str] = None,
    episode_id: Optional[str] = None,
) -> RetrievalFilters:
    """
    Validate a chat scope and reduce it to retrieval filters.

    Args:
        scope: one of "episode", "podcast", "global"
        podcast_name: required for podcast and episode scope
        episode_id: required for episode scope

    Returns:
        The filters retrieval should apply. Global scope yields none.

    Raises:
        ChatScopeError: unknown scope, or a required field missing.
    """
    normalized = (scope or "").strip().lower()
    if normalized not in VALID_SCOPES:
        raise ChatScopeError(f"scope must be one of {', '.join(VALID_SCOPES)}, got {scope!r}")

    podcast_name = (podcast_name or "").strip() or None
    episode_id = (episode_id or "").strip() or None

    if normalized == SCOPE_GLOBAL:
        return RetrievalFilters()

    if normalized == SCOPE_PODCAST:
        if not podcast_name:
            raise ChatScopeError("podcast scope requires podcast_name")
        return RetrievalFilters(podcast_name=podcast_name)

    if not episode_id:
        raise ChatScopeError("episode scope requires episode_id")
    # podcast_name is redundant for a globally unique episode_id but narrows
    # the filter when the caller supplies it.
    return RetrievalFilters(podcast_name=podcast_name, episode_id=episode_id)


class ChatRetriever:
    """
    Turns a question plus a scope into the transcript segments to answer from.

    Combines YakHack#5 (question embedding) and YakHack#6 (vector retrieval);
    context construction and answer generation build on its output.
    """

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        index_service: Optional[OpenSearchService] = None,
    ) -> None:
        self.embedding_service = embedding_service or EmbeddingService()
        self.index_service = index_service or open_search_service

    async def retrieve(
        self,
        question: str,
        scope: str,
        *,
        podcast_name: Optional[str] = None,
        episode_id: Optional[str] = None,
        top_n: int = DEFAULT_TOP_N,
        podcast_names: Optional[Sequence[str]] = None,
        questionnaire_ids: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve the segments most relevant to a question within a scope.

        Returns:
            Segments ordered most relevant first, each with speaker, start,
            end and text. With questionnaire_ids, answers to those questionnaires
            join them (kind "questionnaire_answer"), ranked by the same score.

        Raises:
            ChatScopeError: the scope and fields are inconsistent.
            ValueError: the question is empty.
        """
        filters = resolve_scope(scope, podcast_name=podcast_name, episode_id=episode_id)
        # podcast_names: the podcasts this person may see (None: all). Nothing
        # visible means nothing to search, whatever the scope asks for.
        visibility: Dict[str, Any] = {}
        if podcast_names is not None:
            if not podcast_names:
                return []
            visibility = {"podcast_names": list(podcast_names)}
        embedding = await self.embedding_service.embed_question(question)

        segments = await asyncio.to_thread(
            lambda: self.index_service.search_segments(
                embedding,
                top_n=top_n,
                **filters.as_kwargs(),
                **visibility,
            )
        )
        if not questionnaire_ids:
            return segments
        # questionnaire answers the person may see results of (#85, slice 4), next to the transcript
        from runner.questionnaire_feedback import get_questionnaire_feedback, merge

        feedback = await asyncio.to_thread(
            lambda: get_questionnaire_feedback().search(embedding, questionnaire_ids, **filters.as_kwargs())
        )
        return merge(segments, feedback, top_n)
