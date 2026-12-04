"""Access log: what is recorded, who did it, and the admin query."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from runner import auth
from runner.audit import AuditLog, AuditMiddleware, describe
from runner.auth import AuthSettings, Authenticator, require


class FakeVerifier:
    TOKENS = {
        "editor": {"sub": "u-ed", "preferred_username": "editor", "name": "Eddie Editor",
                   "resource_access": {"yakhack-api": {"roles": ["editor"]}}},
        "viewer": {"sub": "u-vi", "preferred_username": "viewer", "name": "Vera Viewer",
                   "resource_access": {"yakhack-api": {"roles": ["viewer"]}}},
    }

    def verify(self, token):
        import jwt

        if token not in self.TOKENS:
            raise jwt.InvalidTokenError("unknown")
        return self.TOKENS[token]


@pytest.fixture
def setup():
    settings = AuthSettings(mode="oidc", issuer="http://kc.test/realms/yakhack")
    auth.set_authenticator(Authenticator(settings, FakeVerifier()))
    records = []
    app = FastAPI()
    app.add_middleware(AuditMiddleware, sink=records.append, background=False)

    @app.get("/podcasts", dependencies=[require("viewer")])
    def podcasts():
        return []

    @app.delete("/episodes/{episode_id}", dependencies=[require("editor")])
    def delete(episode_id: str):
        return {"ok": True}

    @app.post("/chat", dependencies=[require("viewer")])
    def chat():
        return {"answer": ""}

    @app.post("/podcasts/{podcast_name:path}/episodes", dependencies=[require("editor")])
    def upload(podcast_name: str):
        raise RuntimeError("storage down")

    yield TestClient(app, raise_server_exceptions=False), records
    auth.set_authenticator(None)


def bearer(t):
    return {"Authorization": f"Bearer {t}"}


def test_a_change_is_recorded_with_person_target_and_outcome(setup):
    client, records = setup
    client.delete("/episodes/ep-1", headers=bearer("editor"))
    (r,) = records
    assert r["action"] == "episode.delete" and r["summary"] == "Deleted a recording"
    assert r["outcome"] == "allowed" and r["status"] == 200
    assert r["actor"]["username"] == "editor" and r["actor"]["role"] == "editor"
    assert r["target"] == {"episode_id": "ep-1"} and r["route"] == "/episodes/{episode_id}"


def test_refusals_are_recorded(setup):
    client, records = setup
    client.delete("/episodes/ep-1", headers=bearer("viewer"))
    client.delete("/episodes/ep-1")
    client.get("/podcasts", headers=bearer("forged"))
    assert [(r["outcome"], r["status"], r["actor"]["name"]) for r in records] == [
        ("denied", 403, "Vera Viewer"), ("denied", 401, "Not signed in"), ("denied", 401, "Not signed in"),
    ]


def test_successful_reads_are_not_recorded_but_questions_are(setup):
    client, records = setup
    client.get("/podcasts", headers=bearer("viewer"))
    assert records == []
    client.post("/chat", headers=bearer("viewer"), json={"question": "secret?"})
    (r,) = records
    assert r["action"] == "chat.ask" and "secret" not in str(r)


def test_a_failed_change_is_recorded_as_failed(setup):
    client, records = setup
    client.post("/podcasts/News/episodes", headers=bearer("editor"))
    (r,) = records
    assert r["outcome"] == "failed" and r["status"] == 500 and r["target"] == {"podcast": "News"}


def test_a_broken_sink_never_breaks_the_request():
    def unreachable():
        raise ConnectionError("index down")

    app = FastAPI()
    app.add_middleware(AuditMiddleware, sink=AuditLog(client_factory=unreachable).write, background=False)

    @app.post("/podcasts")
    def create():
        return {"ok": True}

    assert TestClient(app).post("/podcasts").json() == {"ok": True}


def test_describe_unknown_and_processing_routes():
    assert describe("POST", "/scan/force")[0] == "processing.start"
    assert describe("PATCH", "/speakers/{speaker_id}")[0] == "speakers.change"
    assert describe("POST", "/whatever") == ("post /whatever", "POST /whatever")


def test_query_filters_and_paging():
    body = AuditLog.build_query(person="editor", outcome="denied", before="2026-11-29T10:00:00+00:00", size=20)
    filters = body["query"]["bool"]["filter"]
    assert {"term": {"outcome": "denied"}} in filters
    assert {"range": {"timestamp": {"lt": "2026-11-29T10:00:00+00:00"}}} in filters
    assert body["sort"] == [{"timestamp": {"order": "desc"}}] and body["size"] == 20
    assert AuditLog.build_query()["query"] == {"match_all": {}}


def test_search_pages_and_tolerates_a_missing_index():
    class Client:
        def __init__(self, hits=None, missing=False):
            self.hits, self.missing = hits or [], missing

        def search(self, index, body):
            if self.missing:
                raise RuntimeError("index_not_found_exception")
            return {"hits": {"hits": [{"_source": h} for h in self.hits[: body["size"]]]}}

    hits = [{"timestamp": f"2026-11-29T10:0{i}:00"} for i in range(3)]
    assert AuditLog(lambda: Client(hits)).search(size=2)["next_before"] == "2026-11-29T10:01:00"
    assert AuditLog(lambda: Client(hits)).search(size=5)["next_before"] is None
    assert AuditLog(lambda: Client(missing=True)).search() == {"events": [], "next_before": None}
