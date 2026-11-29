"""
Sign-in and roles for the YakHack API.

Two trust paths, never mixed (docs/technical/authentication.md):

* People sign in with Keycloak (OpenID Connect). The web app sends the access
  token as ``Authorization: Bearer <token>``; the API checks its signature
  against the issuer's published keys, the issuer, the audience and the expiry,
  and reads the person's YakHack role from the token.
* Services (the Runner, scheduled scans) send ``X-YakHack-Service-Token``. It
  is accepted only on the endpoints that declare ``service=True`` and never
  carries a person's identity.

Roles are client roles of the API client (``AUTH_AUDIENCE``, default
``yakhack-api``), from least to most:

    viewer    read podcasts and transcripts, ask questions
    reviewer  viewer today; comments and exports arrive with documents (v1.1)
    editor    create podcasts, upload, re-run and delete episodes, see processing
    admin     delete podcasts, scans, configuration and debugging

A higher role includes every lower one. Assign roles to Keycloak groups and
put people in groups.

Settings (environment):

    AUTH_MODE            oidc (default) or off. "off" treats every request as
                         a local admin: only for a laptop without Keycloak.
    AUTH_ISSUER          the realm URL, e.g. http://localhost:8180/realms/yakhack
    AUTH_AUDIENCE        the API client id the token must be issued for (yakhack-api)
    AUTH_WEB_CLIENT_ID   the public client the web app signs in with (yakhack-web)
    AUTH_TEAM_GROUP_PREFIX  Keycloak groups below this path are teams (/teams/);
                         see runner/access.py
    YAKHACK_SERVICE_TOKEN  shared secret for service calls; unset disables them
"""

from __future__ import annotations

import hmac
import logging
import os
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Iterable, Optional

import httpx
import jwt
from fastapi import Depends, HTTPException, Request

logger = logging.getLogger(__name__)

ROLES = ("viewer", "reviewer", "editor", "admin")
SERVICE_HEADER = "X-YakHack-Service-Token"
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"]


class AuthConfigError(RuntimeError):
    """The API cannot check sign-ins with the settings it was given."""


@dataclass(frozen=True)
class AuthSettings:
    mode: str = "oidc"
    issuer: str = ""
    audience: str = "yakhack-api"
    web_client_id: str = "yakhack-web"
    team_group_prefix: str = "/teams/"
    service_token: str = ""
    leeway_seconds: int = 30

    @property
    def enabled(self) -> bool:
        return self.mode != "off"

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "AuthSettings":
        env = os.environ if env is None else env
        mode = (env.get("AUTH_MODE") or "oidc").strip().lower()
        if mode not in ("oidc", "off"):
            raise AuthConfigError(f'AUTH_MODE must be "oidc" or "off", not "{mode}".')
        return cls(
            mode=mode,
            issuer=(env.get("AUTH_ISSUER") or "").strip().rstrip("/"),
            audience=(env.get("AUTH_AUDIENCE") or "yakhack-api").strip(),
            web_client_id=(env.get("AUTH_WEB_CLIENT_ID") or "yakhack-web").strip(),
            team_group_prefix=(env.get("AUTH_TEAM_GROUP_PREFIX") or "/teams/").strip(),
            service_token=(env.get("YAKHACK_SERVICE_TOKEN") or "").strip(),
        )

    def validate(self) -> None:
        if self.enabled and not self.issuer:
            raise AuthConfigError(
                "AUTH_ISSUER is not set. For the local stack, load the settings again "
                "(set -a; . docker/local.env; set +a) and start Keycloak (docker compose -f "
                "docker/docker-compose.local.yml up -d). Elsewhere, point it at the Keycloak realm, "
                "or set AUTH_MODE=off on a laptop without Keycloak."
            )
        if self.service_token and len(self.service_token) < 32:
            raise AuthConfigError("YAKHACK_SERVICE_TOKEN must be at least 32 characters long.")


@dataclass(frozen=True)
class Principal:
    """Who is calling: a signed-in person, a service, or the local admin when AUTH_MODE=off."""

    kind: str  # "user" | "service" | "local"
    subject: str
    name: str
    username: str = ""
    email: str = ""
    roles: FrozenSet[str] = field(default_factory=frozenset)
    groups: FrozenSet[str] = field(default_factory=frozenset)  # team names, see runner/access.py

    @property
    def role(self) -> Optional[str]:
        """The highest YakHack role, or None."""
        for r in reversed(ROLES):
            if r in self.roles:
                return r
        return None

    def has(self, role: str) -> bool:
        top = self.role
        return top is not None and ROLES.index(top) >= ROLES.index(role)

    def public(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "subject": self.subject,
            "name": self.name,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "roles": [r for r in ROLES if r in self.roles],
            "teams": sorted(self.groups),
        }


LOCAL_ADMIN = Principal(kind="local", subject="local", name="Local admin", username="local", roles=frozenset(ROLES))
SERVICE = Principal(kind="service", subject="service", name="Service", roles=frozenset())


def roles_from_claims(claims: Dict[str, Any], audience: str) -> FrozenSet[str]:
    """YakHack roles: client roles of the API client (resource_access.<audience>.roles)."""
    access = claims.get("resource_access")
    client = access.get(audience) if isinstance(access, dict) else None
    raw = client.get("roles") if isinstance(client, dict) else None
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(r for r in raw if r in ROLES)


def principal_from_claims(claims: Dict[str, Any], audience: str, team_group_prefix: str = "/teams/") -> Principal:
    from runner.access import teams_from_groups

    username = str(claims.get("preferred_username") or "")
    name = str(claims.get("name") or username or claims.get("email") or claims.get("sub") or "")
    return Principal(
        kind="user",
        subject=str(claims.get("sub") or ""),
        name=name,
        username=username,
        email=str(claims.get("email") or ""),
        roles=roles_from_claims(claims, audience),
        groups=teams_from_groups(claims.get("groups"), team_group_prefix),
    )


class TokenVerifier:
    """Checks access tokens against the issuer's keys (JWKS), fetched once and refreshed on unknown key ids."""

    def __init__(self, settings: AuthSettings, http_get: Optional[Callable[[str], Dict[str, Any]]] = None):
        self.settings = settings
        self._http_get = http_get or self._get_json
        self._lock = threading.Lock()
        self._jwks_uri: Optional[str] = None
        self._keys: Dict[str, Any] = {}

    @staticmethod
    def _get_json(url: str) -> Dict[str, Any]:
        response = httpx.get(url, timeout=10)
        response.raise_for_status()
        return response.json()

    def _load_keys(self) -> None:
        try:
            if not self._jwks_uri:
                discovery = self._http_get(f"{self.settings.issuer}/.well-known/openid-configuration")
                if discovery.get("issuer", "").rstrip("/") != self.settings.issuer:
                    raise AuthConfigError(
                        f"The sign-in service names itself {discovery.get('issuer')!r}, but AUTH_ISSUER is "
                        f"{self.settings.issuer!r}. They must match exactly."
                    )
                self._jwks_uri = discovery["jwks_uri"]
            jwks = self._http_get(self._jwks_uri)
        except AuthConfigError:
            raise
        except Exception as exc:
            logger.warning(f"Could not load the signing keys from {self.settings.issuer}: {exc}")
            raise HTTPException(
                status_code=503,
                detail=f"The sign-in service at {self.settings.issuer} could not be reached. Try again in a moment.",
            ) from exc
        keys = {}
        for jwk in jwks.get("keys", []):
            if jwk.get("use", "sig") != "sig" or not jwk.get("kid"):
                continue
            try:
                keys[jwk["kid"]] = jwt.PyJWK(jwk)
            except jwt.PyJWKError:
                continue  # an algorithm this server does not support
        self._keys = keys

    def _key_for(self, kid: str) -> Any:
        with self._lock:
            if kid not in self._keys:
                self._load_keys()  # first use, or the issuer rotated its keys
            key = self._keys.get(kid)
        if key is None:
            raise jwt.InvalidTokenError("unknown signing key")
        return key

    def verify(self, token: str) -> Dict[str, Any]:
        """The token's claims; raises jwt.InvalidTokenError when it is not valid for this API."""
        header = jwt.get_unverified_header(token)
        alg = header.get("alg")
        if alg not in ALGORITHMS:
            raise jwt.InvalidAlgorithmError(f"algorithm {alg!r} is not allowed")
        key = self._key_for(str(header.get("kid") or ""))
        return jwt.decode(
            token,
            key=key,
            algorithms=[alg],
            audience=self.settings.audience,
            issuer=self.settings.issuer,
            leeway=self.settings.leeway_seconds,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )


class Authenticator:
    def __init__(self, settings: AuthSettings, verifier: Optional[TokenVerifier] = None):
        self.settings = settings
        self.verifier = verifier or (TokenVerifier(settings) if settings.enabled else None)

    def service_allowed(self, request: Request) -> bool:
        sent = request.headers.get(SERVICE_HEADER)
        if not sent or not self.settings.service_token:
            return False
        return hmac.compare_digest(sent.encode(), self.settings.service_token.encode())

    def principal(self, request: Request) -> Principal:
        """The signed-in person; 401 when the request has no valid token."""
        if not self.settings.enabled:
            return LOCAL_ADMIN
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise _unauthorized("Sign in to use YakHack.")
        try:
            claims = self.verifier.verify(token.strip())
        except jwt.ExpiredSignatureError:
            raise _unauthorized("Your sign-in has expired. Sign in again.", "invalid_token")
        except jwt.InvalidTokenError as exc:
            logger.info(f"Rejected a token: {exc}")
            raise _unauthorized("Your sign-in is not valid for YakHack. Sign in again.", "invalid_token")
        return principal_from_claims(claims, self.settings.audience, self.settings.team_group_prefix)


def _unauthorized(detail: str, error: Optional[str] = None) -> HTTPException:
    challenge = 'Bearer realm="yakhack"' + (f', error="{error}"' if error else "")
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": challenge})


_authenticator: Optional[Authenticator] = None
_authenticator_lock = threading.Lock()


def get_authenticator() -> Authenticator:
    global _authenticator
    with _authenticator_lock:
        if _authenticator is None:
            settings = AuthSettings.from_env()
            settings.validate()
            _authenticator = Authenticator(settings)
        return _authenticator


def set_authenticator(authenticator: Optional[Authenticator]) -> None:
    """Replace the authenticator (tests, or a settings reload)."""
    global _authenticator
    with _authenticator_lock:
        _authenticator = authenticator


def require(role: str, *, service: bool = False):
    """
    FastAPI dependency: the caller must hold ``role`` (or a higher one).
    With ``service=True`` a valid service token is accepted instead.
    """
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")

    # Sync on purpose: FastAPI runs it in a worker thread, so fetching keys never blocks the event loop.
    def dependency(request: Request) -> Principal:
        auth = get_authenticator()
        if service and auth.service_allowed(request):
            request.state.principal = SERVICE
            return SERVICE
        principal = auth.principal(request)
        request.state.principal = principal  # for the access log (runner/audit.py)
        if not principal.has(role):
            have = f"you have {principal.role}" if principal.role else "your account has no YakHack role yet"
            raise HTTPException(
                status_code=403,
                detail=f"This needs the {role} role; {have}. Ask a YakHack admin to change your role.",
            )
        return principal

    dependency.yakhack_role = role  # read by the route coverage test
    dependency.yakhack_service = service
    return Depends(dependency)


def signed_in():
    """Any signed-in person, with or without a YakHack role (for /auth/me)."""

    def dependency(request: Request) -> Principal:
        principal = get_authenticator().principal(request)
        request.state.principal = principal
        return principal

    dependency.yakhack_role = "signed-in"
    dependency.yakhack_service = False
    return Depends(dependency)


def route_guard(dependencies: Iterable[Any]) -> Optional[str]:
    """The role a route's dependency list requires, or None (used by tests)."""
    for dep in dependencies:
        fn = getattr(dep, "dependency", None)
        if fn is not None and hasattr(fn, "yakhack_role"):
            return fn.yakhack_role
    return None


__all__ = [
    "ROLES",
    "SERVICE_HEADER",
    "AuthConfigError",
    "AuthSettings",
    "Authenticator",
    "LOCAL_ADMIN",
    "Principal",
    "TokenVerifier",
    "get_authenticator",
    "principal_from_claims",
    "require",
    "roles_from_claims",
    "route_guard",
    "set_authenticator",
    "signed_in",
]
