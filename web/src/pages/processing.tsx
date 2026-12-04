import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Database, HardDrive, ListOrdered, Pause, Play, RotateCw, Sparkles } from "lucide-react";
import { Page } from "@/components/app-shell";
import { RequireRole } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Banner, EmptyState, Skeleton, StatusBadge } from "@/components/ui/status";
import { getEventStream } from "@/a2ui/stream";
import { api, type Health, type Job, type ProcessingStatus } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { cn } from "@/lib/utils";

/*
 * Processing: are the services available, what is being transcribed now,
 * what waits in the queue, and the live log while it runs.
 */

const services = [
  { key: "opensearch", label: "Search index", icon: Database, what: "OpenSearch stores transcripts and answers searches." },
  { key: "llm", label: "Language model", icon: Sparkles, what: "Writes summaries and answers questions." },
  { key: "seaweedfs", label: "Audio storage", icon: HardDrive, what: "Keeps the recordings' audio (SeaweedFS or any S3 storage)." },
] as const;

function tone(h?: Health) {
  if (!h) return "neutral" as const;
  if (h.status === "healthy") return "success" as const;
  if (h.status === "warning") return "warning" as const;
  return "danger" as const;
}

function ServiceCard({ k, label, icon: Icon, what }: { k: (typeof services)[number]["key"]; label: string; icon: typeof Database; what: string }) {
  const { data, error, loading, slow, reload } = useAsync(() => api.health(k), [k]);
  const word = data
    ? ({ healthy: "Available", warning: "Needs attention", error: "Unavailable" } as Record<string, string>)[data.status] ?? data.status
    : error
      ? "Unavailable"
      : "Checking";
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

const jobWord: Record<Job["status"], { tone: "info" | "success" | "danger" | "neutral"; word: string }> = {
  queued: { tone: "neutral", word: "Queued" },
  processing: { tone: "info", word: "Processing" },
  done: { tone: "success", word: "Done" },
  failed: { tone: "danger", word: "Failed" },
};

function elapsed(from: string | null, to?: string | null): string {
  if (!from) return "–";
  const start = new Date(from).getTime();
  const end = to ? new Date(to).getTime() : Date.now();
  if (Number.isNaN(start) || Number.isNaN(end)) return "–";
  return formatTimestamp((end - start) / 1000);
}

function fileName(path: string) {
  return path.split("/").pop() || path;
}

/** Poll /jobs: every 3 s while something runs or waits, every 15 s otherwise. */
function useJobs() {
  const [data, setData] = useState<{ jobs: Job[]; status: ProcessingStatus }>();
  const [error, setError] = useState<Error>();
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const res = await api.jobs();
        if (cancelled) return;
        setData(res);
        setError(undefined);
        const active = res.status.is_processing || res.jobs.some((j) => j.status === "queued" || j.status === "processing");
        timer = setTimeout(load, active ? 3000 : 15000);
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err : new Error(String(err)));
        timer = setTimeout(load, 15000);
      }
    };
    void load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [tick]);
  return { data, error, reload: () => setTick((t) => t + 1) };
}

interface LogLine {
  timestamp?: string;
  level?: string;
  message?: string;
}

/** Live log from /logs/stream (server-sent events), last 300 lines, pausable. */
function LiveLog() {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [paused, setPaused] = useState(false);
  const [connected, setConnected] = useState(false);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // fetch instead of EventSource, which cannot send the sign-in token; reconnects like EventSource would.
    const controller = new AbortController();
    let retry: ReturnType<typeof setTimeout> | undefined;
    const connect = () => {
      getEventStream(
        "/api/logs/stream",
        (event) => {
          const e = event as { type?: string; data?: unknown };
          if (e?.type === "log" && !pausedRef.current) setLines((l) => [...l.slice(-299), e.data as LogLine]);
        },
        controller.signal,
        () => setConnected(true),
      )
        .catch(() => undefined)
        .finally(() => {
          setConnected(false);
          if (!controller.signal.aborted) retry = setTimeout(connect, 5000);
        });
    };
    connect();
    return () => {
      controller.abort();
      clearTimeout(retry);
    };
  }, []);

  useEffect(() => {
    if (!paused) box.current?.scrollTo({ top: box.current.scrollHeight });
  }, [lines, paused]);

  return (
    <section className="flex flex-col rounded-lg border border-border bg-card shadow-sm" aria-label="Live log">
      <div className="flex items-center justify-between gap-2 border-b border-border bg-muted px-4 py-2">
        <h2 className="flex items-center gap-2 type-section-title">
          Live log
          <StatusBadge tone={connected ? "success" : "neutral"}>{connected ? "Connected" : "Not connected"}</StatusBadge>
        </h2>
        <Button size="sm" onClick={() => setPaused((p) => !p)}>
          {paused ? <Play aria-hidden /> : <Pause aria-hidden />} {paused ? "Resume" : "Pause"}
        </Button>
      </div>
      <div ref={box} className="h-72 overflow-y-auto bg-sunken px-4 py-2" role="log" aria-live="off">
        {lines.length === 0 ? (
          <p className="type-caption text-muted-foreground">New log lines appear here while YakHack works.</p>
        ) : (
          <ol className="flex flex-col gap-0.5">
            {lines.map((l, i) => {
              const level = (l.level ?? "").toUpperCase();
              return (
                <li key={i} className="grid grid-cols-[5.5rem_4.5rem_1fr] gap-2 type-data">
                  <span className="text-subtle-foreground tabular">{(l.timestamp ?? "").slice(11, 19)}</span>
                  <span className={cn(level === "ERROR" && "text-danger", level === "WARNING" && "text-warning", !["ERROR", "WARNING"].includes(level) && "text-muted-foreground")}>
                    {level || "INFO"}
                  </span>
                  <span className="min-w-0 break-words">{(l.message ?? "").trim()}</span>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}

export function ProcessingPage() {
  const { data, error, reload } = useJobs();
  const status = data?.status;
  const stage = typeof status?.progress?.current_stage === "string" ? (status.progress.current_stage as string) : null;
  const jobs = data?.jobs ?? [];
  const [, force] = useState(0);
  useEffect(() => {
    if (!status?.is_processing) return;
    const t = setInterval(() => force((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [status?.is_processing]);

  return (
    <Page
      title="Processing"
      breadcrumb="System"
      wide
      actions={
        <Button onClick={reload}>
          <RotateCw aria-hidden /> Refresh
        </Button>
      }
    >
      <div className="grid gap-4 md:grid-cols-3">
        {services.map((svc) => (
          <ServiceCard key={svc.key} k={svc.key} label={svc.label} icon={svc.icon} what={svc.what} />
        ))}
      </div>

      {error && <Banner>The processing queue could not be loaded. {error.message}</Banner>}

      <section className="rounded-lg border border-border bg-card p-4 shadow-sm">
        <h2 className="type-section-title">Now</h2>
        {status ? (
          <dl className="mt-2 grid grid-cols-[8rem_1fr] gap-y-1 type-table">
            <dt className="text-muted-foreground">State</dt>
            <dd>{status.is_processing ? <StatusBadge tone="info">Processing</StatusBadge> : <StatusBadge tone="neutral">Idle</StatusBadge>}</dd>
            {status.is_processing && (
              <>
                <dt className="text-muted-foreground">File</dt>
                <dd className="type-data break-all">{status.current_file ?? "–"}</dd>
                <dt className="text-muted-foreground">Step</dt>
                <dd>{stage ?? "–"}</dd>
                <dt className="text-muted-foreground">Running for</dt>
                <dd className="tabular">{elapsed(status.start_time)}</dd>
              </>
            )}
            {status.last_error && (
              <>
                <dt className="text-muted-foreground">Last error</dt>
                <dd className="text-danger">{status.last_error}</dd>
              </>
            )}
          </dl>
        ) : (
          <Skeleton className="mt-2 h-4 w-40" />
        )}
      </section>

      <section className="overflow-x-auto rounded-lg border border-border bg-card shadow-sm" aria-label="Queue">
        <h2 className="border-b border-border bg-muted px-4 py-2 type-section-title">Queue</h2>
        {!data ? (
          <div className="flex flex-col gap-2 p-4">
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-4 w-1/3" />
          </div>
        ) : jobs.length === 0 ? (
          <EmptyState icon={ListOrdered} title="Nothing queued">
            Upload recordings from a project's page; they line up here and are transcribed one after another.
          </EmptyState>
        ) : (
          <table className="w-full border-collapse">
            <thead>
              <tr>
                {["Recording", "Project", "State", "Time", ""].map((h) => (
                  <th key={h} className="h-9 border-b border-border px-3 text-left type-label text-muted-foreground">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.job_id} className="align-top">
                  <td className="border-b border-border px-3 py-2 type-table">
                    <span className="font-medium">{j.display_name || fileName(j.file_path)}</span>
                    {j.kind === "reprocess" && <span className="ml-2 type-caption text-muted-foreground">processed again</span>}
                    {j.error && <p className="mt-0.5 type-caption text-danger">{j.error}</p>}
                  </td>
                  <td className="border-b border-border px-3 py-2 type-table">{j.podcast_name}</td>
                  <td className="border-b border-border px-3 py-2">
                    <StatusBadge tone={jobWord[j.status].tone}>
                      {jobWord[j.status].word}
                      {j.status === "queued" && j.position ? `, position ${j.position}` : ""}
                    </StatusBadge>
                  </td>
                  <td className="border-b border-border px-3 py-2 type-table tabular">
                    {j.status === "queued" ? "–" : elapsed(j.started_at, j.finished_at)}
                  </td>
                  <td className="border-b border-border px-3 py-2 text-right type-table">
                    {j.status === "done" && j.episode_id && (
                      <Link to={`/episodes/${encodeURIComponent(j.episode_id)}`} className="text-primary hover:underline">
                        Open recording
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <RequireRole role="admin">
        <LiveLog />
      </RequireRole>
    </Page>
  );
}
