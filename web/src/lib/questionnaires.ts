import { request } from "@/lib/api";
import { raw } from "@/lib/analysis";

/*
 * Questionnaires per podcast (#85). Types follow runner/questionnaires.py: questions
 * stay editable until answered; then a change starts a new version.
 */

export type QuestionKind = "text" | "single" | "multiple" | "scale";

export interface Question {
  question_id?: string;
  text: string;
  kind: QuestionKind;
  required: boolean;
  options?: string[];
  low_label?: string;
  high_label?: string;
}

export interface QuestionnaireSummary {
  questionnaire_id: string;
  podcast_name: string;
  episode_ids: string[];
  title: string;
  description: string;
  questions: number;
  version: number;
  answers: number;
  results_published: boolean;
  updated_at: string;
  revision: number;
}

export interface Questionnaire {
  questionnaire_id: string;
  podcast_name: string;
  episode_ids: string[];
  title: string;
  description: string;
  questions: Question[];
  version: number;
  versions: { version: number; questions: Question[]; until: string }[];
  answers: Record<string, number>;
  results_published: boolean;
  created_at: string;
  created_by: string;
  updated_at: string;
  revision: number;
  history: { at: string; actor: string; action: string; summary: string }[];
}

export interface QuestionnaireFields {
  title: string;
  description: string;
  episode_ids: string[];
  questions: Question[];
}

export const kindLabel: Record<QuestionKind, string> = {
  text: "Free text",
  single: "Single choice",
  multiple: "Multiple choice",
  scale: "Scale 1–5",
};

export function emptyQuestion(kind: QuestionKind = "text"): Question {
  if (kind === "single" || kind === "multiple") return { text: "", kind, required: false, options: ["", ""] };
  if (kind === "scale") return { text: "", kind, required: false, low_label: "", high_label: "" };
  return { text: "", kind, required: false };
}

/** Change a question's kind, keeping its text and what still fits. */
export function withKind(question: Question, kind: QuestionKind): Question {
  const fresh = emptyQuestion(kind);
  const options = question.options && question.options.length >= 2 ? question.options : fresh.options;
  return {
    ...fresh,
    question_id: question.question_id,
    text: question.text,
    required: question.required,
    ...(fresh.options ? { options } : {}),
  };
}

/** What keeps the form from being saved, in words; the server checks the same. */
export function questionnaireProblems(fields: QuestionnaireFields): string[] {
  const problems: string[] = [];
  if (!fields.title.trim()) problems.push("The questionnaire has no title.");
  fields.questions.forEach((q, i) => {
    const n = `Question ${i + 1}`;
    if (!q.text.trim()) problems.push(`${n} has no text.`);
    if (q.kind === "single" || q.kind === "multiple") {
      const options = (q.options ?? []).map((o) => o.trim());
      if (options.some((o) => !o)) problems.push(`${n} has an empty option.`);
      else if (options.length < 2) problems.push(`${n} needs at least two options.`);
      else if (new Set(options.map((o) => o.toLowerCase())).size !== options.length) problems.push(`${n} has the same option twice.`);
    }
  });
  return problems;
}

/** Whether saving these questions starts a new version: the current one has answers and they changed. */
export function startsNewVersion(saved: Questionnaire, questions: Question[]): boolean {
  if (!(saved.answers?.[String(saved.version)] > 0)) return false;
  const clean = (qs: Question[]) => JSON.stringify(qs.map((q) => ({ ...q, text: q.text.trim() })));
  return clean(saved.questions) !== clean(questions);
}

export type AnswerValue = string | string[] | number;
export type AnswerValues = Record<string, AnswerValue>;

export interface Answer {
  answer_id: string;
  questionnaire_id: string;
  version: number;
  episode_id: string | null;
  respondent: string;
  answered_at: string;
  values: AnswerValues;
}

function isEmpty(value: AnswerValue | undefined): boolean {
  if (value === undefined || value === null) return true;
  if (typeof value === "string") return !value.trim();
  if (Array.isArray(value)) return value.length === 0;
  return false;
}

/** What keeps an answer from being sent, in words; the server checks the same. */
export function answerProblems(questions: Question[], values: AnswerValues): string[] {
  const problems = questions.flatMap((q, i) => (q.required && isEmpty(values[q.question_id ?? ""]) ? [`Question ${i + 1} needs an answer.`] : []));
  if (!problems.length && questions.every((q) => isEmpty(values[q.question_id ?? ""]))) problems.push("Answer at least one question.");
  return problems;
}

/** Only the answered questions, as the server stores them. */
export function answeredValues(values: AnswerValues): AnswerValues {
  return Object.fromEntries(
    Object.entries(values)
      .filter(([, v]) => !isEmpty(v))
      .map(([k, v]) => [k, typeof v === "string" ? v.trim() : v]),
  );
}

export interface QuestionResult {
  question_id: string;
  text: string;
  kind: QuestionKind;
  answered: number;
  options?: { option: string; count: number }[];
  scale?: { value: number; count: number }[];
  mean?: number | null;
  low_label?: string;
  high_label?: string;
  texts?: string[];
}

export interface Results {
  questionnaire_id: string;
  version: number;
  versions: number[];
  episode_id: string | null;
  answers: number;
  questions: QuestionResult[];
}

/** "2 of 5 (40 %)" */
export function share(count: number, of: number): string {
  return of ? `${count} of ${of} (${Math.round((count / of) * 100)} %)` : `${count}`;
}

const path = (id: string) => `/questionnaires/${encodeURIComponent(id)}`;

export const questionnaireApi = {
  list: (podcast?: string) =>
    request<{ questionnaires: QuestionnaireSummary[] }>(
      podcast ? `/questionnaires?podcast=${encodeURIComponent(podcast)}` : "/questionnaires",
    ).then((r) => r.questionnaires),
  get: (id: string) => request<Questionnaire>(path(id)),
  create: (podcast_name: string, fields: QuestionnaireFields) =>
    request<Questionnaire>("/questionnaires", { method: "POST", body: JSON.stringify({ podcast_name, ...fields }) }),
  update: (id: string, revision: number, fields: QuestionnaireFields) =>
    request<Questionnaire>(path(id), { method: "PUT", body: JSON.stringify({ revision, ...fields }) }),
  remove: (id: string) => request<{ deleted: boolean }>(path(id), { method: "DELETE" }),
  ownAnswer: (id: string, episodeId?: string) =>
    request<{ answer: Answer | null }>(`${path(id)}/answer${episodeId ? `?episode_id=${encodeURIComponent(episodeId)}` : ""}`).then((r) => r.answer),
  answer: (id: string, revision: number, episodeId: string | null, values: AnswerValues) =>
    request<Answer>(`${path(id)}/answer`, {
      method: "PUT",
      body: JSON.stringify({ revision, episode_id: episodeId, values: answeredValues(values) }),
    }),
  results: (id: string, version?: number, episodeId?: string) => {
    const q = new URLSearchParams();
    if (version) q.set("version", String(version));
    if (episodeId) q.set("episode_id", episodeId);
    return request<Results>(`${path(id)}/results${q.size ? `?${q.toString()}` : ""}`);
  },
  publish: (id: string, revision: number, published: boolean) =>
    request<Questionnaire>(path(id), { method: "PUT", body: JSON.stringify({ revision, results_published: published }) }),
  exportCsv: async (id: string, version: number, delimiter: "comma" | "semicolon") =>
    (await raw(`${path(id)}/answers.csv?version=${version}&delimiter=${delimiter}`)).blob(),
  withdraw: (id: string, episodeId?: string | null) =>
    request<{ withdrawn: boolean }>(`${path(id)}/answer${episodeId ? `?episode_id=${encodeURIComponent(episodeId)}` : ""}`, {
      method: "DELETE",
    }),
};
