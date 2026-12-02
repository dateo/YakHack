import { ApiError, request } from "@/lib/api";

/*
 * Analysis projects (#52): research question, corpus, a codebook draft frozen into
 * versions, AI coding runs and inductive suggestions. Types follow runner/analysis.py,
 * runner/coding.py and runner/suggestions.py.
 */

export type Unit = "segment" | "passage" | "turn";
export type Origin = "deductive" | "inductive";

export interface Category {
  id?: string;
  name: string;
  definition: string;
  anchor_example: string;
  coding_rule: string;
  origin: Origin;
}

export interface Corpus {
  podcasts: string[];
  episode_ids?: string[];
  from?: string | null;
  to?: string | null;
}

export interface FieldChange {
  field: string;
  before: unknown;
  after: unknown;
}

export interface CategoryChange {
  category_id: string;
  name: string;
  change: "added" | "changed" | "removed";
  fields: FieldChange[];
}

export interface HistoryEntry {
  at: string;
  actor: string;
  action: string;
  summary: string;
  changes: (FieldChange | CategoryChange)[];
}

export interface CodebookVersion {
  version: number;
  frozen_at: string;
  frozen_by: string;
  note: string;
  categories: Category[];
}

export interface ProjectSummary {
  project_id: string;
  title: string;
  research_question: string;
  corpus: Corpus;
  unit: Unit;
  categories: number;
  latest_version: number | null;
  updated_at: string;
  revision: number;
}

export interface Project {
  project_id: string;
  title: string;
  research_question: string;
  corpus: Corpus;
  unit: Unit;
  context_unit: number;
  model: string | null;
  created_at: string;
  created_by: string;
  updated_at: string;
  revision: number;
  draft: { categories: Category[] };
  versions: CodebookVersion[];
  history: HistoryEntry[];
}

export interface NewProject {
  title: string;
  research_question: string;
  corpus: Corpus;
  unit: Unit;
  context_unit: number;
  model?: string | null;
}

export type RunStatus = "queued" | "running" | "done" | "failed" | "cancelled" | "interrupted";

export interface Run {
  run_id: string;
  project_id: string;
  version: number;
  status: RunStatus;
  created_at: string;
  created_by: string;
  started_at: string | null;
  finished_at: string | null;
  total_units: number | null;
  done_units: number;
  failed_units: number;
  error: string | null;
  model: string;
  prompt_version: string;
  category_counts?: Record<string, number>;
}

export interface Code {
  category_id: string;
  category_name: string;
  quote: string;
  quote_found: boolean;
  confidence: number | null;
}

export interface CodedUnit {
  unit_id: string;
  episode_id: string;
  podcast_name?: string;
  episode_title?: string;
  speaker: string;
  start: number;
  end: number;
  text: string;
  status: "coded" | "failed";
  codes: Code[];
  rejected?: Code[];
  residual?: string;
}

export type SuggestionStatus = "open" | "accepted" | "discarded";

export interface Suggestion {
  suggestion_id: string;
  status: SuggestionStatus;
  name: string;
  definition: string;
  coding_rule: string;
  anchor_example: string;
  anchor_unit_id: string;
  units: { unit_id: string; episode_id: string; start: number; speaker: string; note: string }[];
  decided_by?: string;
  reason?: string;
}

export interface SuggestionSet {
  run_id: string;
  status: "generating" | "done" | "failed";
  error: string | null;
  suggestions: Suggestion[];
}

const p = (id: string) => `/analysis/projects/${encodeURIComponent(id)}`;
const post = <T,>(path: string, body: unknown = {}) => request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const analysisApi = {
  projects: () => request<{ projects: ProjectSummary[] }>("/analysis/projects").then((r) => r.projects),
  create: (body: NewProject) => post<Project>("/analysis/projects", body),
  project: (id: string) => request<Project>(p(id)),
  updateSettings: (id: string, revision: number, changes: Partial<NewProject>) =>
    request<Project>(p(id), { method: "PATCH", body: JSON.stringify({ revision, ...changes }) }),
  saveDraft: (id: string, revision: number, categories: Category[]) =>
    request<Project>(`${p(id)}/codebook`, { method: "PUT", body: JSON.stringify({ revision, categories }) }),
  freeze: (id: string, revision: number, note: string, startRun: boolean) =>
    post<Project & { started_run?: Run }>(`${p(id)}/versions`, { revision, note, start_run: startRun }),
  diff: (id: string, before: string, after: string) =>
    request<{ changes: CategoryChange[] }>(`${p(id)}/diff?before=${encodeURIComponent(before)}&after=${encodeURIComponent(after)}`),
  runs: (id: string) => request<{ runs: Run[] }>(`${p(id)}/runs`).then((r) => r.runs),
  startRun: (id: string, version: number) => post<Run>(`${p(id)}/runs`, { version }),
  run: (id: string, runId: string) => request<Run>(`${p(id)}/runs/${runId}`),
  units: (id: string, runId: string, categoryId: string | null, offset = 0, size = 50) => {
    const q = new URLSearchParams({ offset: String(offset), size: String(size) });
    if (categoryId) q.set("category_id", categoryId);
    return request<{ total: number; docs: CodedUnit[] }>(`${p(id)}/runs/${runId}/units?${q.toString()}`);
  },
  cancelRun: (id: string, runId: string) => post<Run>(`${p(id)}/runs/${runId}/cancel`),
  resumeRun: (id: string, runId: string) => post<Run>(`${p(id)}/runs/${runId}/resume`),
  suggestions: (id: string, runId: string) =>
    request<SuggestionSet>(`${p(id)}/runs/${runId}/suggestions`).catch((err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return null;
      throw err;
    }),
  suggest: (id: string, runId: string) => post<SuggestionSet>(`${p(id)}/runs/${runId}/suggestions`),
  accept: (id: string, runId: string, suggestionId: string, revision: number, edits: Partial<Category>) =>
    post<Project>(`${p(id)}/runs/${runId}/suggestions/${suggestionId}/accept`, { revision, ...edits }),
  discard: (id: string, runId: string, suggestionId: string, reason: string) =>
    post<SuggestionSet>(`${p(id)}/runs/${runId}/suggestions/${suggestionId}/discard`, { reason }),
};

// --- small pure helpers (tested) -----------------------------------------------------

export const unitLabel: Record<Unit, string> = {
  segment: "Segment (one transcript segment)",
  turn: "Speaker turn (one speaker until the next)",
  passage: "Passage (about 120 words)",
};

export function emptyCategory(origin: Origin = "deductive"): Category {
  return { name: "", definition: "", anchor_example: "", coding_rule: "", origin };
}

/** What still keeps the draft from being frozen; empty when it can be. Mirrors freeze_problems. */
export function freezeProblems(categories: Category[]): string[] {
  if (!categories.length) return ["The codebook has no categories."];
  const problems: string[] = [];
  const names = new Set<string>();
  for (const c of categories) {
    const name = c.name.trim();
    if (!name) problems.push("A category has no name.");
    else if (names.has(name.toLowerCase())) problems.push(`Two categories are called ${name}.`);
    names.add(name.toLowerCase());
    if (name && !c.definition.trim()) problems.push(`${name} has no definition.`);
  }
  return problems;
}

/** "12 of 33 units" / "starting" / "33 units, 1 failed". */
export function runProgress(run: Run): string {
  if (run.total_units == null) return run.status === "queued" ? "waiting to start" : "collecting the units";
  const failed = run.failed_units ? `, ${run.failed_units} failed` : "";
  if (run.status === "done") return `${run.total_units} units${failed}`;
  return `${run.done_units} of ${run.total_units} units${failed}`;
}

export const runTone: Record<RunStatus, "success" | "warning" | "danger" | "neutral" | "info"> = {
  queued: "info",
  running: "info",
  done: "success",
  failed: "danger",
  cancelled: "neutral",
  interrupted: "warning",
};

export function isCategoryChange(c: FieldChange | CategoryChange): c is CategoryChange {
  return (c as CategoryChange).change !== undefined;
}

/** A value from the history, as one readable line. */
export function showValue(value: unknown): string {
  if (value == null || value === "") return "–";
  if (Array.isArray(value)) return value.length ? value.map(showValue).join(", ") : "–";
  if (typeof value === "object") {
    const corpus = value as Corpus;
    if (Array.isArray(corpus.podcasts)) {
      const period = corpus.from || corpus.to ? ` (${corpus.from ?? "…"} to ${corpus.to ?? "…"})` : "";
      return corpus.podcasts.join(", ") + period;
    }
    return JSON.stringify(value);
  }
  return String(value);
}

export function fieldLabel(field: string): string {
  return field.replace(/_/g, " ");
}
