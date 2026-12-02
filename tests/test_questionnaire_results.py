"""Results of a questionnaire: counts for everyone once published, answers and CSV for reviewers (#85, slice 3)."""
import csv
import io

from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_questionnaire_answers import QS, stores  # noqa: F401 - the store fixture
from test_questionnaires import QUESTIONS
from runner.questionnaire_results import answers_csv, results

ANSWERS = [
    {"answer_id": "a1", "answered_at": "2026-12-02T12:00:00+00:00", "respondent": "ben", "episode_id": None,
     "values": {"q1": 4, "q2": ["Datenschutz", "Politik"], "q3": "Mehr Gäste"}},
    {"answer_id": "a2", "answered_at": "2026-12-02T12:05:00+00:00", "respondent": "cara", "episode_id": None,
     "values": {"q1": 2, "q2": ["Datenschutz"]}},
    {"answer_id": "a3", "answered_at": "2026-12-02T12:09:00+00:00", "respondent": "dan", "episode_id": None,
     "values": {"q1": 5, "q3": "=HYPERLINK(\"http://x\")"}},
]


def test_counts_per_question_name_nobody():
    out = results(QS, ANSWERS)
    scale, choice, text = out["questions"]
    assert out["answers"] == 3
    assert (scale["answered"], scale["mean"]) == (3, 3.67)
    assert [s["count"] for s in scale["scale"]] == [0, 1, 0, 1, 1] and scale["low_label"] == "gar nicht"
    assert choice["options"] == [{"option": "Datenschutz", "count": 2}, {"option": "Sicherheit", "count": 0},
                                 {"option": "Politik", "count": 1}]
    assert text["texts"] == ["Mehr Gäste", "=HYPERLINK(\"http://x\")"] and "ben" not in str(out)
    assert results(QS, [])["questions"][0]["mean"] is None


def test_csv_has_a_column_per_question_and_defuses_formulas():
    text = answers_csv({"title": "Feedback"}, 1, QS, ANSWERS, delimiter=";")
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text[1:]), delimiter=";"))
    assert rows[0][:7] == ["questionnaire", "version", "answer_id", "answered_at", "respondent", "episode_id", "episode"]
    assert rows[0][7] == "1. Wie gefällt dir die Folge?"
    assert rows[1][4:] == ["ben", "", "", "4", "Datenschutz; Politik", "Mehr Gäste"]
    assert rows[3][-1] == "'=HYPERLINK(\"http://x\")"  # a spreadsheet shows it as text, never runs it


def test_api_results_answers_and_export(monkeypatch, stores, api):  # noqa: F811
    import api_server

    questionnaires, answers = stores
    monkeypatch.setattr(api_server, "get_questionnaires", lambda: questionnaires)
    monkeypatch.setattr(api_server, "get_questionnaire_answers", lambda: answers)
    q = api.post("/questionnaires", headers=as_("news-editor"),
                 json={"podcast_name": "Newsroom Daily", "title": "Feedback", "questions": QUESTIONS}).json()
    qid = q["questionnaire_id"]
    for who, value in (("news-viewer", 4), ("news-editor", 2)):
        assert api.put(f"/questionnaires/{qid}/answer", headers=as_(who),
                       json={"revision": q["revision"], "values": {"q1": value, "q3": f"von {who}"}}).status_code == 200

    base = f"/questionnaires/{qid}"
    hidden = api.get(f"{base}/results", headers=as_("news-viewer"))
    assert hidden.status_code == 403 and "not published" in hidden.json()["detail"]
    seen = api.get(f"{base}/results", headers=as_("news-reviewer")).json()
    assert (seen["version"], seen["versions"], seen["answers"]) == (1, [1], 2) and seen["questions"][0]["mean"] == 3.0
    assert api.get(f"{base}/results?version=7", headers=as_("news-reviewer")).status_code == 404
    assert api.get(f"{base}/results", headers=as_("lab-editor")).status_code == 404

    assert api.get(f"{base}/answers", headers=as_("news-viewer")).status_code == 403
    listed = api.get(f"{base}/answers", headers=as_("news-reviewer")).json()["answers"]
    assert len(listed) == 2 and {a["respondent"] for a in listed} and listed[0]["values"]["q1"] == 4
    exported = api.get(f"{base}/answers.csv?delimiter=semicolon", headers=as_("news-reviewer"))
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
    assert f"questionnaire-{qid}-v1.csv" in exported.headers["content-disposition"]
    assert len(list(csv.reader(io.StringIO(exported.text.lstrip("\ufeff")), delimiter=";"))) == 3
    assert api.get(f"{base}/answers.csv?delimiter=tab", headers=as_("news-reviewer")).status_code == 400
    assert api.get(f"{base}/answers.csv", headers=as_("news-viewer")).status_code == 403

    current = api.get(base, headers=as_("news-editor")).json()
    published = api.put(base, headers=as_("news-editor"), json={"revision": current["revision"], "results_published": True})
    assert published.json()["results_published"] is True
    assert "Published the results" in published.json()["history"][-1]["summary"]
    assert api.put(base, headers=as_("news-viewer"), json={"results_published": False}).status_code == 403
    shown = api.get(f"{base}/results", headers=as_("news-viewer")).json()
    assert shown["answers"] == 2 and "respondent" not in str(shown)
