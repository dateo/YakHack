"""
Answer generation (YakHack#8) and the chat flow behind POST /chat (YakHack#9).

    question + scope
      -> ChatRetriever       embed the question, find segments (#5, #6)
      -> build_context       numbered passages within a size budget (#7)
      -> LLMClient.chat      any OpenAI-compatible server (#8)
      -> {answer, context}   the answer plus the passages it may cite

The answer cites passages as [n]; context[n-1] is passage n, so the interface
can link each citation to the speaker and moment.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from runner.chat_context import DEFAULT_MAX_CONTEXT_CHARS, build_context, build_messages
from runner.llm import LLMClient, LLMError, get_llm_client

NO_PASSAGES_ANSWER = (
    "No passage in the selected episodes matches this question. "
    "Try other words, or widen the scope to the whole podcast or all podcasts."
)


class ChatAnswerError(RuntimeError):
    """The language model could not produce an answer for this question."""


@dataclass
class ChatAnswer:
    answer: str
    sources: List[Dict[str, Any]] = field(default_factory=list)

    def to_response(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "context": [
                {
                    "number": s["number"],
                    "speaker": s.get("speaker", ""),
                    "timestamp": float(s.get("start", 0.0)),
                    "start": float(s.get("start", 0.0)),
                    "end": float(s.get("end", 0.0)),
                    "text": s.get("text", ""),
                    "podcast_name": s.get("podcast_name", ""),
                    "episode_title": s.get("episode_title", ""),
                    "episode_id": s.get("episode_id", ""),
                    "segment_id": s.get("segment_id", ""),
                }
                for s in self.sources
            ],
        }


class ChatAnswerer:
    """Builds the prompt from retrieved segments and asks the language model."""

    def __init__(
        self,
        llm: Optional[LLMClient] = None,
        *,
        max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
        temperature: float = 0.2,
    ) -> None:
        self._llm = llm
        self.max_context_chars = max_context_chars
        self.temperature = temperature

    @property
    def llm(self) -> LLMClient:
        return self._llm or get_llm_client()

    def answer(self, question: str, segments: Sequence[Dict[str, Any]]) -> ChatAnswer:
        """
        Raises:
            ValueError: the question is empty.
            ChatAnswerError: the language model failed; the message says why.
        """
        if not (question or "").strip():
            raise ValueError("question must not be empty")

        context = build_context(segments, max_chars=self.max_context_chars)
        if context.empty:
            return ChatAnswer(answer=NO_PASSAGES_ANSWER, sources=[])

        try:
            reply = self.llm.chat(build_messages(question, context), temperature=self.temperature)
        except LLMError as exc:
            raise ChatAnswerError(str(exc)) from exc
        return ChatAnswer(answer=reply.strip(), sources=context.sources)


class ChatService:
    """Retrieval plus answer: the whole /chat request."""

    def __init__(self, retriever: Any = None, answerer: Optional[ChatAnswerer] = None) -> None:
        self._retriever = retriever
        self.answerer = answerer or ChatAnswerer()

    @property
    def retriever(self) -> Any:
        if self._retriever is None:
            from runner.chat_retrieval import ChatRetriever

            self._retriever = ChatRetriever()
        return self._retriever

    async def ask(
        self,
        question: str,
        scope: str,
        *,
        podcast_name: Optional[str] = None,
        episode_id: Optional[str] = None,
        top_n: int = 8,
    ) -> Dict[str, Any]:
        """
        Raises:
            ChatScopeError: scope and fields don't match (from retrieval).
            ValueError: empty question.
            ChatAnswerError: the language model failed.
        """
        if not (question or "").strip():
            raise ValueError("question must not be empty")
        segments = await self.retriever.retrieve(
            question,
            scope,
            podcast_name=podcast_name,
            episode_id=episode_id,
            top_n=top_n,
        )
        result = await asyncio.to_thread(self.answerer.answer, question, segments)
        return result.to_response()


__all__ = ["ChatAnswer", "ChatAnswerError", "ChatAnswerer", "ChatService", "NO_PASSAGES_ANSWER"]
