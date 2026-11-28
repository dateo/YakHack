"""Sign-in: token checks, roles, the service path, and that every API route is guarded."""
import sys
import time
import types

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from runner import auth
from runner.auth import (
    SERVICE_HEADER,
    AuthConfigError,
    AuthSettings,
    Authenticator,
    TokenVerifier,
    principal_from_claims,
    require,
    signed_in,
)

ISSUER = "http://kc.test/realms/yakhack"
SERVICE_TOKEN = "s" * 40


def _keypair(kid):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return key, public


KEY, JWK = _keypair("k1")
OTHER_KEY, _ = _keypair("k1")  # same kid, different key: a forged token


class FakeIssuer:
    def __init__(self, keys=(JWK,), issuer=ISSUER):
        self.keys, self.issuer, self.calls = list(keys), issuer, []

    def __call__(self, url):
        self.calls.append(url)
        if url.endswith("/.well-known/openid-configuration"):
            return {"issuer": self.issuer, "jwks_uri": f"{ISSUER}/protocol/openid-connect/certs"}
        return {"keys": self.keys}


def token(roles=("viewer",), *, key=KEY, kid="k1", alg="RS256", **overrides):
    now = int(time.time())
    claims = {
        "iss": ISSUER, "aud": ["yakhack-api", "account"], "sub": "u-1", "iat": now, "exp": now + 300,
        "preferred_username": "ada", "name": "Ada Lovelace", "email": "ada@example.test",
        "resource_access": {"yakhack-api": {"roles": list(roles)}, "account": {"roles": ["admin"]}},
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


@pytest.fixture
def client():
    issuer = FakeIssuer()
    settings = AuthSettings(mode="oidc", issuer=ISSUER, service_token=SERVICE_TOKEN)
    auth.set_authenticator(Authenticator(settings, TokenVerifier(settings, http_get=issuer)))
    app = FastAPI()

    @app.get("/read", dependencies=[require("viewer")])
    def read():
        return {"ok": True}

    @app.post("/edit", dependencies=[require("editor")])
    def edit():
        return {"ok": True}

    @app.post("/scan", dependencies=[require("admin", service=True)])
    def scan():
        return {"ok": True}

    @app.get("/me")
    def me(p=signed_in()):
        return p.public()

    with TestClient(app) as c:
        c.issuer = issuer
        yield c
    auth.set_authenticator(None)


def bearer(t):
    return {"Authorization": f"Bearer {t}"}


# --- tokens -----------------------------------------------------------------


def test_no_token_is_401_with_a_bearer_challenge(client):
    r = client.get("/read")
    assert r.status_code == 401
    assert r.json()["detail"] == "Sign in to use YakHack."
    assert r.headers["www-authenticate"].startswith("Bearer")


def test_valid_viewer_token_reads(client):
    assert client.get("/read", headers=bearer(token())).json() == {"ok": True}


@pytest.mark.parametrize("bad", [
    token(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200),
    token(iss="http://evil.test/realms/yakhack"),
    token(aud="account"),  # issued for another client
    token(key=OTHER_KEY),  # signature does not match the published key
    token(sub=None),
    "not-a-jwt",
])
def test_invalid_tokens_are_401(client, bad):
    r = client.get("/read", headers=bearer(bad))
    assert r.status_code == 401
    assert "Sign in again" in r.json()["detail"]


def test_expired_token_says_so(client):
    r = client.get("/read", headers=bearer(token(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200)))
    assert r.json()["detail"] == "Your sign-in has expired. Sign in again."


def test_hs256_token_signed_with_the_public_key_is_rejected(client):
    # algorithm confusion: never accept a symmetric algorithm
    forged = jwt.encode({"iss": ISSUER, "aud": "yakhack-api", "sub": "x", "iat": 1, "exp": 2**31},
                        "secret", algorithm="HS256", headers={"kid": "k1"})
    assert client.get("/read", headers=bearer(forged)).status_code == 401


def test_keys_are_fetched_once_and_refetched_for_an_unknown_key_id(client):
    client.get("/read", headers=bearer(token()))
    client.get("/read", headers=bearer(token()))
    assert len(client.issuer.calls) == 2  # discovery + keys
    new_key, new_jwk = _keypair("k2")
    client.issuer.keys.append(new_jwk)
    assert client.get("/read", headers=bearer(token(key=new_key, kid="k2"))).status_code == 200
    assert len(client.issuer.calls) == 3


def test_unreachable_issuer_is_503():
    def down(url):
        raise ConnectionError("refused")

    settings = AuthSettings(mode="oidc", issuer=ISSUER)
    authn = Authenticator(settings, TokenVerifier(settings, http_get=down))
    with pytest.raises(Exception) as exc:
        authn.verifier.verify(token())
    assert getattr(exc.value, "status_code", None) == 503


def test_issuer_mismatch_in_discovery_is_a_config_error():
    settings = AuthSettings(mode="oidc", issuer=ISSUER)
    verifier = TokenVerifier(settings, http_get=FakeIssuer(issuer="http://keycloak:8080/realms/yakhack"))
    with pytest.raises(AuthConfigError, match="must match exactly"):
        verifier.verify(token())


# --- roles ------------------------------------------------------------------


def test_roles_come_from_the_api_client_only():
    p = principal_from_claims({"sub": "u", "realm_access": {"roles": ["admin"]},
                               "resource_access": {"account": {"roles": ["admin"]}, "yakhack-api": {"roles": ["viewer", "x"]}}},
                              "yakhack-api")
    assert p.roles == {"viewer"} and p.role == "viewer"


def test_higher_role_includes_lower(client):
    assert client.post("/edit", headers=bearer(token(["admin"]))).status_code == 200
    r = client.post("/edit", headers=bearer(token(["viewer"])))
    assert r.status_code == 403
    assert r.json()["detail"].startswith("This needs the editor role; you have viewer.")


def test_no_role_is_403_but_can_see_who_they_are(client):
    t = token([])
    assert "no YakHack role yet" in client.get("/read", headers=bearer(t)).json()["detail"]
    me = client.get("/me", headers=bearer(t)).json()
    assert me["name"] == "Ada Lovelace" and me["role"] is None and me["kind"] == "user"


# --- service path -----------------------------------------------------------


def test_service_token_only_where_allowed(client):
    assert client.post("/scan", headers={SERVICE_HEADER: SERVICE_TOKEN}).status_code == 200
    assert client.post("/edit", headers={SERVICE_HEADER: SERVICE_TOKEN}).status_code == 401
    assert client.post("/scan", headers={SERVICE_HEADER: "wrong" * 10}).status_code == 401


def test_service_path_disabled_without_a_token():
    settings = AuthSettings(mode="oidc", issuer=ISSUER, service_token="")
    assert not Authenticator(settings, TokenVerifier(settings, http_get=FakeIssuer())).service_allowed(
        types.SimpleNamespace(headers={SERVICE_HEADER: ""}))


# --- settings ---------------------------------------------------------------


def test_settings_from_env():
    s = AuthSettings.from_env({"AUTH_ISSUER": ISSUER + "/"})
    assert s.mode == "oidc" and s.issuer == ISSUER and s.audience == "yakhack-api" and s.web_client_id == "yakhack-web"


@pytest.mark.parametrize("env,message", [
    ({}, "AUTH_ISSUER is not set"),
    ({"AUTH_ISSUER": ISSUER, "YAKHACK_SERVICE_TOKEN": "short"}, "at least 32"),
])
def test_unusable_settings_fail(env, message):
    with pytest.raises(AuthConfigError, match=message):
        AuthSettings.from_env(env).validate()


def test_bad_mode_fails():
    with pytest.raises(AuthConfigError):
        AuthSettings.from_env({"AUTH_MODE": "maybe"})


def test_mode_off_is_local_admin():
    authn = Authenticator(AuthSettings(mode="off"))
    p = authn.principal(types.SimpleNamespace(headers={}))
    assert p.kind == "local" and p.role == "admin"


# --- every API route is guarded -----------------------------------------------

PUBLIC_ROUTES = {"/", "/health", "/auth/config", "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


def _guard(route):
    for dep in route.dependant.dependencies:
        role = getattr(dep.call, "yakhack_role", None)
        if role:
            return role
    return None


def test_every_api_route_requires_a_role(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "off")
    try:
        import magic  # noqa: F401
    except ImportError:
        monkeypatch.setitem(sys.modules, "magic", types.ModuleType("magic"))  # libmagic is not needed to list routes
    try:
        import api_server
    except Exception as exc:  # heavy optional dependencies missing in this environment
        pytest.skip(f"api_server cannot be imported here: {exc}")
    from fastapi.routing import APIRoute

    unguarded = [r.path for r in api_server.app.routes
                 if isinstance(r, APIRoute) and r.path not in PUBLIC_ROUTES and not _guard(r)]
    assert unguarded == []
    guards = {(m, r.path): _guard(r) for r in api_server.app.routes if isinstance(r, APIRoute) for m in r.methods}
    assert guards[("POST", "/chat/stream")] == "viewer"
    assert guards[("POST", "/podcasts/{podcast_name:path}/episodes")] == "editor"
    assert guards[("DELETE", "/podcasts/{podcast_name:path}")] == "admin"
    assert guards[("GET", "/config")] == "admin"
    assert guards[("GET", "/auth/me")] == "signed-in"
