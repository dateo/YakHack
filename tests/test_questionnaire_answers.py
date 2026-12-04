"""Answering questionnaires: one answer per person, version and episode; counts drive versions (#85, slice 2)."""
import pytest

from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_analysis import FakeOpenSearch, NotFound
from test_questionnaires import QUESTIONS
from runner.questionnaire_answers import QuestionnaireAnswers, check_episode, validate_values
from runner.questionnaires import Questionnaires, QuestionnaireValidationError, validate_questions


class FakeAnswerSearch(FakeOpenSearch):
    """Adds the counting aggregation and delete_by_query on questionnaire_id."""

    def search(self, index, body):
        docs = list(self.docs.get(index, {}).values())
        if "bool" in body.get("query", {}):  # answers_of: term filters, oldest first
            terms = [f["term"] for f in body["query"]["bool"]["filter"]]
            hits = [d for d in docs if all(d.get(k) == v for t in terms for k, v in t.items())]
            hits.sort(key=lambda d: d["answered_at"])
            return {"hits": {"hits": [{"_source": d} for d in hits]}}
        if "aggs" not in body:
            return super().search(index, body)
        wanted = set(body["query"]["terms"]["questionnaire_id"])
        buckets = {}
        for d in docs:
            if d["questionnaire_id"] in wanted:
                per = buckets.setdefault(d["questionnaire_id"], {})
                per[d["version"]] = per.get(d["version"], 0) + 1
        return {"aggregations": {"q": {"buckets": [
            {"key": q, "v": {"buckets": [{"key": v, "doc_count": n} for v, n in sorted(per.items())]}}
            for q, per in buckets.items()]}}}

    def delete_by_query(self, index, body, refresh=False):
        target = body["query"]["term"]["questionnaire_id"]
        gone = [k for k, d in self.docs.get(index, {}).items() if d["questionnaire_id"] == target]
        for k in gone:
            del self.docs[index][k]
        return {"deleted": len(gone)}


@pytest.fixture
def stores(monkeypatch):
    from runner import questionnaire_answers, questionnaires

    for module in (questionnaires, questionnaire_answers):
        monkeypatch.setattr(module, "_is_missing", lambda exc: isinstance(exc, NotFound))
    client = FakeAnswerSearch()
    clock = iter(f"2026-12-02T12:{m:02d}:00+00:00" for m in range(60))
    now = lambda: next(clock)  # noqa: E731
    answers = QuestionnaireAnswers(lambda: client, now=now)
    return Questionnaires(lambda: client, now=now, count_answers=answers.counts), answers


QS = validate_questions(QUESTIONS)  # q1 scale (required), q2 multiple, q3 text


def test_values_follow_the_question_kinds():
    assert validate_values(QS, {"q1": 4, "q2": ["Politik", "Datenschutz"], "q3": "  Mehr Gäste. "}) == {
        "q1": 4, "q2": ["Datenschutz", "Politik"], "q3": "Mehr Gäste."}  # options in the questionnaire's order
    assert validate_values(QS, {"q1": 1, "q2": [], "q3": " "}) == {"q1": 1}  # empty answers are left out


@pytest.mark.parametrize("raw, words", [
    ({"q2": ["Politik"]}, "needs an answer"),
    ({"q1": 6}, "from 1 to 5"),
    ({"q1": True}, "from 1 to 5"),
    ({"q1": 3, "q2": ["Sport"]}, "choose from the options"),
    ({"q1": 3, "q3": 5}, "must be text"),
    ({"q1": 3, "q9": "x"}, "No question q9"),
    ("x", "must be an object"),
])
def test_invalid_values(raw, words):
    with pytest.raises(QuestionnaireValidationError, match=words):
        validate_values(QS, raw)


def test_single_choice_and_empty_answers():
    single = validate_questions([{"question_id": "s", "text": "Ja?", "kind": "single", "options": ["ja", "nein"]}])
    assert validate_values(single, {"s": "nein"}) == {"s": "nein"}
    with pytest.raises(QuestionnaireValidationError, match="choose one"):
        validate_values(single, {"s": "vielleicht"})
    with pytest.raises(QuestionnaireValidationError, match="empty"):
        validate_values(single, {})


def test_episodes():
    assert check_episode({"episode_ids": ["e1", "e2"]}, "e2") == "e2"
    assert check_episode({"episode_ids": []}, " ") is None
    for q, ep, words in [({"episode_ids": ["e1"]}, None, "Choose the recording"),
                         ({"episode_ids": ["e1"]}, "e3", "not one this questionnaire"),
                         ({"episode_ids": []}, "e1", "whole project")]:
        with pytest.raises(QuestionnaireValidationError, match=words):
            check_episode(q, ep)


def test_one_answer_per_person_and_new_version_once_answered(stores):
    questionnaires, answers = stores
    q = questionnaires.create("Newsroom Daily", {"title": "Feedback", "questions": QUESTIONS}, "anna")
    qid = q["questionnaire_id"]
    answers.save(q, "ben", None, {"q1": 3})
    answers.save(q, "ben", None, {"q1": 5, "q3": "Kürzer"})  # replaces ben's answer
    answers.save(q, "cara", None, {"q1": 2})
    assert answers.own(q, "ben", None)["values"] == {"q1": 5, "q3": "Kürzer"}
    current = questionnaires.get(qid)
    assert current["answers"] == {"1": 2}
    assert questionnaires.list()[0]["answers"] == 2

    changed = questionnaires.update(qid, {"questions": QUESTIONS[:2]}, "anna")
    assert changed["version"] == 2 and changed["versions"][0]["version"] == 1
    assert answers.own(changed, "ben", None) is None  # version 2 is not answered yet
    answers.save(changed, "ben", None, {"q1": 4})
    assert questionnaires.get(qid)["answers"] == {"1": 2, "2": 1}

    assert answers.withdraw(changed, "ben", None) is True and answers.withdraw(changed, "ben", None) is False
    assert answers.delete_questionnaire(qid) == 2 and answers.counts([qid]) == {}


def test_api_answering(monkeypatch, stores, api):
    import api_server

    questionnaires, answers = stores
    monkeypatch.setattr(api_server, "get_questionnaires", lambda: questionnaires)
    monkeypatch.setattr(api_server, "get_questionnaire_answers", lambda: answers)
    created = api.post("/questionnaires", headers=as_("news-editor"),
                       json={"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS})
    q = created.json()
    path = f"/questionnaires/{q['questionnaire_id']}/answer"

    assert api.get(path, headers=as_("news-viewer")).json() == {"answer": None}
    assert api.put(path, headers=as_("lab-editor"), json={"revision": q["revision"], "values": {"q1": 3}}).status_code == 404
    assert api.put(path, headers=as_("news-viewer"), json={"revision": q["revision"], "values": {"q1": 9}}).status_code == 400
    assert api.put(path, headers=as_("news-viewer"), json={"revision": q["revision"] - 1, "values": {"q1": 3}}).status_code == 409
    saved = api.put(path, headers=as_("news-viewer"), json={"revision": q["revision"], "values": {"q1": 3, "q2": ["Politik"]}})
    assert saved.status_code == 200 and saved.json()["version"] == 1 and saved.json()["respondent"]
    assert api.get(path, headers=as_("news-viewer")).json()["answer"]["values"] == {"q1": 3, "q2": ["Politik"]}
    assert api.get(path, headers=as_("news-editor")).json() == {"answer": None}  # someone else's answer stays theirs
    assert api.get(f"/questionnaires/{q['questionnaire_id']}", headers=as_("news-editor")).json()["answers"] == {"1": 1}

    assert api.delete(path, headers=as_("news-viewer")).status_code == 200
    assert api.delete(path, headers=as_("news-viewer")).status_code == 404
    api.put(path, headers=as_("news-viewer"), json={"revision": q["revision"], "values": {"q1": 2}})
    removed = api.delete(f"/questionnaires/{q['questionnaire_id']}", headers=as_("news-editor"))
    assert removed.json()["deleted_answers"] == 1
    actions = [r["action"] for r in api.fakes.audit]
    assert {"questionnaire.answer", "questionnaire.withdraw"} <= set(actions)
