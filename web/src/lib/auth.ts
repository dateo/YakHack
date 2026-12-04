/**
 * Sign-in with Keycloak (OpenID Connect, authorization code + PKCE) through
 * oidc-client-ts. The API tells the app where to sign in (/auth/config) and
 * who the person is (/auth/me); the role comes from the API, not from parsing
 * tokens here. The access token lives in memory and session storage only and
 * is renewed with the refresh token before it expires.
 */
import { UserManager, WebStorageStateStore, type User } from "oidc-client-ts";

export const ROLES = ["viewer", "reviewer", "editor", "admin"] as const;
export type Role = (typeof ROLES)[number];

export interface AuthConfig {
  mode: "oidc" | "off";
  issuer?: string;
  client_id?: string;
  scope?: string;
  /** what the sign-in page shows (dateo LoginPage instance identity) */
  instance?: { name: string; version: string };
  provider?: string;
  notice?: { title: string; text: string } | null;
  docs_url?: string | null;
}

export interface Me {
  kind: "user" | "local" | "service";
  subject: string;
  name: string;
  username: string;
  email: string;
  role: Role | null;
  roles: Role[];
  /** teams (Keycloak groups below /teams/); podcasts are shared with teams */
  teams: string[];
}

/** Team names the API accepts (runner/access.py TEAM_NAME). */
export const TEAM_NAME = /^[A-Za-z0-9][A-Za-z0-9 ._-]{0,62}$/;

/** True when the person holds `role` or a higher one. */
export function hasRole(me: Pick<Me, "role"> | null | undefined, role: Role): boolean {
  if (!me?.role) return false;
  return ROLES.indexOf(me.role) >= ROLES.indexOf(role);
}

export const CALLBACK_PATH = "/auth/callback";

let token: string | null = null;
const unauthorizedListeners = new Set<() => void>();

/** Headers that carry the current access token, if any. */
export function authHeaders(): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function setAccessToken(value: string | null) {
  token = value;
}

/** The API answered 401: the session is over (called by the API client). */
export function reportUnauthorized() {
  unauthorizedListeners.forEach((fn) => fn());
}

export function onUnauthorized(fn: () => void): () => void {
  unauthorizedListeners.add(fn);
  return () => unauthorizedListeners.delete(fn);
}

export async function fetchAuthConfig(): Promise<AuthConfig> {
  let res: Response;
  try {
    res = await fetch("/api/auth/config");
  } catch {
    throw new Error("The YakHack server could not be reached. Check that it is running.");
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = typeof body?.detail === "string" ? body.detail : "";
    } catch {
      /* not JSON */
    }
    throw new Error(detail || `The YakHack server answered ${res.status}.`);
  }
  return res.json();
}

export function createUserManager(config: AuthConfig): UserManager {
  if (!config.issuer || !config.client_id) throw new Error("The server did not say where to sign in.");
  const manager = new UserManager({
    authority: config.issuer,
    client_id: config.client_id,
    redirect_uri: `${window.location.origin}${CALLBACK_PATH}`,
    post_logout_redirect_uri: `${window.location.origin}/`,
    response_type: "code",
    scope: config.scope ?? "openid profile email",
    // session storage: the sign-in ends with the tab, and other sites cannot read it
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
    automaticSilentRenew: true,
    monitorSession: false,
  });
  manager.events.addUserLoaded((user: User) => setAccessToken(user.access_token));
  manager.events.addUserUnloaded(() => setAccessToken(null));
  return manager;
}

/** Where to go after signing in: a path inside the app, never another site. */
export function safeReturnPath(state: unknown): string {
  if (typeof state !== "string" || !state.startsWith("/") || state.startsWith("//") || state.startsWith(CALLBACK_PATH)) {
    return "/";
  }
  return state;
}
