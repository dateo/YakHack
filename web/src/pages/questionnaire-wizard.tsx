import { useEffect, useState } from "react";
import { Check, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { SideSheet } from "@/components/ui/sheet";
import { Banner } from "@/components/ui/status";
import { api } from "@/lib/api";
import {
  copiedQuestions,
  previewQuestionnaire,
  starterTemplates,
  stepProblems,
  templateQuestions,
  wizardSteps,
  type WizardStep,
} from "@/lib/questionnaire-wizard";
import { emptyQuestion, kindLabel, questionnaireApi, type AnswerValues, type Question, type QuestionnaireFields } from "@/lib/questionnaires";
import { useAsync } from "@/lib/use-async";
import { cn } from "@/lib/utils";
import { AnswerForm, QuestionEditor } from "@/pages/questionnaires";

/*
 * Survey wizard: a new questionnaire in six steps (purpose, scope, start, questions,
 * try it, create). It saves through the same API as the editor; changing a
 * questionnaire later still happens in the editor.
 */

type Start = { kind: "blank" } | { kind: "template"; key: string } | { kind: "copy"; id: string };

const blank: QuestionnaireFields = { title: "", description: "", episode_ids: [], questions: [] };

function startKey(start: Start): string {
  return start.kind === "blank" ? "blank" : start.kind === "template" ? `template:${start.key}` : `copy:${start.id}`;
}

export function QuestionnaireWizard({
  open,
  podcastChoices,
  initialPodcast,
  onClose,
  onCreated,
}: {
  open: boolean;
  podcastChoices: string[];
  initialPodcast: string;
  onClose: () => void;
  onCreated: (id: string) => void;
}) {
  const [step, setStep] = useState(0);
  const [project, setProject] = useState("");
  const [fields, setFields] = useState<QuestionnaireFields>(blank);
  const [perRecording, setPerRecording] = useState(false);
  const [start, setStart] = useState<Start>({ kind: "blank" });
  const [preview, setPreview] = useState<AnswerValues>({});
  const [previewRecording, setPreviewRecording] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setStep(0);
    setProject(initialPodcast);
    setFields(blank);
    setPerRecording(false);
    setStart({ kind: "blank" });
    setPreview({});
    setPreviewRecording("");
    setError("");
  }, [open, initialPodcast]);

  const recordings = useAsync(() => (open && project ? api.episodes(project) : Promise.resolve([])), [open, project]);
  const others = useAsync(() => (open ? questionnaireApi.list() : Promise.resolve([])), [open]);

  const current: WizardStep = wizardSteps[step].key;
  const scopeProblem = perRecording && fields.episode_ids.length === 0 ? ["Tick at least one recording, or ask about the whole project."] : [];
  const problemsAt = (key: WizardStep) => [...stepProblems(key, project, fields), ...(key === "purpose" ? [] : scopeProblem)];
  const problems = problemsAt(current);
  const last = step === wizardSteps.length - 1;

  async function choose(next: Start) {
    setError("");
    setStart(next);
    try {
      let questions: Question[] = [];
      let description = "";
      if (next.kind === "template") {
        const t = starterTemplates.find((x) => x.key === next.key);
        if (t) {
          questions = templateQuestions(t);
          description = t.description;
        }
      } else if (next.kind === "copy") {
        const q = await questionnaireApi.get(next.id);
        questions = copiedQuestions(q.questions);
        description = q.description;
      }
      setFields((f) => ({ ...f, questions, description: f.description.trim() ? f.description : description }));
      setPreview({});
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function create() {
    setBusy(true);
    setError("");
    try {
      const saved = await questionnaireApi.create(project, { ...fields, episode_ids: perRecording ? fields.episode_ids : [] });
      onCreated(saved.questionnaire_id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const setQuestion = (i: number, q: Question) => setFields((f) => ({ ...f, questions: f.questions.map((old, j) => (j === i ? q : old)) }));
  const move = (i: number, by: number) =>
    setFields((f) => {
      const qs = [...f.questions];
      [qs[i], qs[i + by]] = [qs[i + by], qs[i]];
      return { ...f, questions: qs };
    });

  const previewQ = previewQuestionnaire(project, { ...fields, episode_ids: perRecording ? fields.episode_ids : [] });
  const recordingTitle = (id: string) => recordings.data?.find((r) => r.episode_id === id)?.title ?? id;

  return (
    <SideSheet
      open={open}
      onClose={onClose}
      title="New questionnaire"
      description={`Step ${step + 1} of ${wizardSteps.length}: ${wizardSteps[step].label}`}
      footer={
        <>
          <Button className="mr-auto" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          {step > 0 && (
            <Button onClick={() => setStep(step - 1)} disabled={busy}>
              <ChevronLeft aria-hidden /> Back
            </Button>
          )}
          {last ? (
            <Button variant="primary" onClick={create} disabled={busy || problems.length > 0}>
              <Check aria-hidden /> Create questionnaire
            </Button>
          ) : (
            <Button variant="primary" onClick={() => setStep(step + 1)} disabled={problems.length > 0}>
              Next <ChevronRight aria-hidden />
            </Button>
          )}
        </>
      }
    >
      <ol aria-label="Steps" className="mb-4 flex flex-wrap gap-1">
        {wizardSteps.map((s, i) => {
          const reachable = i <= step || problemsAt(wizardSteps[i - 1].key).length === 0;
          return (
            <li key={s.key}>
              <button
                type="button"
                aria-current={i === step ? "step" : undefined}
                disabled={!reachable || busy}
                onClick={() => setStep(i)}
                className={cn(
                  "rounded-sm px-2 py-0.5 type-caption",
                  i === step ? "bg-primary-soft text-primary" : "text-muted-foreground hover:bg-accent disabled:opacity-50 disabled:hover:bg-transparent",
                )}
              >
                {i + 1}. {s.label}
              </button>
            </li>
          );
        })}
      </ol>
      {error && <Banner>{error}</Banner>}

      {current === "purpose" && (
        <div className="flex flex-col gap-4">
          <p className="max-w-prose text-muted-foreground">What do you want to learn, and from whom? The title and description are what respondents read first.</p>
          <Field id="w-project" label="Project">
            <Select id="w-project" value={project} onChange={(e) => { setProject(e.target.value); setFields((f) => ({ ...f, episode_ids: [] })); }}>
              <option value="">Choose a project</option>
              {podcastChoices.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="w-title" label="Title">
            <Input id="w-title" value={fields.title} maxLength={200} onChange={(e) => setFields({ ...fields, title: e.target.value })} />
          </Field>
          <Field id="w-description" label="Description" help="Shown above the questions: why you ask, and how long it takes.">
            <Textarea id="w-description" value={fields.description} maxLength={4000} onChange={(e) => setFields({ ...fields, description: e.target.value })} />
          </Field>
        </div>
      )}

      {current === "scope" && (
        <fieldset className="flex flex-col gap-3">
          <legend className="type-label">What is it about?</legend>
          <label className="flex items-start gap-2" htmlFor="w-scope-project">
            <input id="w-scope-project" type="radio" name="w-scope" className="mt-0.5 size-4 accent-[var(--brand)]" checked={!perRecording} onChange={() => setPerRecording(false)} />
            <span>
              <span className="type-label">The whole project</span>
              <span className="block type-caption text-muted-foreground">Everyone who may see {project} answers once.</span>
            </span>
          </label>
          <label className="flex items-start gap-2" htmlFor="w-scope-recordings">
            <input id="w-scope-recordings" type="radio" name="w-scope" className="mt-0.5 size-4 accent-[var(--brand)]" checked={perRecording} onChange={() => setPerRecording(true)} />
            <span>
              <span className="type-label">Single recordings</span>
              <span className="block type-caption text-muted-foreground">Respondents answer once for each recording they choose.</span>
            </span>
          </label>
          {perRecording && (
            <div className="flex max-h-60 flex-col gap-1 overflow-y-auto pl-6">
              {recordings.data?.length === 0 && <p className="text-muted-foreground">{project} has no recordings yet.</p>}
              {recordings.data?.map((r) => (
                <Checkbox
                  key={r.episode_id}
                  id={`w-rec-${r.episode_id}`}
                  label={r.title}
                  checked={fields.episode_ids.includes(r.episode_id)}
                  onChange={(e) =>
                    setFields((f) => ({
                      ...f,
                      episode_ids: e.target.checked ? [...f.episode_ids, r.episode_id] : f.episode_ids.filter((x) => x !== r.episode_id),
                    }))
                  }
                />
              ))}
            </div>
          )}
        </fieldset>
      )}

      {current === "start" && (
        <fieldset className="flex flex-col gap-3">
          <legend className="type-label">Start from</legend>
          {fields.questions.length > 0 && <p className="type-caption text-muted-foreground">Choosing another start replaces the questions you have so far.</p>}
          <StartOption id="w-start-blank" checked={start.kind === "blank"} onChoose={() => void choose({ kind: "blank" })} title="A blank questionnaire" about="Write every question yourself." />
          {starterTemplates.map((t) => (
            <StartOption
              key={t.key}
              id={`w-start-${t.key}`}
              checked={startKey(start) === `template:${t.key}`}
              onChoose={() => void choose({ kind: "template", key: t.key })}
              title={t.title}
              about={`${t.about} ${t.questions.length} questions.`}
            />
          ))}
          {(others.data?.length ?? 0) > 0 && (
            <Field id="w-copy" label="Or copy the questions of an existing questionnaire">
              <Select
                id="w-copy"
                value={start.kind === "copy" ? start.id : ""}
                onChange={(e) => void (e.target.value ? choose({ kind: "copy", id: e.target.value }) : choose({ kind: "blank" }))}
              >
                <option value="">Choose a questionnaire</option>
                {others.data?.map((q) => (
                  <option key={q.questionnaire_id} value={q.questionnaire_id}>
                    {q.title} ({q.podcast_name}, {q.questions === 1 ? "1 question" : `${q.questions} questions`})
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </fieldset>
      )}

      {current === "questions" && (
        <section className="flex flex-col gap-3" aria-label="Questions">
          {fields.questions.map((q, i) => (
            <QuestionEditor
              key={`${startKey(start)}-${i}`}
              index={i}
              question={q}
              count={fields.questions.length}
              onChange={(next) => setQuestion(i, next)}
              onMove={(by) => move(i, by)}
              onRemove={() => setFields((f) => ({ ...f, questions: f.questions.filter((_, j) => j !== i) }))}
            />
          ))}
          <div>
            <Button disabled={fields.questions.length >= 50} onClick={() => setFields((f) => ({ ...f, questions: [...f.questions, emptyQuestion()] }))}>
              <Plus aria-hidden /> Add a question
            </Button>
          </div>
        </section>
      )}

      {current === "preview" && (
        <div className="flex flex-col gap-4">
          <Banner tone="info">This is what respondents see. Try it: nothing you enter here is saved.</Banner>
          <AnswerForm
            questionnaire={previewQ}
            episodes={previewQ.episode_ids.map((id) => ({ id, title: recordingTitle(id) }))}
            episode={previewRecording}
            onEpisode={setPreviewRecording}
            values={preview}
            onChange={setPreview}
          />
        </div>
      )}

      {current === "create" && (
        <div className="flex flex-col gap-3">
          <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
            <dt className="type-label">Project</dt>
            <dd>{project}</dd>
            <dt className="type-label">Title</dt>
            <dd>{fields.title}</dd>
            <dt className="type-label">About</dt>
            <dd>{perRecording ? (fields.episode_ids.length === 1 ? "1 recording" : `${fields.episode_ids.length} recordings, answered one at a time`) : "the whole project"}</dd>
            <dt className="type-label">Questions</dt>
            <dd>
              {fields.questions.length}, {fields.questions.filter((q) => q.required).length} required
              <span className="block type-caption text-muted-foreground">
                {Object.entries(
                  fields.questions.reduce<Record<string, number>>((acc, q) => ({ ...acc, [kindLabel[q.kind]]: (acc[kindLabel[q.kind]] ?? 0) + 1 }), {}),
                )
                  .map(([k, n]) => `${n} × ${k}`)
                  .join(" · ")}
              </span>
            </dd>
          </dl>
          <p className="max-w-prose text-muted-foreground">
            Everyone who may see {project} can answer as soon as you create it; only signed-in YakHack users answer. You can change the questions
            freely until the first answer arrives; after that a change starts a new version.
          </p>
        </div>
      )}

      {problems.length > 0 && current !== "purpose" && (
        <ul className="mt-3 type-caption text-muted-foreground">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
    </SideSheet>
  );
}

function StartOption({ id, checked, onChoose, title, about }: { id: string; checked: boolean; onChoose: () => void; title: string; about: string }) {
  return (
    <label className="flex items-start gap-2" htmlFor={id}>
      <input id={id} type="radio" name="w-start" className="mt-0.5 size-4 accent-[var(--brand)]" checked={checked} onChange={onChoose} />
      <span>
        <span className="type-label">{title}</span>
        <span className="block type-caption text-muted-foreground">{about}</span>
      </span>
    </label>
  );
}
