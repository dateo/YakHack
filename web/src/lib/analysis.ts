import { ApiError, request, type Statement } from "@/lib/api";
import { authHeaders, reportUnauthorized } from "@/lib/auth";

/*
 * Analysis projects (#52): research question, corpus, a codebook draft frozen into
 * versions, AI coding runs and inductive suggestions. Types follow runner/analysis.py,
 * runner/coding.py and runner/suggestions.py.
 */

export type Unit = "segment" | "passage" | "turn";
export type Origin = "deductive" | "inductive";

export interface Example {
  text: string;
  reason?: string;
  source?: { run_id?: string; unit_id?: string; episode_id?: string; start?: number; reviewer?: string };
  added_by?: string;
  added_at?: string;
}

export interface Category {
  id?: string;
  name: string;
  definition: string;
  anchor_example: string;
  coding_rule: string;
  origin: Origin;
  /** from reviewed codings (#53): the newest few go into the coding prompt */
  examples?: Example[];
  counter_examples?: Example[];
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
  prompt?: PromptSettings;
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
  /** how quotes are cited in exports: APA 7 or a German author-date style (#54) */
  citation_style?: "apa" | "de";
  created_at: string;
  created_by: string;
  updated_at: string;
  revision: number;
  draft: { categories: Category[]; prompt?: PromptSettings };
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
  citation_style?: "apa" | "de";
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

export interface Sample {
  sample_id: string;
  run_id: string;
  version: number;
  size: number;
  seed: number;
  unit_ids: string[];
  created_at: string;
  created_by: string;
}

export interface SampleUnit {
  unit_id: string;
  episode_id: string;
  episode_title?: string;
  speaker: string;
  start: number;
  text: string;
}

export interface SampleDetail extends Sample {
  categories: Category[];
  units: SampleUnit[];
  my_codings: Record<string, string[]>;
}

export interface Comparison {
  a: string;
  b: string;
  n: number;
  kappa: number | null;
  /** 95 % percentile bootstrap interval over the units; null when too few units carry the category */
  kappa_low?: number | null;
  kappa_high?: number | null;
  /** Krippendorff's alpha, nominal; null when every value is the same */
  alpha?: number | null;
  observed: number | null;
  both: number;
  only_a: number;
  only_b: number;
  neither: number;
  strength: string;
}

export interface Agreement {
  units: number;
  coded_by: Record<string, number>;
  target?: number;
  categories: { category_id: string; name: string; comparisons: Comparison[]; below_target?: boolean; note?: string }[];
}

export interface RunSettings {
  run_id: string;
  version: number;
  model: string;
  prompt_version: string;
  unit: string;
  context_unit: number;
}

export interface RunComparison {
  a: RunSettings;
  b: RunSettings;
  settings_changed: string[];
  common_units: number;
  only_a: number;
  only_b: number;
  identical: number | null;
  target: number;
  categories: ({ category_id: string; name: string; in: "both" | "a" | "b"; below_target?: boolean } & Partial<Comparison>)[];
  changed: { unit_id: string; episode_id: string; episode_title?: string; start: number; speaker: string; text: string; a: string[]; b: string[] }[];
  changed_total: number;
}

export type Verdict = "accepted" | "rejected" | "added";
export type ReviewState = "open" | "reviewed" | "accepted" | "corrected" | "rejected";

export interface Decision {
  category_id: string;
  verdict: Verdict;
  reason: string;
}

export interface Review {
  unit_id: string;
  decisions: Decision[];
  reviewer: string;
  reviewed_at: string;
  final_category_ids: string[];
  history: { decisions: Decision[]; reviewer: string; reviewed_at: string; final_category_ids: string[] }[];
}

export interface ReviewItem extends CodedUnit {
  review: Review | null;
  state: Exclude<ReviewState, "reviewed">;
  lowest_confidence: number | null;
  category_ids: string[];
}

export interface ReviewQueue {
  total: number;
  units: ReviewItem[];
  categories: Category[];
  episodes: { episode_id: string; title: string }[];
  summary: {
    coded_units: number;
    reviewed: number;
    categories: { category_id: string; name: string; accepted: number; rejected: number; added: number }[];
  };
}

export interface ReviewFilter {
  category_id?: string;
  episode_id?: string;
  state?: ReviewState;
  max_confidence?: number;
  include_uncoded?: boolean;
  offset?: number;
}

export interface PromptSettings {
  coding_guidance: string;
  suggestion_guidance: string;
  language: string;
}

export interface PromptPart {
  kind: "fixed" | "guidance" | "material";
  key?: string;
  text: string;
}

export interface PromptsView {
  version: string;
  settings: PromptSettings;
  coding: { prompt_version: string; parts: PromptPart[] };
  suggestions: { prompt_version: string; parts: PromptPart[] };
  read_only: { summary: { prompt_version: string; text: string }; support_check: { prompt_version: string; text: string }; note: string };
}

export type HypothesisVerdict = "supports" | "contradicts" | "neutral" | "irrelevant" | "no_evidence" | "failed";

export interface JudgedPassage {
  segment_id: string;
  episode_id: string;
  episode_title?: string;
  podcast_name?: string;
  speaker: string;
  start: number;
  text: string;
  judgement: { verdict: HypothesisVerdict; quote: string; reason: string; claimed?: string };
}

export interface SideCounts {
  supports: number;
  contradicts: number;
  neutral: number;
}

export interface HypothesisCheck {
  hypothesis_id: string;
  statement: string;
  status: "running" | "done" | "failed";
  step: string;
  done: number;
  total: number;
  created_at: string;
  created_by: string;
  error: string | null;
  model: string;
  queries?: string[];
  passages?: JudgedPassage[];
  counts?: { total: SideCounts; episodes: (SideCounts & { episode_id: string; title?: string })[]; speakers: (SideCounts & { speaker: string })[] };
  summary?: string;
  /** the summary of both sides, checked against its passages like a recording's summary */
  summary_statements?: Statement[];
}

/** Fetch with sign-in but without JSON handling, for CSV download and upload. */
export async function raw(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...init, headers: { ...authHeaders(), ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError(0, "The YakHack server could not be reached. Check that it is running.");
  }
  if (res.status === 401) reportUnauthorized();
  if (!res.ok) {
    let detail = "";
    try {
      detail = (await res.json())?.detail ?? "";
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail || `The server answered ${res.status}.`);
  }
  return res;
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
  samples: (id: string, runId: string) => request<{ samples: Sample[] }>(`${p(id)}/runs/${runId}/samples`).then((r) => r.samples),
  drawSample: (id: string, runId: string, size: number) => post<Sample>(`${p(id)}/runs/${runId}/samples`, { size }),
  sample: (id: string, runId: string, sampleId: string) => request<SampleDetail>(`${p(id)}/runs/${runId}/samples/${sampleId}`),
  codeUnit: (id: string, runId: string, sampleId: string, unitId: string, categoryIds: string[]) =>
    request<unknown>(`${p(id)}/runs/${runId}/samples/${sampleId}/codings/${encodeURIComponent(unitId)}`, {
      method: "PUT",
      body: JSON.stringify({ category_ids: categoryIds }),
    }),
  exportCsv: async (id: string, runId: string, sampleId: string) =>
    (await raw(`${p(id)}/runs/${runId}/samples/${sampleId}/export.csv`)).blob(),
  importCsv: async (id: string, runId: string, sampleId: string, file: File, coder: string) => {
    const form = new FormData();
    form.append("file", file);
    if (coder.trim()) form.append("coder", coder.trim());
    return (await raw(`${p(id)}/runs/${runId}/samples/${sampleId}/import`, { method: "POST", body: form })).json() as Promise<{
      coder: string;
      units: number;
    }>;
  },
  reviewQueue: (id: string, runId: string, f: ReviewFilter) => {
    const q = new URLSearchParams({ size: "50", offset: String(f.offset ?? 0) });
    if (f.category_id) q.set("category_id", f.category_id);
    if (f.episode_id) q.set("episode_id", f.episode_id);
    if (f.state) q.set("state", f.state);
    if (f.max_confidence != null) q.set("max_confidence", String(f.max_confidence));
    if (f.include_uncoded) q.set("include_uncoded", "true");
    return request<ReviewQueue>(`${p(id)}/runs/${runId}/review?${q.toString()}`);
  },
  review: (id: string, runId: string, unitId: string, decisions: Decision[]) =>
    request<Review>(`${p(id)}/runs/${runId}/review/${encodeURIComponent(unitId)}`, {
      method: "PUT",
      body: JSON.stringify({ decisions }),
    }),
  learn: (id: string, runId: string, unitId: string, categoryId: string, kind: "example" | "counter_example") =>
    post<Project>(`${p(id)}/runs/${runId}/review/${encodeURIComponent(unitId)}/learn`, { category_id: categoryId, kind }),
  prompts: (id: string, version: string) => request<PromptsView>(`${p(id)}/prompts?version=${encodeURIComponent(version)}`),
  savePrompt: (id: string, revision: number, settings: PromptSettings) =>
    request<Project>(`${p(id)}/prompt`, { method: "PUT", body: JSON.stringify({ revision, ...settings }) }),
  exportCodings: async (id: string, runId: string, delimiter: "comma" | "semicolon") =>
    (await raw(`${p(id)}/runs/${runId}/export.csv?delimiter=${delimiter}`)).blob(),
  exportQdpx: async (id: string, runId: string) => (await raw(`${p(id)}/runs/${runId}/export.qdpx`)).blob(),
  methodAppendix: async (id: string, lang: "en" | "de") => (await raw(`${p(id)}/appendix.md?lang=${lang}`)).blob(),
  exportStatements: async (id: string, delimiter: "comma" | "semicolon") =>
    (await raw(`${p(id)}/statements.csv?delimiter=${delimiter}`)).blob(),
  hypotheses: (id: string) => request<{ hypotheses: HypothesisCheck[] }>(`${p(id)}/hypotheses`).then((r) => r.hypotheses),
  hypothesis: (id: string, hid: string) => request<HypothesisCheck>(`${p(id)}/hypotheses/${hid}`),
  checkHypothesis: (id: string, statement: string) => post<HypothesisCheck>(`${p(id)}/hypotheses`, { statement }),
  compare: (id: string, a: string, b: string) =>
    request<RunComparison>(`${p(id)}/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  agreement: (id: string, runId: string, sampleId: string) =>
    request<Agreement>(`${p(id)}/runs/${runId}/samples/${sampleId}/agreement`),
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
  if (Array.isArray(value)) {
    if (!value.length) return "–";
    if (value.every((v) => v && typeof v === "object" && "text" in v)) {
      return value.map((v) => `“${(v as Example).text}”${(v as Example).reason ? ` (${(v as Example).reason})` : ""}`).join("; ");
    }
    return value.map(showValue).join(", ");
  }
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

/** "0.62 (substantial), 95 % CI 0.41–0.80" / "not defined (agreement 100 %)". */
export function kappaText(c: Comparison): string {
  if (c.n === 0) return "no units coded by both";
  if (c.kappa === null) return `not defined (agreement ${Math.round((c.observed ?? 0) * 100)} %)`;
  const ci = c.kappa_low != null && c.kappa_high != null ? `, 95 % CI ${c.kappa_low.toFixed(2)}–${c.kappa_high.toFixed(2)}` : "";
  return `${c.kappa.toFixed(2)} (${c.strength})${ci}`;
}

/** Krippendorff's alpha, or a dash where it is not defined. */
export function alphaText(c: Comparison): string {
  return c.alpha == null ? "–" : c.alpha.toFixed(2);
}

/**
 * Wilson score interval (95 %) for k of n: better than "share ± 2 SE" for small n
 * and shares near 0 or 1. Returns [low, high] as shares, or null without passages.
 */
export function wilson(k: number, n: number, z = 1.96): [number, number] | null {
  if (n <= 0) return null;
  const p = k / n;
  const denom = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / denom;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / denom;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}

/** "12 of 40 (30 %, 95 % CI 18–45 %)" */
export function shareText(k: number, n: number): string {
  const ci = wilson(k, n);
  if (!ci) return `${k} of ${n}`;
  const pct = (x: number) => Math.round(x * 100);
  return `${k} of ${n} (${pct(k / n)} %, 95 % CI ${pct(ci[0])}–${pct(ci[1])} %)`;
}

/** The decisions a review form produces: per AI code accepted/rejected, plus added categories. */
export function decisionsFrom(
  aiCodes: string[],
  verdicts: Record<string, "accepted" | "rejected" | undefined>,
  reasons: Record<string, string>,
  added: string[],
): { decisions: Decision[]; problem: string } {
  const decisions: Decision[] = [];
  for (const id of aiCodes) {
    const v = verdicts[id];
    if (v) decisions.push({ category_id: id, verdict: v, reason: (reasons[id] ?? "").trim() });
  }
  for (const id of added) decisions.push({ category_id: id, verdict: "added", reason: (reasons[id] ?? "").trim() });
  if (!decisions.length) return { decisions, problem: "Decide on at least one code, or add a category." };
  const unreasoned = decisions.find((d) => d.verdict === "rejected" && !d.reason);
  if (unreasoned) return { decisions, problem: "Say why a rejected code does not fit." };
  return { decisions, problem: "" };
}
