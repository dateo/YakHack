"""People decide on summary statements: accepted, corrected, rejected with a reason (#53, slice 5)."""
import pytest

from runner import statement_review
from runner.statement_review import StatementReviewError, attach, review_doc, validate
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens

SEGMENTS = [{"segment_id": f"ep-news:{i}", "start": float(i * 5), "speaker": "Anna", "text": t}
            for i, t in enumerate(["87 Prozent wollen eine E-ID vom Staat.", "Nur zwei Prozent von privaten.",
                                   "Die Unterstützung war zu knapp."])]
STATEMENTS = [{"text": "Die Mehrheit will eine staatliche E-ID.", "status": "supported", "evidence": []},
              {"text": "Das Parlament stimmte für die staatliche E-ID.", "status": "supported", "evidence": []}]


def test_rules_for_each_verdict():
    assert validate("accepted", "", [], 3) == {"verdict": "accepted", "reason": "", "segment_indices": []}
    assert validate("corrected", "Steht in 0 und 1.", [1, 0, 1], 3)["segment_indices"] == [0, 1]
    for args, message in [
        (("maybe", "", [], 3), "verdict must be"),
        (("rejected", " ", [], 3), "rejection needs a reason"),
        (("corrected", "", [0], 3), "correction needs a reason"),
        (("corrected", "r", [], 3), "names 1 to 10"),
        (("corrected", "r", [3], 3), "outside this recording"),
        (("corrected", "r", ["x"], 3), "passage numbers"),
    ]:
        with pytest.raises(StatementReviewError, match=message):
            validate(*args)


def test_reviews_attach_by_number_and_go_outdated_with_new_wording():
    corrected = review_doc("ep", 0, STATEMENTS[0]["text"], validate("corrected", "Siehe Umfrage.", [0, 1], 3), "anna", "t1")
    stale = review_doc("ep", 1, "Eine frühere Fassung.", validate("rejected", "Falsch.", [], 3), "ben", "t2")
    shown = attach(STATEMENTS, {0: corrected, 1: stale}, SEGMENTS)
    assert shown[0]["review"]["outdated"] is False
    assert [p["segment_id"] for p in shown[0]["review"]["passages"]] == ["ep-news:0", "ep-news:1"]
    assert shown[1]["review"]["outdated"] is True
    assert attach(STATEMENTS, {}, SEGMENTS)[0]["review"] is None
    again = review_doc("ep", 0, STATEMENTS[0]["text"], validate("accepted", "", [], 3), "ben", "t3", corrected)
    assert again["history"][0]["verdict"] == "corrected" and again["history"][0]["reviewer"] == "anna"


class MemoryReviews:
    def __init__(self):
        self.docs = {}

    def for_episode(self, episode_id):
        return {d["index"]: d for d in self.docs.values() if d["episode_id"] == episode_id}

    def put(self, doc):
        self.docs[(doc["episode_id"], doc["index"])] = doc


def test_api_reviews_statements_and_keeps_rejected_ones_marked(monkeypatch, api):  # noqa: F811
    reviews = MemoryReviews()
    monkeypatch.setattr(statement_review, "get_statement_reviews", lambda: reviews)
    library = api.fakes.library
    monkeypatch.setattr(library, "get_episode", lambda episode_id: {
        "episode_id": episode_id, "podcast_name": "Newsroom Daily", "segments": SEGMENTS,
        "summary_statements": [dict(s) for s in STATEMENTS]})

    path = "/episodes/ep-news/statements/1/review"
    rejection = {"verdict": "rejected", "reason": "Die Mehrheit wollte eine private Lösung."}
    assert api.put(path, headers=as_("news-viewer"), json=rejection).status_code == 403
    assert api.put(path, headers=as_("lab-editor"), json=rejection).status_code == 404  # another team's episode
    assert api.put("/episodes/ep-news/statements/9/review", headers=as_("news-editor"), json=rejection).status_code == 404
    assert api.put(path, headers=as_("news-editor"), json={"verdict": "rejected"}).status_code == 400
    saved = api.put(path, headers=as_("news-editor"), json=rejection).json()
    assert saved["verdict"] == "rejected" and saved["reviewer"] and saved["reviewed_at"]
    api.put("/episodes/ep-news/statements/0/review", headers=as_("news-editor"),
            json={"verdict": "corrected", "reason": "Die Umfrage zeigt es.", "segment_indices": [0, 1]})

    episode = api.get("/episodes/ep-news", headers=as_("news-viewer")).json()
    statements = episode["summary_statements"]
    assert len(statements) == 2  # the rejected statement stays, marked
    assert statements[1]["review"]["verdict"] == "rejected" and statements[1]["text"] == STATEMENTS[1]["text"]
    assert [p["segment_index"] for p in statements[0]["review"]["passages"]] == [0, 1]
    assert "statement.review" in [r["action"] for r in api.fakes.audit]
