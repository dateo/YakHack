import { request } from "@/lib/api";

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
};
