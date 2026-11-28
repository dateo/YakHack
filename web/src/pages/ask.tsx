import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUp, MessageSquareText, Quote, X } from "lucide-react";
import { Page } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Banner, EmptyState, Spinner } from "@/components/ui/status";
import { api, type ChatSource, type Scope } from "@/lib/api";
import { formatTimestamp, splitCitations } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { cn } from "@/lib/utils";

/*
 * Questions over the transcripts, after the dateo ConversationThread:
 * the person's question in a brand bubble on the right, the answer as a
 * full-width document with its cited passages, the composer at the bottom.
 * The scope (all podcasts, one podcast, one episode) is in the URL.
 */

interface Turn {
  id: number;
  question: string;
  scopeLabel: string;
  answer?: string;
  sources?: ChatSource[];
  error?: string;
}

const EXAMPLES = [
  "What were the main arguments in the latest episode?",
  "When did the hosts talk about artificial intelligence?",
  "Which guests disagreed with the hosts, and on what?",
];

export function AskPage() {
  const [params, setParams] = useSearchParams();
  const podcast = params.get("podcast") ?? "";
  const episodeId = params.get("episode") ?? "";
  const episodeTitle = params.get("title") ?? "";
  const scope: Scope = episodeId ? "episode" : podcast ? "podcast" : "global";
  const scopeLabel = episodeId ? episodeTitle || "this episode" : podcast || "all podcasts";

  const podcasts = useAsync(() => api.podcasts(), []);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turns.length, busy]);

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const id = Date.now();
    setTurns((t) => [...t, { id, question: q, scopeLabel }]);
    setDraft("");
    setBusy(true);
    const timer = setTimeout(() => setSlow(true), 300);
    try {
      const res = await api.chat({
        question: q,
        scope,
        podcast_name: podcast || undefined,
        episode_id: episodeId || undefined,
      });
      setTurns((t) => t.map((turn) => (turn.id === id ? { ...turn, answer: res.answer, sources: res.context } : turn)));
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setTurns((t) => t.map((turn) => (turn.id === id ? { ...turn, error: message } : turn)));
    } finally {
      clearTimeout(timer);
      setBusy(false);
      setSlow(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void ask(draft);
    }
  }

  function setPodcast(name: string) {
    const next = new URLSearchParams();
    if (name) next.set("podcast", name);
    setParams(next);
  }

  return (
    <Page title="Ask" breadcrumb="Questions over the transcripts">
      <div className="flex min-h-[calc(100vh-10rem)] flex-col gap-4">
        <div role="log" aria-live="polite" aria-busy={busy} aria-label="Questions and answers" className="flex flex-1 flex-col gap-6">
          {turns.length === 0 && (
            <EmptyState
              icon={MessageSquareText}
              title="No questions yet"
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  {EXAMPLES.map((q) => (
                    <Button key={q} variant="secondary" size="sm" className="h-auto min-h-[var(--control-h-sm)] whitespace-normal py-1 text-left" onClick={() => void ask(q)}>
                      {q}
                    </Button>
                  ))}
                </div>
              }
            >
              Ask about what was said in the episodes. Every answer quotes the passages it rests on, with speaker and time.
            </EmptyState>
          )}
          {turns.map((turn) => (
            <article key={turn.id} className="flex flex-col gap-3">
              <div className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-primary px-3 py-2 text-primary-foreground md:max-w-[44rem]">
                {turn.question}
              </div>
              <div className="type-caption text-subtle-foreground">About {turn.scopeLabel}</div>
              {turn.answer !== undefined && <Answer answer={turn.answer} sources={turn.sources ?? []} />}
              {turn.error && (
                <Banner>
                  {turn.error} Ask again, or narrow the question to one podcast.
                </Banner>
              )}
              {turn.answer === undefined && !turn.error && slow && <Spinner label="Searching the transcripts…" />}
            </article>
          ))}
          <div ref={endRef} />
        </div>

        <div className="sticky bottom-0 -mx-1 bg-background px-1 pb-2 pt-1">
          <div className="flex flex-col gap-2 rounded-lg border border-input bg-card p-2 shadow-sm focus-within:outline-2 focus-within:outline-ring">
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="scope" className="type-caption text-muted-foreground">
                About
              </label>
              {episodeId ? (
                <span className="inline-flex items-center gap-1 rounded-sm bg-primary-soft px-2 py-0.5 type-caption text-primary">
                  {scopeLabel}
                  <button type="button" aria-label="Ask about the whole podcast instead" onClick={() => setPodcast(podcast)}>
                    <X className="size-3.5" aria-hidden />
                  </button>
                </span>
              ) : (
                <select
                  id="scope"
                  value={podcast}
                  onChange={(e) => setPodcast(e.target.value)}
                  className="h-[var(--control-h-sm)] rounded-md border border-input bg-card px-2 type-table"
                >
                  <option value="">All podcasts</option>
                  {(podcasts.data ?? []).map((p) => (
                    <option key={p.podcast_name} value={p.podcast_name}>
                      {p.podcast_name}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <div className="flex items-end gap-2">
              <label htmlFor="question" className="sr-only">
                Question
              </label>
              <textarea
                id="question"
                rows={2}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Ask a question"
                className="max-h-48 min-h-10 flex-1 resize-y bg-transparent px-1 py-1 outline-none placeholder:text-subtle-foreground"
              />
              <Button variant="primary" size="icon" aria-label="Send" title="Send" disabled={busy || !draft.trim()} onClick={() => void ask(draft)}>
                <ArrowUp aria-hidden />
              </Button>
            </div>
          </div>
        </div>
      </div>
    </Page>
  );
}

function Answer({ answer, sources }: { answer: string; sources: ChatSource[] }) {
  const [active, setActive] = useState<number | null>(null);
  const parts = splitCitations(answer, sources.length);
  return (
    <div className="flex flex-col gap-3">
      <p className="max-w-[70ch] whitespace-pre-wrap leading-6">
        {parts.map((part, i) =>
          typeof part === "string" ? (
            <span key={i}>{part}</span>
          ) : (
            <button
              key={i}
              type="button"
              onClick={() => setActive(part.cite)}
              aria-label={`Passage ${part.cite}`}
              className="mx-0.5 rounded-sm bg-primary-soft px-1 type-caption font-medium text-primary align-baseline hover:bg-selected"
            >
              {part.cite}
            </button>
          ),
        )}
      </p>
      {sources.length > 0 && (
        <ol className="flex flex-col gap-1.5 border-l border-border pl-3" aria-label="Passages">
          {sources.map((s) => (
            <li
              key={s.number}
              className={cn(
                "rounded-md px-2 py-1.5 transition-colors duration-[var(--duration-change)]",
                active === s.number && "bg-selected",
              )}
            >
              <div className="flex flex-wrap items-center gap-x-2 type-caption text-muted-foreground">
                <Quote className="size-3.5" aria-hidden />
                <span className="font-medium text-foreground">[{s.number}] {s.speaker || "Unknown speaker"}</span>
                <Link to={`/episodes/${encodeURIComponent(s.episode_id)}?t=${Math.floor(s.start)}`} className="text-primary hover:underline">
                  {s.episode_title || s.episode_id} · <span className="tabular">{formatTimestamp(s.start)}</span>
                </Link>
                {s.podcast_name && <span>{s.podcast_name}</span>}
              </div>
              <p className="mt-0.5 type-table text-muted-foreground">{s.text}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
