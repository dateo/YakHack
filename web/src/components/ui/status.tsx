import type { ReactNode } from "react";
import { CircleCheckBig, CircleAlert, CircleX, Loader2, SearchX, Lock } from "lucide-react";
import { cn } from "@/lib/utils";

/** dateo StatusBadge: colour always with an icon and a word. */
type Tone = "success" | "warning" | "danger" | "neutral" | "info";
const tones: Record<Tone, string> = {
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger",
  neutral: "bg-muted text-muted-foreground",
  info: "bg-primary-soft text-primary",
};
const icons: Record<Tone, typeof CircleCheckBig> = {
  success: CircleCheckBig,
  warning: CircleAlert,
  danger: CircleX,
  neutral: CircleAlert,
  info: CircleAlert,
};

export function StatusBadge({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  const Icon = icons[tone];
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 type-caption font-medium", tones[tone], className)}>
      <Icon className="size-3.5" aria-hidden />
      {children}
    </span>
  );
}

/** Small label chip, e.g. "Guest" or a topic. */
export function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center rounded-sm bg-muted px-1.5 py-0.5 type-caption text-muted-foreground", className)}>
      {children}
    </span>
  );
}

/** dateo EmptyState: what happened, what it means, what to do. */
export function EmptyState({
  title,
  children,
  icon: Icon = SearchX,
  action,
}: {
  title: string;
  children?: ReactNode;
  icon?: typeof SearchX;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <Icon className="size-6 text-subtle-foreground" aria-hidden />
      <p className="type-section-title">{title}</p>
      {children && <p className="max-w-prose text-muted-foreground">{children}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

/** A failed load or action, said in words; the rest of the page stays usable. */
export function Banner({ tone = "danger", children }: { tone?: "danger" | "warning" | "info"; children: ReactNode }) {
  const styles = {
    danger: "border-danger bg-danger-soft text-foreground",
    warning: "border-warning bg-warning-soft text-foreground",
    info: "border-primary bg-primary-soft text-foreground",
  }[tone];
  const Icon = tone === "danger" ? CircleX : CircleAlert;
  return (
    <div role="alert" className={cn("flex items-start gap-2 rounded-md border px-3 py-2", styles)}>
      <Icon className={cn("mt-0.5 size-4 shrink-0", tone === "danger" ? "text-danger" : tone === "warning" ? "text-warning" : "text-primary")} aria-hidden />
      <div>{children}</div>
    </div>
  );
}

/** Spinner for waits over 300 ms (callers decide when to show it). */
export function Spinner({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-muted-foreground" role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-sm bg-sunken", className)} aria-hidden />;
}

export { Lock };
