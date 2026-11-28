import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { UserManager } from "oidc-client-ts";
import { LogIn, LogOut } from "lucide-react";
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
        if (result.returnTo) onReturnRef.current(result.returnTo);
        if (result.manager) {
          result.manager.events.addSilentRenewError(() => setState({ kind: "signed-out", notice: "Your session ended. Sign in again." }));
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
          setState({ kind: "signed-out", notice: "YakHack did not accept your sign-in. Sign in again." });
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
        setState({ kind: "signed-out", notice: "Your session ended. Sign in again." });
      }),
    [],
  );

  const signIn = useCallback(() => {
    const here = window.location.pathname + window.location.search;
    void manager.current?.signinRedirect({ state: safeReturnPath(here) });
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
      <AuthFrame>
        <Spinner label="Checking your sign-in…" />
      </AuthFrame>
    );
  }
  if (state.kind === "error") {
    return (
      <AuthFrame>
        <h1 className="type-page-title">YakHack is not available</h1>
        <Banner>{state.message}</Banner>
        <Button onClick={() => window.location.reload()}>Try again</Button>
      </AuthFrame>
    );
  }
  if (state.kind === "signed-out") {
    return <SignInScreen notice={state.notice} onSignIn={signIn} />;
  }
  if (!state.me.role) {
    return (
      <AuthFrame>
        <h1 className="type-page-title">You don't have access yet</h1>
        <p className="text-muted-foreground">
          You're signed in as <span className="font-medium text-foreground">{state.me.name || state.me.username}</span>, but your account has no
          YakHack role. Ask a YakHack admin to add you to a YakHack group, then sign in again.
        </p>
        <Button onClick={signOut}>
          <LogOut aria-hidden /> Sign out
        </Button>
      </AuthFrame>
    );
  }
  const value: AuthContextValue = {
    me: state.me,
    signInOff: state.signInOff,
    can: (role) => hasRole(state.me, role),
    signOut,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

interface StartResult {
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
    if (config.mode === "off") return { manager: null, signedIn: true };
    const manager = createUserManager(config);
    if (window.location.pathname === CALLBACK_PATH) {
      try {
        const user = await manager.signinRedirectCallback();
        setAccessToken(user.access_token);
        return { manager, signedIn: true, returnTo: safeReturnPath(user.state) };
      } catch (err) {
        window.history.replaceState(null, "", "/");
        return { manager, signedIn: false, notice: `Signing in did not finish: ${(err as Error).message}` };
      }
    }
    let user = await manager.getUser();
    if (user?.expired) user = await manager.signinSilent().catch(() => null);
    if (!user) return { manager, signedIn: false };
    setAccessToken(user.access_token);
    return { manager, signedIn: true };
  })();
  return started;
}

function AuthFrame({ children }: { children: ReactNode }) {
  return (
    <main className="grid min-h-full place-items-center bg-background p-4">
      <div className="flex w-full max-w-sm flex-col items-start gap-4 rounded-lg border border-border bg-card p-6 shadow-sm">
        <img src="/brand/yakhack-stacked-by-dateo-light.svg" alt="YakHack by dateo" className="brand-light h-16" />
        <img src="/brand/yakhack-stacked-by-dateo-dark.svg" alt="YakHack by dateo" className="brand-dark h-16" />
        {children}
      </div>
    </main>
  );
}

export function SignInScreen({ notice, onSignIn }: { notice?: string; onSignIn: () => void }) {
  return (
    <AuthFrame>
      <div className="flex flex-col gap-1">
        <h1 className="type-page-title">Sign in to YakHack</h1>
        <p className="text-muted-foreground">Use your organization account. Your role decides what you can see and change.</p>
      </div>
      {notice && <Banner tone="info">{notice}</Banner>}
      <Button variant="primary" className="w-full" onClick={onSignIn} autoFocus>
        <LogIn aria-hidden /> Sign in
      </Button>
    </AuthFrame>
  );
}
