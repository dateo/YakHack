import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ClipboardList, Plus, Trash2, X } from "lucide-react";
import { Page } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { ConfirmDialog, SideSheet } from "@/components/ui/sheet";
import { Banner, Chip, EmptyState, Skeleton } from "@/components/ui/status";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  emptyQuestion,
  kindLabel,
  questionnaireApi,
  questionnaireProblems,
  startsNewVersion,
  withKind,
  type Question,
  type QuestionKind,
  type Questionnaire,
  type QuestionnaireFields,
  type QuestionnaireSummary,
} from "@/lib/questionnaires";
import { useAsync } from "@/lib/use-async";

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

  return (
    <Page
      title="Questionnaires"
      breadcrumb="Listener feedback"
      actions={
        can("editor") && (
          <Button variant="primary" onClick={() => setOpen("new")}>
            <Plus aria-hidden /> New questionnaire
          </Button>
        )
      }
    >
      <p className="max-w-prose text-muted-foreground">
        A questionnaire asks about one podcast, or some of its episodes. Questions can be changed freely until the first
        answer arrives; after that a change starts a new version, so every answer keeps the questions it answered.
      </p>
      <div className="max-w-xs">
        <Field id="q-filter" label="Podcast">
          <Select
            id="q-filter"
            value={podcast}
            onChange={(e) => setParams(e.target.value ? { podcast: e.target.value } : {})}
          >
            <option value="">All podcasts</option>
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
          {can("editor") ? "Create one to ask listeners about a podcast." : "Editors can create one for a podcast."}
        </EmptyState>
      )}
      <QuestionnaireList items={list.data ?? []} onOpen={setOpen} />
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

export function QuestionnaireList({ items, onOpen }: { items: QuestionnaireSummary[]; onOpen: (id: string) => void }) {
  return (
    <ul className="flex flex-col gap-2">
      {items.map((q) => (
        <li key={q.questionnaire_id}>
          <button
            type="button"
            onClick={() => onOpen(q.questionnaire_id)}
            className="block w-full rounded-md border border-border bg-card px-4 py-3 text-left hover:bg-accent"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="type-object-title">{q.title}</span>
              <span className="type-caption text-muted-foreground">changed {formatDate(q.updated_at)}</span>
            </div>
            {q.description && <p className="mt-1 line-clamp-2 text-muted-foreground">{q.description}</p>}
            <div className="mt-2 flex flex-wrap gap-1">
              <Chip>{q.podcast_name}</Chip>
              {q.episode_ids.length > 0 && <Chip>{q.episode_ids.length === 1 ? "1 episode" : `${q.episode_ids.length} episodes`}</Chip>}
              <Chip>{q.questions === 1 ? "1 question" : `${q.questions} questions`}</Chip>
              <Chip>version {q.version}</Chip>
              <Chip>{q.answers === 1 ? "1 answer" : `${q.answers} answers`}</Chip>
            </div>
          </button>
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
  const current: Questionnaire | undefined = isNew ? undefined : saved.data;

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
            <Field id="q-podcast" label="Podcast">
              <Select id="q-podcast" value={podcast} onChange={(e) => { setPodcast(e.target.value); setFields((f) => ({ ...f, episode_ids: [] })); }}>
                <option value="">Choose a podcast</option>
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
              <legend className="type-label">Episodes</legend>
              <p className="type-caption text-muted-foreground">None ticked: the questionnaire is about the whole podcast.</p>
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

function QuestionEditor({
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
