# Authentication

## User Authentication

User authentication is handled through Keycloak.

Keycloak is responsible for:

- User identity
- Roles
- Group membership
- Identity provider integration

## Runner Authentication

The Runner does not use Keycloak.

Runner authentication must remain independent and service-oriented:

- API key
- Service token
- No user session context

## Authorization Model

Access is group-based.

- Users inside a group have access to that group's Episodes
- Admin users can manage users, groups, permissions, and notification mappings
- Default users can create groups, upload Episodes, edit transcripts, and comment
- Read-only users can only view accessible content

## Separation Rule

Authentication systems must not be mixed.

The backend must treat user-authenticated requests and Runner-authenticated requests as separate trust paths.

## Implementation (v1.0)

### People: Keycloak

The web app signs in with OpenID Connect, authorization code flow with PKCE (`oidc-client-ts`, public client `yakhack-web`). It sends the access token as `Authorization: Bearer …` on every API call, including streams and uploads. Tokens stay in memory and session storage and are renewed with the refresh token before they expire. When the API answers 401, the app shows the sign-in screen again.

The API (`runner/auth.py`) checks each token:
- the signature, against the realm's published keys (JWKS), which it fetches once and fetches again when a token names an unknown key;
- the issuer (`AUTH_ISSUER`), the audience (`AUTH_AUDIENCE`, default `yakhack-api`) and the expiry;
- asymmetric algorithms only.

The role comes from the client roles of `yakhack-api` (`resource_access.yakhack-api.roles`). Realm roles and roles of other clients are ignored.

| Role | Can |
|---|---|
| viewer | read podcasts, episodes and transcripts; ask questions |
| reviewer | viewer for now; comments and exports arrive with documents (v1.1) |
| editor | create podcasts, upload, re-run and delete episodes, edit speakers, see Processing and logs |
| admin | delete podcasts, scans, `/config`, debug endpoints |

A higher role includes every lower one. Assign roles to Keycloak groups (`yakhack-admins`, `yakhack-editors`, `yakhack-reviewers`, `yakhack-viewers`) and add people to groups. A signed-in person without a role sees a "You don't have access yet" screen.

Every API route declares its role with `dependencies=[require("…")]`. `tests/test_auth.py` fails if a route outside the public list (`/`, `/health`, `/auth/config`, the API docs) has none. `GET /auth/me` returns the caller and their role.

The web app hides actions the person's role does not allow. The API enforces them regardless.

### Services: service token

Scans, processing and health/status endpoints also accept `X-YakHack-Service-Token: <YAKHACK_SERVICE_TOKEN>`; they declare `require(…, service=True)`. Only those endpoints accept it. Without the setting, the service path is off.

### Settings

| Variable | Default | Meaning |
|---|---|---|
| `AUTH_MODE` | `oidc` | `off` treats every request as a local admin; only for a laptop |
| `AUTH_ISSUER` | – | realm URL; must equal the token's `iss` exactly |
| `AUTH_AUDIENCE` | `yakhack-api` | client holding the YakHack roles |
| `AUTH_WEB_CLIENT_ID` | `yakhack-web` | public client of the web app |
| `YAKHACK_SERVICE_TOKEN` | – | 32+ characters; enables the service path |
| `CORS_ALLOW_ORIGINS` | – | extra browser origins; the web app normally uses its own `/api` proxy |

### Keycloak clients

- `yakhack-api`: bearer-only, holds the roles `viewer`, `reviewer`, `editor` and `admin`.
- `yakhack-web`: public, standard flow only, PKCE `S256`, redirect `<app origin>/*`. It has an audience mapper that adds `yakhack-api` to access tokens.

`docker/local/keycloak/yakhack-realm.json` is a complete example.

### OpenSearch

The API talks to OpenSearch with its own service credentials and enforces roles itself. People do not sign in to OpenSearch or OpenSearch Dashboards: the standalone web app replaced the Dashboards plugin. Group-based access to episodes (see Authorization Model) is not built yet.
