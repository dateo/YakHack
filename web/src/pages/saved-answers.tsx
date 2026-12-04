import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Bookmark, MessageSquareText, Trash2 } from "lucide-react";
import { Page } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/form";
import { ConfirmDialog } from "@/components/ui/sheet";
import { Banner, EmptyState, Skeleton, StatusBadge } from "@/components/ui/status";
import { AnswerSurface, createAnswerProcessor } from "@/a2ui/answer-surface";
import { api, type SavedAnswerSummary, type StatementStatus } from "@/lib/api";
import { EVIDENCE, EVIDENCE_ORDER } from "@/lib/evidence";
import { formatDate } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

/*
 * Saved chat answers (#51): every answer from Ask is kept with its checked
 * sentences. Everyone who may see every project an answer quotes can read it;
 * the asker and those projects' editors can delete it. A saved answer is drawn
 * with the same A2UI surface as a live one, from messages the server rebuilds.
 */

/** "3 supported, 1 probably not", in the legend's order; "no checked sentences" when empty. */
export function checkCounts(counts: Partial<Record<StatementStatus, number>>): string {
  const parts = EVIDENCE_ORDER.filter((s) => counts[s]).map((s) => `${counts[s]} ${EVIDENCE[s].label}`);
  return parts.length ? parts.join(", ") : "no checked sentences";
}

/** Where the question was asked: one recording, one project, or several. */
export function scopeText(a: Pick<SavedAnswerSummary, "scope" | "podcast_name" | "podcasts">): string {
  if (a.scope === "episode") return `a recording of ${a.podcast_name ?? a.podcasts[0] ?? "a project"}`;
  if (a.scope === "podcast") return a.podcast_name ?? "one project";
  return a.podcasts.length === 1 ? `all projects (quotes ${a.podcasts[0]})` : `all projects (quotes ${a.podcasts.length})`;
}

function worstTone(counts: Partial<Record<StatementStatus, number>>) {
  const found = EVIDENCE_ORDER.filter((s) => counts[s]).map((s) => EVIDENCE[s].tone);
  return found.includes("danger") ? "danger" : found.includes("warning") ? "warning" : found.includes("success") ? "success" : "neutral";
}

export function SavedAnswersPage() {
  const [params, setParams] = useSearchParams();
  const podcast = params.get("podcast") ?? "";
  const mine = params.get("mine") === "1";
  const podcasts = useAsync(() => api.podcasts(), []);
  const saved = useAsync(() => api.savedAnswers({ podcast: podcast || undefined, mine }), [podcast, mine]);

  function set(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
  }

  return (
    <Page title="Saved answers" breadcrumb={<Link to="/ask">Ask</Link>}>
      <div className="flex flex-col gap-4">
        <p className="type-body text-muted-foreground">
          Every answer from Ask, with its passages and checked sentences. You see the answers whose quoted projects you may
          see, with who asked them.
        </p>
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 type-caption text-muted-foreground">
            Project
            <Select value={podcast} onChange={(e) => set("podcast", e.target.value)} aria-label="Project">
              <option value="">All projects</option>
              {(podcasts.data ?? []).map((p) => (
                <option key={p.podcast_name} value={p.podcast_name}>
                  {p.podcast_name}
                </option>
              ))}
            </Select>
          </label>
          <Checkbox id="mine" label="Only my questions" checked={mine} onChange={(e) => set("mine", e.target.checked ? "1" : "")} />
        </div>
        {saved.error && <Banner>{saved.error.message}</Banner>}
        {saved.loading && !saved.data && <Skeleton className="h-24" />}
        {saved.data && !saved.data.saving && (
          <Banner tone="info">This server does not save chat answers (CHAT_SAVE=off).</Banner>
        )}
        {saved.data?.saving && saved.data.answers.length === 0 && (
          <EmptyState icon={Bookmark} title="No saved answers yet" action={<Button asChild><Link to="/ask">Ask a question</Link></Button>}>
            {mine ? "You have not asked anything here yet." : "Answers appear here once someone asks a question about these projects."}
          </EmptyState>
        )}
        {saved.data?.saving && saved.data.answers.length > 0 && (
          <ul className="flex flex-col divide-y divide-border rounded-lg border border-border bg-card" data-testid="saved-answers">
            {saved.data.answers.map((a) => (
              <li key={a.answer_id} data-testid="saved-answer">
                <Link to={`/ask/saved/${a.answer_id}`} className="flex flex-col gap-1 px-4 py-3 hover:bg-muted">
                  <span className="type-body font-medium">{a.question}</span>
                  <span className="flex flex-wrap items-center gap-2 type-caption text-muted-foreground">
                    <StatusBadge tone={worstTone(a.statements)}>{checkCounts(a.statements)}</StatusBadge>
                    <span>
                      {formatDate(a.asked_at)} · {a.mine ? "asked by you" : `asked by ${a.asked_by ?? "someone"}`} · about {scopeText(a)}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Page>
  );
}

export function SavedAnswerPage() {
  const { answerId = "" } = useParams();
  const navigate = useNavigate();
  const saved = useAsync(() => api.savedAnswer(answerId), [answerId]);
  // saved answers keep no follow-up questions, so the surface sends no actions
  const processor = useMemo(() => createAnswerProcessor(), []);
  const [surfaceId, setSurfaceId] = useState<string>();
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string>();

  useEffect(() => {
    const messages = saved.data?.surface;
    if (!messages?.length) return;
    const first = messages[0] as { createSurface?: { surfaceId?: string } };
    const id = first.createSurface?.surfaceId;
    if (id && !processor.getSurfaces().get(id)) {
      const errors = processor.processMessagesWithErrors(messages as never[]);
      if (errors.length) console.warn("A2UI message rejected", errors);
    }
    setSurfaceId(id);
  }, [saved.data, processor]);

  async function remove() {
    setDeleting(true);
    try {
      await api.deleteSavedAnswer(answerId);
      navigate("/ask/saved", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setDeleting(false);
      setConfirm(false);
    }
  }

  const a = saved.data;
  return (
    <Page
      title="Saved answer"
      breadcrumb={
        <>
          <Link to="/ask">Ask</Link> / <Link to="/ask/saved">Saved answers</Link>
        </>
      }
      actions={
        a?.can_delete && (
          <Button variant="secondary" onClick={() => setConfirm(true)}>
            <Trash2 aria-hidden /> Delete
          </Button>
        )
      }
    >
      {saved.error && <Banner>{saved.error.message}</Banner>}
      {error && <Banner>{error}</Banner>}
      {saved.loading && !a && <Skeleton className="h-40" />}
      {a && (
        <article className="flex flex-col gap-3" data-testid="saved-answer-detail">
          <div className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-primary px-3 py-2 text-primary-foreground md:max-w-[44rem]">
            {a.question}
          </div>
          <div className="type-caption text-subtle-foreground">
            {formatDate(a.asked_at)} · {a.mine ? "asked by you" : `asked by ${a.asked_by ?? "someone"}`} · about {scopeText(a)}
          </div>
          {surfaceId ? (
            <AnswerSurface processor={processor} surfaceId={surfaceId} />
          ) : (
            <EmptyState icon={MessageSquareText} title="The answer could not be shown">
              {a.answer}
            </EmptyState>
          )}
        </article>
      )}
      <ConfirmDialog
        open={confirm}
        title="Delete this saved answer?"
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={() => void remove()}
        onCancel={() => setConfirm(false)}
      >
        It disappears for everyone who can see it. The recordings and their summaries stay as they are.
      </ConfirmDialog>
    </Page>
  );
}
