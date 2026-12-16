"""A2UI answers: message shapes, the streaming chat flow and LLM token streaming."""
import asyncio
import json

import httpx
import pytest

from runner import a2ui
from runner.chat_answer import NO_PASSAGES_ANSWER, ChatAnswerer, ChatService
from runner.chat_context import build_messages, build_context, clean_history, parse_follow_ups, retrieval_query
from runner.llm import LLMClient, LLMError, LLMSettings

SEGMENTS = [
    {"segment_id": "s1", "episode_id": "ep-1", "podcast_name": "Brandt & Weber", "episode_title": "Folge 42",
     "speaker": "Weber", "start": 754.4, "end": 782.0, "text": "Ich halte das für überschätzt.", "score": 0.9},
    {"segment_id": "s2", "episode_id": "ep-1", "podcast_name": "Brandt & Weber", "episode_title": "Folge 42",
     "speaker": "Brandt", "start": 790.0, "end": 801.5, "text": "Warum?", "score": 0.7},
]


class FakeRetriever:
    def __init__(self, segments=SEGMENTS, error=None):
        self.segments, self.error, self.queries = segments, error, []

    async def retrieve(self, question, scope, **kwargs):
        self.queries.append(question)
        if self.error:
            raise self.error
        return self.segments


class FakeStreamLLM:
    def __init__(self, pieces=("Weber ", "hält das ", "für überschätzt [1]."), fail_after=None):
        self.pieces, self.fail_after, self.calls = pieces, fail_after, []

    async def chat_stream(self, messages, **kwargs):
        self.calls.append(messages)
        for i, piece in enumerate(self.pieces):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError("The language model at http://llm/v1/chat/completions did not answer within 120 s.")
            yield piece


def collect(service, **kwargs):
    async def run():
        return [m async for m in service.ask_stream("Was hält Weber von KI?", "podcast",
                                                    podcast_name="Brandt & Weber", surface_id="s", clock=lambda: 0.0,
                                                    flush_seconds=0.0, **kwargs)]
    return asyncio.run(run())


def data_at(messages, path):
    return [m["updateDataModel"]["value"] for m in messages if "updateDataModel" in m and m["updateDataModel"]["path"] == path]


# --- message shapes --------------------------------------------------------


def test_opening_messages_are_valid_a2ui_1_0():
    msgs = a2ui.opening_messages("s", "Searching…")
    assert all(a2ui.is_valid_message(m) for m in msgs)
    assert msgs[0] == {"version": "1.0", "createSurface": {"surfaceId": "s", "catalogId": a2ui.CATALOG_ID}}
    components = msgs[1]["updateComponents"]["components"]
    assert [c["id"] for c in components].count("root") == 1
    ids = {c["id"] for c in components}
    for c in components:
        children = c.get("children")
        if isinstance(children, list):
            assert set(children) <= ids
        elif isinstance(children, dict):
            assert children["componentId"] in ids and children["path"] in ("/passages", "/followUps")
    assert msgs[2]["updateDataModel"]["value"]["step"] == {"text": "Searching…", "state": "running"}
    check = next(c for c in components if c["id"] == "check")  # the per-sentence check (accuracy plan, slice 2)
    assert check["component"] == "AnswerCheck" and check["statements"] == {"@path": "/statements"}
    assert components[0]["children"].index("check") == components[0]["children"].index("answer") + 1
    assert msgs[2]["updateDataModel"]["value"]["statements"] == [] and msgs[2]["updateDataModel"]["value"]["judge"] == ""


def test_passages_value_uses_component_field_names():
    assert a2ui.passages_value([{**SEGMENTS[0], "number": 1}]) == [{
        "number": 1, "speaker": "Weber", "start": 754.4, "end": 782.0, "text": "Ich halte das für überschätzt.",
        "episodeTitle": "Folge 42", "episodeId": "ep-1", "podcastName": "Brandt & Weber",
        "kind": "transcript", "question": "", "questionnaireTitle": "", "changed": "",
    }]


def test_sse_frames_one_message_per_event():
    frame = a2ui.sse(a2ui.update_data("s", "ä", "/answer"))
    assert frame.startswith("data: {") and frame.endswith("\n\n")
    assert json.loads(frame[6:]) == {"version": "1.0", "updateDataModel": {"surfaceId": "s", "path": "/answer", "value": "ä"}}


# --- streaming flow --------------------------------------------------------


def test_stream_sends_layout_then_passages_then_growing_answer_then_done():
    llm = FakeStreamLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(llm)))

    assert all(a2ui.is_valid_message(m) for m in msgs)
    assert "createSurface" in msgs[0] and "updateComponents" in msgs[1]
    assert [p["number"] for p in data_at(msgs, "/passages")[0]] == [1, 2]
    assert data_at(msgs, "/passageCount") == [2]
    answers = data_at(msgs, "/answer")
    assert answers[0] == "Weber " and answers[-1] == "Weber hält das für überschätzt [1]."
    steps = data_at(msgs, "/step")
    # this fake model streams only, so the support check cannot run: the sentence counts as cited, unchecked (#51)
    assert steps[0]["state"] == "running" and steps[-1] == {"text": "Read 2 passages · 1 of 1 sentences cite a passage · 0.0 s", "state": "done"}
    checked = data_at(msgs, "/statements")[0]
    assert checked[0]["text"] == "Weber hält das für überschätzt." and checked[0]["status"] == "unchecked"
    assert checked[0]["evidence"][0]["passage"] == 1
    assert data_at(msgs, "/judge") and isinstance(data_at(msgs, "/judge")[0], str)
    assert "[1] Brandt & Weber · Folge 42 · Weber · 12:34–13:02" in llm.calls[0][1]["content"]


def test_no_passages_answers_without_the_model():
    llm = FakeStreamLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(segments=[]), answerer=ChatAnswerer(llm)))

    assert data_at(msgs, "/answer") == [NO_PASSAGES_ANSWER]
    assert data_at(msgs, "/step")[-1]["state"] == "done"
    assert llm.calls == []


def test_model_failure_keeps_text_so_far_and_marks_the_step_failed():
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(FakeStreamLLM(fail_after=2))))

    assert data_at(msgs, "/answer")[-1] == "Weber hält das "
    last = data_at(msgs, "/step")[-1]
    assert last["state"] == "failed" and "did not answer within 120 s" in last["text"]


def test_search_failure_is_reported_in_the_surface():
    msgs = collect(ChatService(retriever=FakeRetriever(error=ConnectionError("Connection refused")), answerer=ChatAnswerer(FakeStreamLLM())))

    assert data_at(msgs, "/step")[-1] == {"text": "The transcripts could not be searched. Connection refused", "state": "failed"}


# --- LLM token streaming ---------------------------------------------------


def _streaming_client(handler):
    settings = LLMSettings(base_url="http://llm.test/v1", model="mistral", api_key=None, timeout=5)
    return LLMClient(settings, async_transport=httpx.MockTransport(handler))


def _pieces(client):
    async def run():
        return [p async for p in client.chat_stream([{"role": "user", "content": "Hi"}], temperature=0.2)]
    return asyncio.run(run())


def test_chat_stream_parses_openai_sse_chunks():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        body = "".join(
            f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in ["Hal", "lo", ""]
        ) + "data: [DONE]\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    assert _pieces(_streaming_client(handler)) == ["Hal", "lo"]
    assert seen["body"]["stream"] is True and seen["body"]["temperature"] == 0.2


def test_chat_stream_error_status_raises_llm_error():
    def handler(request):
        return httpx.Response(404, json={"error": {"message": "model 'mistral' not found"}})

    with pytest.raises(LLMError, match="returned 404: model 'mistral' not found"):
        _pieces(_streaming_client(handler))


# --- follow-ups and conversation history --------------------------------------


class FollowUpLLM(FakeStreamLLM):
    def __init__(self, suggestions="1. Warum hält Weber das für überschätzt?\n- Was sagt Brandt dazu?\nKeine Frage hier.", **kw):
        super().__init__(**kw)
        self.suggestions, self.follow_up_calls, self.checks = suggestions, [], []

    def chat(self, messages, **kwargs):
        if messages[-1]["content"].startswith("You check a claim"):  # the support check (#51)
            self.checks.append(messages)
            return '{"verdict": "supports", "confidence": 0.9}'
        self.follow_up_calls.append(messages)
        if isinstance(self.suggestions, Exception):
            raise self.suggestions
        return self.suggestions


def test_follow_ups_arrive_after_the_done_step():
    llm = FollowUpLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(llm)))
    paths = [m["updateDataModel"]["path"] for m in msgs if "updateDataModel" in m]
    assert paths[-1] == "/followUps" and data_at(msgs, "/step")[-1]["state"] == "done"
    assert data_at(msgs, "/followUps")[0] == [{"text": "Warum hält Weber das für überschätzt?"}, {"text": "Was sagt Brandt dazu?"}]
    assert "für überschätzt." in llm.follow_up_calls[0][0]["content"]  # the answer, without its [1]
    assert "[1]." not in llm.follow_up_calls[0][0]["content"].split("Answer:")[1]


def test_follow_up_failure_leaves_the_answer_alone():
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(FollowUpLLM(suggestions=LLMError("down")))))
    assert data_at(msgs, "/followUps") == [] and data_at(msgs, "/step")[-1]["state"] == "done"


def test_follow_ups_can_be_switched_off():
    llm = FollowUpLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(llm)), follow_ups=False)
    assert data_at(msgs, "/followUps") == [] and llm.follow_up_calls == []


def test_history_reaches_retrieval_and_prompt():
    llm, retriever = FollowUpLLM(), FakeRetriever()
    history = [{"question": "Was hält Weber von KI?", "answer": "Er hält sie für überschätzt [1]."}]
    collect(ChatService(retriever=retriever, answerer=ChatAnswerer(llm)), history=history, follow_ups=False)
    assert retriever.queries == ["Was hält Weber von KI? Was hält Weber von KI?"]
    roles = [m["role"] for m in llm.calls[0]]
    assert roles == ["system", "user", "assistant", "user"]
    assert llm.calls[0][2]["content"] == "Er hält sie für überschätzt."


def test_clean_history_keeps_the_last_three_complete_turns():
    raw = [{"question": f"q{i}", "answer": f"a{i} [2][3]"} for i in range(5)] + [{"question": "open", "answer": ""}, "junk"]
    assert clean_history(raw) == [{"question": "q2", "answer": "a2"}, {"question": "q3", "answer": "a3"}, {"question": "q4", "answer": "a4"}]
    assert clean_history(None) == [] and clean_history("x") == []


def test_retrieval_query_and_messages_without_history():
    assert retrieval_query("  Und dann? ") == "Und dann?"
    ctx = build_context(SEGMENTS)
    assert [m["role"] for m in build_messages("Q?", ctx)] == ["system", "user"]


def test_parse_follow_ups():
    text = '1) "Wer widerspricht?"\n2. Wer widerspricht?\n* Kurz?\nWas folgt daraus für die Schule?\nNoch eine Frage dazu?\nUnd eine vierte Frage?'
    assert parse_follow_ups(text, "Original?") == ["Wer widerspricht?", "Was folgt daraus für die Schule?", "Noch eine Frage dazu?"]



def test_answer_sentences_are_checked_against_their_passages():
    llm = FollowUpLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(llm)), follow_ups=False)
    checked = data_at(msgs, "/statements")[0]
    assert checked[0]["status"] == "supported" and len(llm.checks) == 1
    assert "Claim: Weber hält das für überschätzt." in llm.checks[0][0]["content"]
    assert data_at(msgs, "/step")[-1]["text"].startswith("Read 2 passages · automatic check: 1 of 1 sentences supported by their passages")


def test_chat_support_check_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("CHAT_SUPPORT_CHECK", "off")
    llm = FollowUpLLM()
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(llm)), follow_ups=False)
    assert llm.checks == [] and data_at(msgs, "/statements")[0][0]["status"] == "unchecked"
