"""
A2UI 1.0 messages for chat answers.

An answer is one A2UI surface built from YakHack's answer catalog (the web app
registers the same components, styled with dateo tokens). The server owns the
layout: a step line, the answer text with [n] citations, and the cited
passages as a list bound to the data model. The language model only writes
the answer text, which streams into /answer through updateDataModel.
Suggested follow-up questions arrive last in /followUps; choosing one sends
the client action "ask" with the question in its context.

    createSurface  -> catalog, surface id
    updateComponents -> the fixed layout below
    updateDataModel  -> /step, /passages, /answer (repeated while streaming), /judge and
                        /statements (the answer checked sentence by sentence), /followUps

Spec: https://a2ui.org/specification/v1.0-a2ui/ (version "1.0").
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

VERSION = "1.0"
CATALOG_ID = "https://yakhack.dateo.dev/a2ui/catalogs/answers/v1"

STEP_RUNNING, STEP_DONE, STEP_FAILED = "running", "done", "failed"
ASK_ACTION = "ask"  # client -> app: ask the question in context.question

Message = Dict[str, Any]


def create_surface(surface_id: str) -> Message:
    return {"version": VERSION, "createSurface": {"surfaceId": surface_id, "catalogId": CATALOG_ID}}


def answer_layout(surface_id: str) -> Message:
    """The components of an answer surface; every value is bound to the data model."""
    return {
        "version": VERSION,
        "updateComponents": {
            "surfaceId": surface_id,
            "components": [
                {"id": "root", "component": "AnswerCard", "children": ["step", "answer", "check", "passages", "followUps"]},
                {"id": "step", "component": "StepLine", "text": {"@path": "/step/text"}, "state": {"@path": "/step/state"}},
                {
                    "id": "answer",
                    "component": "AnswerText",
                    "text": {"@path": "/answer"},
                    "passageCount": {"@path": "/passageCount"},
                },
                # the support check per sentence, with badges (accuracy plan, slice 2)
                {"id": "check", "component": "AnswerCheck", "statements": {"@path": "/statements"}, "judge": {"@path": "/judge"}},
                {"id": "passages", "component": "PassageList", "children": {"path": "/passages", "componentId": "passage"}},
                {
                    "id": "passage",
                    "component": "Passage",
                    "number": {"@path": "number"},
                    "speaker": {"@path": "speaker"},
                    "start": {"@path": "start"},
                    "end": {"@path": "end"},
                    "text": {"@path": "text"},
                    "episodeTitle": {"@path": "episodeTitle"},
                    "episodeId": {"@path": "episodeId"},
                    "podcastName": {"@path": "podcastName"},
                    "kind": {"@path": "kind"},
                    "question": {"@path": "question"},
                    "questionnaireTitle": {"@path": "questionnaireTitle"},
                    "changed": {"@path": "changed"},
                },
                {"id": "followUps", "component": "FollowUpList", "children": {"path": "/followUps", "componentId": "followUp"}},
                {
                    "id": "followUp",
                    "component": "FollowUp",
                    "text": {"@path": "text"},
                    "action": {"event": {"name": ASK_ACTION, "context": {"question": {"@path": "text"}}}},
                },
            ],
        },
    }


def update_data(surface_id: str, value: Any, path: str = "/") -> Message:
    return {"version": VERSION, "updateDataModel": {"surfaceId": surface_id, "path": path, "value": value}}


def initial_data(step_text: str) -> Dict[str, Any]:
    return {"step": {"text": step_text, "state": STEP_RUNNING}, "answer": "", "passages": [], "passageCount": 0,
            "statements": [], "judge": "", "answerId": "", "followUps": []}


def follow_ups_value(questions: Sequence[str]) -> List[Dict[str, str]]:
    return [{"text": q} for q in questions]


def step(text: str, state: str) -> Dict[str, str]:
    return {"text": text, "state": state}


def passages_value(sources: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cited passages in the shape the Passage component binds to (camelCase, numbers as numbers)."""
    return [
        {
            "number": int(s.get("number", i + 1)),
            "speaker": str(s.get("speaker") or ""),
            "start": float(s.get("start") or 0.0),
            "end": float(s.get("end") or 0.0),
            "text": str(s.get("text") or ""),
            "episodeTitle": str(s.get("episode_title") or ""),
            "episodeId": str(s.get("episode_id") or ""),
            "podcastName": str(s.get("podcast_name") or ""),
            # questionnaire answers (#85): shown as such, without a link into the audio
            "kind": str(s.get("kind") or "transcript"),
            "question": str(s.get("question") or ""),
            "questionnaireTitle": str(s.get("questionnaire_title") or ""),
            # saved answers: the transcript no longer has these words here (runner/current_quotes.py)
            "changed": "yes" if s.get("changed") else "",
        }
        for i, s in enumerate(sources)
    ]


def sse(message: Message) -> str:
    """One A2UI message as a server-sent event."""
    import json

    return f"data: {json.dumps(message, ensure_ascii=False, separators=(',', ':'))}\n\n"


def opening_messages(surface_id: str, step_text: str) -> List[Message]:
    return [create_surface(surface_id), answer_layout(surface_id), update_data(surface_id, initial_data(step_text))]


def is_valid_message(message: Optional[Message]) -> bool:
    """Envelope check: version 1.0 and exactly one server-to-renderer message key."""
    if not isinstance(message, dict) or message.get("version") != VERSION:
        return False
    keys = set(message) - {"version"}
    return len(keys) == 1 and keys <= {"createSurface", "updateComponents", "updateDataModel", "deleteSurface"}


__all__ = [
    "CATALOG_ID",
    "STEP_DONE",
    "STEP_FAILED",
    "STEP_RUNNING",
    "VERSION",
    "ASK_ACTION",
    "answer_layout",
    "follow_ups_value",
    "create_surface",
    "initial_data",
    "is_valid_message",
    "opening_messages",
    "passages_value",
    "sse",
    "step",
    "update_data",
]
