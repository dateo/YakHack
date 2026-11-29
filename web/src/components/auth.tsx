import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { UserManager } from "oidc-client-ts";
import { LogOut } from "lucide-react";
import { LoginHeading, LoginLayout, SsoButton } from "@/components/login-page";
import { Button } from "@/components/ui/button";
import { Banner, Spinner } from "@/components/ui/status";
import { api, ApiError } from "@/lib/api";
import {
  CALLBACK_PATH,
  createUserManager,
  fetchAuthConfig,
  hasRole,
  onUnauthorized,
  safeReturnPath,
  setAccessToken,
  type AuthConfig,
  type Me,
  type Role,
} from "@/lib/auth";

/*
 * The sign-in gate: nothing of the app renders until the API knows who the
 * person is. Signed out → the dateo sign-in screen; signed in without a
 * YakHack role → a screen that says whom to ask. Signing in leaves the app
 * for Keycloak and comes back to /auth/callback, then to the page it left.
 */

type State =
  | { kind: "loading" }
  | { kind: "signed-out"; notice?: string }
  | { kind: "error"; message: string }
  | { kind: "signed-in"; me: Me; signInOff: boolean };

interface AuthContextValue {
  me: Me;
  signInOff: boolean;
  config?: AuthConfig;
  can: (role: Role) => boolean;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth outside AuthProvider");
  return value;
}

/** Renders its children only for people who hold `role` or a higher one. */
export function RequireRole({ role, children, fallback = null }: { role: Role; children: ReactNode; fallback?: ReactNode }) {
  const { can } = useAuth();
  return <>{can(role) ? children : fallback}</>;
}

export function AuthProvider({ children, onReturn }: { children: ReactNode; onReturn: (path: string) => void }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [config, setConfig] = useState<AuthConfig>();
  const [redirecting, setRedirecting] = useState(false);
  const manager = useRef<UserManager | null>(null);
  const onReturnRef = useRef(onReturn);
  onReturnRef.current = onReturn;

  const loadMe = useCallback(async (signInOff: boolean) => {
    const me = await api.me();
    setState({ kind: "signed-in", me, signInOff });
  }, []);

  useEffect(() => {
    let cancelled = false;
    startAuth()
      .then(async (result) => {
        if (cancelled) return;
        manager.current = result.manager;
        setConfig(result.config);
        if (result.returnTo) onReturnRef.current(result.returnTo);
        if (result.manager) {
          result.manager.events.addSilentRenewError(() => setState({ kind: "signed-out", notice: SESSION_ENDED }));
        }
        if (!result.signedIn) {
          setState({ kind: "signed-out", notice: result.notice });
          return;
        }
        await loadMe(!result.manager);
      })
      .catch((err: Error) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          setState({ kind: "signed-out", notice: "YakHack did not accept your sign-in. Sign in again to continue." });
        } else {
          setState({ kind: "error", message: err.message });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [loadMe]);

  // The API refused the token (expired and not renewable, or revoked).
  useEffect(
    () =>
      onUnauthorized(() => {
        if (!manager.current) return;
        void manager.current.removeUser();
        setState({ kind: "signed-out", notice: SESSION_ENDED });
      }),
    [],
  );

  const signIn = useCallback(() => {
    const here = window.location.pathname + window.location.search;
    if (!manager.current) return;
    setRedirecting(true);
    manager.current.signinRedirect({ state: safeReturnPath(here) }).catch((err: Error) => {
      setRedirecting(false);
      setState({ kind: "signed-out", notice: `The sign-in service could not be reached. ${err.message}` });
    });
  }, []);

  const signOut = useCallback(() => {
    if (!manager.current) return;
    void manager.current.signoutRedirect().catch(async () => {
      // the sign-in service is unreachable: forget the session here at least
      await manager.current?.removeUser();
      setState({ kind: "signed-out" });
    });
  }, []);

  if (state.kind === "loading") {
    return (
      <LoginLayout config={config}>
        <Spinner label="Checking your sign-in…" />
      </LoginLayout>
    );
  }
  if (state.kind === "error") {
    return (
      <LoginLayout config={config}>
        <h1 className="text-2xl leading-8 font-semibold tracking-[-0.01em]">YakHack is not available</h1>
        <Banner>{state.message}</Banner>
        <Button className="h-10 w-full" onClick={() => window.location.reload()}>
          Try again
        </Button>
      </LoginLayout>
    );
  }
  if (state.kind === "signed-out") {
    return (
      <LoginLayout config={config}>
        <LoginHeading title="Sign in" config={config} />
        {state.notice && <Banner>{state.notice}</Banner>}
        <SsoButton provider={config?.provider ?? "Keycloak"} busy={redirecting} onClick={signIn} />
      </LoginLayout>
    );
  }
  if (!state.me.role) {
    return (
      <LoginLayout config={config}>
        <LoginHeading title="No access yet" config={config} />
        <p className="text-sm text-muted-foreground">
          You are signed in as <span className="font-medium text-foreground">{state.me.name || state.me.username}</span>, but your account has
          no YakHack role. Ask a YakHack admin to add you to a YakHack group, then sign in again.
        </p>
        <Button className="h-10 w-full" onClick={signOut}>
          <LogOut aria-hidden /> Sign out
        </Button>
      </LoginLayout>
    );
  }
  const value: AuthContextValue = {
    me: state.me,
    signInOff: state.signInOff,
    config,
    can: (role) => hasRole(state.me, role),
    signOut,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

const SESSION_ENDED = "Your session has ended. Sign in again to continue.";

interface StartResult {
  config: AuthConfig;
  manager: UserManager | null; // null when sign-in is off
  signedIn: boolean;
  returnTo?: string;
  notice?: string;
}

let started: Promise<StartResult> | null = null;

/**
 * Read the sign-in settings and finish a returning sign-in. Runs once per page
 * load: the code in the callback URL can be exchanged only once, and React
 * runs effects twice in development.
 */
function startAuth(): Promise<StartResult> {
  started ??= (async () => {
    const config = await fetchAuthConfig();
    if (config.mode === "off") return { config, manager: null, signedIn: true };
    const manager = createUserManager(config);
    if (window.location.pathname === CALLBACK_PATH) {
      try {
        const user = await manager.signinRedirectCallback();
        setAccessToken(user.access_token);
        return { config, manager, signedIn: true, returnTo: safeReturnPath(user.state) };
      } catch (err) {
        window.history.replaceState(null, "", "/");
        return { config, manager, signedIn: false, notice: `Signing in with ${config.provider ?? "the identity provider"} did not finish: ${(err as Error).message}` };
      }
    }
    let user = await manager.getUser();
    if (user?.expired) user = await manager.signinSilent().catch(() => null);
    if (!user) return { config, manager, signedIn: false };
    setAccessToken(user.access_token);
    return { config, manager, signedIn: true };
  })();
  return started;
}
