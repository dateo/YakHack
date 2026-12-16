/*
 * YakHack's A2UI answer catalog: the components an answer surface may use,
 * implemented with dateo tokens. The server (runner/a2ui.py) lays them out and
 * binds every value to the data model; only this catalog is registered, so an
 * answer can contain nothing else. Agent messages are data: components render
 * text as text, never as HTML.
 */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { CircleCheckBig, ClipboardList, CornerDownRight, Loader2, Quote, TriangleAlert } from "lucide-react";
import { createComponentImplementation, useA2uiSurface } from "@a2ui/react";
import { ActionSchema, Catalog, ChildListSchema, DynamicNumberSchema, DynamicStringSchema, DynamicValueSchema } from "@a2ui/web_core/v1_0";
import { CHANGED } from "@/lib/evidence";
import type { Statement } from "@/lib/api";
import { formatTimestamp, splitCitations } from "@/lib/format";
import { cn } from "@/lib/utils";
import { SummaryStatements } from "@/pages/library";

/** Must match runner/a2ui.py CATALOG_ID. */
export const CATALOG_ID = "https://yakhack.dateo.dev/a2ui/catalogs/answers/v1";

type ChildRef = string | { id: string; basePath?: string };
type BuildChild = (id: string, basePath?: string) => ReactNode;

function renderChildren(children: unknown, buildChild: BuildChild): ReactNode[] {
  if (!Array.isArray(children)) return [];
  return (children as ChildRef[]).map((child, i) =>
    typeof child === "string" ? (
      <span key={child} className="contents">
        {buildChild(child)}
      </span>
    ) : (
      <span key={`${child.id}-${child.basePath ?? i}`} className="contents">
        {buildChild(child.id, child.basePath)}
      </span>
    ),
  );
}

function passageDomId(surfaceId: string | undefined, n: number) {
  return `${surfaceId ?? "answer"}-passage-${n}`;
}

const AnswerCard = createComponentImplementation(
  { name: "AnswerCard", schema: z.object({ children: ChildListSchema }) },
  ({ props, buildChild }) => <div className="flex flex-col gap-3">{renderChildren(props.children, buildChild)}</div>,
);

const StepLine = createComponentImplementation(
  { name: "StepLine", schema: z.object({ text: DynamicStringSchema, state: DynamicStringSchema }) },
  ({ props }) => {
    const state = String(props.state ?? "running");
    const Icon = state === "done" ? CircleCheckBig : state === "failed" ? TriangleAlert : Loader2;
    return (
      <p
        className={cn(
          "flex items-start gap-1.5 type-caption",
          state === "failed" ? "text-danger" : "text-muted-foreground",
        )}
        role={state === "failed" ? "alert" : undefined}
      >
        <Icon
          className={cn("mt-px size-3.5 shrink-0", state === "running" && "animate-spin", state === "done" && "text-success")}
          aria-hidden
        />
        <span className={cn(state === "running" && "animate-pulse")}>{String(props.text ?? "")}</span>
      </p>
    );
  },
);

const AnswerText = createComponentImplementation(
  { name: "AnswerText", schema: z.object({ text: DynamicStringSchema, passageCount: DynamicNumberSchema.optional() }) },
  ({ props }) => {
    const surface = useA2uiSurface();
    const text = String(props.text ?? "");
    if (!text) return null;
    const parts = splitCitations(text, Number(props.passageCount ?? 0));
    const jump = (n: number) => jumpToPassage(surface?.id, n);
    return (
      <p className="max-w-[70ch] whitespace-pre-wrap leading-6">
        {parts.map((part, i) =>
          typeof part === "string" ? (
            <span key={i}>{part}</span>
          ) : (
            <button
              key={i}
              type="button"
              onClick={() => jump(part.cite)}
              aria-label={`Passage ${part.cite}`}
              className="mx-0.5 rounded-sm bg-primary-soft px-1 align-baseline type-caption font-medium text-primary hover:bg-selected"
            >
              {part.cite}
            </button>
          ),
        )}
      </p>
    );
  },
);

/** Highlights passage [n] under the answer, where the citation buttons lead. */
function jumpToPassage(surfaceId: string | undefined, n: number) {
  const el = document.getElementById(passageDomId(surfaceId, n));
  el?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  el?.classList.add("bg-selected");
  setTimeout(() => el?.classList.remove("bg-selected"), 1200);
}

/**
 * The answer checked sentence by sentence (accuracy plan, slice 2): the same badges,
 * details and legend as a recording's summary; a source is the passage [n] below.
 */
const AnswerCheck = createComponentImplementation(
  { name: "AnswerCheck", schema: z.object({ statements: DynamicValueSchema.optional(), judge: DynamicStringSchema.optional() }) },
  ({ props }) => {
    const surface = useA2uiSurface();
    const statements = Array.isArray(props.statements) ? (props.statements as Statement[]) : [];
    if (statements.length === 0) return null;
    return (
      <section aria-label="Automatic check" className="rounded-md border border-border px-3 py-2" data-testid="answer-check">
        <h3 className="type-label">Checked sentence by sentence</h3>
        <SummaryStatements
          statements={statements}
          judge={props.judge ? String(props.judge) : undefined}
          source={(e) => (
            <button
              type="button"
              onClick={() => jumpToPassage(surface?.id, e.passage ?? 0)}
              aria-label={`Passage ${e.passage}`}
              data-changed={e.changed || undefined}
              title={`${e.changed ? `This passage is ${CHANGED}. ` : ""}${e.snapped ? "Found nearby (not cited by the model). " : ""}${e.speaker || "Unknown speaker"}: \u201c${e.quote}\u201d`}
              className={cn(
                "ml-1 rounded-sm bg-primary-soft px-1 align-baseline type-caption font-medium text-primary hover:bg-selected",
                e.snapped && "border border-dashed border-primary",
                e.changed && "text-warning line-through",
              )}
            >
              {e.passage}
            </button>
          )}
        />
      </section>
    );
  },
);

const PassageList = createComponentImplementation(
  { name: "PassageList", schema: z.object({ children: ChildListSchema }) },
  ({ props, buildChild }) => {
    const items = renderChildren(props.children, buildChild);
    if (items.length === 0) return null;
    return (
      <ol className="flex flex-col gap-1.5 border-l border-border pl-3" aria-label="Passages">
        {items}
      </ol>
    );
  },
);

const Passage = createComponentImplementation(
  {
    name: "Passage",
    schema: z.object({
      number: DynamicNumberSchema,
      speaker: DynamicStringSchema,
      start: DynamicNumberSchema,
      end: DynamicNumberSchema.optional(),
      text: DynamicStringSchema,
      episodeTitle: DynamicStringSchema.optional(),
      episodeId: DynamicStringSchema,
      podcastName: DynamicStringSchema.optional(),
      /** "questionnaire_answer" (#85): what someone wrote in a questionnaire, not said in an episode */
      kind: DynamicStringSchema.optional(),
      question: DynamicStringSchema.optional(),
      questionnaireTitle: DynamicStringSchema.optional(),
      /** "yes": a saved answer's passage the current transcript no longer has */
      changed: DynamicStringSchema.optional(),
    }),
  },
  ({ props }) => {
    const surface = useA2uiSurface();
    const [open, setOpen] = useState(false);
    const n = Number(props.number ?? 0);
    const start = Number(props.start ?? 0);
    const text = String(props.text ?? "");
    const long = text.length > 280;
    return (
      <li id={passageDomId(surface?.id, n)} className="list-none rounded-md px-2 py-1.5 transition-colors duration-[var(--duration-change)]">
        {props.kind === "questionnaire_answer" ? (
          <div className="flex flex-wrap items-center gap-x-2 type-caption text-muted-foreground">
            <ClipboardList className="size-3.5" aria-hidden />
            <span className="font-medium text-foreground">[{n}] Questionnaire answer</span>
            <Link to={`/questionnaires?podcast=${encodeURIComponent(String(props.podcastName ?? ""))}`} className="text-primary hover:underline">
              {String(props.questionnaireTitle || "Questionnaire")}
            </Link>
            {props.podcastName ? <span>{String(props.podcastName)}</span> : null}
            {props.question ? <span className="w-full">Question: {String(props.question)}</span> : null}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-x-2 type-caption text-muted-foreground">
            <Quote className="size-3.5" aria-hidden />
            <span className="font-medium text-foreground">
              [{n}] {String(props.speaker || "Unknown speaker")}
            </span>
            <Link to={`/episodes/${encodeURIComponent(String(props.episodeId ?? ""))}?t=${Math.floor(start)}`} className="text-primary hover:underline">
              {String(props.episodeTitle || props.episodeId || "")} · <span className="tabular">{formatTimestamp(start)}</span>
            </Link>
            {props.podcastName ? <span>{String(props.podcastName)}</span> : null}
          </div>
        )}
        {props.changed === "yes" && <p className="type-caption text-warning">This passage is {CHANGED}.</p>}
        <p className="mt-0.5 type-table text-muted-foreground">
          {long && !open ? `${text.slice(0, 280).trimEnd()}…` : text}
          {long && (
            <button type="button" className="ml-1 text-primary hover:underline" onClick={() => setOpen((o) => !o)}>
              {open ? "Show less" : "Show more"}
            </button>
          )}
        </p>
      </li>
    );
  },
);

const FollowUpList = createComponentImplementation(
  { name: "FollowUpList", schema: z.object({ children: ChildListSchema }) },
  ({ props, buildChild }) => {
    const items = renderChildren(props.children, buildChild);
    if (items.length === 0) return null;
    return (
      <div className="flex flex-col gap-1.5">
        <p className="type-caption text-muted-foreground">Ask next</p>
        <ul className="flex flex-wrap gap-2" aria-label="Suggested follow-up questions">
          {items}
        </ul>
      </div>
    );
  },
);

/** A suggested question; choosing it sends the server-declared action (name "ask", context.question). */
const FollowUp = createComponentImplementation(
  { name: "FollowUp", schema: z.object({ text: DynamicStringSchema, action: ActionSchema }) },
  ({ props }) => {
    const text = String(props.text ?? "");
    if (!text) return null;
    return (
      <li className="list-none">
        <button
          type="button"
          onClick={() => void props.action?.()}
          className="inline-flex max-w-full items-start gap-1.5 rounded-md border border-input bg-card px-2.5 py-1 text-left type-table hover:bg-accent"
        >
          <CornerDownRight className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
          <span>{text}</span>
        </button>
      </li>
    );
  },
);

export const answerCatalog = new Catalog(CATALOG_ID, "1.0", [AnswerCard, StepLine, AnswerText, AnswerCheck, PassageList, Passage, FollowUpList, FollowUp]);
