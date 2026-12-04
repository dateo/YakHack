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

Access is team-based: a podcast belongs to teams (Keycloak groups below `/teams/`), and only their members see it, its episodes and its passages in answers. What a person may do depends on their role (viewer, reviewer, editor, admin); see the role table under Implementation. Admins see every podcast.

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
| viewer | read projects, recordings and transcripts; ask questions; read the saved answers whose quoted projects they may see, and delete their own |
| reviewer | viewer, plus: review summary statements; code agreement samples and import their CSV; decide in the coding review queue; see questionnaire results before they are published, every answer and the answers CSV |
| editor | create projects, upload, re-run and delete recordings, see Processing; create and change analysis projects, codebooks, coding runs, samples and hypothesis checks; create, change and delete questionnaires; delete saved answers that quote only projects they may see |
| admin | everything in every team: delete podcasts, change teams, speakers, logs, scans, `/config`, debug endpoints |

A higher role includes every lower one. Assign roles to Keycloak groups (`yakhack-admins`, `yakhack-editors`, `yakhack-reviewers`, `yakhack-viewers`) and add people to groups. A signed-in person without a role sees a "You don't have access yet" screen.

Every API route declares its role with `require("…")`, as a dependency (`dependencies=[require("…")]`) or as the principal parameter (`principal: Principal = require("…")`). `tests/test_auth.py` fails if a route outside the public list (`/`, `/health`, `/auth/config`, the API docs) has none. `GET /auth/me` returns the caller and their role.

The web app hides actions the person's role does not allow. The API enforces them regardless.

### Sign-in page

The sign-in page follows the dateo LoginPage card, as Testudo and molekai use it (`web/src/components/login-page.tsx`):
- **Brand pane** (`nav-bg`): the stacked "by dateo" lockup. At the bottom, the instance identity (CR-9): installation, version and sign-in provider, then the login notice when one is set.
- **Form pane:** "Sign in / to <installation>" and one "Continue with <provider>" button. Two-factor is the identity provider's step, so there is no local form or code step.
- **Errors:** a danger banner above the button for an ended session, a failed sign-in or an unreachable provider.
- **Other states:** "No access yet" and "YakHack is not available" use the same layout.

Settings, all optional and public: `YAKHACK_INSTANCE_NAME`, `AUTH_PROVIDER_NAME`, `YAKHACK_LOGIN_NOTICE_TITLE`, `YAKHACK_LOGIN_NOTICE` (at most three lines) and `YAKHACK_DOCS_URL`.

With `AUTH_MODE=off`, every page shows a warning bar: "Sign-in is off. Everyone who can reach YakHack acts as an admin…".

### Access log and sessions (#12)

**Access log** (`runner/audit.py`):
- **What is recorded:** one middleware records every change (POST, PUT, PATCH, DELETE), every refusal (401, 403) and every question. Each record holds the person and role, the action in words ("Created a project", "Uploaded a recording", "Asked a question"), its target (project or recording), the outcome (allowed, denied, failed), the status and the client address.
- **What is not recorded:** successful reads, and the text of questions. The question texts are kept elsewhere: with `CHAT_SAVE` on (the default), every answer is saved with its question in `yakhack-chat-answers` (see [architecture.md](architecture.md) and the user guide's [Saved answers](../user/ask.md#saved-answers)).
- **Where:** records go to the OpenSearch index `yakhack-audit` in the background. A failed write is logged and never affects the request.
- **Reading it:** admins use the Access log page (`GET /audit`, filters: person, outcome, action; cursor paging).

**Sign-ins:** these happen at Keycloak. The realm records login, logout, token and refresh events, and their errors, for 30 days, plus admin events. Keycloak console → Events.

**Sessions:**
- **Tokens:** access tokens live 5 minutes. The web app renews them with the refresh token before they expire; refresh tokens are rotated and can be used once.
- **Timeouts:** a session ends after 30 minutes without activity, or after 10 hours at most (`ssoSessionIdleTimeout`, `ssoSessionMaxLifespan`).
- **When a session ends:** if renewal fails or the API answers 401, the app shows the sign-in page with "Your session has ended. Sign in again to continue."

**OpenSearch security audit logs:** these are only needed when people access OpenSearch directly. With the standalone app they don't, so the API's access log replaces them (see #10).

### Services: service token

Scans, processing and health/status endpoints also accept `X-YakHack-Service-Token: <YAKHACK_SERVICE_TOKEN>`; they declare `require(…, service=True)`. Only those endpoints accept it. Without the setting, the service path is off.

### Settings

| Variable | Default | Meaning |
|---|---|---|
| `AUTH_MODE` | `oidc` | `off` treats every request as a local admin; only for a laptop |
| `AUTH_ISSUER` | – | realm URL; must equal the token's `iss` exactly |
| `AUTH_AUDIENCE` | `yakhack-api` | client holding the YakHack roles |
| `AUTH_WEB_CLIENT_ID` | `yakhack-web` | public client of the web app |
| `AUTH_TEAM_GROUP_PREFIX` | `/teams/` | Keycloak groups below this path are teams |
| `YAKHACK_SERVICE_TOKEN` | – | 32+ characters; enables the service path |
| `CORS_ALLOW_ORIGINS` | – | extra browser origins; the web app normally uses its own `/api` proxy |

### Keycloak clients

- `yakhack-api`: bearer-only, holds the roles `viewer`, `reviewer`, `editor` and `admin`.
- `yakhack-web`: public, standard flow only, PKCE `S256`, redirect `<app origin>/*`. It has an audience mapper that adds `yakhack-api` to access tokens.

`docker/local/keycloak/yakhack-realm.json` is a complete example.

### Teams: who sees which podcast

Roles say what someone may do; teams say on which podcasts (`runner/access.py`).

- A team is a Keycloak group below `/teams/` (`AUTH_TEAM_GROUP_PREFIX`): members of `/teams/newsroom` are in team `newsroom`. Only direct subgroups count. Role groups such as `yakhack-editors` are not teams.
- The `yakhack-web` client needs a *Group Membership* mapper: claim `groups`, full group path on, added to the access token.
- Each podcast lists its teams (`groups` in `yakhack-podcasts`). People see a podcast only if they share a team with it. That covers its episodes, transcripts, jobs and the passages answers are built from.
- Admins, services and `AUTH_MODE=off` see every podcast.
- Podcasts without a team are visible to admins only. That includes podcasts created before teams existed and podcasts found only in transcripts. An admin gives them a team (project page → Teams, or `PUT /podcasts/{name}/teams`).
- Creating a podcast: editors pick one or more of their own teams. Admins may pick any team, or none.
- Another team's podcast or episode answers 404, exactly like one that does not exist, so names don't leak.
- Chat filters by team inside the OpenSearch query: passages of other teams' podcasts are never retrieved.
- Processing: the queue lists only visible jobs, and the current file of another team's job is not named. The live log, logs and speaker profiles span all teams, so they are admin-only.

### OpenSearch

The API talks to OpenSearch with its own service credentials and enforces roles and teams itself. People do not sign in to OpenSearch or OpenSearch Dashboards: the standalone web app replaced the Dashboards plugin.
