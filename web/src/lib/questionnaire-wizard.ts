import { questionnaireProblems, type Question, type Questionnaire, type QuestionnaireFields } from "@/lib/questionnaires";

/*
 * Survey wizard (slice 2 of the questionnaire plan): the steps a new questionnaire
 * goes through, the starter templates, and what keeps each step from going on.
 * It builds the same QuestionnaireFields the editor saves; the API is unchanged.
 */

export type WizardStep = "purpose" | "scope" | "start" | "questions" | "preview" | "create";

export const wizardSteps: { key: WizardStep; label: string }[] = [
  { key: "purpose", label: "Purpose" },
  { key: "scope", label: "Scope" },
  { key: "start", label: "Start from" },
  { key: "questions", label: "Questions" },
  { key: "preview", label: "Try it" },
  { key: "create", label: "Create" },
];

export interface StarterTemplate {
  key: string;
  title: string;
  /** who answers it and when, shown when choosing */
  about: string;
  description: string;
  questions: Question[];
}

export const starterTemplates: StarterTemplate[] = [
  {
    key: "session-feedback",
    title: "Feedback after an interview or focus group",
    about: "Participants, right after a session: how it went for them, and what they want to add.",
    description: "Thank you for taking part. These questions take about two minutes.",
    questions: [
      { text: "How comfortable did you feel during the session?", kind: "scale", required: true, low_label: "not at all", high_label: "very" },
      { text: "How clear were the questions?", kind: "scale", required: true, low_label: "unclear", high_label: "very clear" },
      { text: "Was there enough time to say what you wanted?", kind: "single", required: false, options: ["Yes", "Partly", "No"] },
      { text: "Is there anything you would like to add or correct?", kind: "text", required: false },
    ],
  },
  {
    key: "course-evaluation",
    title: "Short course evaluation",
    about: "Students, after a recorded lecture or seminar session.",
    description: "Your answers help to improve the course.",
    questions: [
      { text: "How much did you learn in this session?", kind: "scale", required: true, low_label: "nothing", high_label: "a lot" },
      { text: "How well was the session organised?", kind: "scale", required: true, low_label: "poorly", high_label: "very well" },
      { text: "What helped you most?", kind: "multiple", required: false, options: ["Lecture", "Discussion", "Exercises", "Materials"] },
      { text: "What should change next time?", kind: "text", required: false },
    ],
  },
  {
    key: "transcript-check",
    title: "Transcript quality check",
    about: "Team members, about single recordings: is the transcript good enough to analyse?",
    description: "Read or listen to a part of the recording and compare it with the transcript.",
    questions: [
      { text: "How accurate is the transcript?", kind: "scale", required: true, low_label: "many errors", high_label: "almost none" },
      { text: "Are the speakers named correctly?", kind: "single", required: true, options: ["Yes", "Mostly", "No"] },
      { text: "Which problems did you notice?", kind: "multiple", required: false, options: ["Wrong words", "Missing passages", "Wrong speaker", "Wrong times"] },
      { text: "Where exactly? Give the time and what is wrong.", kind: "text", required: false },
    ],
  },
];

/** Questions of another questionnaire, as new questions: ids dropped, so they get new ones when saved. */
export function copiedQuestions(questions: Question[]): Question[] {
  return questions.map((q) => {
    const copy: Question = { ...q, ...(q.options ? { options: [...q.options] } : {}) };
    delete copy.question_id;
    return copy;
  });
}

/** A template's questions, as new questions the wizard may change without touching the template. */
export function templateQuestions(template: StarterTemplate): Question[] {
  return copiedQuestions(template.questions);
}

/** What keeps a step from going on, in words. Later steps also need the earlier ones. */
export function stepProblems(step: WizardStep, project: string, fields: QuestionnaireFields): string[] {
  const purpose = [...(project ? [] : ["Choose a project."]), ...(fields.title.trim() ? [] : ["The questionnaire has no title."])];
  if (step === "purpose" || step === "scope" || step === "start") return purpose;
  const questions = fields.questions.length
    ? questionnaireProblems(fields).filter((p) => !p.startsWith("The questionnaire has no title"))
    : ["Add at least one question."];
  return [...purpose, ...questions];
}

/** The questionnaire as respondents will see it, for trying it out before it exists. */
export function previewQuestionnaire(project: string, fields: QuestionnaireFields): Questionnaire {
  return {
    questionnaire_id: "preview",
    podcast_name: project,
    episode_ids: fields.episode_ids,
    title: fields.title,
    description: fields.description,
    questions: fields.questions.map((q, i) => ({ ...q, question_id: `preview-${i}` })),
    version: 1,
    versions: [],
    answers: {},
    results_published: false,
    created_at: "",
    created_by: "",
    updated_at: "",
    revision: 0,
    history: [],
  };
}
