import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ScrollText } from "lucide-react";
import { Page } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Banner, EmptyState, Skeleton, StatusBadge } from "@/components/ui/status";
import { api, type AuditEvent, type AuditFilter } from "@/lib/api";

/*
 * Access log (admins): who changed what, who was refused, who asked questions.
 * dateo DataTable with the cursor paging footer ("Show 50 more"). Sign-ins
 * themselves are in Keycloak's events.
 */

const th = "h-9 px-3 text-left type-label text-muted-foreground bg-muted border-b border-border";
const td = "px-3 py-2 type-table border-b border-border align-top";

const outcomeBadge: Record<AuditEvent["outcome"], { tone: "success" | "danger" | "warning"; label: string }> = {
  allowed: { tone: "success", label: "Allowed" },
  denied: { tone: "danger", label: "Denied" },
  failed: { tone: "warning", label: "Failed" },
};

const timeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });

function Target({ target }: { target: AuditEvent["target"] }) {
  if (target.episode_id) {
    return (
      <Link to={`/episodes/${encodeURIComponent(target.episode_id)}`} className="type-data text-primary hover:underline">
        {target.episode_id}
      </Link>
    );
  }
  if (target.podcast) {
    return (
      <Link to={`/podcasts/${encodeURIComponent(target.podcast)}`} className="text-primary hover:underline">
        {target.podcast}
      </Link>
    );
  }
  return <span className="text-muted-foreground">–</span>;
}

export function AccessLogPage() {
  const [filter, setFilter] = useState<AuditFilter>({ outcome: "" });
  const [person, setPerson] = useState("");
  const [events, setEvents] = useState<AuditEvent[]>();
  const [next, setNext] = useState<string | null>(null);
  const [error, setError] = useState<string>();
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setEvents(undefined);
    setError(undefined);
    api
      .audit(filter)
      .then((r) => {
        if (cancelled) return;
        setEvents(r.events);
        setNext(r.next_before);
      })
      .catch((err: Error) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [filter]);

  async function more() {
    if (!next) return;
    setLoadingMore(true);
    try {
      const r = await api.audit({ ...filter, before: next });
      setEvents((e) => [...(e ?? []), ...r.events]);
      setNext(r.next_before);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingMore(false);
    }
  }

  function applyPerson(e: FormEvent) {
    e.preventDefault();
    setFilter((f) => ({ ...f, person: person.trim() || undefined }));
  }

  return (
    <Page title="Access log" breadcrumb="System" wide>
      <p className="max-w-[70ch] text-muted-foreground">
        Every change, every refused request and every question, newest first. Question texts are not stored. Sign-ins and sign-outs are recorded in
        Keycloak (console → Events).
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor="outcome" className="type-label">
            Outcome
          </label>
          <select
            id="outcome"
            value={filter.outcome}
            onChange={(e) => setFilter((f) => ({ ...f, outcome: e.target.value as AuditFilter["outcome"] }))}
            className="h-[var(--control-h)] rounded-md border border-input bg-card px-2 type-table"
          >
            <option value="">All</option>
            <option value="allowed">Allowed</option>
            <option value="denied">Denied</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <form onSubmit={applyPerson} className="flex flex-col gap-1">
          <label htmlFor="person" className="type-label">
            Person
          </label>
          <div className="flex gap-2">
            <input
              id="person"
              value={person}
              onChange={(e) => setPerson(e.target.value)}
              placeholder="Username or name"
              autoComplete="off"
              spellCheck={false}
              className="h-[var(--control-h)] rounded-md border border-input bg-card px-2 type-table"
            />
            <Button type="submit">Filter</Button>
          </div>
        </form>
      </div>

      {error && <Banner>The access log could not be loaded. {error}</Banner>}

      <div className="overflow-x-auto rounded-lg border border-border bg-card shadow-sm">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={th}>Time</th>
              <th className={th}>Person</th>
              <th className={th}>Action</th>
              <th className={th}>On</th>
              <th className={th}>Outcome</th>
              <th className={th}>Address</th>
            </tr>
          </thead>
          <tbody>
            {!events && !error &&
              Array.from({ length: 5 }, (_, r) => (
                <tr key={r}>
                  {Array.from({ length: 6 }, (_, c) => (
                    <td key={c} className={td}>
                      <Skeleton className="h-3.5 w-3/4" />
                    </td>
                  ))}
                </tr>
              ))}
            {(events ?? []).map((e, i) => {
              const badge = outcomeBadge[e.outcome] ?? outcomeBadge.failed;
              return (
                <tr key={`${e.timestamp}-${i}`}>
                  <td className={`${td} whitespace-nowrap tabular`}>{timeFormat.format(new Date(e.timestamp))}</td>
                  <td className={td}>
                    <div>{e.actor.name || e.actor.username || "–"}</div>
                    {e.actor.username && e.actor.username !== e.actor.name && (
                      <div className="type-caption text-muted-foreground">
                        {e.actor.username}
                        {e.actor.role ? ` · ${e.actor.role}` : ""}
                      </div>
                    )}
                  </td>
                  <td className={td}>{e.summary}</td>
                  <td className={td}>
                    <Target target={e.target} />
                  </td>
                  <td className={td}>
                    <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
                    {e.outcome !== "allowed" && <span className="ml-2 type-caption text-muted-foreground tabular">{e.status}</span>}
                  </td>
                  <td className={`${td} type-data text-muted-foreground`}>{e.ip || "–"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {events?.length === 0 && (
          <EmptyState icon={ScrollText} title="Nothing recorded yet">
            {filter.person || filter.outcome ? "No entry matches these filters." : "Changes, refusals and questions appear here as they happen."}
          </EmptyState>
        )}
        {next && (
          <div className="flex justify-center border-t border-border p-2">
            <Button size="sm" onClick={() => void more()} disabled={loadingMore}>
              {loadingMore ? "Loading…" : "Show 50 more"}
            </Button>
          </div>
        )}
      </div>
    </Page>
  );
}
