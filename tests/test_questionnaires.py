"""Questionnaires per podcast: questions, versions once answered, teams and roles (#85, slice 1)."""
import pytest

from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_analysis import FakeOpenSearch, NotFound
from runner.questionnaires import (
    QuestionnaireConflictError,
    QuestionnaireNotFoundError,
    Questionnaires,
    QuestionnaireValidationError,
    validate_questions,
)

QUESTIONS = [
    {"question_id": "q1", "text": "Wie gefällt dir die Folge?", "kind": "scale", "low_label": "gar nicht",
     "high_label": "sehr", "required": True},
    {"question_id": "q2", "text": "Welche Themen willst du hören?", "kind": "multiple",
     "options": ["Datenschutz", "Sicherheit", "Politik"]},
    {"question_id": "q3", "text": "Was fehlt dir?", "kind": "text"},
]


@pytest.fixture
def store(monkeypatch):
    from runner import questionnaires

    monkeypatch.setattr(questionnaires, "_is_missing", lambda exc: isinstance(exc, NotFound))
    client = FakeOpenSearch()
    clock = iter(f"2026-12-02T11:{m:02d}:00+00:00" for m in range(60))
    return Questionnaires(lambda: client, now=lambda: next(clock))


def test_questions_are_checked_and_round_trip():
    questions = validate_questions(QUESTIONS)
    assert questions[0] == {"question_id": "q1", "text": "Wie gefällt dir die Folge?", "kind": "scale",
                            "required": True, "low_label": "gar nicht", "high_label": "sehr"}
    assert questions[1]["options"] == ["Datenschutz", "Sicherheit", "Politik"]
    assert validate_questions(questions) == questions  # what the API returns can be sent back unchanged
    assert validate_questions([{"text": "Neu?", "kind": "text"}])[0]["question_id"].startswith("q")


@pytest.mark.parametrize("bad, words", [
    ([{"text": "x", "kind": "essay"}], "kind must be one of"),
    ([{"text": " ", "kind": "text"}], "the question is missing"),
    ([{"text": "x", "kind": "single", "options": ["ja"]}], "2 to 20 options"),
    ([{"text": "x", "kind": "single", "options": ["Ja", "ja"]}], "two options are the same"),
    ([{"question_id": "a", "text": "x", "kind": "text"}, {"question_id": "a", "text": "y", "kind": "text"}],
     "same question_id"),
    ("nope", "must be a list"),
])
def test_invalid_questions(bad, words):
    with pytest.raises(QuestionnaireValidationError, match=words):
        validate_questions(bad)


def test_questions_stay_editable_until_answered_then_version(store):
    doc = store.create("Newsroom Daily", {"title": "Feedback", "questions": QUESTIONS}, "anna")
    qid = doc["questionnaire_id"]
    edited = store.update(qid, {"questions": QUESTIONS[:2]}, "anna", revision=doc["revision"])
    assert (edited["version"], edited["versions"]) == (1, [])  # nobody answered yet: changed in place

    with pytest.raises(QuestionnaireConflictError):
        store.update(qid, {"title": "Alt"}, "ben", revision=doc["revision"])

    # slice 2 counts answers per version; simulate three answers to version 1
    answered = store.get(qid)
    answered["answers"] = {"1": 3}
    store._save(answered)
    changed = store.update(qid, {"questions": QUESTIONS}, "ben")
    assert changed["version"] == 2 and [q["question_id"] for q in changed["versions"][0]["questions"]] == ["q1", "q2"]
    assert store.version(qid, 1)[1]["kind"] == "multiple" and len(store.version(qid, 2)) == 3
    assert "version 1 has answers and is kept" in changed["history"][-1]["summary"]
    same = store.update(qid, {"questions": changed["questions"], "title": "Feedback"}, "ben")
    assert same["revision"] == changed["revision"]  # nothing changed, nothing recorded


def test_teams_see_only_their_podcasts(store):
    news = store.create("Newsroom Daily", {"title": "A"}, "anna")
    store.create("Lab Notes", {"title": "B"}, "lea")
    assert [q["title"] for q in store.list(None, {"Newsroom Daily"})] == ["A"]
    assert [q["title"] for q in store.list("Lab Notes", None)] == ["B"]
    with pytest.raises(QuestionnaireNotFoundError):
        store.get(news["questionnaire_id"], {"Lab Notes"})
    store.delete(news["questionnaire_id"], {"Newsroom Daily"})
    assert [q["title"] for q in store.list()] == ["B"]


def test_api_follows_teams_and_roles(monkeypatch, store, api):
    import api_server

    monkeypatch.setattr(api_server, "get_questionnaires", lambda: store)
    import types

    monkeypatch.setattr(api_server, "get_questionnaire_answers",
                        lambda: types.SimpleNamespace(delete_questionnaire=lambda qid: 0))
    body = {"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS, "episode_ids": ["ep-news"]}
    assert api.post("/questionnaires", headers=as_("news-viewer"), json=body).status_code == 403
    assert api.post("/questionnaires", headers=as_("lab-editor"), json=body).status_code == 404
    wrong_episode = api.post("/questionnaires", headers=as_("news-editor"), json={**body, "episode_ids": ["ep-lab"]})
    assert wrong_episode.status_code == 400 and "not a recording of" in wrong_episode.json()["detail"]
    assert api.post("/questionnaires", headers=as_("news-editor"), json={**body, "questions": [{"kind": "x"}]}).status_code == 400
    created = api.post("/questionnaires", headers=as_("news-editor"), json=body)
    assert created.status_code == 201
    qid = created.json()["questionnaire_id"]

    listed = api.get("/questionnaires?podcast=Newsroom Daily", headers=as_("news-viewer")).json()["questionnaires"]
    assert [(q["questionnaire_id"], q["questions"]) for q in listed] == [(qid, 3)]
    assert api.get("/questionnaires?podcast=Newsroom Daily", headers=as_("lab-editor")).status_code == 404
    assert api.get("/questionnaires", headers=as_("lab-editor")).json()["questionnaires"] == []
    assert api.get(f"/questionnaires/{qid}", headers=as_("lab-editor")).status_code == 404

    path = f"/questionnaires/{qid}"
    assert api.put(path, headers=as_("news-viewer"), json={"title": "x"}).status_code == 403
    assert api.put(path, headers=as_("news-editor"), json={"podcast_name": "Lab Notes"}).status_code == 400
    assert api.put(path, headers=as_("news-editor"), json={"revision": 0, "title": "x"}).status_code == 409
    renamed = api.put(path, headers=as_("news-editor"), json={"revision": created.json()["revision"], "title": "Hörerumfrage"})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Hörerumfrage"
    assert api.delete(path, headers=as_("lab-editor")).status_code == 404
    assert api.delete(path, headers=as_("news-editor")).status_code == 200
    assert api.get(path, headers=as_("news-viewer")).status_code == 404
    actions = [r["action"] for r in api.fakes.audit]
    assert {"questionnaire.create", "questionnaire.update", "questionnaire.delete"} <= set(actions)
