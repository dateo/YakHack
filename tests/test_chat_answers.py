"""Saved chat answers (#51): what is kept, who sees it, who deletes it, and the hook in the chat flow."""
import asyncio

import pytest

from runner import chat_answers as ca
from runner.chat_answer import ChatAnswerer, ChatService
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_chat_stream import SEGMENTS, FakeRetriever, FakeStreamLLM, collect, data_at

STATEMENT = {"text": "Weber hält das für überschätzt.", "status": "supported",
             "evidence": [{"passage": 1, "segment_index": 0, "quote": "Ich halte das für überschätzt."}],
             "support": {"verdict": "supports", "confidence": 0.9}}


def doc(**overrides):
    fields = dict(owner="sub-anna", asked_by="anna", question="Was hält Weber von KI?", scope="podcast",
                  podcast_name="Newsroom Daily", answer="Weber hält das für überschätzt [1].",
                  sources=[{**SEGMENTS[0], "podcast_name": "Newsroom Daily", "number": 1, "embedding": [0.1]}],
                  statements=[STATEMENT], provenance={"model": "gemma3:4b"}, judge="gemma3:12b",
                  answer_id="a1", asked_at="2026-12-04T10:00:00+00:00")
    fields.update(overrides)
    return ca.answer_doc(**fields)


def test_the_document_keeps_what_a_citation_needs():
    d = doc()
    assert d["podcasts"] == ["Newsroom Daily"] and d["judge"] == "gemma3:12b" and d["asked_by"] == "anna"
    assert "embedding" not in d["sources"][0] and "score" not in d["sources"][0]
    assert d["sources"][0]["text"] == "Ich halte das für überschätzt." and d["sources"][0]["start"] == 754.4
    assert ca.summary_of(d)["statements"] == {"supported": 1}
    assert ca.counts([{"status": "supported"}, {"status": "uncited"}, {}]) == {"supported": 1, "uncited": 1, "unchecked": 1}
    assert len(ca.answer_doc(owner="x", question="q", scope="global", answer="a", sources=[], statements=[])["answer_id"]) == 32


def test_whoever_sees_every_quoted_project_sees_the_answer():
    both = doc(sources=[{"podcast_name": "Newsroom Daily", "text": "a"}, {"podcast_name": "Shared", "text": "b"}])
    assert ca.readable(both, {"Newsroom Daily", "Shared"}) and ca.readable(both, None)  # None: admins see all
    assert not ca.readable(both, {"Newsroom Daily"})  # one project not visible: the whole answer is hidden
    assert not ca.readable(doc(sources=[]), None)  # nothing quoted, nothing to show
    assert ca.deletable(both, "sub-anna", False, {"Newsroom Daily", "Shared"})
    assert ca.deletable(both, "sub-ben", True, {"Newsroom Daily", "Shared"})
    assert not ca.deletable(both, "sub-ben", False, {"Newsroom Daily", "Shared"})
    assert not ca.deletable(both, "sub-ben", True, {"Newsroom Daily"})


def test_a_reader_sees_whether_they_may_delete_and_never_the_account_id():
    d = doc()
    mine = ca.shown(d, "sub-anna", False, {"Newsroom Daily"})
    assert "owner" not in mine and mine["mine"] and mine["can_delete"] and mine["asked_by"] == "anna"
    other = ca.shown(d, "sub-ben", False, {"Newsroom Daily"})
    assert not other["mine"] and not other["can_delete"]
    assert ca.shown(d, "sub-ben", True, {"Newsroom Daily"})["can_delete"]  # an editor of its project
    assert ca.summary_of(d, "sub-anna")["mine"] and not ca.summary_of(d)["mine"]


def test_a_saved_answer_is_drawn_with_the_chat_surface():
    from runner import a2ui

    messages = ca.surface_messages(doc())
    assert all(a2ui.is_valid_message(m) for m in messages)
    assert messages[0]["createSurface"]["surfaceId"] == "saved-a1"
    data = {m["updateDataModel"]["path"]: m["updateDataModel"]["value"] for m in messages if "updateDataModel" in m}
    assert data["/answer"] == "Weber hält das für überschätzt [1]." and data["/answerId"] == "a1"
    assert data["/passageCount"] == 1 and data["/passages"][0]["text"] == "Ich halte das für überschätzt."
    assert data["/statements"] == [STATEMENT] and data["/judge"] == "gemma3:12b"
    assert data["/step"]["state"] == a2ui.STEP_DONE and data["/step"]["text"].startswith("Saved answer · read 1 passage ·")
    assert ca.shown(doc(), "x", False, None)["surface"] == messages


class FakeIndices:
    def exists(self, index):
        return True


class FakeClient:
    def __init__(self):
        self.docs, self.indices, self.queries = {}, FakeIndices(), []

    def index(self, index, id, body, refresh=None):
        self.docs[id] = body

    def get(self, index, id):
        if id not in self.docs:
            raise Exception("NotFoundError(404, 'not_found')")
        return {"_source": self.docs[id]}

    def search(self, index, body):
        self.queries.append(body["query"])
        terms = [f["term"] for f in body["query"].get("bool", {}).get("filter", [])]

        def matches(d):
            for term in terms:
                (field, value), = term.items()
                if value not in (d[field] if isinstance(d[field], list) else [d[field]]):
                    return False
            return True

        docs = sorted(filter(matches, self.docs.values()), key=lambda d: d["asked_at"], reverse=True)
        return {"hits": {"hits": [{"_source": d} for d in docs]}}

    def delete(self, index, id, refresh=None):
        del self.docs[id]


def test_the_store_lists_reads_and_deletes_by_the_rules():
    client = FakeClient()
    store = ca.ChatAnswers(lambda: client)
    store.save(doc())
    store.save(doc(answer_id="a2", owner="sub-ben", asked_at="2026-12-04T11:00:00+00:00",
                   sources=[{"podcast_name": "Lab Notes", "text": "x"}]))
    assert [a["answer_id"] for a in store.list(None)] == ["a2", "a1"]
    assert [a["answer_id"] for a in store.list({"Newsroom Daily"})] == ["a1"]
    store.list(None, "Newsroom Daily", "sub-anna")
    assert client.queries[-1] == {"bool": {"filter": [{"term": {"podcasts": "Newsroom Daily"}}, {"term": {"owner": "sub-anna"}}]}}
    assert store.get("a1", {"Newsroom Daily"})["statements"] == [STATEMENT]
    with pytest.raises(ca.ChatAnswerNotFoundError):
        store.get("a2", {"Newsroom Daily"})  # another team's project: unknown, not forbidden
    with pytest.raises(PermissionError):
        store.delete("a1", "sub-ben", False, {"Newsroom Daily"})
    store.delete("a1", "sub-anna", False, {"Newsroom Daily"})
    assert "a1" not in client.docs


def test_saving_never_breaks_the_answer():
    class Broken:
        def save(self, doc):
            raise RuntimeError("OpenSearch is down")

    assert ca.save_quietly(Broken(), doc()) is None
    assert ca.save_quietly(None, doc()) is None


def test_the_stream_hands_over_the_checked_answer_and_shows_its_id():
    saved = []

    def save(record):
        saved.append(record)
        return "a9"

    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(FakeStreamLLM())), save=save)
    assert data_at(msgs, "/answerId") == ["a9"]
    record = saved[0]
    assert record["question"] == "Was hält Weber von KI?" and record["scope"] == "podcast"
    assert record["answer"] == "Weber hält das für überschätzt [1]." and len(record["sources"]) == 2
    assert record["statements"][0]["text"] == "Weber hält das für überschätzt."
    assert "judge" in record and "provenance" in record
    # a failed save: the answer is complete, without an id
    msgs = collect(ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(FakeStreamLLM())), save=lambda r: None)
    assert data_at(msgs, "/answerId") == [] and data_at(msgs, "/statements")
    # nothing to save when no passage matched
    saved.clear()
    collect(ChatService(retriever=FakeRetriever(segments=[]), answerer=ChatAnswerer(FakeStreamLLM())), save=save)
    assert saved == []


def test_the_plain_chat_saves_too():
    class OneShotLLM:
        def chat(self, messages, **kwargs):
            return "Weber hält das für überschätzt [1]."

    saved = []
    service = ChatService(retriever=FakeRetriever(), answerer=ChatAnswerer(OneShotLLM()))
    result = asyncio.run(service.ask("Was hält Weber von KI?", "podcast", podcast_name="Brandt & Weber",
                                     save=lambda r: saved.append(r) or "a7"))
    assert result["answer_id"] == "a7" and saved[0]["statements"]


class MemoryAnswers(ca.ChatAnswers):
    def __init__(self):
        super().__init__(lambda: self.client)
        self.client = FakeClient()


def test_api_shows_answers_to_the_project_and_lets_asker_or_editor_delete(monkeypatch, api):  # noqa: F811
    import api_server

    store = MemoryAnswers()
    monkeypatch.setattr(api_server, "get_chat_answers", lambda: store)
    store.save(doc(owner="someone-else"))
    library = type("L", (), {"get_episode": staticmethod(lambda e: {"episode_id": e, "segments": SEGMENTS})})()
    monkeypatch.setattr(api_server, "get_library_service", lambda: library)
    store.save(doc(answer_id="lab", sources=[{"podcast_name": "Lab Notes", "text": "x"}]))

    listed = api.get("/chat/answers", headers=as_("news-viewer")).json()
    assert listed["saving"] is True and [a["answer_id"] for a in listed["answers"]] == ["a1"]
    assert api.get("/chat/answers?mine=true", headers=as_("news-viewer")).json()["answers"] == []
    full = api.get("/chat/answers/a1", headers=as_("news-viewer")).json()
    assert full["statements"][0]["status"] == "supported" and full["judge"] == "gemma3:12b"
    assert full["can_delete"] is False and "owner" not in full and full["surface"][0]["createSurface"]
    assert api.get("/chat/answers/a1", headers=as_("news-editor")).json()["can_delete"] is True
    assert api.get("/chat/answers/lab", headers=as_("news-viewer")).status_code == 404
    assert api.delete("/chat/answers/a1", headers=as_("news-viewer")).status_code == 403  # neither asker nor editor
    assert api.delete("/chat/answers/a1", headers=as_("lab-editor")).status_code == 404  # cannot see it
    assert api.delete("/chat/answers/a1", headers=as_("news-editor")).status_code == 200
    assert "a1" not in store.client.docs

    monkeypatch.setattr(api_server, "get_chat_answers", lambda: None)  # CHAT_SAVE=off
    assert api.get("/chat/answers", headers=as_("news-viewer")).json() == {"answers": [], "saving": False}


def test_chat_endpoint_passes_a_saver_bound_to_the_asker(monkeypatch, api):  # noqa: F811
    import api_server

    monkeypatch.setattr(api_server, "get_chat_answers", lambda: MemoryAnswers())
    api.post("/chat", headers=as_("news-viewer"), json={"question": "q", "scope": "global"})
    save = api.fakes.chat.calls[-1]["save"]
    answer_id = save({"question": "q", "scope": "global", "answer": "a", "statements": [],
                      "sources": [{"podcast_name": "Newsroom Daily", "text": "x"}]})
    assert answer_id and len(answer_id) == 32
