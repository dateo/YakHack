"""Questionnaire answers in the chat: indexed without names, searched within access, marked as such (#85, slice 4)."""
import asyncio

import pytest

from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_analysis import NotFound
from test_questionnaire_answers import FakeAnswerSearch, stores  # noqa: F401 - the store fixture
from test_questionnaires import QUESTIONS
from runner.chat_context import build_context, build_messages
from runner.questionnaire_feedback import KIND, QuestionnaireFeedback, as_passage, feedback_docs, merge, search_body

QUESTIONNAIRE = {"questionnaire_id": "qn1", "title": "Hörerumfrage", "podcast_name": "Newsroom Daily",
                 "questions": [{"question_id": "q1", "text": "Wie gefällt dir die Folge?", "kind": "scale"},
                               {"question_id": "q3", "text": "Was fehlt dir?", "kind": "text"}]}
ANSWER = {"answer_id": "a1", "version": 1, "episode_id": None, "respondent": "ben", "answered_at": "2026-12-02T12:00:00+00:00",
          "values": {"q1": 4, "q3": "  Mehr Gäste aus der Verwaltung. "}}


def test_only_free_text_is_indexed_and_nobody_is_named():
    docs = feedback_docs(QUESTIONNAIRE, ANSWER)
    assert len(docs) == 1
    assert docs[0]["text"] == "Mehr Gäste aus der Verwaltung." and docs[0]["question"] == "Was fehlt dir?"
    assert "ben" not in str(docs) and "respondent" not in docs[0]
    assert feedback_docs(QUESTIONNAIRE, {**ANSWER, "values": {"q1": 2}}) == []


def test_search_is_limited_to_the_allowed_questionnaires_and_scope():
    body = search_body([0.1, 0.2], ["qn2", "qn1"], podcast_name="Newsroom Daily", episode_id="ep1")
    filters = body["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]
    assert filters == [{"terms": {"questionnaire_id": ["qn1", "qn2"]}}, {"term": {"podcast_name": "Newsroom Daily"}},
                       {"term": {"episode_id": "ep1"}}]
    assert body["_source"] == {"excludes": ["embedding"]}


def passage(text, score, kind=None):
    return {"segment_id": text, "text": text, "score": score, **({"kind": kind} if kind else {})}


def test_merge_ranks_by_score_and_keeps_the_best_transcript_passage():
    segments = [passage("s1", 1.5), passage("s2", 1.2)]
    feedback = [passage("f1", 1.6, KIND), passage("f2", 1.3, KIND)]
    assert [p["segment_id"] for p in merge(segments, feedback, 3)] == ["f1", "s1", "f2"]
    assert [p["segment_id"] for p in merge(segments, [passage("f9", 1.9, KIND), passage("f8", 1.8, KIND)], 2)] == ["s1", "f9"]
    assert merge([], feedback, 2) == feedback


def test_the_model_is_told_which_passages_are_questionnaire_answers():
    hit = {"_score": 1.4, "_source": {**feedback_docs(QUESTIONNAIRE, ANSWER)[0]}}
    context = build_context([as_passage(hit)])
    assert context.text.startswith("[1] Questionnaire answer · Newsroom Daily · Hörerumfrage · question: Was fehlt dir?")
    assert "according to a questionnaire answer" in build_messages("Was fehlt?", context)[0]["content"]


class FeedbackSearch(FakeAnswerSearch):
    def __init__(self):
        super().__init__()
        self.searches = []

    def search(self, index, body):
        if "knn" in body.get("query", {}):
            self.searches.append(body)
            wanted = set(body["query"]["knn"]["embedding"]["filter"]["bool"]["filter"][0]["terms"]["questionnaire_id"])
            hits = [{"_score": 1.4, "_source": {k: v for k, v in d.items() if k != "embedding"}}
                    for d in self.docs.get(index, {}).values() if d["questionnaire_id"] in wanted]
            return {"hits": {"hits": hits}}
        return super().search(index, body)

    def delete_by_query(self, index, body, refresh=False):
        (field, value), = body["query"]["term"].items()
        gone = [k for k, d in self.docs.get(index, {}).items() if d.get(field) == value]
        for k in gone:
            del self.docs[index][k]
        return {"deleted": len(gone)}


@pytest.fixture
def feedback(monkeypatch):
    from runner import questionnaire_feedback

    monkeypatch.setattr(questionnaire_feedback, "_is_missing", lambda exc: isinstance(exc, NotFound))
    client = FeedbackSearch()
    return QuestionnaireFeedback(lambda: client, encode=lambda texts: [[0.5, 0.5] for _ in texts], dimension=lambda: 2), client


def test_store_puts_replaces_removes_and_searches(feedback):
    store, client = feedback
    assert store.search([0.1, 0.1], []) == []  # nothing allowed, nothing searched
    assert store.put(QUESTIONNAIRE, ANSWER) == 1
    assert store.put(QUESTIONNAIRE, {**ANSWER, "values": {"q3": "Kürzere Folgen."}}) == 1  # replaces the first
    found = store.search([0.1, 0.1], ["qn1"])
    assert [(p["kind"], p["text"]) for p in found] == [(KIND, "Kürzere Folgen.")]
    assert store.search([0.1, 0.1], ["qn-other"]) == []
    assert store.remove(answer_id="a1") == 1 and store.search([0.1, 0.1], ["qn1"]) == []


def test_api_keeps_the_chat_copy_and_limits_it_by_role(monkeypatch, stores, feedback, api):  # noqa: F811
    import api_server

    questionnaires, answers = stores
    store, client = feedback
    monkeypatch.setattr(api_server, "get_questionnaires", lambda: questionnaires)
    monkeypatch.setattr(api_server, "get_questionnaire_answers", lambda: answers)
    monkeypatch.setattr(api_server, "get_questionnaire_feedback", lambda: store)
    q = api.post("/questionnaires", headers=as_("news-editor"),
                 json={"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS}).json()
    qid = q["questionnaire_id"]
    path = f"/questionnaires/{qid}/answer"
    assert api.put(path, headers=as_("news-viewer"), json={"revision": q["revision"], "values": {"q1": 3, "q3": "Mehr Gäste"}}).status_code == 200
    assert [d["text"] for d in client.docs[store.index].values()] == ["Mehr Gäste"]

    from runner.auth import Principal

    viewer = Principal(kind="user", subject="v", name="v", username="v", roles=frozenset({"viewer"}))
    reviewer = Principal(kind="user", subject="r", name="r", username="r", roles=frozenset({"reviewer"}))
    visible = {"Newsroom Daily"}
    assert asyncio.run(api_server._chat_questionnaires(viewer, visible)) == []  # results not published
    assert asyncio.run(api_server._chat_questionnaires(reviewer, visible)) == [qid]
    current = api.get(f"/questionnaires/{qid}", headers=as_("news-editor")).json()
    api.put(f"/questionnaires/{qid}", headers=as_("news-editor"), json={"revision": current["revision"], "results_published": True})
    assert asyncio.run(api_server._chat_questionnaires(viewer, visible)) == [qid]
    assert asyncio.run(api_server._chat_questionnaires(reviewer, {"Lab Notes"})) == []

    assert api.delete(path, headers=as_("news-viewer")).status_code == 200
    assert client.docs[store.index] == {}
    again = api.put(path, headers=as_("news-viewer"), json={"revision": current["revision"] + 1, "values": {"q1": 5, "q3": "Wieder da"}})
    assert again.status_code == 200, again.text
    assert len(client.docs[store.index]) == 1
    assert api.delete(f"/questionnaires/{qid}", headers=as_("news-editor")).status_code == 200
    assert client.docs[store.index] == {}


def test_a_failing_chat_copy_does_not_fail_the_answer(monkeypatch, stores, api):  # noqa: F811
    import api_server

    questionnaires, answers = stores
    monkeypatch.setattr(api_server, "get_questionnaires", lambda: questionnaires)
    monkeypatch.setattr(api_server, "get_questionnaire_answers", lambda: answers)

    class Broken:
        def put(self, *a):
            raise RuntimeError("OpenSearch is down")

    monkeypatch.setattr(api_server, "get_questionnaire_feedback", lambda: Broken())
    q = api.post("/questionnaires", headers=as_("news-editor"),
                 json={"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS}).json()
    saved = api.put(f"/questionnaires/{q['questionnaire_id']}/answer", headers=as_("news-viewer"),
                    json={"revision": q["revision"], "values": {"q1": 3, "q3": "x"}})
    assert saved.status_code == 200


def test_a_note_names_the_cited_questionnaire_answers():
    from runner.chat_context import questionnaire_note, with_note

    sources = [{"number": 1, "kind": KIND}, {"number": 2}, {"number": 3, "kind": KIND}]
    assert questionnaire_note("Welche Gäste wünschen sich die Hörer?", "Mehr Feuerwehr [1].", sources) == (
        "Hinweis: [1] ist eine Antwort aus einem Fragebogen, nicht etwas, das in einer Aufnahme gesagt wurde.")
    assert questionnaire_note("What do listeners want?", "More guests [3][1], said in [2].", sources) == (
        "Note: [1] and [3] are questionnaire answers, not something said in a recording.")
    assert questionnaire_note("Was sagt Weber?", "Weber zweifelt [2].", sources) == ""  # only transcript cited
    assert questionnaire_note("Was?", "Nichts zitiert.", sources) == ""
    assert with_note(" Antwort [1]. ", "Hinweis: x") == "Antwort [1].\n\nHinweis: x" and with_note("A ", "") == "A"


def test_the_answer_carries_the_note_and_the_check_uses_the_models_words():
    from runner.chat_answer import ChatAnswerer

    class Model:
        settings = None

        def chat(self, messages, **kwargs):
            return "Die Hörer wünschen sich Gäste aus der Feuerwehr [1]."

    answerer = ChatAnswerer(llm=Model())
    answerer.check = lambda reply, sources: [{"text": reply}]
    hit = {"_score": 1.4, "_source": {**feedback_docs(QUESTIONNAIRE, ANSWER)[0]}}
    result = answerer.answer("Welche Gäste wünschen sich die Hörer?", [as_passage(hit)])
    assert result.answer.endswith("Hinweis: [1] ist eine Antwort aus einem Fragebogen, nicht etwas, das in einer Aufnahme gesagt wurde.")
    assert result.statements == [{"text": "Die Hörer wünschen sich Gäste aus der Feuerwehr [1]."}]


def test_admins_rebuild_the_chat_index_with_each_answers_version(monkeypatch, stores, feedback, api):  # noqa: F811
    import api_server

    questionnaires, answers = stores
    store, client = feedback
    monkeypatch.setattr(api_server, "get_questionnaires", lambda: questionnaires)
    monkeypatch.setattr(api_server, "get_questionnaire_answers", lambda: answers)
    monkeypatch.setattr(api_server, "get_questionnaire_feedback", lambda: store)
    q = api.post("/questionnaires", headers=as_("news-editor"),
                 json={"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS}).json()
    qid = q["questionnaire_id"]
    api.put(f"/questionnaires/{qid}/answer", headers=as_("news-viewer"), json={"revision": q["revision"], "values": {"q1": 3, "q3": "Mehr Gäste"}})
    renamed = [*QUESTIONS[:2], {**QUESTIONS[2], "text": "Was wünschst du dir?"}]
    v2 = api.put(f"/questionnaires/{qid}", headers=as_("news-editor"), json={"revision": q["revision"], "questions": renamed}).json()
    assert v2["version"] == 2
    api.put(f"/questionnaires/{qid}/answer", headers=as_("news-editor"), json={"revision": v2["revision"], "values": {"q1": 4, "q3": "Kürzer"}})
    client.docs[store.index] = {}  # as before slice 4: answers, but no chat copies

    assert api.post("/questionnaires/feedback/rebuild", headers=as_("news-editor")).status_code == 403
    done = api.post("/questionnaires/feedback/rebuild", headers=as_("admin"))
    assert done.status_code == 200, done.text
    assert done.json() == {"questionnaires": 1, "answers": 2, "indexed": 2}
    docs = sorted((d["version"], d["question"], d["text"]) for d in client.docs[store.index].values())
    assert docs == [(1, "Was fehlt dir?", "Mehr Gäste"), (2, "Was wünschst du dir?", "Kürzer")]
    assert api.post("/questionnaires/feedback/rebuild", headers=as_("admin")).json()["indexed"] == 2  # again: replaced, not doubled
    assert len(client.docs[store.index]) == 2
