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
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Collection, Dict, List, Optional, Sequence

import logging

from runner.chat_context import (
    CHAT_PROMPT_VERSION,
    DEFAULT_MAX_CONTEXT_CHARS,
    build_context,
    build_follow_up_messages,
    build_messages,
    clean_history,
    parse_follow_ups,
    questionnaire_note,
    retrieval_query,
    with_note,
)
from runner import a2ui
from runner.llm import LLMClient, LLMError, get_llm_client

logger = logging.getLogger(__name__)

NO_PASSAGES_ANSWER = (
    "No passage in the selected recordings matches this question. "
    "Try other words, or widen the scope to the whole project or all projects."
)


class ChatAnswerError(RuntimeError):
    """The language model could not produce an answer for this question."""


@dataclass
class ChatAnswer:
    answer: str
    sources: List[Dict[str, Any]] = field(default_factory=list)
    provenance: Dict[str, Any] = field(default_factory=dict)
    statements: List[Dict[str, Any]] = field(default_factory=list)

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
                    **({"kind": s["kind"], "question": s.get("question", ""),
                        "questionnaire_id": s.get("questionnaire_id", ""),
                        "questionnaire_title": s.get("questionnaire_title", "")} if s.get("kind") else {}),
                }
                for s in self.sources
            ],
            "provenance": self.provenance,
            "statements": self.statements,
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

    def judge_llm(self) -> LLMClient:
        """The support check's server: SUPPORT_CHECK_URL when set, else the one that wrote the answer."""
        from runner.llm import get_judge_client

        return get_judge_client() if (os.getenv("SUPPORT_CHECK_URL") or "").strip() else self.llm

    def answer(
        self, question: str, segments: Sequence[Dict[str, Any]], history: Optional[Sequence[Dict[str, str]]] = None
    ) -> ChatAnswer:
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
            reply = self.llm.chat(build_messages(question, context, history), temperature=self.temperature)
        except LLMError as exc:
            raise ChatAnswerError(str(exc)) from exc
        # the statements are checked on the model's own words; the note is added after
        return ChatAnswer(answer=with_note(reply, questionnaire_note(question, reply, context.sources)),
                          sources=context.sources, provenance=self.provenance(context.sources),
                          statements=self.check(reply, context.sources))

    def check(self, answer: str, sources: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        The answer's sentences with their [n] citations, support-checked against those passages (#51).
        CHAT_SUPPORT_CHECK=off (or SUPPORT_CHECK=off) skips the check; the statements are listed unchecked.
        """
        from runner import statements as st

        enabled = st.support_enabled() and st.support_enabled({"SUPPORT_CHECK": os.getenv("CHAT_SUPPORT_CHECK", "on")})
        judge = st.judge_model()
        judge_llm = self.judge_llm()
        ask = (lambda prompt: judge_llm.chat([{"role": "user", "content": prompt}], model=judge, temperature=0.0,
                                            max_tokens=st.SUPPORT_MAX_TOKENS)) if enabled else None
        titles = {t for s in sources for t in (s.get("podcast_name"), s.get("episode_title")) if t}
        found = st.build_statements(answer, list(sources), ask, titles=titles, similarity=st.embedding_similarity,
                                   consecutive=False)
        for statement in found:
            for item in statement["evidence"]:
                item["passage"] = item["segment_index"] + 1  # the [n] the answer shows
                item["segment_id"] = sources[item["segment_index"]].get("segment_id", "")
        return found

    def provenance(self, sources: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """How an answer came about (#50): model, prompt version, settings, the passages it was given."""
        from runner.provenance import record

        settings = getattr(self.llm, "settings", None)
        return record("chat_answer", CHAT_PROMPT_VERSION, model=getattr(settings, "model", None),
                      base_url=getattr(settings, "base_url", None), temperature=self.temperature,
                      extra={"passages": [s.get("segment_id", "") for s in sources]})

    def follow_ups(self, question: str, answer: str, context: Any) -> List[str]:
        """Suggested next questions; empty when the model cannot give any (they are optional)."""
        try:
            reply = self.llm.chat(build_follow_up_messages(question, answer, context), temperature=0.4, max_tokens=200)
        except Exception as exc:  # noqa: BLE001 - suggestions never fail an answer
            logger.info(f"No follow-up suggestions: {exc}")
            return []
        return parse_follow_ups(reply, question)


def check_summary(found: Sequence[Dict[str, Any]]) -> str:
    """One line for the reader: how many sentences their passages support."""
    cited = [s for s in found if s["evidence"]]
    if not found:
        return "no sentences to check"
    supported = sum(1 for s in cited if s["status"] == "supported")
    unchecked = sum(1 for s in cited if s["status"] == "unchecked")
    if unchecked == len(cited):
        return f"{len(cited)} of {len(found)} sentences cite a passage"
    flagged = len(cited) - supported - unchecked
    line = f"automatic check: {supported} of {len(found)} sentences supported by their passages"
    return line + (f", {flagged} probably not" if flagged else "")


def _visibility(podcast_names: Optional[Collection[str]], questionnaire_ids: Optional[Collection[str]] = None) -> Dict[str, Any]:
    """
    Retrieval kwargs limiting passages to the podcasts the person may see (None: all), and
    the questionnaires whose answers may join them (#85; none: transcripts only).
    """
    kwargs: Dict[str, Any] = {} if podcast_names is None else {"podcast_names": sorted(podcast_names)}
    if questionnaire_ids:
        kwargs["questionnaire_ids"] = sorted(questionnaire_ids)
    return kwargs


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
        podcast_names: Optional[Collection[str]] = None,
        questionnaire_ids: Optional[Collection[str]] = None,
        history: Any = None,
        save: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None,
    ) -> Dict[str, Any]:
        """
        Raises:
            ChatScopeError: scope and fields don't match (from retrieval).
            ValueError: empty question.
            ChatAnswerError: the language model failed.
        """
        if not (question or "").strip():
            raise ValueError("question must not be empty")
        turns = clean_history(history)
        segments = await self.retriever.retrieve(
            retrieval_query(question, turns),
            scope,
            podcast_name=podcast_name,
            episode_id=episode_id,
            top_n=top_n,
            **_visibility(podcast_names, questionnaire_ids),
        )
        result = await asyncio.to_thread(self.answerer.answer, question, segments, turns)
        response = result.to_response()
        if save is not None and result.sources:
            from runner.statements import judge_model

            response["answer_id"] = await asyncio.to_thread(save, {
                "question": question, "scope": scope, "podcast_name": podcast_name, "episode_id": episode_id,
                "answer": result.answer, "sources": result.sources, "statements": result.statements,
                "provenance": result.provenance, "judge": judge_model() or ""})
        return response


    async def ask_stream(
        self,
        question: str,
        scope: str,
        *,
        podcast_name: Optional[str] = None,
        episode_id: Optional[str] = None,
        top_n: int = 8,
        podcast_names: Optional[Collection[str]] = None,
        questionnaire_ids: Optional[Collection[str]] = None,
        history: Any = None,
        follow_ups: bool = True,
        save: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None,
        surface_id: Optional[str] = None,
        clock: Callable[[], float] = time.monotonic,
        flush_seconds: float = 0.12,
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        The same flow as ask(), as A2UI 1.0 messages for one answer surface.
        With save, the checked answer is handed to it (runner/chat_answers.py) and
        the id it returns goes to /answerId; an answer that could not be saved is
        still shown.

        Validate the scope (resolve_scope) and the question before calling, so
        those errors can still be plain 400 responses. Everything after the
        first message is reported inside the surface: a failed search or model
        leaves the step line in state "failed" with the reason in words, and
        keeps any answer text that already arrived.
        """
        sid = surface_id or f"answer-{uuid.uuid4().hex[:12]}"
        started = clock()
        for message in a2ui.opening_messages(sid, "Searching the transcripts…"):
            yield message

        turns = clean_history(history)
        try:
            segments = await self.retriever.retrieve(
                retrieval_query(question, turns), scope, podcast_name=podcast_name, episode_id=episode_id, top_n=top_n,
                **_visibility(podcast_names, questionnaire_ids),
            )
        except Exception as exc:  # noqa: BLE001 - reported to the reader, not raised mid-stream
            yield a2ui.update_data(sid, a2ui.step(f"The transcripts could not be searched. {exc}", a2ui.STEP_FAILED), "/step")
            return

        context = build_context(segments, max_chars=self.answerer.max_context_chars)
        if context.empty:
            yield a2ui.update_data(sid, NO_PASSAGES_ANSWER, "/answer")
            yield a2ui.update_data(sid, a2ui.step("Searched the transcripts · no matching passage", a2ui.STEP_DONE), "/step")
            return

        count = len(context.sources)
        noun = "passage" if count == 1 else "passages"
        yield a2ui.update_data(sid, a2ui.passages_value(context.sources), "/passages")
        yield a2ui.update_data(sid, count, "/passageCount")
        yield a2ui.update_data(sid, a2ui.step(f"Found {count} {noun} · writing the answer…", a2ui.STEP_RUNNING), "/step")

        text, last_flush = "", clock()
        try:
            async for piece in self.answerer.llm.chat_stream(
                build_messages(question, context, turns), temperature=self.answerer.temperature
            ):
                text += piece
                if clock() - last_flush >= flush_seconds:
                    yield a2ui.update_data(sid, text, "/answer")
                    last_flush = clock()
        except LLMError as exc:
            if text:
                yield a2ui.update_data(sid, text, "/answer")
            yield a2ui.update_data(sid, a2ui.step(f"The language model could not answer. {exc}", a2ui.STEP_FAILED), "/step")
            return

        if not text.strip():
            yield a2ui.update_data(sid, a2ui.step("The language model returned an empty answer. Ask again.", a2ui.STEP_FAILED), "/step")
            return
        yield a2ui.update_data(sid, with_note(text, questionnaire_note(question, text, context.sources)), "/answer")
        yield a2ui.update_data(sid, self.answerer.provenance(context.sources), "/provenance")
        yield a2ui.update_data(sid, a2ui.step(f"Read {count} {noun} · checking the sources…", a2ui.STEP_RUNNING), "/step")
        checked = await asyncio.to_thread(self.answerer.check, text, context.sources)
        from runner.statements import judge_model

        yield a2ui.update_data(sid, judge_model() or "", "/judge")
        yield a2ui.update_data(sid, checked, "/statements")
        if save is not None:
            answer_id = await asyncio.to_thread(save, {
                "question": question, "scope": scope, "podcast_name": podcast_name, "episode_id": episode_id,
                "answer": with_note(text, questionnaire_note(question, text, context.sources)),
                "sources": context.sources, "statements": checked,
                "provenance": self.answerer.provenance(context.sources), "judge": judge_model() or ""})
            if answer_id:
                yield a2ui.update_data(sid, answer_id, "/answerId")
        yield a2ui.update_data(
            sid, a2ui.step(f"Read {count} {noun} · {check_summary(checked)} · {clock() - started:.1f} s", a2ui.STEP_DONE), "/step"
        )
        if follow_ups:
            questions = await asyncio.to_thread(self.answerer.follow_ups, question, text, context)
            if questions:
                yield a2ui.update_data(sid, a2ui.follow_ups_value(questions), "/followUps")


__all__ = ["ChatAnswer", "ChatAnswerError", "ChatAnswerer", "ChatService", "NO_PASSAGES_ANSWER"]
