import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, BarChart3, ClipboardList, Download, PenLine, Plus, Trash2, X } from "lucide-react";
import { Page } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { ConfirmDialog, SideSheet } from "@/components/ui/sheet";
import { Banner, Chip, EmptyState, Skeleton } from "@/components/ui/status";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  answerProblems,
  emptyQuestion,
  kindLabel,
  questionnaireApi,
  questionnaireProblems,
  share,
  startsNewVersion,
  withKind,
  type Answer,
  type AnswerValue,
  type AnswerValues,
  type Question,
  type QuestionKind,
  type Questionnaire,
  type QuestionnaireFields,
  type QuestionnaireSummary,
  type QuestionResult,
} from "@/lib/questionnaires";
import { useAsync } from "@/lib/use-async";
import { QuestionnaireWizard } from "@/pages/questionnaire-wizard";

/*
 * Questionnaires per podcast (#85, slice 1): editors create and edit them; everyone
 * who may see the podcast reads them. Answering and results follow in later slices.
 */

export function QuestionnairesPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const podcast = params.get("podcast") ?? "";
  const podcasts = useAsync(() => api.podcasts(), []);
  const list = useAsync(() => questionnaireApi.list(podcast || undefined), [podcast]);
  const [open, setOpen] = useState<string | "new" | null>(null);
  const [answering, setAnswering] = useState<string | null>(null);
  const [showing, setShowing] = useState<string | null>(null);
  const [wizard, setWizard] = useState(false);

  return (
    <Page
      title="Questionnaires"
      breadcrumb="Feedback"
      actions={
        can("editor") && (
          <Button variant="primary" onClick={() => setWizard(true)}>
            <Plus aria-hidden /> New questionnaire
          </Button>
        )
      }
    >
      <p className="max-w-prose text-muted-foreground">
        A questionnaire asks about one project, or some of its recordings. Everyone who may see the project can answer;
        answering again replaces your answer. Questions can be changed freely until the first answer arrives; after that
        a change starts a new version, so every answer keeps the questions it answered.
      </p>
      <div className="max-w-xs">
        <Field id="q-filter" label="Project">
          <Select
            id="q-filter"
            value={podcast}
            onChange={(e) => setParams(e.target.value ? { podcast: e.target.value } : {})}
          >
            <option value="">All projects</option>
            {podcasts.data?.map((p) => (
              <option key={p.podcast_name} value={p.podcast_name}>
                {p.podcast_name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      {list.error && <Banner>{list.error.message}</Banner>}
      {list.slow && !list.data && <Skeleton className="h-24" />}
      {list.data && list.data.length === 0 && (
        <EmptyState icon={ClipboardList} title="No questionnaires yet">
          {can("editor") ? "Create one to ask participants about a project." : "Editors can create one for a project."}
        </EmptyState>
      )}
      <QuestionnaireList
        items={list.data ?? []}
        onOpen={setOpen}
        onAnswer={setAnswering}
        onResults={(q) => (can("reviewer") || q.results_published ? setShowing : undefined)}
      />
      <ResultsSheet id={showing} onClose={() => setShowing(null)} onChanged={() => list.reload()} />
      <AnswerSheet id={answering} onClose={() => setAnswering(null)} onChanged={() => list.reload()} />
      <QuestionnaireWizard
        open={wizard}
        podcastChoices={podcasts.data?.map((p) => p.podcast_name) ?? []}
        initialPodcast={podcast}
        onClose={() => setWizard(false)}
        onCreated={() => list.reload()}
      />
      <QuestionnaireSheet
        id={open}
        podcastChoices={podcasts.data?.map((p) => p.podcast_name) ?? []}
        initialPodcast={podcast}
        editable={can("editor")}
        onClose={() => setOpen(null)}
        onChanged={() => list.reload()}
      />
    </Page>
  );
}

export function QuestionnaireList({
  items,
  onOpen,
  onAnswer,
  onResults,
}: {
  items: QuestionnaireSummary[];
  onOpen: (id: string) => void;
  onAnswer?: (id: string) => void;
  /** offered when the person may see the results (reviewers, or published) and there are answers */
  onResults?: (q: QuestionnaireSummary) => ((id: string) => void) | undefined;
}) {
  return (
    <ul className="flex flex-col gap-2">
      {items.map((q) => (
        <li key={q.questionnaire_id} className="flex items-stretch gap-2 rounded-md border border-border bg-card">
          <button
            type="button"
            onClick={() => onOpen(q.questionnaire_id)}
            className="block min-w-0 flex-1 rounded-l-md px-4 py-3 text-left hover:bg-accent"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="type-object-title">{q.title}</span>
              <span className="type-caption text-muted-foreground">changed {formatDate(q.updated_at)}</span>
            </div>
            {q.description && <p className="mt-1 line-clamp-2 text-muted-foreground">{q.description}</p>}
            <div className="mt-2 flex flex-wrap gap-1">
              <Chip>{q.podcast_name}</Chip>
              {q.episode_ids.length > 0 && <Chip>{q.episode_ids.length === 1 ? "1 recording" : `${q.episode_ids.length} recordings`}</Chip>}
              <Chip>{q.questions === 1 ? "1 question" : `${q.questions} questions`}</Chip>
              <Chip>version {q.version}</Chip>
              <Chip>{q.answers === 1 ? "1 answer" : `${q.answers} answers`}</Chip>
              {q.results_published && <Chip>results published</Chip>}
            </div>
          </button>
          <div className="flex flex-col items-stretch justify-center gap-1 py-2 pr-3">
            {onAnswer && q.questions > 0 && (
              <Button onClick={() => onAnswer(q.questionnaire_id)}>
                <PenLine aria-hidden /> Answer
              </Button>
            )}
            {q.answers > 0 && onResults?.(q) && (
              <Button onClick={() => onResults(q)?.(q.questionnaire_id)}>
                <BarChart3 aria-hidden /> Results
              </Button>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

const blank: QuestionnaireFields = { title: "", description: "", episode_ids: [], questions: [] };

function QuestionnaireSheet({
  id,
  podcastChoices,
  initialPodcast,
  editable,
  onClose,
  onChanged,
}: {
  id: string | "new" | null;
  podcastChoices: string[];
  initialPodcast: string;
  editable: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const isNew = id === "new";
  const saved = useAsync(() => (id && !isNew ? questionnaireApi.get(id) : Promise.resolve(undefined)), [id]);
  const [podcast, setPodcast] = useState("");
  const [fields, setFields] = useState<QuestionnaireFields>(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const current: Questionnaire | undefined = isNew || saved.data?.questionnaire_id !== id ? undefined : saved.data;

  useEffect(() => {
    setError("");
    if (isNew) {
      setPodcast(initialPodcast);
      setFields(blank);
    } else if (current) {
      setPodcast(current.podcast_name);
      setFields({ title: current.title, description: current.description, episode_ids: current.episode_ids, questions: current.questions });
    }
  }, [id, current, isNew, initialPodcast]);

  const episodes = useAsync(() => (podcast && editable ? api.episodes(podcast) : Promise.resolve([])), [podcast, editable]);
  const problems = questionnaireProblems(fields);
  const newVersion = current ? startsNewVersion(current, fields.questions) : false;

  async function save() {
    setBusy(true);
    setError("");
    try {
      if (isNew) await questionnaireApi.create(podcast, fields);
      else if (current) await questionnaireApi.update(current.questionnaire_id, current.revision, fields);
      onChanged();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!current) return;
    setBusy(true);
    try {
      await questionnaireApi.remove(current.questionnaire_id);
      setConfirmDelete(false);
      onChanged();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const setQuestion = (i: number, q: Question) =>
    setFields((f) => ({ ...f, questions: f.questions.map((old, j) => (j === i ? q : old)) }));
  const move = (i: number, by: number) =>
    setFields((f) => {
      const qs = [...f.questions];
      [qs[i], qs[i + by]] = [qs[i + by], qs[i]];
      return { ...f, questions: qs };
    });

  return (
    <SideSheet
      open={id !== null}
      onClose={onClose}
      title={isNew ? "New questionnaire" : (current?.title ?? "Questionnaire")}
      description={current ? `${current.podcast_name} · version ${current.version} · created by ${current.created_by}` : undefined}
      footer={
        editable && (
          <>
            {current && (
              <Button variant="danger-outline" className="mr-auto" onClick={() => setConfirmDelete(true)} disabled={busy}>
                <Trash2 aria-hidden /> Delete
              </Button>
            )}
            <Button onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={save} disabled={busy || problems.length > 0 || (isNew && !podcast)}>
              {isNew ? "Create" : "Save"}
            </Button>
          </>
        )
      }
    >
      {saved.error && <Banner>{saved.error.message}</Banner>}
      {error && <Banner>{error}</Banner>}
      {!editable && current && <QuestionnaireView questionnaire={current} />}
      {editable && (isNew || current) && (
        <div className="flex flex-col gap-4">
          {isNew ? (
            <Field id="q-podcast" label="Project">
              <Select id="q-podcast" value={podcast} onChange={(e) => { setPodcast(e.target.value); setFields((f) => ({ ...f, episode_ids: [] })); }}>
                <option value="">Choose a project</option>
                {podcastChoices.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
          <Field id="q-title" label="Title">
            <Input id="q-title" value={fields.title} maxLength={200} onChange={(e) => setFields({ ...fields, title: e.target.value })} />
          </Field>
          <Field id="q-description" label="Description" help="Shown above the questions.">
            <Textarea id="q-description" value={fields.description} maxLength={4000} onChange={(e) => setFields({ ...fields, description: e.target.value })} />
          </Field>
          {podcast && (episodes.data?.length ?? 0) > 0 && (
            <fieldset className="flex flex-col gap-1">
              <legend className="type-label">Recordings</legend>
              <p className="type-caption text-muted-foreground">None ticked: the questionnaire is about the whole project.</p>
              <div className="flex max-h-40 flex-col gap-1 overflow-y-auto">
                {episodes.data?.map((ep) => (
                  <Checkbox
                    key={ep.episode_id}
                    id={`q-ep-${ep.episode_id}`}
                    label={ep.title}
                    checked={fields.episode_ids.includes(ep.episode_id)}
                    onChange={(e) =>
                      setFields((f) => ({
                        ...f,
                        episode_ids: e.target.checked ? [...f.episode_ids, ep.episode_id] : f.episode_ids.filter((x) => x !== ep.episode_id),
                      }))
                    }
                  />
                ))}
              </div>
            </fieldset>
          )}
          <section className="flex flex-col gap-3" aria-label="Questions">
            <h3 className="type-section-title">Questions</h3>
            {fields.questions.map((q, i) => (
              <QuestionEditor
                key={q.question_id ?? `new-${i}`}
                index={i}
                question={q}
                count={fields.questions.length}
                onChange={(next) => setQuestion(i, next)}
                onMove={(by) => move(i, by)}
                onRemove={() => setFields((f) => ({ ...f, questions: f.questions.filter((_, j) => j !== i) }))}
              />
            ))}
            <div>
              <Button onClick={() => setFields((f) => ({ ...f, questions: [...f.questions, emptyQuestion()] }))}>
                <Plus aria-hidden /> Add a question
              </Button>
            </div>
          </section>
          {newVersion && (
            <Banner tone="info">
              Version {current?.version} already has answers. Saving keeps it as it is and starts version {(current?.version ?? 0) + 1}.
            </Banner>
          )}
          {problems.length > 0 && fields.questions.length > 0 && (
            <ul className="type-caption text-muted-foreground">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      <ConfirmDialog
        open={confirmDelete}
        title="Delete this questionnaire?"
        confirmLabel="Delete"
        danger
        busy={busy}
        onConfirm={remove}
        onCancel={() => setConfirmDelete(false)}
      >
        {current && current.version > 1 ? "Its questions and all earlier versions are deleted." : "Its questions are deleted."}
      </ConfirmDialog>
    </SideSheet>
  );
}

export function QuestionEditor({
  index,
  question,
  count,
  onChange,
  onMove,
  onRemove,
}: {
  index: number;
  question: Question;
  count: number;
  onChange: (q: Question) => void;
  onMove: (by: number) => void;
  onRemove: () => void;
}) {
  const id = `q-${index}`;
  const options = question.options ?? [];
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border p-3" data-testid="question">
      <div className="flex items-center justify-between gap-2">
        <span className="type-label">Question {index + 1}</span>
        <div className="flex gap-1">
          <Button variant="ghost" size="icon-sm" aria-label="Move up" title="Move up" disabled={index === 0} onClick={() => onMove(-1)}>
            <ArrowUp aria-hidden />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Move down" title="Move down" disabled={index === count - 1} onClick={() => onMove(1)}>
            <ArrowDown aria-hidden />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Remove question" title="Remove question" onClick={onRemove}>
            <Trash2 aria-hidden />
          </Button>
        </div>
      </div>
      <Field id={`${id}-text`} label="Question">
        <Input id={`${id}-text`} value={question.text} maxLength={1000} onChange={(e) => onChange({ ...question, text: e.target.value })} />
      </Field>
      <div className="flex flex-wrap items-end gap-3">
        <Field id={`${id}-kind`} label="Kind">
          <Select id={`${id}-kind`} value={question.kind} onChange={(e) => onChange(withKind(question, e.target.value as QuestionKind))}>
            {(Object.keys(kindLabel) as QuestionKind[]).map((k) => (
              <option key={k} value={k}>
                {kindLabel[k]}
              </option>
            ))}
          </Select>
        </Field>
        <Checkbox
          id={`${id}-required`}
          label="Answer required"
          checked={question.required}
          onChange={(e) => onChange({ ...question, required: e.target.checked })}
        />
      </div>
      {(question.kind === "single" || question.kind === "multiple") && (
        <fieldset className="flex flex-col gap-1">
          <legend className="type-label">Options</legend>
          {options.map((o, j) => (
            <div key={j} className="flex gap-1">
              <Input
                aria-label={`Option ${j + 1}`}
                value={o}
                maxLength={200}
                onChange={(e) => onChange({ ...question, options: options.map((x, k) => (k === j ? e.target.value : x)) })}
              />
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={`Remove option ${j + 1}`}
                title="Remove option"
                disabled={options.length <= 2}
                onClick={() => onChange({ ...question, options: options.filter((_, k) => k !== j) })}
              >
                <X aria-hidden />
              </Button>
            </div>
          ))}
          <div>
            <Button size="sm" disabled={options.length >= 20} onClick={() => onChange({ ...question, options: [...options, ""] })}>
              <Plus aria-hidden /> Add an option
            </Button>
          </div>
        </fieldset>
      )}
      {question.kind === "scale" && (
        <div className="grid grid-cols-2 gap-2">
          <Field id={`${id}-low`} label="1 means">
            <Input id={`${id}-low`} value={question.low_label ?? ""} maxLength={60} placeholder="not at all" onChange={(e) => onChange({ ...question, low_label: e.target.value })} />
          </Field>
          <Field id={`${id}-high`} label="5 means">
            <Input id={`${id}-high`} value={question.high_label ?? ""} maxLength={60} placeholder="very much" onChange={(e) => onChange({ ...question, high_label: e.target.value })} />
          </Field>
        </div>
      )}
    </div>
  );
}

/** Read-only view for viewers and reviewers. */
export function QuestionnaireView({ questionnaire }: { questionnaire: Questionnaire }) {
  return (
    <div className="flex flex-col gap-3">
      {questionnaire.description && <p className="whitespace-pre-line">{questionnaire.description}</p>}
      {questionnaire.questions.length === 0 && <p className="text-muted-foreground">No questions yet.</p>}
      <ol className="flex list-decimal flex-col gap-2 pl-5">
        {questionnaire.questions.map((q) => (
          <li key={q.question_id}>
            <span>{q.text}</span>
            {q.required && <span className="text-muted-foreground"> (required)</span>}
            <div className="type-caption text-muted-foreground">
              {kindLabel[q.kind]}
              {q.options && `: ${q.options.join(" · ")}`}
              {q.kind === "scale" && (q.low_label || q.high_label) && `: 1 ${q.low_label || "…"}, 5 ${q.high_label || "…"}`}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

// --- answering (#85, slice 2) -------------------------------------------------------

function AnswerSheet({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const questionnaire = useAsync(() => (id ? questionnaireApi.get(id) : Promise.resolve(undefined)), [id]);
  // useAsync keeps the previous questionnaire while the next one loads: never show or answer that one
  const q = questionnaire.data?.questionnaire_id === id ? questionnaire.data : undefined;
  const episodeIds = q?.episode_ids ?? [];
  const episodes = useAsync(
    () => (q && episodeIds.length ? api.episodes(q.podcast_name) : Promise.resolve([])),
    [q?.questionnaire_id, episodeIds.join(",")],
  );
  const [episode, setEpisode] = useState("");
  const [values, setValues] = useState<AnswerValues>({});
  const [existing, setExisting] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setEpisode(episodeIds.length === 1 ? episodeIds[0] : "");
    setDone("");
    setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q?.questionnaire_id]);

  const needsEpisode = episodeIds.length > 0;
  useEffect(() => {
    setValues({});
    setExisting(null);
    if (!q || (needsEpisode && !episode)) return;
    let cancelled = false;
    questionnaireApi
      .ownAnswer(q.questionnaire_id, episode || undefined)
      .then((a) => {
        if (cancelled) return;
        setExisting(a);
        setValues(a?.values ?? {});
      })
      .catch((err: unknown) => !cancelled && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      cancelled = true;
    };
  }, [q, episode, needsEpisode]);

  const problems = q ? answerProblems(q.questions, values) : [];

  async function send() {
    if (!q) return;
    setBusy(true);
    setError("");
    try {
      const saved = await questionnaireApi.answer(q.questionnaire_id, q.revision, episode || null, values);
      setExisting(saved);
      setDone(existing ? "Your answer was replaced." : "Thank you, your answer was saved.");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function withdraw() {
    if (!q) return;
    setBusy(true);
    setError("");
    try {
      await questionnaireApi.withdraw(q.questionnaire_id, episode || null);
      setExisting(null);
      setValues({});
      setDone("Your answer was withdrawn.");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SideSheet
      open={id !== null}
      onClose={onClose}
      title={q ? q.title : "Answer"}
      description={q ? `${q.podcast_name} · version ${q.version}` : undefined}
      footer={
        q && (
          <>
            {existing && (
              <Button variant="danger-outline" className="mr-auto" onClick={withdraw} disabled={busy}>
                Withdraw my answer
              </Button>
            )}
            <Button onClick={onClose} disabled={busy}>
              Close
            </Button>
            <Button variant="primary" onClick={send} disabled={busy || problems.length > 0 || (needsEpisode && !episode)}>
              {existing ? "Replace my answer" : "Send answer"}
            </Button>
          </>
        )
      }
    >
      {questionnaire.error && <Banner>{questionnaire.error.message}</Banner>}
      {error && <Banner>{error}</Banner>}
      {done && <Banner tone="info">{done}</Banner>}
      {q && (
        <AnswerForm
          questionnaire={q}
          episodes={(episodes.data ?? []).filter((e) => episodeIds.includes(e.episode_id)).map((e) => ({ id: e.episode_id, title: e.title }))}
          episode={episode}
          onEpisode={setEpisode}
          values={values}
          onChange={setValues}
          answeredAt={existing?.answered_at}
        />
      )}
    </SideSheet>
  );
}

export function AnswerForm({
  questionnaire,
  episodes,
  episode,
  onEpisode,
  values,
  onChange,
  answeredAt,
}: {
  questionnaire: Questionnaire;
  episodes: { id: string; title: string }[];
  episode: string;
  onEpisode: (id: string) => void;
  values: AnswerValues;
  onChange: (values: AnswerValues) => void;
  answeredAt?: string;
}) {
  const set = (qid: string, value: AnswerValue | undefined) => {
    const next = { ...values };
    if (value === undefined) delete next[qid];
    else next[qid] = value;
    onChange(next);
  };
  const needsEpisode = questionnaire.episode_ids.length > 0;
  return (
    <div className="flex flex-col gap-4">
      {questionnaire.description && <p className="whitespace-pre-line">{questionnaire.description}</p>}
      {needsEpisode && (
        <Field id="a-episode" label="Recording" help="This questionnaire asks about single recordings: answer for one at a time.">
          <Select id="a-episode" value={episode} onChange={(e) => onEpisode(e.target.value)}>
            <option value="">Choose a recording</option>
            {questionnaire.episode_ids.map((eid) => (
              <option key={eid} value={eid}>
                {episodes.find((e) => e.id === eid)?.title ?? eid}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {answeredAt && <p className="type-caption text-muted-foreground">You answered on {formatDate(answeredAt)}. Sending again replaces it.</p>}
      {(!needsEpisode || episode) &&
        questionnaire.questions.map((question, i) => {
          const qid = question.question_id ?? String(i);
          const value = values[qid];
          const label = `${i + 1}. ${question.text}${question.required ? " *" : ""}`;
          if (question.kind === "text")
            return (
              <Field key={qid} id={`a-${qid}`} label={label}>
                <Textarea id={`a-${qid}`} maxLength={4000} value={typeof value === "string" ? value : ""} onChange={(e) => set(qid, e.target.value)} />
              </Field>
            );
          if (question.kind === "single" || question.kind === "multiple") {
            const chosen = Array.isArray(value) ? value : typeof value === "string" ? [value] : [];
            return (
              <fieldset key={qid} className="flex flex-col gap-1">
                <legend className="type-label">{label}</legend>
                {(question.options ?? []).map((option, j) => (
                  <label key={option} className="flex items-center gap-2" htmlFor={`a-${qid}-${j}`}>
                    <input
                      id={`a-${qid}-${j}`}
                      type={question.kind === "single" ? "radio" : "checkbox"}
                      name={`a-${qid}`}
                      className="size-4 accent-[var(--brand)]"
                      checked={chosen.includes(option)}
                      onChange={(e) =>
                        question.kind === "single"
                          ? set(qid, option)
                          : set(qid, e.target.checked ? [...chosen, option] : chosen.filter((o) => o !== option))
                      }
                    />
                    {option}
                  </label>
                ))}
                {question.kind === "single" && !question.required && chosen.length > 0 && (
                  <div>
                    <Button size="sm" variant="ghost" onClick={() => set(qid, undefined)}>
                      Clear
                    </Button>
                  </div>
                )}
              </fieldset>
            );
          }
          return (
            <fieldset key={qid} className="flex flex-col gap-1">
              <legend className="type-label">{label}</legend>
              <div className="flex flex-wrap items-center gap-3">
                {question.low_label && <span className="type-caption text-muted-foreground">1 = {question.low_label}</span>}
                {[1, 2, 3, 4, 5].map((n) => (
                  <label key={n} className="flex items-center gap-1" htmlFor={`a-${qid}-${n}`}>
                    <input
                      id={`a-${qid}-${n}`}
                      type="radio"
                      name={`a-${qid}`}
                      className="size-4 accent-[var(--brand)]"
                      checked={value === n}
                      onChange={() => set(qid, n)}
                    />
                    {n}
                  </label>
                ))}
                {question.high_label && <span className="type-caption text-muted-foreground">5 = {question.high_label}</span>}
              </div>
            </fieldset>
          );
        })}
      <p className="type-caption text-muted-foreground">* needs an answer. Your answer is stored with your name and the time.</p>
    </div>
  );
}

// --- results (#85, slice 3) ---------------------------------------------------------

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function ResultsSheet({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const questionnaire = useAsync(() => (id ? questionnaireApi.get(id) : Promise.resolve(undefined)), [id]);
  const q = questionnaire.data?.questionnaire_id === id ? questionnaire.data : undefined;
  const [version, setVersion] = useState<number | undefined>();
  const [episode, setEpisode] = useState("");
  useEffect(() => {
    setVersion(undefined);
    setEpisode("");
  }, [id]);
  const results = useAsync(
    () => (id ? questionnaireApi.results(id, version, episode || undefined) : Promise.resolve(undefined)),
    [id, version, episode],
  );
  const r = results.data?.questionnaire_id === id ? results.data : undefined;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function publish(published: boolean) {
    if (!q) return;
    setBusy(true);
    setError("");
    try {
      await questionnaireApi.publish(q.questionnaire_id, q.revision, published);
      questionnaire.reload();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function exportCsv(delimiter: "comma" | "semicolon") {
    if (!q || !r) return;
    try {
      download(await questionnaireApi.exportCsv(q.questionnaire_id, r.version, delimiter), `questionnaire-${q.questionnaire_id}-v${r.version}.csv`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <SideSheet open={id !== null} onClose={onClose} title={q ? `Results: ${q.title}` : "Results"} description={q?.podcast_name}>
      {(questionnaire.error || results.error) && <Banner>{(questionnaire.error ?? results.error)?.message}</Banner>}
      {error && <Banner>{error}</Banner>}
      {q && r && (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-end gap-3">
            {r.versions.length > 1 && (
              <Field id="r-version" label="Version">
                <Select id="r-version" value={r.version} onChange={(e) => setVersion(Number(e.target.value))}>
                  {r.versions.map((v) => (
                    <option key={v} value={v}>
                      Version {v}
                      {v === q.version ? " (current)" : ""}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            {q.episode_ids.length > 1 && (
              <Field id="r-episode" label="Recording">
                <Select id="r-episode" value={episode} onChange={(e) => setEpisode(e.target.value)}>
                  <option value="">All recordings</option>
                  {q.episode_ids.map((eid) => (
                    <option key={eid} value={eid}>
                      {eid}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
          </div>
          {can("reviewer") && (
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" onClick={() => exportCsv("comma")} disabled={!r.answers}>
                <Download aria-hidden /> Answers as CSV
              </Button>
              <Button size="sm" onClick={() => exportCsv("semicolon")} disabled={!r.answers}>
                <Download aria-hidden /> (Excel ;)
              </Button>
              <span className="type-caption text-muted-foreground">With who answered and when; for reviewers and editors only.</span>
            </div>
          )}
          {can("editor") && (
            <Checkbox
              id="r-publish"
              label="Viewers see these results"
              help="Counts and free-text answers, without names. Reviewers and editors always see them."
              checked={q.results_published}
              disabled={busy}
              onChange={(e) => publish(e.target.checked)}
            />
          )}
          <ResultsView questions={r.questions} answers={r.answers} />
        </div>
      )}
    </SideSheet>
  );
}

export function ResultsView({ questions, answers }: { questions: QuestionResult[]; answers: number }) {
  if (!answers) return <p className="text-muted-foreground">No answers to this version yet.</p>;
  return (
    <div className="flex flex-col gap-4">
      <p>{answers === 1 ? "1 answer" : `${answers} answers`}</p>
      {questions.map((question, i) => (
        <section key={question.question_id} className="flex flex-col gap-1.5" aria-label={question.text}>
          <h3 className="type-label">
            {i + 1}. {question.text}
          </h3>
          <p className="type-caption text-muted-foreground">answered by {share(question.answered, answers)}</p>
          {question.options && <Bars rows={question.options.map((o) => ({ label: o.option, count: o.count }))} of={question.answered} />}
          {question.scale && (
            <>
              <p>
                Mean {question.mean ?? "–"}
                {(question.low_label || question.high_label) && (
                  <span className="text-muted-foreground">
                    {" "}
                    (1 = {question.low_label || "…"}, 5 = {question.high_label || "…"})
                  </span>
                )}
              </p>
              <Bars rows={question.scale.map((s) => ({ label: String(s.value), count: s.count }))} of={question.answered} />
            </>
          )}
          {question.texts && (
            <ul className="flex flex-col gap-1">
              {question.texts.map((t, j) => (
                <li key={j} className="whitespace-pre-line rounded-md bg-muted px-3 py-2">
                  {t}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}

function Bars({ rows, of }: { rows: { label: string; count: number }[]; of: number }) {
  return (
    <table className="w-full type-body">
      <tbody>
        {rows.map((row) => (
          <tr key={row.label}>
            <th scope="row" className="w-1/3 py-0.5 pr-2 text-left font-normal">
              {row.label}
            </th>
            <td className="py-0.5">
              <div className="flex items-center gap-2">
                <div className="h-3 rounded-sm bg-primary" style={{ width: `${of ? (row.count / of) * 100 : 0}%`, minWidth: row.count ? 4 : 0 }} aria-hidden />
                <span className="type-caption text-muted-foreground">{share(row.count, of)}</span>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
