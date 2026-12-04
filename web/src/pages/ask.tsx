import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUp, Bookmark, MessageSquareText, MessageSquarePlus, Square, X } from "lucide-react";
import { Page } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Banner, EmptyState, Spinner } from "@/components/ui/status";
import { AnswerSurface, createAnswerProcessor } from "@/a2ui/answer-surface";
import { postEventStream } from "@/a2ui/stream";
import { api, type Scope } from "@/lib/api";
import { useAsync } from "@/lib/use-async";

/*
 * Questions over the transcripts, after the dateo ConversationThread:
 * the person's question in a brand bubble on the right, the answer as a
 * full-width document with its cited passages, the composer at the bottom.
 * Each answer is an A2UI surface streamed from POST /chat/stream and rendered
 * with YakHack's answer catalog. The scope is in the URL.
 */

interface Turn {
  id: number;
  question: string;
  scopeLabel: string;
  /** the scope it was asked in; earlier turns count as context only within the same scope */
  scopeKey: string;
  /** the finished answer text, sent back as conversation history */
  answer?: string;
  surfaceId?: string;
  error?: string;
  stopped?: boolean;
}

const EXAMPLES = [
  "What were the main arguments in the latest recording?",
  "When did the hosts talk about artificial intelligence?",
  "Which guests disagreed with the hosts, and on what?",
];

export function AskPage() {
  const [params, setParams] = useSearchParams();
  const podcast = params.get("podcast") ?? "";
  const episodeId = params.get("episode") ?? "";
  const episodeTitle = params.get("title") ?? "";
  const scope: Scope = episodeId ? "episode" : podcast ? "podcast" : "global";
  const scopeLabel = episodeId ? episodeTitle || "this recording" : podcast || "all projects";

  const podcasts = useAsync(() => api.podcasts(), []);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  // A suggested follow-up question (A2UI action "ask") is asked like a typed one.
  const askRef = useRef<(q: string) => void>(() => undefined);
  const processor = useMemo(() => createAnswerProcessor((action) => askRef.current(action.question)), []);
  const scopeKey = `${scope}|${podcast}|${episodeId}`;
  const abortRef = useRef<AbortController | null>(null);
  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turns.length, busy]);

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const id = Date.now();
    // the last few finished answers in this scope give the model the conversation so far
    const history = turns
      .filter((t) => t.scopeKey === scopeKey && t.answer && !t.error)
      .slice(-3)
      .map((t) => ({ question: t.question, answer: t.answer! }));
    setTurns((t) => [...t, { id, question: q, scopeLabel, scopeKey }]);
    setDraft("");
    setBusy(true);
    const timer = setTimeout(() => setSlow(true), 300);
    const controller = new AbortController();
    abortRef.current = controller;
    const patch = (p: Partial<Turn>) => setTurns((t) => t.map((turn) => (turn.id === id ? { ...turn, ...p } : turn)));
    try {
      await postEventStream(
        "/api/chat/stream",
        { question: q, scope, podcast_name: podcast || undefined, episode_id: episodeId || undefined, history },
        (message) => {
          const errors = processor.processMessagesWithErrors([message]);
          if (errors.length) console.warn("A2UI message rejected", errors);
          const m = message as { createSurface?: { surfaceId?: string }; updateDataModel?: { path?: string; value?: unknown } };
          if (m.createSurface?.surfaceId) patch({ surfaceId: m.createSurface.surfaceId });
          const data = m.updateDataModel;
          if (data?.path === "/answer" && typeof data.value === "string") patch({ answer: data.value });
          if (data?.path === "/step" && (data.value as { state?: string })?.state === "failed") patch({ answer: undefined });
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error).name === "AbortError") patch({ stopped: true });
      else patch({ error: err instanceof Error ? err.message : String(err) });
    } finally {
      clearTimeout(timer);
      abortRef.current = null;
      setBusy(false);
      setSlow(false);
    }
  }

  askRef.current = (q: string) => void ask(q);

  function newConversation() {
    abortRef.current?.abort();
    setTurns([]);
    setDraft("");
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
    <Page
      title="Ask"
      breadcrumb="Questions over the transcripts"
      actions={
        <>
          <Button variant="secondary" asChild>
            <Link to={podcast ? `/ask/saved?podcast=${encodeURIComponent(podcast)}` : "/ask/saved"}>
              <Bookmark aria-hidden /> Saved answers
            </Link>
          </Button>
          {turns.length > 0 && (
            <Button onClick={newConversation}>
              <MessageSquarePlus aria-hidden /> New conversation
            </Button>
          )}
        </>
      }
    >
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
              Ask about what was said in the recordings. Every answer quotes the passages it rests on, with speaker and time. Questions and answers are saved, and everyone who may see the quoted projects can read them.
            </EmptyState>
          )}
          {turns.map((turn) => (
            <article key={turn.id} className="flex flex-col gap-3">
              <div className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-primary px-3 py-2 text-primary-foreground md:max-w-[44rem]">
                {turn.question}
              </div>
              <div className="type-caption text-subtle-foreground">About {turn.scopeLabel}</div>
              {turn.surfaceId && <AnswerSurface processor={processor} surfaceId={turn.surfaceId} />}
              {turn.stopped && <p className="type-caption text-muted-foreground">Stopped{turn.surfaceId ? "" : " before an answer"}.</p>}
              {turn.error && (
                <Banner>
                  {turn.error} Ask again, or narrow the question to one project.
                </Banner>
              )}
              {!turn.surfaceId && !turn.error && !turn.stopped && slow && <Spinner label="Searching the transcripts…" />}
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
                  <button type="button" aria-label="Ask about the whole project instead" onClick={() => setPodcast(podcast)}>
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
                  <option value="">All projects</option>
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
              {busy ? (
                <Button variant="danger-outline" size="icon" aria-label="Stop" title="Stop" onClick={() => abortRef.current?.abort()}>
                  <Square aria-hidden />
                </Button>
              ) : (
                <Button variant="primary" size="icon" aria-label="Send" title="Send" disabled={!draft.trim()} onClick={() => void ask(draft)}>
                  <ArrowUp aria-hidden />
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>
    </Page>
  );
}
