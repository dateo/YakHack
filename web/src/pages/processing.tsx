import { Database, HardDrive, RotateCw, Sparkles } from "lucide-react";
import { Page } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Banner, Skeleton, StatusBadge } from "@/components/ui/status";
import { api, type Health } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

/* Processing: is the pipeline busy, and are the services it needs available. */

const services = [
  { key: "opensearch", label: "Search index", icon: Database, what: "OpenSearch stores transcripts and answers searches." },
  { key: "llm", label: "Language model", icon: Sparkles, what: "Writes summaries and answers questions." },
  { key: "seaweedfs", label: "Audio storage", icon: HardDrive, what: "SeaweedFS keeps the episode audio." },
] as const;

function tone(h?: Health) {
  if (!h) return "neutral" as const;
  if (h.status === "healthy") return "success" as const;
  if (h.status === "warning") return "warning" as const;
  return "danger" as const;
}

function ServiceCard({ k, label, icon: Icon, what }: { k: (typeof services)[number]["key"]; label: string; icon: typeof Database; what: string }) {
  const { data, error, loading, slow, reload } = useAsync(() => api.health(k), [k]);
  const word = data ? { healthy: "Available", warning: "Needs attention", error: "Unavailable" }[data.status] ?? data.status : error ? "Unavailable" : "Checking";
  return (
    <section className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 type-section-title">
          <Icon className="size-4 text-muted-foreground" aria-hidden /> {label}
        </h2>
        <Button variant="ghost" size="icon-sm" aria-label={`Check ${label} again`} title="Check again" onClick={reload}>
          <RotateCw aria-hidden />
        </Button>
      </div>
      {loading && slow && !data ? <Skeleton className="h-5 w-24" /> : <StatusBadge tone={error ? "danger" : tone(data)}>{word}</StatusBadge>}
      <p className="type-caption text-muted-foreground">{error ? error.message : data?.message ?? what}</p>
    </section>
  );
}

export function ProcessingPage() {
  const status = useAsync(() => api.status(), []);
  const s = status.data;
  return (
    <Page
      title="Processing"
      breadcrumb="System"
      actions={
        <Button onClick={status.reload}>
          <RotateCw aria-hidden /> Refresh
        </Button>
      }
    >
      <div className="grid gap-4 md:grid-cols-3">
        {services.map((svc) => (
          <ServiceCard key={svc.key} k={svc.key} label={svc.label} icon={svc.icon} what={svc.what} />
        ))}
      </div>
      <section className="rounded-lg border border-border bg-card p-4 shadow-sm">
        <h2 className="type-section-title">Current work</h2>
        {status.error && <Banner>The processing status could not be loaded. {status.error.message}</Banner>}
        {s && (
          <dl className="mt-2 grid grid-cols-[10rem_1fr] gap-y-1 type-table">
            <dt className="text-muted-foreground">State</dt>
            <dd>{s.is_processing ? <StatusBadge tone="info">Processing</StatusBadge> : <StatusBadge tone="neutral">Idle</StatusBadge>}</dd>
            <dt className="text-muted-foreground">File</dt>
            <dd className="type-data break-all">{s.current_file ?? "–"}</dd>
            <dt className="text-muted-foreground">Started</dt>
            <dd className="tabular">{formatDate(s.start_time)}</dd>
            <dt className="text-muted-foreground">Last error</dt>
            <dd>{s.last_error ?? "None"}</dd>
          </dl>
        )}
      </section>
    </Page>
  );
}
