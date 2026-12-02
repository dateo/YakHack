"""Team access: who sees which podcast, and that nothing leaks through the API."""
import sys
import types

import pytest

from runner import auth
from runner.access import (
    Access,
    TeamPermissionError,
    TeamValidationError,
    is_visible,
    teams_for_new_podcast,
    teams_from_groups,
    validate_teams,
    visible_podcasts,
)
from runner.auth import AuthSettings, Authenticator, Principal

DOCS = [
    {"podcast_name": "Newsroom Daily", "groups": ["newsroom"]},
    {"podcast_name": "Lab Notes", "groups": ["research"]},
    {"podcast_name": "Shared", "groups": ["newsroom", "research"]},
    {"podcast_name": "Legacy"},  # created before teams existed
]


def person(role="viewer", teams=(), kind="user"):
    return Principal(kind=kind, subject="u", name="U", roles=frozenset([role]) if role else frozenset(),
                     groups=frozenset(teams))


# --- rules ------------------------------------------------------------------


def test_teams_come_from_groups_below_the_prefix_only():
    groups = ["/teams/newsroom", "/teams/research/", "/yakhack-editors", "/teams/", "teams/x", "/teams/a/b"]
    assert teams_from_groups(groups, "/teams/") == {"newsroom", "research"}
    assert teams_from_groups(None, "/teams/") == frozenset()


def test_members_see_their_teams_podcasts_and_no_legacy_ones():
    visible = visible_podcasts(Access.for_principal(person(teams=["newsroom"])), DOCS)
    assert visible == {"Newsroom Daily", "Shared"}
    assert visible_podcasts(Access.for_principal(person(teams=[])), DOCS) == set()


@pytest.mark.parametrize("principal", [person("admin"), person(None, kind="service"), auth.LOCAL_ADMIN])
def test_admins_and_services_see_everything(principal):
    assert visible_podcasts(Access.for_principal(principal), DOCS) is None


def test_visibility_ignores_case_and_rejects_empty_names():
    assert is_visible("newsroom daily", {"Newsroom Daily"})
    assert not is_visible("", {"Newsroom Daily"})
    assert not is_visible("Lab Notes", {"Newsroom Daily"})
    assert is_visible("anything", None)


def test_new_podcast_teams():
    editor = Access.for_principal(person("editor", ["newsroom", "research"]))
    assert teams_for_new_podcast(editor, ["research", " newsroom ", "research"]) == ["newsroom", "research"]
    with pytest.raises(TeamValidationError, match="at least one"):
        teams_for_new_podcast(editor, [])
    with pytest.raises(TeamPermissionError, match="not in sales"):
        teams_for_new_podcast(editor, ["sales"])
    with pytest.raises(TeamPermissionError, match="not in a team yet"):
        teams_for_new_podcast(Access.for_principal(person("editor")), ["newsroom"])
    admin = Access.for_principal(person("admin"))
    assert teams_for_new_podcast(admin, ["sales"]) == ["sales"]
    assert teams_for_new_podcast(admin, []) == []


@pytest.mark.parametrize("bad", ["../x", "a" * 64, "/teams/x", "-x"])
def test_invalid_team_names(bad):
    with pytest.raises(TeamValidationError):
        validate_teams([bad])


# --- through the API ----------------------------------------------------------


class FakeVerifier:
    def __init__(self, tokens):
        self.tokens = tokens

    def verify(self, token):
        import jwt

        if token not in self.tokens:
            raise jwt.InvalidTokenError("unknown")
        return self.tokens[token]


def _claims(role, teams):
    return {"sub": role, "preferred_username": role, "resource_access": {"yakhack-api": {"roles": [role]}},
            "groups": [f"/teams/{t}" for t in teams]}


TOKENS = {
    "news-viewer": _claims("viewer", ["newsroom"]),
    "news-reviewer": _claims("reviewer", ["newsroom"]),
    "news-editor": _claims("editor", ["newsroom"]),
    "lab-editor": _claims("editor", ["research"]),
    "admin": _claims("admin", []),
}

EPISODES = {"ep-news": "Newsroom Daily", "ep-lab": "Lab Notes", "ep-legacy": "Legacy"}


class FakeAdmin:
    def __init__(self):
        self.created, self.teams_set, self.deleted, self.engines_set = [], [], [], []

    def podcast_definitions(self):
        return DOCS

    def episode_podcast(self, episode_id):
        from runner.podcast_admin import PodcastNotFoundError

        if episode_id not in EPISODES:
            raise PodcastNotFoundError(f"No episode with id {episode_id}.")
        return EPISODES[episode_id]

    def find_episode_source(self, episode_id):
        return {"episode_id": episode_id, "source_file": f"{EPISODES[episode_id]}/a.mp3",
                "podcast_name": EPISODES[episode_id], "display_name": None}

    def delete_episode(self, episode_id, delete_audio=False):
        self.deleted.append(episode_id)
        return {"episode_id": episode_id, "deleted_documents": 1, "audio_deleted": False}

    def create_podcast(self, name, language, description, speakers, teams, asr_engine="auto", separate_speakers=True):
        self.created.append((name, teams))
        return {"podcast_name": name, "teams": teams}

    def update_podcast_settings(self, name, settings):
        self.settings_set = getattr(self, "settings_set", []) + [(name, settings)]
        return {"podcast_name": name, **settings}

    def set_podcast_asr_engine(self, name, engine):
        from runner.podcast_admin import validate_asr_engine

        self.engines_set.append((name, validate_asr_engine(engine)))
        return {"podcast_name": name, "asr_engine": engine}

    def set_podcast_teams(self, name, teams):
        self.teams_set.append((name, teams))
        return {"podcast_name": name, "teams": teams}


class FakeLibrary:
    def list_podcasts(self):
        return {"podcasts": [{"podcast_name": d["podcast_name"]} for d in DOCS] + [{"podcast_name": "Orphan"}]}

    def list_episodes(self, name):
        return {"podcast_name": name, "episodes": []}

    def get_episode(self, episode_id):
        return {"episode_id": episode_id, "podcast_name": EPISODES[episode_id], "segments": []}


class FakeChat:
    def __init__(self):
        self.calls = []

    async def ask(self, question, scope, **kwargs):
        self.calls.append(kwargs)
        return {"answer": "", "context": []}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "off")
    try:
        import magic  # noqa: F401
    except ImportError:
        monkeypatch.setitem(sys.modules, "magic", types.ModuleType("magic"))
    try:
        import api_server
    except Exception as exc:
        pytest.skip(f"api_server cannot be imported here: {exc}")
    from fastapi.testclient import TestClient

    settings = AuthSettings(mode="oidc", issuer="http://kc.test/realms/yakhack")
    auth.set_authenticator(Authenticator(settings, FakeVerifier(TOKENS)))
    from runner import audit

    audit_records = []
    monkeypatch.setattr(audit, "_audit_log", types.SimpleNamespace(write=audit_records.append))
    fakes = types.SimpleNamespace(audit=audit_records, admin=FakeAdmin(), library=FakeLibrary(), chat=FakeChat())
    monkeypatch.setattr(api_server, "get_podcast_admin", lambda: fakes.admin)
    monkeypatch.setattr(api_server, "get_library_service", lambda: fakes.library)
    monkeypatch.setattr(api_server, "get_chat_service", lambda: fakes.chat)
    client = TestClient(api_server.app)  # no lifespan: nothing external starts
    client.fakes = fakes
    yield client
    auth.set_authenticator(None)


def as_(token):
    return {"Authorization": f"Bearer {token}"}


def test_podcast_list_is_limited_to_the_persons_teams(api):
    names = [p["podcast_name"] for p in api.get("/podcasts", headers=as_("news-viewer")).json()["podcasts"]]
    assert names == ["Newsroom Daily", "Shared"]
    everything = [p["podcast_name"] for p in api.get("/podcasts", headers=as_("admin")).json()["podcasts"]]
    assert "Legacy" in everything and "Orphan" in everything


@pytest.mark.parametrize("path", [
    "/podcasts/Lab%20Notes/episodes", "/podcasts/Legacy/episodes", "/podcasts/Nope/episodes",
    "/episodes/ep-lab", "/episodes/ep-legacy",
])
def test_other_teams_content_answers_like_unknown_content(api, path):
    r = api.get(path, headers=as_("news-viewer"))
    assert r.status_code == 404


def test_own_content_is_readable(api):
    assert api.get("/podcasts/Newsroom%20Daily/episodes", headers=as_("news-viewer")).status_code == 200
    assert api.get("/episodes/ep-news", headers=as_("news-viewer")).json()["podcast_name"] == "Newsroom Daily"


def test_chat_searches_only_visible_podcasts(api):
    api.post("/chat", headers=as_("news-viewer"), json={"question": "q", "scope": "global"})
    api.post("/chat", headers=as_("admin"), json={"question": "q", "scope": "global"})
    assert api.fakes.chat.calls[0]["podcast_names"] == {"Newsroom Daily", "Shared"}
    assert api.fakes.chat.calls[1]["podcast_names"] is None


def test_editors_cannot_change_other_teams_episodes(api):
    assert api.delete("/episodes/ep-lab", headers=as_("news-editor")).status_code == 404
    assert api.post("/episodes/ep-lab/reprocess", headers=as_("news-editor")).status_code == 404
    assert api.delete("/episodes/ep-news", headers=as_("news-editor")).status_code == 200
    assert api.fakes.admin.deleted == ["ep-news"]


def test_upload_to_another_teams_podcast_is_404(api):
    r = api.post("/podcasts/Lab%20Notes/episodes", headers=as_("news-editor"),
                 files={"file": ("a.mp3", b"x", "audio/mpeg")})
    assert r.status_code == 404


def test_creating_a_podcast_needs_own_teams(api):
    body = {"podcast_name": "New", "teams": ["research"]}
    assert api.post("/podcasts", headers=as_("news-editor"), json=body).status_code == 403
    assert api.post("/podcasts", headers=as_("news-editor"), json={"podcast_name": "New"}).status_code == 400
    assert api.post("/podcasts", headers=as_("lab-editor"), json=body).status_code == 201
    assert api.fakes.admin.created == [("New", ["research"])]


def test_only_admins_change_teams(api):
    body = {"teams": ["newsroom"]}
    assert api.put("/podcasts/Legacy/teams", headers=as_("news-editor"), json=body).status_code == 403
    assert api.put("/podcasts/Legacy/teams", headers=as_("admin"), json=body).json() == {"podcast_name": "Legacy", "teams": ["newsroom"]}


def test_me_lists_teams(api):
    assert api.get("/auth/me", headers=as_("news-editor")).json()["teams"] == ["newsroom"]


def test_auth_config_carries_the_login_page_identity_and_notice(api, monkeypatch):
    monkeypatch.setenv("YAKHACK_INSTANCE_NAME", "YakHack · Newsroom")
    monkeypatch.setenv("YAKHACK_LOGIN_NOTICE_TITLE", "Authorized use only")
    monkeypatch.setenv("YAKHACK_LOGIN_NOTICE", "one\ntwo\nthree\nfour")
    body = api.get("/auth/config").json()
    assert body["mode"] == "oidc" and body["client_id"] == "yakhack-web"
    assert body["instance"]["name"] == "YakHack · Newsroom" and body["instance"]["version"]
    assert body["provider"] == "Keycloak"
    assert body["notice"] == {"title": "Authorized use only", "text": "one\ntwo\nthree"}
    monkeypatch.delenv("YAKHACK_LOGIN_NOTICE_TITLE")
    monkeypatch.delenv("YAKHACK_LOGIN_NOTICE")
    assert api.get("/auth/config").json()["notice"] is None


def test_reprocess_keeps_the_episode_id_and_its_date(api, monkeypatch):
    import api_server

    queued = []

    class FakeQueue:
        def pending_for(self, **kwargs):
            return False

        def enqueue(self, kind, podcast, path, display, options):
            queued.append(options)
            return types.SimpleNamespace(kind=kind)

        def start(self):
            pass

        def job_dict(self, job):
            return {"kind": job.kind}

    source = {"episode_id": "ep-news", "source_file": "Newsroom Daily/a.mp3", "podcast_name": "Newsroom Daily",
              "display_name": None, "published_date": "2025-03-02"}
    monkeypatch.setattr(api.fakes.admin, "find_episode_source", lambda episode_id: source, raising=False)
    monkeypatch.setattr(api_server, "job_queue", FakeQueue())
    assert api.post("/episodes/ep-news/reprocess", headers=as_("news-editor")).status_code == 202
    assert queued == [{"episode_id": "ep-news", "published_date": "2025-03-02", "name_speakers": True}]


def test_the_api_records_changes_and_refusals(api):
    api.delete("/episodes/ep-news", headers=as_("news-editor"))
    api.delete("/episodes/ep-news", headers=as_("news-viewer"))
    api.get("/podcasts", headers=as_("news-viewer"))
    import time

    for _ in range(50):  # records are written in a worker thread
        if len(api.fakes.audit) >= 2:
            break
        time.sleep(0.02)
    assert [(r["action"], r["outcome"], r["actor"]["username"]) for r in api.fakes.audit] == [
        ("episode.delete", "allowed", "editor"), ("episode.delete", "denied", "viewer"),
    ]


def test_only_admins_read_the_access_log(api):
    assert api.get("/audit", headers=as_("news-editor")).status_code == 403


def test_editors_choose_the_asr_engine_of_their_teams_podcasts_only(api):
    url = "/podcasts/{}/asr-engine"
    assert api.put(url.format("Lab%20Notes"), headers=as_("news-editor"), json={"asr_engine": "whisper"}).status_code == 404
    assert api.put(url.format("Newsroom%20Daily"), headers=as_("news-viewer"), json={"asr_engine": "whisper"}).status_code == 403
    assert api.put(url.format("Newsroom%20Daily"), headers=as_("news-editor"), json={"asr_engine": "kaldi"}).status_code == 400
    r = api.put(url.format("Newsroom%20Daily"), headers=as_("news-editor"), json={"asr_engine": "parakeet"})
    assert r.status_code == 200
    assert api.fakes.admin.engines_set == [("Newsroom Daily", "parakeet")]


def test_podcast_settings_send_only_the_fields_given(api):
    url = "/podcasts/Newsroom%20Daily"
    assert api.patch("/podcasts/Lab%20Notes", headers=as_("news-editor"), json={"separate_speakers": False}).status_code == 404
    assert api.patch(url, headers=as_("news-viewer"), json={"separate_speakers": False}).status_code == 403
    assert api.patch(url, headers=as_("news-editor"), json={"separate_speakers": False}).status_code == 200
    assert api.fakes.admin.settings_set == [("Newsroom Daily", {"separate_speakers": False})]
