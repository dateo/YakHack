import type { ReactNode } from "react";
import { KeyRound, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AuthConfig } from "@/lib/auth";

/*
 * dateo LoginPage for YakHack (as in Testudo and molekai, CR-9 instance
 * identity): from 1024px a brand pane (5/12, nav-bg) with the stacked
 * "by dateo" lockup, the instance identity and the optional login notice, and
 * the form pane (7/12) with a column of at most 380px. Below 1024px a 96px
 * nav-bg band with the horizontal lockup, then the form. Sign-in is single
 * sign-on only: two-factor is the identity provider's step, not ours. No
 * theme switch, no marketing copy.
 */

const FALLBACK: Pick<AuthConfig, "instance" | "provider"> = { instance: { name: "YakHack", version: "" }, provider: "Keycloak" };

function Identity({ config }: { config?: AuthConfig }) {
  const instance = config?.instance ?? FALLBACK.instance!;
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-[13px]">
      <dt className="text-nav-section">Installation</dt>
      <dd className="text-white">{instance.name}</dd>
      {instance.version && (
        <>
          <dt className="text-nav-section">Version</dt>
          <dd className="type-data text-nav-foreground">{instance.version}</dd>
        </>
      )}
      {config?.mode === "oidc" && (
        <>
          <dt className="text-nav-section">Sign-in</dt>
          <dd className="text-white">{config.provider ?? FALLBACK.provider}</dd>
        </>
      )}
    </dl>
  );
}

function Notice({ config, onDark }: { config?: AuthConfig; onDark: boolean }) {
  const notice = config?.notice;
  if (!notice) return null;
  return (
    <div
      className={
        onDark
          ? "rounded-md border border-[#2a3547] px-4 py-3.5 text-[12.5px] leading-[18px] text-nav-foreground"
          : "rounded-md border border-border px-4 py-3.5 type-caption text-muted-foreground"
      }
    >
      {notice.title && <b className={onDark ? "mb-1 block font-semibold text-white" : "mb-1 block font-semibold text-foreground"}>{notice.title}</b>}
      <span className="whitespace-pre-line">{notice.text}</span>
    </div>
  );
}

/** The two panes; `children` is the form column. */
export function LoginLayout({ config, children }: { config?: AuthConfig; children: ReactNode }) {
  const instance = config?.instance ?? FALLBACK.instance!;
  return (
    <div className="grid min-h-full bg-card lg:grid-cols-[5fr_7fr]">
      <aside className="flex bg-nav text-nav-foreground max-lg:h-24 max-lg:items-center max-lg:px-4 lg:flex-col lg:p-10">
        <img src="/brand/yakhack-stacked-by-dateo-dark.svg" alt="YakHack by dateo" className="h-24 self-start max-lg:hidden" />
        <img src="/brand/yakhack-horizontal-by-dateo-dark.svg" alt="YakHack by dateo" className="h-9 lg:hidden" />
        <div className="mt-auto flex flex-col gap-7 max-lg:hidden">
          <Identity config={config} />
          <Notice config={config} onDark />
        </div>
      </aside>
      <main className="flex flex-col justify-center px-4 py-12 sm:px-10 lg:px-[72px]">
        <div className="mx-auto flex w-full max-w-[380px] flex-col gap-4">
          {children}
          <div className="mt-2 flex justify-between gap-3 type-caption text-subtle-foreground">
            <span>{instance.version ? `YakHack ${instance.version}` : "YakHack"}</span>
            {config?.docs_url && (
              <a href={config.docs_url} className="text-muted-foreground hover:text-primary hover:underline" target="_blank" rel="noreferrer">
                Docs
              </a>
            )}
          </div>
          <div className="lg:hidden">
            <Notice config={config} onDark={false} />
          </div>
        </div>
      </main>
    </div>
  );
}

export function LoginHeading({ title, config }: { title: string; config?: AuthConfig }) {
  return (
    <div className="flex flex-col gap-1">
      <h1 className="text-2xl leading-8 font-semibold tracking-[-0.01em]">{title}</h1>
      <p className="text-sm text-muted-foreground">to {config?.instance?.name ?? FALLBACK.instance!.name}</p>
    </div>
  );
}

/** Single sign-on button per the LoginPage card: full width, 40px, provider mark or key-round. */
export function SsoButton({ provider, busy, onClick }: { provider: string; busy: boolean; onClick: () => void }) {
  return (
    <Button className="h-10 w-full justify-start px-3.5 text-sm" onClick={onClick} disabled={busy} autoFocus>
      {busy ? <Loader2 className="animate-spin text-muted-foreground" aria-hidden /> : <KeyRound className="text-muted-foreground" aria-hidden />}
      {busy ? "Signing in…" : `Continue with ${provider}`}
    </Button>
  );
}
