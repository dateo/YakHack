import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { FlaskConical, GitCompare, History, Lightbulb, Play, Plus, RotateCw, Snowflake, Square, Trash2 } from "lucide-react";
import { Page } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { SideSheet } from "@/components/ui/sheet";
import { Banner, Chip, EmptyState, Skeleton, Spinner, StatusBadge } from "@/components/ui/status";
import { api, ApiError } from "@/lib/api";
import {
  analysisApi,
  emptyCategory,
  fieldLabel,
  freezeProblems,
  isCategoryChange,
  runProgress,
  runTone,
  showValue,
  unitLabel,
  type Category,
  type CategoryChange,
  type CodedUnit,
  type FieldChange,
  type HistoryEntry,
  type Project,
  type Run,
  kappaText,
  alphaText,
  shareText,
  type Agreement,
  decisionsFrom,
  type Comparison,
  type HypothesisCheck,
  type JudgedPassage,
  type PromptPart,
  type PromptSettings,
  type ReviewFilter,
  type ReviewItem,
  type ReviewState,
  type RunComparison,
  type Sample,
  type SampleDetail,
  type Suggestion,
  type SuggestionSet,
  type Unit,
} from "@/lib/analysis";
import { formatDate, formatTimestamp } from "@/lib/format";
import { BAND_LIMITS, codeRatingText, selfRatingText } from "@/lib/evidence";
import { SummaryStatements } from "@/pages/library";
import { useAsync } from "@/lib/use-async";
import { cn } from "@/lib/utils";

/*
 * Analysis (#52): projects with a research question and a codebook the user owns.
 * The AI codes the corpus against a frozen codebook version and proposes new
 * categories; people edit the draft, freeze versions, and accept or discard.
 */

function message(err: unknown): string {
  if (err instanceof ApiError && err.status === 409) return `${err.message}`;
  return err instanceof Error ? err.message : String(err);
}

// --- project list ------------------------------------------------------------------

export function AnalysisPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const projects = useAsync(() => analysisApi.projects(), []);
  const [creating, setCreating] = useState(false);

  return (
    <Page
      title="Analysis"
      breadcrumb="Scientific text analysis"
      actions={
        can("editor") && (
          <Button variant="primary" onClick={() => setCreating(true)}>
            <Plus aria-hidden /> New analysis
          </Button>
        )
      }
    >
      <p className="max-w-prose text-muted-foreground">
        An analysis codes recordings against a category system you own: definitions, anchor examples and coding rules.
        The AI applies the categories and proposes new ones; it never changes them on its own.
      </p>
      {projects.error && <Banner>{projects.error.message}</Banner>}
      {projects.slow && !projects.data && <Skeleton className="h-24" />}
      {projects.data && projects.data.length === 0 && (
        <EmptyState icon={FlaskConical} title="No analyses yet">
          Start one with a research question and the projects to analyse.
        </EmptyState>
      )}
      <ul className="flex flex-col gap-2">
        {projects.data?.map((p) => (
          <li key={p.project_id}>
            <Link
              to={`/analysis/${p.project_id}`}
              className="block rounded-md border border-border bg-card px-4 py-3 hover:bg-accent"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="type-object-title">{p.title}</span>
                <span className="type-caption text-muted-foreground">changed {formatDate(p.updated_at)}</span>
              </div>
              <p className="mt-1 line-clamp-2 text-muted-foreground">{p.research_question}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {p.corpus.podcasts.map((name) => (
                  <Chip key={name}>{name}</Chip>
                ))}
                <Chip>{p.categories} categories</Chip>
                <Chip>{p.latest_version ? `codebook version ${p.latest_version}` : "draft only"}</Chip>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      <NewProjectSheet
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(p) => navigate(`/analysis/${p.project_id}`)}
      />
    </Page>
  );
}

function NewProjectSheet({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (p: Project) => void }) {
  const podcasts = useAsync(() => (open ? api.podcasts() : Promise.resolve([])), [open]);
  const [title, setTitle] = useState("");
  const [question, setQuestion] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [unit, setUnit] = useState<Unit>("segment");
  const [context, setContext] = useState(1);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = title.trim() && question.trim() && chosen.length > 0;

  async function create() {
    setBusy(true);
    setError("");
    try {
      onCreated(
        await analysisApi.create({
          title,
          research_question: question,
          corpus: { podcasts: chosen, from: from || null, to: to || null },
          unit,
          context_unit: context,
        }),
      );
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SideSheet
      open={open}
      onClose={onClose}
      title="New analysis"
      description="The codebook comes next, on the analysis page."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!ready || busy} onClick={() => void create()}>
            Create analysis
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {error && <Banner>{error}</Banner>}
        <Field id="ap-title" label="Title">
          <Input id="ap-title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field id="ap-question" label="Research question" help="What the analysis should answer. The AI reads it with every unit.">
          <Textarea id="ap-question" value={question} onChange={(e) => setQuestion(e.target.value)} />
        </Field>
        <fieldset className="flex flex-col gap-2">
          <legend className="type-label">Projects in the corpus</legend>
          {podcasts.data?.map((pod) => (
            <Checkbox
              key={pod.podcast_name}
              id={`ap-pod-${pod.podcast_name}`}
              label={pod.podcast_name}
              checked={chosen.includes(pod.podcast_name)}
              onChange={(e) =>
                setChosen((c) => (e.target.checked ? [...c, pod.podcast_name] : c.filter((n) => n !== pod.podcast_name)))
              }
            />
          ))}
          {podcasts.data?.length === 0 && <p className="text-muted-foreground">No projects you can see yet.</p>}
        </fieldset>
        <div className="grid grid-cols-2 gap-3">
          <Field id="ap-from" label="Recordings from" help="Optional. Undated recordings then count as outside.">
            <Input id="ap-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </Field>
          <Field id="ap-to" label="to">
            <Input id="ap-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </Field>
        </div>
        <Field id="ap-unit" label="Unit of analysis" help="What one coding decision is about.">
          <Select id="ap-unit" value={unit} onChange={(e) => setUnit(e.target.value as Unit)}>
            {(Object.keys(unitLabel) as Unit[]).map((u) => (
              <option key={u} value={u}>
                {unitLabel[u]}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="ap-context" label="Context" help="Units before and after that the AI reads but does not code.">
          <Input
            id="ap-context"
            type="number"
            min={0}
            max={10}
            value={context}
            onChange={(e) => setContext(Number(e.target.value))}
          />
        </Field>
      </div>
    </SideSheet>
  );
}

// --- project page ------------------------------------------------------------------

type Tab = "codebook" | "prompts" | "coding" | "hypotheses" | "history";

export function AnalysisProjectPage() {
  const { projectId = "" } = useParams();
  const loaded = useAsync(() => analysisApi.project(projectId), [projectId]);
  const [project, setProject] = useState<Project>();
  const [tab, setTab] = useState<Tab>("codebook");
  useEffect(() => setProject(loaded.data), [loaded.data]);

  if (loaded.error) {
    return (
      <Page title="Analysis" breadcrumb={<Link to="/analysis">Analysis</Link>}>
        <Banner>{loaded.error.message}</Banner>
      </Page>
    );
  }
  if (!project) {
    return (
      <Page title="Analysis" breadcrumb={<Link to="/analysis">Analysis</Link>}>
        {loaded.slow && <Skeleton className="h-40" />}
      </Page>
    );
  }
  const tabs: { key: Tab; label: string }[] = [
    { key: "codebook", label: "Codebook" },
    { key: "prompts", label: "Prompts" },
    { key: "coding", label: "Coding" },
    { key: "hypotheses", label: "Hypotheses" },
    { key: "history", label: `History (${project.history.length})` },
  ];
  return (
    <Page title={project.title} breadcrumb={<Link to="/analysis">Analysis</Link>} wide>
      <section className="rounded-md border border-border bg-card px-4 py-3">
        <p className="type-label">Research question</p>
        <p className="max-w-prose">{project.research_question}</p>
        <div className="mt-2 flex flex-wrap gap-1">
          <Chip>{showValue(project.corpus)}</Chip>
          <Chip>unit: {project.unit}</Chip>
          <Chip>context: {project.context_unit}</Chip>
          {project.model && <Chip>model: {project.model}</Chip>}
        </div>
        <ProjectExports project={project} onChange={setProject} />
      </section>
      <div role="tablist" aria-label="Analysis" className="flex gap-1 border-b border-border">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            type="button"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 type-label",
              tab === t.key ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "codebook" && <CodebookTab project={project} onChange={setProject} reload={loaded.reload} />}
      {tab === "prompts" && <PromptsTab project={project} onChange={setProject} />}
      {tab === "coding" && <CodingTab project={project} onChange={setProject} />}
      {tab === "hypotheses" && <HypothesesTab project={project} />}
      {tab === "history" && <HistoryList entries={project.history} />}
    </Page>
  );
}

// --- codebook ----------------------------------------------------------------------

function CodebookTab({ project, onChange, reload }: { project: Project; onChange: (p: Project) => void; reload: () => void }) {
  const { can } = useAuth();
  const editor = can("editor");
  const [draft, setDraft] = useState<Category[]>(project.draft.categories);
  const [note, setNote] = useState("");
  const [recode, setRecode] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [compare, setCompare] = useState<number | null>(null);
  useEffect(() => setDraft(project.draft.categories), [project.draft.categories]);
  const dirty = JSON.stringify(draft) !== JSON.stringify(project.draft.categories);
  const problems = freezeProblems(draft);

  async function act(run: () => Promise<Project>) {
    setBusy(true);
    setError("");
    try {
      onChange(await run());
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  const update = (i: number, changes: Partial<Category>) => setDraft((d) => d.map((c, j) => (j === i ? { ...c, ...changes } : c)));

  return (
    <div className="flex flex-col gap-4">
      {error && (
        <Banner>
          {error}{" "}
          {error.includes("changed since") && (
            <Button variant="link" onClick={reload}>
              Reload the analysis
            </Button>
          )}
        </Banner>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="type-section-title">Draft ({draft.length} categories)</h2>
        {editor && (
          <div className="flex gap-2">
            <Button onClick={() => setDraft((d) => [...d, emptyCategory()])}>
              <Plus aria-hidden /> Category
            </Button>
            <Button
              variant="primary"
              disabled={!dirty || busy}
              onClick={() => void act(() => analysisApi.saveDraft(project.project_id, project.revision, draft))}
            >
              Save draft
            </Button>
          </div>
        )}
      </div>
      {draft.length === 0 && (
        <EmptyState title="No categories yet">
          Add the categories you derive from theory (deductive). The AI can propose more from the material after a coding run.
        </EmptyState>
      )}
      <ol className="flex flex-col gap-3">
        {draft.map((c, i) => (
          <li key={c.id ?? `new-${i}`}>
            <CategoryEditor
              category={c}
              index={i}
              readOnly={!editor}
              onChange={(changes) => update(i, changes)}
              onRemove={() => setDraft((d) => d.filter((_, j) => j !== i))}
            />
          </li>
        ))}
      </ol>
      {editor && (
        <section className="flex flex-col gap-2 rounded-md border border-border bg-muted px-4 py-3">
          <h2 className="type-section-title">Freeze as version {project.versions.length + 1}</h2>
          <p className="text-muted-foreground">
            A frozen version never changes. Coding always names the version it used.
          </p>
          {dirty && <p className="type-caption text-warning">Save the draft first.</p>}
          {!dirty && problems.length > 0 && <p className="type-caption text-warning">{problems.join(" ")}</p>}
          <Field id="cb-note" label="Note" help="Optional: what changed and why, for the audit trail.">
            <Input id="cb-note" value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <Checkbox
            id="cb-recode"
            label="Code the corpus with it right away"
            checked={recode}
            onChange={(e) => setRecode(e.target.checked)}
          />
          <div>
            <Button
              variant="primary"
              disabled={dirty || problems.length > 0 || busy}
              onClick={() =>
                void act(async () => {
                  const result = await analysisApi.freeze(project.project_id, project.revision, note, recode);
                  setNote("");
                  return result;
                })
              }
            >
              <Snowflake aria-hidden /> Freeze version {project.versions.length + 1}
            </Button>
          </div>
        </section>
      )}
      <section className="flex flex-col gap-2">
        <h2 className="type-section-title">Versions</h2>
        {project.versions.length === 0 && <p className="text-muted-foreground">No version frozen yet.</p>}
        <ul className="flex flex-col gap-1">
          {[...project.versions].reverse().map((v) => (
            <li key={v.version} className="flex flex-wrap items-center gap-2">
              <span className="type-label">Version {v.version}</span>
              <span className="type-caption text-muted-foreground">
                {v.categories.length} categories · {formatDate(v.frozen_at)} · {v.frozen_by}
                {v.note && ` · ${v.note}`}
              </span>
              <Button size="sm" variant="ghost" onClick={() => setCompare(compare === v.version ? null : v.version)}>
                <GitCompare aria-hidden /> {v.version > 1 ? `Changes from version ${v.version - 1}` : "Contents"}
              </Button>
              {compare === v.version && (
                <div className="w-full">
                  <VersionDiff projectId={project.project_id} before={v.version > 1 ? String(v.version - 1) : null} after={v.version} />
                </div>
              )}
            </li>
          ))}
        </ul>
        {project.versions.length > 0 && !dirty && (
          <DraftChanges projectId={project.project_id} latest={project.versions[project.versions.length - 1].version} revision={project.revision} />
        )}
      </section>
    </div>
  );
}

function CategoryEditor({
  category: c,
  index,
  readOnly,
  onChange,
  onRemove,
}: {
  category: Category;
  index: number;
  readOnly: boolean;
  onChange: (changes: Partial<Category>) => void;
  onRemove: () => void;
}) {
  const id = `cat-${index}`;
  return (
    <fieldset className="grid gap-3 rounded-md border border-border bg-card px-4 py-3 md:grid-cols-2" disabled={readOnly}>
      <div className="flex items-end gap-2 md:col-span-2">
        <div className="flex-1">
          <Field id={`${id}-name`} label="Name">
            <Input id={`${id}-name`} value={c.name} onChange={(e) => onChange({ name: e.target.value })} />
          </Field>
        </div>
        <Field id={`${id}-origin`} label="Origin">
          <Select id={`${id}-origin`} value={c.origin} onChange={(e) => onChange({ origin: e.target.value as Category["origin"] })}>
            <option value="deductive">deductive (from theory)</option>
            <option value="inductive">inductive (from the material)</option>
          </Select>
        </Field>
        {!readOnly && (
          <Button variant="ghost" size="icon" aria-label={`Remove ${c.name || "category"}`} title="Remove" onClick={onRemove}>
            <Trash2 aria-hidden />
          </Button>
        )}
      </div>
      <Field id={`${id}-def`} label="Definition">
        <Textarea id={`${id}-def`} value={c.definition} onChange={(e) => onChange({ definition: e.target.value })} />
      </Field>
      <Field id={`${id}-rule`} label="Coding rule" help="When to code it, and how to tell it from neighbouring categories.">
        <Textarea id={`${id}-rule`} value={c.coding_rule} onChange={(e) => onChange({ coding_rule: e.target.value })} />
      </Field>
      <div className="md:col-span-2">
        <Field id={`${id}-anchor`} label="Anchor example" help="A typical passage, word for word.">
          <Textarea id={`${id}-anchor`} value={c.anchor_example} onChange={(e) => onChange({ anchor_example: e.target.value })} />
        </Field>
      </div>
      {(["examples", "counter_examples"] as const).map((kind) =>
        (c[kind]?.length ?? 0) > 0 ? (
          <div key={kind} className="md:col-span-2">
            <p className="type-label">{kind === "examples" ? "Examples from reviews" : "Counter-examples from reviews"}</p>
            <ul className="mt-1 flex flex-col gap-1">
              {c[kind]!.map((e, j) => (
                <li key={j} className="flex items-start justify-between gap-2 type-caption">
                  <span>
                    “{e.text}”{e.reason && <span className="text-muted-foreground"> — not this, because: {e.reason}</span>}
                    {e.added_by && <span className="text-muted-foreground"> · {e.added_by}</span>}
                  </span>
                  {!readOnly && (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="Remove this example"
                      title="Remove"
                      onClick={() => onChange({ [kind]: c[kind]!.filter((_, k) => k !== j) } as Partial<Category>)}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
    </fieldset>
  );
}

function VersionDiff({ projectId, before, after }: { projectId: string; before: string | null; after: number | "draft" }) {
  const diff = useAsync(
    () => analysisApi.diff(projectId, before ?? "draft", String(after)),
    [projectId, before, after],
  );
  if (before === null) return null;
  if (diff.error) return <Banner>{diff.error.message}</Banner>;
  if (!diff.data) return diff.slow ? <Spinner label="Comparing" /> : null;
  return <CategoryChanges changes={diff.data.changes} />;
}

function DraftChanges({ projectId, latest, revision }: { projectId: string; latest: number; revision: number }) {
  const diff = useAsync(() => analysisApi.diff(projectId, String(latest), "draft"), [projectId, latest, revision]);
  if (!diff.data || diff.data.changes.length === 0) return null;
  return (
    <div className="flex flex-col gap-1">
      <p className="type-label">Draft changes since version {latest}</p>
      <CategoryChanges changes={diff.data.changes} />
    </div>
  );
}

export function CategoryChanges({ changes }: { changes: CategoryChange[] }) {
  if (!changes.length) return <p className="text-muted-foreground">No changes.</p>;
  const tone = { added: "success", changed: "info", removed: "danger" } as const;
  return (
    <ul className="flex flex-col gap-2">
      {changes.map((c) => (
        <li key={`${c.category_id}-${c.change}`} className="rounded-md border border-border px-3 py-2">
          <div className="flex items-center gap-2">
            <StatusBadge tone={tone[c.change]}>{c.change}</StatusBadge>
            <span className="type-label">{c.name}</span>
          </div>
          {c.change === "changed" && <FieldChanges changes={c.fields} />}
        </li>
      ))}
    </ul>
  );
}

function FieldChanges({ changes }: { changes: FieldChange[] }) {
  return (
    <dl className="mt-1 grid gap-1">
      {changes.map((f) => (
        <div key={f.field} className="grid gap-x-3 md:grid-cols-[10rem_1fr]">
          <dt className="type-caption text-muted-foreground">{fieldLabel(f.field)}</dt>
          <dd>
            <del className="text-danger">{showValue(f.before)}</del> → <ins className="text-success no-underline">{showValue(f.after)}</ins>
          </dd>
        </div>
      ))}
    </dl>
  );
}

// --- history -----------------------------------------------------------------------

export function HistoryList({ entries }: { entries: HistoryEntry[] }) {
  if (!entries.length) return <EmptyState icon={History} title="No changes yet" />;
  return (
    <ol className="flex flex-col gap-2">
      {[...entries].reverse().map((e, i) => {
        const categories = e.changes.filter(isCategoryChange);
        const fields = e.changes.filter((c): c is FieldChange => !isCategoryChange(c) && c.field !== "categories");
        return (
          <li key={`${e.at}-${i}`} className="rounded-md border border-border bg-card px-4 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="type-label">{e.summary}</span>
              <span className="type-caption text-muted-foreground">
                {new Date(e.at).toLocaleString()} · {e.actor}
              </span>
            </div>
            {(fields.length > 0 || categories.length > 0) && (
              <details className="mt-1">
                <summary className="cursor-pointer type-caption text-muted-foreground">Before and after</summary>
                <div className="mt-2 flex flex-col gap-2">
                  {fields.length > 0 && <FieldChanges changes={fields} />}
                  {categories.length > 0 && <CategoryChanges changes={categories} />}
                </div>
              </details>
            )}
          </li>
        );
      })}
    </ol>
  );
}

// --- coding ------------------------------------------------------------------------

function CodingTab({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const { can } = useAuth();
  const runs = useAsync(() => analysisApi.runs(project.project_id), [project.project_id, project.revision]);
  const [selected, setSelected] = useState<string | null>(null);
  const [version, setVersion] = useState<number | null>(null);
  const [error, setError] = useState("");
  const latest = project.versions.length ? project.versions[project.versions.length - 1].version : null;
  const active = runs.data?.some((r) => r.status === "queued" || r.status === "running");
  useEffect(() => {
    if (!active) return;
    const t = setInterval(runs.reload, 3000);
    return () => clearInterval(t);
  }, [active, runs.reload]);
  const current = runs.data?.find((r) => r.run_id === selected) ?? runs.data?.[0];

  async function start() {
    setError("");
    try {
      const run = await analysisApi.startRun(project.project_id, version ?? latest!);
      setSelected(run.run_id);
      runs.reload();
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <div className="flex flex-col gap-4">
      {error && <Banner>{error}</Banner>}
      {runs.error && <Banner>{runs.error.message}</Banner>}
      {latest === null ? (
        <EmptyState title="Freeze a codebook version first">The AI codes against a frozen version, never the draft.</EmptyState>
      ) : (
        can("editor") && (
          <div className="flex flex-wrap items-end gap-2">
            <Field id="run-version" label="Codebook version">
              <Select id="run-version" value={version ?? latest} onChange={(e) => setVersion(Number(e.target.value))}>
                {[...project.versions].reverse().map((v) => (
                  <option key={v.version} value={v.version}>
                    Version {v.version} ({v.categories.length} categories)
                  </option>
                ))}
              </Select>
            </Field>
            <Button variant="primary" disabled={!!active} onClick={() => void start()}>
              <Play aria-hidden /> Code the corpus
            </Button>
          </div>
        )
      )}
      {runs.data && runs.data.length > 0 && (
        <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
          <ul className="flex flex-col gap-1" aria-label="Coding runs">
            {runs.data.map((r) => (
              <li key={r.run_id}>
                <button
                  type="button"
                  aria-current={current?.run_id === r.run_id}
                  onClick={() => setSelected(r.run_id)}
                  className={cn(
                    "w-full rounded-md border px-3 py-2 text-left",
                    current?.run_id === r.run_id ? "border-primary bg-primary-soft" : "border-border bg-card hover:bg-accent",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="type-label">Version {r.version}</span>
                    <StatusBadge tone={runTone[r.status]}>{r.status}</StatusBadge>
                  </div>
                  <p className="type-caption text-muted-foreground">
                    {formatDate(r.created_at)} · {runProgress(r)}
                  </p>
                </button>
              </li>
            ))}
          </ul>
          {current && <RunDetail project={project} run={current} onRunChanged={runs.reload} onProject={onChange} />}
        </div>
      )}
      {runs.data && runs.data.filter((r) => r.status === "done").length >= 2 && (
        <CompareRuns project={project} runs={runs.data.filter((r) => r.status === "done")} />
      )}
    </div>
  );
}

function RunDetail({
  project,
  run: listed,
  onRunChanged,
  onProject,
}: {
  project: Project;
  run: Run;
  onRunChanged: () => void;
  onProject: (p: Project) => void;
}) {
  const { can } = useAuth();
  const detail = useAsync(() => analysisApi.run(project.project_id, listed.run_id), [listed.run_id, listed.done_units, listed.status]);
  const run = detail.data ?? listed;
  const version = project.versions.find((v) => v.version === run.version);
  const [category, setCategory] = useState<string | null>(null);
  const [error, setError] = useState("");
  const counts = run.category_counts ?? {};
  const max = Math.max(1, ...Object.values(counts));

  async function act(call: () => Promise<unknown>) {
    setError("");
    try {
      await call();
      onRunChanged();
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <section className="flex flex-col gap-3" aria-label={`Run of version ${run.version}`}>
      {error && <Banner>{error}</Banner>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p>
          <span className="type-label">Version {run.version}</span>{" "}
          <span className="text-muted-foreground">
            · {runProgress(run)} · {run.model} · prompt {run.prompt_version}
          </span>
        </p>
        {run.status === "done" && (
          <Button size="sm" variant="primary" asChild>
            <Link to={`/analysis/${project.project_id}/review/${run.run_id}`}>Review codings</Link>
          </Button>
        )}
        {run.status === "done" && (
          <ExportButtons
            label="Codings as CSV"
            load={(delimiter) => analysisApi.exportCodings(project.project_id, run.run_id, delimiter)}
            name={`codings-${run.run_id}.csv`}
          />
        )}
        {run.status === "done" && (
          <Button
            size="sm"
            title="REFI-QDA project for MAXQDA, ATLAS.ti, NVivo or QualCoder: transcripts, codebook and the codings after review"
            onClick={() =>
              void analysisApi
                .exportQdpx(project.project_id, run.run_id)
                .then((b) => download(b, `yakhack-${project.project_id}-${run.run_id}.qdpx`))
                .catch((err: unknown) => setError(message(err)))
            }
          >
            For MAXQDA / ATLAS.ti (.qdpx)
          </Button>
        )}
        {can("editor") && (
          <div className="flex gap-2">
            {(run.status === "queued" || run.status === "running") && (
              <Button size="sm" onClick={() => void act(() => analysisApi.cancelRun(project.project_id, run.run_id))}>
                <Square aria-hidden /> Cancel
              </Button>
            )}
            {(run.status === "interrupted" || run.status === "failed") && (
              <Button size="sm" onClick={() => void act(() => analysisApi.resumeRun(project.project_id, run.run_id))}>
                <RotateCw aria-hidden /> Resume
              </Button>
            )}
          </div>
        )}
      </div>
      {run.error && <Banner>{run.error}</Banner>}
      {run.total_units != null && (
        <div
          className="h-2 overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={run.total_units}
          aria-valuenow={run.done_units}
          aria-label="Units coded"
        >
          <div className="h-full bg-primary" style={{ width: `${(100 * run.done_units) / Math.max(1, run.total_units)}%` }} />
        </div>
      )}
      <ul className="flex flex-col gap-1" aria-label="Units per category">
        {version?.categories.map((c) => (
          <li key={c.id}>
            <button
              type="button"
              aria-pressed={category === c.id}
              onClick={() => setCategory(category === c.id ? null : c.id ?? null)}
              className={cn("grid w-full grid-cols-[12rem_1fr_3rem] items-center gap-2 rounded-sm px-1 text-left hover:bg-accent", category === c.id && "bg-primary-soft")}
            >
              <span className="truncate">{c.name}</span>
              <span className="h-2 rounded-full bg-muted">
                <span className="block h-full rounded-full bg-primary" style={{ width: `${(100 * (counts[c.id!] ?? 0)) / max}%` }} />
              </span>
              <span className="text-right tabular">{counts[c.id!] ?? 0}</span>
            </button>
          </li>
        ))}
      </ul>
      <UnitList projectId={project.project_id} runId={run.run_id} categoryId={category} key={`${run.run_id}-${category}-${run.done_units}`} />
      {run.status === "done" && <SuggestionsPanel project={project} run={run} onProject={onProject} />}
      {run.status === "done" && <SamplesPanel project={project} run={run} />}
    </section>
  );
}

/** The unit's text with the coded words marked. */
export function MarkedText({ text, quotes }: { text: string; quotes: string[] }) {
  const parts = useMemo(() => {
    const spans: [number, number][] = [];
    const lower = text.toLowerCase();
    for (const q of quotes) {
      const at = q ? lower.indexOf(q.toLowerCase()) : -1;
      if (at >= 0) spans.push([at, at + q.length]);
    }
    spans.sort((a, b) => a[0] - b[0]);
    const out: ReactNode[] = [];
    let pos = 0;
    spans.forEach(([s, e], i) => {
      if (s < pos) return;
      out.push(text.slice(pos, s), <mark key={i}>{text.slice(s, e)}</mark>);
      pos = e;
    });
    out.push(text.slice(pos));
    return out;
  }, [text, quotes]);
  return <>{parts}</>;
}

/** What "rated high" next to an AI code means (accuracy plan: self-ratings as bands). */
export function CodingRatingLegend() {
  return (
    <details className="type-caption text-muted-foreground" data-testid="coding-legend">
      <summary className="cursor-pointer text-subtle-foreground hover:text-foreground">How to read the codes</summary>
      <ul className="mt-1 flex flex-col gap-1">
        <li>
          <b className="font-medium text-foreground">rated high, medium, low</b>: the coding model&apos;s rating of itself that the
          category applies (high from {BAND_LIMITS.high}, medium from {BAND_LIMITS.medium}). It is not a probability: the model is not
          calibrated. The number is shown when you review the unit.
        </li>
        <li>A code counts only with words from its unit as evidence (marked in the text); a crossed-out code had none and does not count.</li>
        <li>How far the codes can be trusted is measured by the agreement with people (kappa per category), not by the rating.</li>
      </ul>
    </details>
  );
}

function UnitList({ projectId, runId, categoryId }: { projectId: string; runId: string; categoryId: string | null }) {
  const [units, setUnits] = useState<CodedUnit[]>([]);
  const [offset, setOffset] = useState(0);
  const page = useAsync(() => analysisApi.units(projectId, runId, categoryId, offset), [projectId, runId, categoryId, offset]);
  useEffect(() => {
    if (page.data) setUnits((u) => (offset === 0 ? page.data!.docs : [...u, ...page.data!.docs]));
  }, [page.data, offset]);
  if (page.error) return <Banner>{page.error.message}</Banner>;
  const total = page.data?.total ?? 0;
  return (
    <div className="flex flex-col gap-2">
      <p className="type-caption text-muted-foreground">
        {total} {categoryId ? "units in this category" : "coded units"}, in transcript order
      </p>
      <CodingRatingLegend />
      <ul className="flex flex-col gap-2">
        {units.map((u) => (
          <li key={u.unit_id} className="rounded-md border border-border bg-card px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 type-caption text-muted-foreground">
              <Link to={`/episodes/${encodeURIComponent(u.episode_id)}?t=${Math.floor(u.start)}`} className="text-primary hover:underline">
                {u.episode_title ?? u.episode_id} · {formatTimestamp(u.start)}
              </Link>
              <span>{u.speaker || "Unknown speaker"}</span>
              {u.status === "failed" && <StatusBadge tone="danger">not coded</StatusBadge>}
            </div>
            <p className="mt-1">
              <MarkedText text={u.text} quotes={u.codes.map((c) => c.quote)} />
            </p>
            <div className="mt-1 flex flex-wrap gap-1">
              {u.codes.map((c) => (
                <Chip key={c.category_id} className="bg-primary-soft text-primary">
                  {c.category_name}
                  {c.confidence != null && ` · ${codeRatingText(c.confidence)}`}
                </Chip>
              ))}
              {u.rejected?.map((c) => (
                <span key={`r-${c.category_id}`} title={`Not counted: the quoted words are not in this unit (“${c.quote}”)`}>
                  <Chip className="line-through">{c.category_name}</Chip>
                </span>
              ))}
            </div>
            {u.residual && <p className="mt-1 type-caption text-muted-foreground">Not covered: {u.residual}</p>}
          </li>
        ))}
      </ul>
      {units.length < total && (
        <Button onClick={() => setOffset(units.length)} disabled={page.loading}>
          Load more
        </Button>
      )}
    </div>
  );
}

// --- suggestions -------------------------------------------------------------------

function SuggestionsPanel({ project, run, onProject }: { project: Project; run: Run; onProject: (p: Project) => void }) {
  const { can } = useAuth();
  const found = useAsync(() => analysisApi.suggestions(project.project_id, run.run_id), [run.run_id]);
  const [set, setSet] = useState<SuggestionSet | null>(null);
  const [editing, setEditing] = useState<Suggestion | null>(null);
  const [error, setError] = useState("");
  useEffect(() => setSet(found.data ?? null), [found.data]);
  useEffect(() => {
    if (set?.status !== "generating") return;
    const t = setInterval(found.reload, 3000);
    return () => clearInterval(t);
  }, [set?.status, found.reload]);

  async function act(call: () => Promise<void>) {
    setError("");
    try {
      await call();
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <section className="flex flex-col gap-2 border-t border-border pt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="type-section-title">Suggested categories</h3>
        {can("editor") && set?.status !== "generating" && (
          <Button size="sm" onClick={() => void act(async () => setSet(await analysisApi.suggest(project.project_id, run.run_id)))}>
            <Lightbulb aria-hidden /> {set ? "Suggest again" : "Suggest categories"}
          </Button>
        )}
      </div>
      <p className="type-caption text-muted-foreground">
        From what this run found but no category covered. You decide: accept (and edit) or discard.
      </p>
      {error && <Banner>{error}</Banner>}
      {set?.status === "generating" && <Spinner label="Reading the uncovered material" />}
      {set?.status === "failed" && <Banner>{set.error}</Banner>}
      {set?.status === "done" && set.suggestions.length === 0 && <p className="text-muted-foreground">No new categories suggested.</p>}
      <ul className="flex flex-col gap-2">
        {set?.suggestions.map((s) => (
          <li key={s.suggestion_id} className="rounded-md border border-border bg-card px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="type-label">{s.name}</span>
              {s.status === "open" ? (
                can("editor") && (
                  <div className="flex gap-2">
                    <Button size="sm" variant="primary" onClick={() => setEditing(s)}>
                      Accept…
                    </Button>
                    <Button
                      size="sm"
                      onClick={() =>
                        void act(async () => {
                          const reason = window.prompt(`Why leave out “${s.name}”? (optional)`) ?? "";
                          setSet(await analysisApi.discard(project.project_id, run.run_id, s.suggestion_id, reason));
                        })
                      }
                    >
                      Discard
                    </Button>
                  </div>
                )
              ) : (
                <StatusBadge tone={s.status === "accepted" ? "success" : "neutral"}>{s.status}</StatusBadge>
              )}
            </div>
            <p className="mt-1">{s.definition}</p>
            {s.coding_rule && <p className="type-caption text-muted-foreground">Coding rule: {s.coding_rule}</p>}
            <blockquote className="mt-1 border-l-2 border-border pl-2 italic">{s.anchor_example}</blockquote>
            <details className="mt-1">
              <summary className="cursor-pointer type-caption text-muted-foreground">{s.units.length} units behind it</summary>
              <ul className="mt-1 flex flex-col gap-1">
                {s.units.map((u) => (
                  <li key={u.unit_id} className="type-caption">
                    <Link to={`/episodes/${encodeURIComponent(u.episode_id)}?t=${Math.floor(u.start)}`} className="text-primary hover:underline">
                      {formatTimestamp(u.start)}
                    </Link>{" "}
                    {u.note}
                  </li>
                ))}
              </ul>
            </details>
          </li>
        ))}
      </ul>
      {editing && (
        <AcceptSheet
          suggestion={editing}
          onClose={() => setEditing(null)}
          onAccept={(edits) =>
            act(async () => {
              const project2 = await analysisApi.accept(project.project_id, run.run_id, editing.suggestion_id, project.revision, edits);
              onProject(project2);
              setEditing(null);
              found.reload();
            })
          }
        />
      )}
    </section>
  );
}

function AcceptSheet({
  suggestion,
  onClose,
  onAccept,
}: {
  suggestion: Suggestion;
  onClose: () => void;
  onAccept: (edits: Partial<Category>) => Promise<void>;
}) {
  const [c, setC] = useState<Category>({
    name: suggestion.name,
    definition: suggestion.definition,
    coding_rule: suggestion.coding_rule,
    anchor_example: suggestion.anchor_example,
    origin: "inductive",
  });
  const edits: Partial<Category> = {};
  (["name", "definition", "coding_rule", "anchor_example"] as const).forEach((k) => {
    if (c[k] !== suggestion[k]) edits[k] = c[k];
  });
  return (
    <SideSheet
      open
      onClose={onClose}
      title={`Accept “${suggestion.name}”`}
      description="It goes into the codebook draft as an inductive category. Freeze a new version to code with it."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!c.name.trim() || !c.definition.trim()} onClick={() => void onAccept(edits)}>
            Accept into the draft
          </Button>
        </>
      }
    >
      <CategoryEditor category={c} index={999} readOnly={false} onChange={(ch) => setC((x) => ({ ...x, ...ch }))} onRemove={onClose} />
    </SideSheet>
  );
}

// --- agreement: people code a sample ------------------------------------------------

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function SamplesPanel({ project, run }: { project: Project; run: Run }) {
  const { can } = useAuth();
  const samples = useAsync(() => analysisApi.samples(project.project_id, run.run_id), [run.run_id]);
  const [size, setSize] = useState(50);
  const [open, setOpen] = useState<string | null>(null);
  const [coding, setCoding] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function draw() {
    setError("");
    try {
      const s = await analysisApi.drawSample(project.project_id, run.run_id, size);
      samples.reload();
      setOpen(s.sample_id);
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <section className="flex flex-col gap-2 border-t border-border pt-3">
      <h3 className="type-section-title">Agreement with people</h3>
      <p className="type-caption text-muted-foreground">
        People code a random sample of this run&apos;s units without seeing the AI&apos;s codes, here or in a spreadsheet.
        Cohen&apos;s kappa per category then says how well the AI agrees with them.
      </p>
      {error && <Banner>{error}</Banner>}
      {can("editor") && (
        <div className="flex flex-wrap items-end gap-2">
          <Field id="sample-size" label="Sample size">
            <Input id="sample-size" type="number" min={1} max={1000} value={size} onChange={(e) => setSize(Number(e.target.value))} className="w-28" />
          </Field>
          <Button onClick={() => void draw()}>Draw a sample</Button>
        </div>
      )}
      <ul className="flex flex-col gap-2">
        {samples.data?.map((s) => (
          <li key={s.sample_id} className="rounded-md border border-border bg-card px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="type-label">
                Sample of {s.size} units <span className="type-caption text-muted-foreground">· {formatDate(s.created_at)} · seed {s.seed}</span>
              </span>
              <div className="flex flex-wrap gap-2">
                {can("reviewer") && (
                  <Button size="sm" variant="primary" onClick={() => setCoding(s.sample_id)}>
                    Code
                  </Button>
                )}
                <Button size="sm" onClick={() => setOpen(open === s.sample_id ? null : s.sample_id)}>
                  {open === s.sample_id ? "Hide" : "Agreement and CSV"}
                </Button>
              </div>
            </div>
            {open === s.sample_id && <SampleDetails project={project} run={run} sample={s} />}
          </li>
        ))}
      </ul>
      {coding && <SampleCoder project={project} run={run} sampleId={coding} onClose={() => { setCoding(null); samples.reload(); }} />}
    </section>
  );
}

function SampleDetails({ project, run, sample }: { project: Project; run: Run; sample: Sample }) {
  const { can } = useAuth();
  const [tick, setTick] = useState(0);
  const result = useAsync(() => analysisApi.agreement(project.project_id, run.run_id, sample.sample_id), [sample.sample_id, tick]);
  const [coder, setCoder] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  async function upload(file: File | undefined) {
    if (!file) return;
    setError("");
    setNote("");
    try {
      const r = await analysisApi.importCsv(project.project_id, run.run_id, sample.sample_id, file, coder);
      setNote(`Imported ${r.units} units coded by ${r.coder}.`);
      setTick((t) => t + 1);
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <div className="mt-2 flex flex-col gap-3">
      {error && <Banner>{error}</Banner>}
      {note && <Banner tone="info">{note}</Banner>}
      <div className="flex flex-wrap items-end gap-2">
        <Button
          size="sm"
          onClick={() =>
            void analysisApi
              .exportCsv(project.project_id, run.run_id, sample.sample_id)
              .then((b) => download(b, `sample-${sample.sample_id}.csv`))
              .catch((err: unknown) => setError(message(err)))
          }
        >
          Download CSV to fill in
        </Button>
        {can("reviewer") && (
          <>
            {can("editor") && (
              <Field id={`coder-${sample.sample_id}`} label="Coded by" help="Empty: you. Another name for a colleague's file.">
                <Input id={`coder-${sample.sample_id}`} value={coder} onChange={(e) => setCoder(e.target.value)} className="w-40" />
              </Field>
            )}
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-input bg-card px-2.5 py-1 type-label hover:bg-accent">
              Import filled-in CSV
              <input type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => void upload(e.target.files?.[0])} />
            </label>
          </>
        )}
      </div>
      <p className="type-caption text-muted-foreground">
        In the file, mark a category with 1 or x where it applies and leave it empty where it does not. Every row in the
        file counts as coded: delete the rows you did not code.
      </p>
      {result.error && <Banner>{result.error.message}</Banner>}
      {result.data && <AgreementTable agreement={result.data} />}
    </div>
  );
}

export function AgreementTable({ agreement }: { agreement: Agreement }) {
  const coders = Object.entries(agreement.coded_by);
  if (!coders.length) return <p className="text-muted-foreground">Nobody has coded this sample yet.</p>;
  return (
    <div className="flex flex-col gap-2">
      <p className="type-caption text-muted-foreground">
        Coded so far: {coders.map(([name, n]) => `${name} ${n} of ${agreement.units}`).join(" · ")}. Kappa per category:
        above 0.6 substantial, above 0.8 almost perfect agreement (Landis and Koch). The 95 % interval (bootstrap over the units)
        shows how far kappa could move with another sample; a wide one means few units carry the category, and none is given when too
        few do. Krippendorff&apos;s alpha is the same agreement measured the way many journals ask for.
      </p>
      {agreement.categories.some((c) => c.below_target) && (
        <Banner tone="warning">
          {agreement.categories.filter((c) => c.below_target).map((c) => c.name).join(", ")}: kappa against people below{" "}
          {agreement.target ?? 0.7}. Sharpen the definition or the coding rule, or add examples, then freeze a new version.
        </Banner>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead>
            <tr className="type-caption text-muted-foreground">
              <th className="py-1 pr-3 font-medium">Category</th>
              <th className="py-1 pr-3 font-medium">Compared</th>
              <th className="py-1 pr-3 font-medium">Kappa</th>
              <th className="py-1 pr-3 font-medium">Alpha</th>
              <th className="py-1 pr-3 font-medium">Units: both · only first · only second · neither</th>
            </tr>
          </thead>
          <tbody>
            {agreement.categories.flatMap((c) =>
              c.comparisons.map((r, i) => (
                <tr key={`${c.category_id}-${r.a}-${r.b}`} className="border-t border-border">
                  <td className="py-1 pr-3">
                    {i === 0 && (
                      <>
                        {c.name}
                        {c.below_target && (
                          <span className="ml-1 align-middle" title={c.note}>
                            <StatusBadge tone="warning">below {agreement.target ?? 0.7}</StatusBadge>
                          </span>
                        )}
                      </>
                    )}
                  </td>
                  <td className="py-1 pr-3">
                    {r.a} – {r.b}
                  </td>
                  <td className="py-1 pr-3 tabular" data-kappa={r.kappa ?? ""}>
                    {kappaText(r)}
                  </td>
                  <td className="py-1 pr-3 tabular" data-alpha={r.alpha ?? ""}>
                    {alphaText(r)}
                  </td>
                  <td className="py-1 pr-3 tabular">
                    {r.both} · {r.only_a} · {r.only_b} · {r.neither}
                  </td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SampleCoder({ project, run, sampleId, onClose }: { project: Project; run: Run; sampleId: string; onClose: () => void }) {
  const detail = useAsync(() => analysisApi.sample(project.project_id, run.run_id, sampleId), [sampleId]);
  const [index, setIndex] = useState<number | null>(null);
  const [done, setDone] = useState<Record<string, string[]>>({});
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState("");
  const d: SampleDetail | undefined = detail.data;
  useEffect(() => {
    if (!d) return;
    setDone(d.my_codings);
    // continue where you stopped
    const next = d.units.findIndex((u) => !(u.unit_id in d.my_codings));
    setIndex(next === -1 ? 0 : next);
  }, [d]);
  const unit = d && index !== null ? d.units[index] : undefined;
  useEffect(() => setChosen(unit ? done[unit.unit_id] ?? [] : []), [unit?.unit_id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(next: number) {
    if (!d || !unit) return;
    setError("");
    try {
      await analysisApi.codeUnit(project.project_id, run.run_id, sampleId, unit.unit_id, chosen);
      setDone((x) => ({ ...x, [unit.unit_id]: chosen }));
      if (next >= d.units.length) onClose();
      else setIndex(next);
    } catch (err) {
      setError(message(err));
    }
  }

  const coded = d ? d.units.filter((u) => u.unit_id in done).length : 0;
  return (
    <SideSheet
      open
      onClose={onClose}
      title="Code the sample"
      description={d ? `Unit ${index! + 1} of ${d.units.length} · ${coded} coded · codebook version ${d.version}` : undefined}
      footer={
        d &&
        unit && (
          <>
            <Button disabled={index === 0} onClick={() => setIndex(index! - 1)}>
              Back
            </Button>
            <Button variant="primary" onClick={() => void save(index! + 1)}>
              {index! + 1 >= d.units.length ? "Save and finish" : "Save and next"}
            </Button>
          </>
        )
      }
    >
      {error && <Banner>{error}</Banner>}
      {detail.error && <Banner>{detail.error.message}</Banner>}
      {unit && d && (
        <div className="flex flex-col gap-4">
          <div>
            <p className="type-caption text-muted-foreground">
              {unit.episode_title ?? unit.episode_id} · {formatTimestamp(unit.start)} · {unit.speaker || "Unknown speaker"}
            </p>
            <p className="mt-1 text-pretty">{unit.text}</p>
          </div>
          <fieldset className="flex flex-col gap-3">
            <legend className="type-label">Which categories apply? (none is a valid answer)</legend>
            {d.categories.map((c) => (
              <div key={c.id} className="rounded-md border border-border px-3 py-2">
                <Checkbox
                  id={`code-${c.id}`}
                  label={c.name}
                  checked={chosen.includes(c.id!)}
                  onChange={(e) => setChosen((x) => (e.target.checked ? [...x, c.id!] : x.filter((y) => y !== c.id)))}
                />
                <p className="mt-1 type-caption text-muted-foreground">{c.definition}</p>
                {c.coding_rule && <p className="type-caption text-muted-foreground">Rule: {c.coding_rule}</p>}
              </div>
            ))}
          </fieldset>
        </div>
      )}
    </SideSheet>
  );
}

// --- run comparison (#53) ----------------------------------------------------------

function runLabel(r: Run): string {
  return `Version ${r.version} · ${formatDate(r.created_at)} · ${r.model}`;
}

function CompareRuns({ project, runs }: { project: Project; runs: Run[] }) {
  const [a, setA] = useState(runs[1].run_id);
  const [b, setB] = useState(runs[0].run_id);
  const [shown, setShown] = useState<RunComparison | null>(null);
  const [error, setError] = useState("");

  async function compare() {
    setError("");
    try {
      setShown(await analysisApi.compare(project.project_id, a, b));
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <section className="flex flex-col gap-3 border-t border-border pt-3" aria-label="Compare runs">
      <h2 className="type-section-title">Compare two runs</h2>
      <p className="type-caption text-muted-foreground">
        Same settings twice shows how stable the coding is (target: kappa at least 0.8 per category); another version,
        model or prompt shows what the change did.
      </p>
      {error && <Banner>{error}</Banner>}
      <div className="flex flex-wrap items-end gap-2">
        <Field id="cmp-a" label="First run">
          <Select id="cmp-a" value={a} onChange={(e) => setA(e.target.value)}>
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {runLabel(r)}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="cmp-b" label="Second run">
          <Select id="cmp-b" value={b} onChange={(e) => setB(e.target.value)}>
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {runLabel(r)}
              </option>
            ))}
          </Select>
        </Field>
        <Button disabled={a === b} onClick={() => void compare()}>
          <GitCompare aria-hidden /> Compare
        </Button>
      </div>
      {shown && <ComparisonView comparison={shown} />}
    </section>
  );
}

export function ComparisonView({ comparison: c }: { comparison: RunComparison }) {
  return (
    <div className="flex flex-col gap-3">
      <p>
        {c.settings_changed.length ? (
          <>Changed between the runs: {c.settings_changed.map((s) => `${fieldLabel(s)} (${String(c.a[s as keyof typeof c.a])} → ${String(c.b[s as keyof typeof c.b])})`).join(", ")}.</>
        ) : (
          <>Same settings in both runs.</>
        )}{" "}
        {c.identical === null
          ? "No unit was coded in both."
          : `${Math.round(c.identical * 100)} % of the ${c.common_units} units coded in both have the same codes.`}
        {(c.only_a > 0 || c.only_b > 0) && ` ${c.only_a} units only in the first run, ${c.only_b} only in the second.`}
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead>
            <tr className="type-caption text-muted-foreground">
              <th className="py-1 pr-3 font-medium">Category</th>
              <th className="py-1 pr-3 font-medium">Kappa between the runs</th>
              <th className="py-1 pr-3 font-medium">Units: both · only first · only second · neither</th>
            </tr>
          </thead>
          <tbody>
            {c.categories.map((cat) => (
              <tr key={cat.category_id} className="border-t border-border">
                <td className="py-1 pr-3">{cat.name}</td>
                <td className="py-1 pr-3 tabular">
                  {cat.in !== "both" ? (
                    `only in the ${cat.in === "a" ? "first" : "second"} run's codebook`
                  ) : (
                    <>
                      {kappaText(cat as Comparison)}
                      {cat.below_target && (
                        <span className="ml-1 align-middle">
                          <StatusBadge tone="warning">below {c.target}</StatusBadge>
                        </span>
                      )}
                    </>
                  )}
                </td>
                <td className="py-1 pr-3 tabular">{cat.in === "both" ? `${cat.both} · ${cat.only_a} · ${cat.only_b} · ${cat.neither}` : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {c.changed_total > 0 && (
        <details>
          <summary className="cursor-pointer type-label">
            {c.changed_total} units with changed codes{c.changed_total > c.changed.length && ` (first ${c.changed.length} shown)`}
          </summary>
          <ul className="mt-2 flex flex-col gap-2">
            {c.changed.map((u) => (
              <li key={u.unit_id} className="rounded-md border border-border bg-card px-3 py-2">
                <div className="type-caption text-muted-foreground">
                  <Link to={`/episodes/${encodeURIComponent(u.episode_id)}?t=${Math.floor(u.start)}`} className="text-primary hover:underline">
                    {u.episode_title ?? u.episode_id} · {formatTimestamp(u.start)}
                  </Link>{" "}
                  · {u.speaker || "Unknown speaker"}
                </div>
                <p className="mt-1">{u.text}</p>
                <p className="mt-1 type-caption">
                  <del className="text-danger">{u.a.join(", ") || "no category"}</del> →{" "}
                  <ins className="text-success no-underline">{u.b.join(", ") || "no category"}</ins>
                </p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

// --- review queue (#53) ------------------------------------------------------------

const stateLabel: Record<ReviewState, string> = {
  open: "Not reviewed",
  reviewed: "Reviewed",
  accepted: "Accepted",
  corrected: "Corrected",
  rejected: "Rejected",
};
const stateTone = { open: "neutral", accepted: "success", corrected: "info", rejected: "danger" } as const;

export function ReviewPage() {
  const { projectId = "", runId = "" } = useParams();
  const project = useAsync(() => analysisApi.project(projectId), [projectId]);
  const [filter, setFilter] = useState<ReviewFilter>({ state: "open" });
  const [tick, setTick] = useState(0);
  const queue = useAsync(() => analysisApi.reviewQueue(projectId, runId, filter), [projectId, runId, JSON.stringify(filter), tick]);
  const set = (changes: Partial<ReviewFilter>) => setFilter((f) => ({ ...f, offset: 0, ...changes }));
  const q = queue.data;

  return (
    <Page
      title="Review codings"
      breadcrumb={
        <>
          <Link to="/analysis">Analysis</Link> / <Link to={`/analysis/${projectId}`}>{project.data?.title ?? "Analysis"}</Link>
        </>
      }
      wide
    >
      <p className="max-w-prose text-muted-foreground">
        Accept the AI&apos;s codes that fit, reject the ones that do not (say why), and add categories it missed. Every
        decision is kept with who made it and when; accepted codes and rejections feed the next codebook version.
      </p>
      {queue.error && <Banner>{queue.error.message}</Banner>}
      {q && (
        <p>
          {q.summary.reviewed} of {q.summary.coded_units} coded units reviewed.{" "}
          <span className="type-caption text-muted-foreground">
            {q.summary.categories
              .filter((c) => c.accepted + c.rejected + c.added > 0)
              .map((c) => `${c.name}: ${c.accepted} accepted, ${c.rejected} rejected, ${c.added} added`)
              .join(" · ")}
          </span>
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <Field id="rv-state" label="Show">
          <Select id="rv-state" value={filter.state ?? ""} onChange={(e) => set({ state: (e.target.value || undefined) as ReviewState })}>
            <option value="">All</option>
            {(Object.keys(stateLabel) as ReviewState[]).map((s) => (
              <option key={s} value={s}>
                {stateLabel[s]}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="rv-cat" label="Category">
          <Select id="rv-cat" value={filter.category_id ?? ""} onChange={(e) => set({ category_id: e.target.value || undefined })}>
            <option value="">All</option>
            {q?.categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="rv-ep" label="Recording">
          <Select id="rv-ep" value={filter.episode_id ?? ""} onChange={(e) => set({ episode_id: e.target.value || undefined })}>
            <option value="">All</option>
            {q?.episodes.map((e) => (
              <option key={e.episode_id} value={e.episode_id}>
                {e.title}
              </option>
            ))}
          </Select>
        </Field>
        <Checkbox
          id="rv-unsure"
          label="Lowest self-rating first"
          checked={filter.max_confidence != null}
          onChange={(e) => set({ max_confidence: e.target.checked ? 1 : undefined })}
        />
        <Checkbox
          id="rv-uncoded"
          label="Also units without codes (find missed ones)"
          checked={!!filter.include_uncoded}
          onChange={(e) => set({ include_uncoded: e.target.checked })}
        />
      </div>
      <CodingRatingLegend />
      {q && q.total === 0 && <EmptyState title="Nothing to review here">Change the filters to see other units.</EmptyState>}
      <ul className="flex flex-col gap-3">
        {q?.units.map((item) => (
          <li key={item.unit_id}>
            <ReviewCard projectId={projectId} runId={runId} item={item} categories={q.categories} onSaved={() => setTick((t) => t + 1)} />
          </li>
        ))}
      </ul>
      {q && (filter.offset ?? 0) + q.units.length < q.total && (
        <Button onClick={() => setFilter((f) => ({ ...f, offset: (f.offset ?? 0) + 50 }))}>Next 50</Button>
      )}
    </Page>
  );
}

export function ReviewCard({
  projectId,
  runId,
  item,
  categories,
  onSaved,
}: {
  projectId: string;
  runId: string;
  item: ReviewItem;
  categories: Category[];
  onSaved: () => void;
}) {
  const { can } = useAuth();
  const aiCodes = item.codes.map((c) => c.category_id);
  const prior = item.review?.decisions ?? [];
  const [verdicts, setVerdicts] = useState<Record<string, "accepted" | "rejected" | undefined>>(() =>
    Object.fromEntries(prior.filter((d) => d.verdict !== "added").map((d) => [d.category_id, d.verdict as "accepted" | "rejected"])),
  );
  const [reasons, setReasons] = useState<Record<string, string>>(() => Object.fromEntries(prior.map((d) => [d.category_id, d.reason])));
  const [added, setAdded] = useState<string[]>(() => prior.filter((d) => d.verdict === "added").map((d) => d.category_id));
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const names = Object.fromEntries(categories.map((c) => [c.id, c.name]));
  const addable = categories.filter((c) => !aiCodes.includes(c.id!) && !added.includes(c.id!));

  async function save() {
    const { decisions, problem } = decisionsFrom(aiCodes, verdicts, reasons, added);
    if (problem) return setError(problem);
    setError("");
    try {
      await analysisApi.review(projectId, runId, item.unit_id, decisions);
      setSaved(true);
      onSaved();
    } catch (err) {
      setError(message(err));
    }
  }

  const reasonField = (id: string, label: string) => (
    <Input
      aria-label={label}
      placeholder={label}
      value={reasons[id] ?? ""}
      onChange={(e) => setReasons((r) => ({ ...r, [id]: e.target.value }))}
      className="mt-1"
    />
  );

  return (
    <article className="rounded-md border border-border bg-card px-4 py-3" aria-label={`Unit ${item.unit_id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 type-caption text-muted-foreground">
        <span>
          <Link to={`/episodes/${encodeURIComponent(item.episode_id)}?t=${Math.floor(item.start)}`} className="text-primary hover:underline">
            {item.episode_title ?? item.episode_id} · {formatTimestamp(item.start)}
          </Link>{" "}
          · {item.speaker || "Unknown speaker"}
        </span>
        <span className="flex items-center gap-2">
          {item.review && (
            <span>
              {item.review.reviewer}, {new Date(item.review.reviewed_at).toLocaleString()}
            </span>
          )}
          <StatusBadge tone={stateTone[item.state]}>{stateLabel[item.state]}</StatusBadge>
        </span>
      </div>
      <p className="mt-1">
        <MarkedText text={item.text} quotes={item.codes.map((c) => c.quote)} />
      </p>
      {item.residual && <p className="mt-1 type-caption text-muted-foreground">Not covered: {item.residual}</p>}
      <fieldset className="mt-2 flex flex-col gap-2" disabled={!can("reviewer")}>
        <legend className="sr-only">Decisions</legend>
        {item.codes.map((c) => (
          <div key={c.category_id} className="rounded-sm border border-border px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <span className="type-label">{c.category_name}</span>{" "}
                <span className="type-caption text-muted-foreground">
                  {c.confidence != null && (
                    <span data-rating title={selfRatingText(c.confidence, "coding model")}>
                      {selfRatingText(c.confidence, "coding model").split(":")[0]} self-rating ·{" "}
                    </span>
                  )}
                  “{c.quote}”
                </span>
              </span>
              <span className="flex gap-1" role="group" aria-label={`Decision on ${c.category_name}`}>
                {(["accepted", "rejected"] as const).map((v) => (
                  <Button
                    key={v}
                    size="sm"
                    variant={verdicts[c.category_id] === v ? "primary" : "secondary"}
                    aria-pressed={verdicts[c.category_id] === v}
                    onClick={() => setVerdicts((x) => ({ ...x, [c.category_id]: x[c.category_id] === v ? undefined : v }))}
                  >
                    {v === "accepted" ? "Accept" : "Reject"}
                  </Button>
                ))}
              </span>
            </div>
            {verdicts[c.category_id] === "rejected" && reasonField(c.category_id, "Why it does not fit")}
          </div>
        ))}
        {added.map((id) => (
          <div key={id} className="rounded-sm border border-dashed border-border px-3 py-2">
            <div className="flex items-center justify-between gap-2">
              <span>
                <span className="type-label">{names[id]}</span> <span className="type-caption text-muted-foreground">added: the AI missed it</span>
              </span>
              <Button size="sm" variant="ghost" onClick={() => setAdded((a) => a.filter((x) => x !== id))}>
                Remove
              </Button>
            </div>
            {reasonField(id, "Why it applies (optional)")}
          </div>
        ))}
        {can("reviewer") && (
          <div className="flex flex-wrap items-end gap-2">
            {addable.length > 0 && (
              <Select
                aria-label="Add a missed category"
                value=""
                onChange={(e) => e.target.value && setAdded((a) => [...a, e.target.value])}
                className="w-auto"
              >
                <option value="">Add a missed category…</option>
                {addable.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            )}
            <Button variant="primary" size="sm" onClick={() => void save()}>
              {item.review ? "Save new decision" : "Save decision"}
            </Button>
            {saved && <span className="type-caption text-success">Saved</span>}
          </div>
        )}
        {error && <p className="type-caption text-danger">{error}</p>}
      </fieldset>
      {item.review && can("editor") && (
        <LearnButtons projectId={projectId} runId={runId} unitId={item.unit_id} decisions={item.review.decisions} names={names} />
      )}
      {item.review && item.review.decisions.some((d) => d.reason) && (
        <p className="mt-1 type-caption text-muted-foreground">
          {item.review.decisions
            .filter((d) => d.reason)
            .map((d) => `${names[d.category_id] ?? d.category_id} ${d.verdict}: ${d.reason}`)
            .join(" · ")}
        </p>
      )}
    </article>
  );
}

function LearnButtons({
  projectId,
  runId,
  unitId,
  decisions,
  names,
}: {
  projectId: string;
  runId: string;
  unitId: string;
  decisions: { category_id: string; verdict: string }[];
  names: Record<string, string | undefined>;
}) {
  const [done, setDone] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  async function learn(categoryId: string, kind: "example" | "counter_example") {
    setError("");
    try {
      await analysisApi.learn(projectId, runId, unitId, categoryId, kind);
      setDone((d) => ({ ...d, [categoryId]: kind === "example" ? "added as an example" : "added as a counter-example" }));
    } catch (err) {
      setError(message(err));
    }
  }
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 type-caption">
      <span className="text-muted-foreground">Learn from it:</span>
      {decisions.map((d) =>
        done[d.category_id] ? (
          <span key={d.category_id} className="text-success">
            {names[d.category_id]} {done[d.category_id]} to the draft
          </span>
        ) : (
          <Button
            key={d.category_id}
            size="sm"
            variant="ghost"
            onClick={() => void learn(d.category_id, d.verdict === "rejected" ? "counter_example" : "example")}
          >
            {names[d.category_id]}: use as {d.verdict === "rejected" ? "counter-example" : "example"}
          </Button>
        ),
      )}
      {error && <span className="text-danger">{error}</span>}
    </div>
  );
}

// --- prompt templates (#53) --------------------------------------------------------

const emptyPrompt: PromptSettings = { coding_guidance: "", suggestion_guidance: "", language: "" };

function PromptsTab({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const { can } = useAuth();
  const saved = { ...emptyPrompt, ...(project.draft.prompt ?? {}) };
  const [form, setForm] = useState<PromptSettings>(saved);
  const [version, setVersion] = useState("draft");
  const [error, setError] = useState("");
  useEffect(() => setForm({ ...emptyPrompt, ...(project.draft.prompt ?? {}) }), [project.draft.prompt]);
  const view = useAsync(() => analysisApi.prompts(project.project_id, version), [project.project_id, version, project.revision]);
  const dirty = JSON.stringify(form) !== JSON.stringify(saved);

  async function save() {
    setError("");
    try {
      onChange(await analysisApi.savePrompt(project.project_id, project.revision, form));
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-prose text-muted-foreground">
        What the AI is told, part by part. You can add guidance and choose the language of its notes; the rules on
        evidence and the answer format stay fixed, so a change cannot switch the evidence off. Changes go into the
        codebook draft and are frozen with the next version; each run records the settings it used.
      </p>
      {error && <Banner>{error}</Banner>}
      <fieldset className="grid gap-3 md:grid-cols-2" disabled={!can("editor")}>
        <Field id="pr-coding" label="Guidance for coding" help="E.g. how strict to be, what to watch for. Up to 2,000 characters.">
          <Textarea id="pr-coding" value={form.coding_guidance} onChange={(e) => setForm({ ...form, coding_guidance: e.target.value })} />
        </Field>
        <Field id="pr-suggest" label="Guidance for suggested categories" help="E.g. which kind of categories you are looking for.">
          <Textarea id="pr-suggest" value={form.suggestion_guidance} onChange={(e) => setForm({ ...form, suggestion_guidance: e.target.value })} />
        </Field>
        <Field id="pr-lang" label="Language of the AI's notes and suggestions" help="Empty: as the model likes. E.g. Deutsch.">
          <Input id="pr-lang" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })} />
        </Field>
        {can("editor") && (
          <div className="flex items-end">
            <Button variant="primary" disabled={!dirty} onClick={() => void save()}>
              Save to the draft
            </Button>
          </div>
        )}
      </fieldset>
      <div className="flex flex-wrap items-end gap-2">
        <Field id="pr-version" label="Show the prompts of">
          <Select id="pr-version" value={version} onChange={(e) => setVersion(e.target.value)}>
            <option value="draft">the draft (saved settings)</option>
            {[...project.versions].reverse().map((v) => (
              <option key={v.version} value={String(v.version)}>
                version {v.version}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      {view.error && <Banner>{view.error.message}</Banner>}
      {view.data && (
        <>
          <PromptPreview title={`Coding (${view.data.coding.prompt_version}), for each unit`} parts={view.data.coding.parts} />
          <PromptPreview title={`Suggested categories (${view.data.suggestions.prompt_version})`} parts={view.data.suggestions.parts} />
          <details>
            <summary className="cursor-pointer type-label">Summary and fact check (per recording, read-only)</summary>
            <p className="mt-1 type-caption text-muted-foreground">{view.data.read_only.note}</p>
            <pre className="mt-2 whitespace-pre-wrap rounded-md bg-muted px-3 py-2 type-caption">{view.data.read_only.summary.text}</pre>
            <pre className="mt-2 whitespace-pre-wrap rounded-md bg-muted px-3 py-2 type-caption">{view.data.read_only.support_check.text}</pre>
          </details>
        </>
      )}
    </div>
  );
}

const partStyle: Record<PromptPart["kind"], { label: string; className: string }> = {
  fixed: { label: "fixed", className: "border-border bg-muted" },
  guidance: { label: "your guidance", className: "border-primary bg-primary-soft" },
  material: { label: "from the analysis", className: "border-border bg-card" },
};

export function PromptPreview({ title, parts }: { title: string; parts: PromptPart[] }) {
  return (
    <section className="flex flex-col gap-1" aria-label={title}>
      <h3 className="type-section-title">{title}</h3>
      <ol className="flex flex-col gap-1">
        {parts.map((part, i) => (
          <li key={i} data-kind={part.kind} className={cn("rounded-md border px-3 py-2", partStyle[part.kind].className)}>
            <span className="type-caption text-muted-foreground">{partStyle[part.kind].label}</span>
            <pre className="mt-0.5 whitespace-pre-wrap font-sans type-caption">{part.text}</pre>
          </li>
        ))}
      </ol>
    </section>
  );
}

// --- exports (#54) -----------------------------------------------------------------

function ExportButtons({ label, load, name }: { label: string; load: (d: "comma" | "semicolon") => Promise<Blob>; name: string }) {
  const [error, setError] = useState("");
  const get = (d: "comma" | "semicolon") =>
    void load(d)
      .then((blob) => download(blob, name))
      .catch((err: unknown) => setError(message(err)));
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Button size="sm" onClick={() => get("comma")} title="Comma-separated, UTF-8">
        {label}
      </Button>
      <Button size="sm" variant="ghost" onClick={() => get("semicolon")} title="Semicolon-separated, for Excel with German settings">
        (Excel ;)
      </Button>
      {error && <span className="type-caption text-danger">{error}</span>}
    </span>
  );
}

function ProjectExports({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const { can } = useAuth();
  const [error, setError] = useState("");
  async function setStyle(style: "apa" | "de") {
    setError("");
    try {
      onChange(await analysisApi.updateSettings(project.project_id, project.revision, { citation_style: style }));
    } catch (err) {
      setError(message(err));
    }
  }
  return (
    <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-border pt-3">
      <Field id="cite-style" label="Citation style in exports">
        <Select
          id="cite-style"
          value={project.citation_style ?? "apa"}
          disabled={!can("editor")}
          onChange={(e) => void setStyle(e.target.value as "apa" | "de")}
        >
          <option value="apa">APA 7: (Project, 2019, 12:34)</option>
          <option value="de">Deutsch: (Project 2019, Min. 12:34)</option>
        </Select>
      </Field>
      <ExportButtons
        label="Summary statements as CSV"
        load={(d) => analysisApi.exportStatements(project.project_id, d)}
        name={`statements-${project.project_id}.csv`}
      />
      <span className="inline-flex flex-wrap items-center gap-1">
        {(["en", "de"] as const).map((lang) => (
          <Button
            key={lang}
            size="sm"
            variant={lang === "en" ? "secondary" : "ghost"}
            title="Models, prompt and codebook versions, settings, agreement figures and quality targets, as Markdown"
            onClick={() =>
              void analysisApi
                .methodAppendix(project.project_id, lang)
                .then((b) => download(b, `method-appendix-${project.project_id}-${lang}.md`))
                .catch((err: unknown) => setError(message(err)))
            }
          >
            {lang === "en" ? "Method appendix" : "(Deutsch)"}
          </Button>
        ))}
      </span>
      {error && <span className="type-caption text-danger">{error}</span>}
    </div>
  );
}

// --- hypothesis checks (#54) -------------------------------------------------------

function HypothesesTab({ project }: { project: Project }) {
  const { can } = useAuth();
  const list = useAsync(() => analysisApi.hypotheses(project.project_id), [project.project_id]);
  const [statement, setStatement] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");
  const running = list.data?.some((h) => h.status === "running");
  useEffect(() => {
    if (!running) return;
    const t = setInterval(list.reload, 3000);
    return () => clearInterval(t);
  }, [running, list.reload]);

  async function check() {
    setError("");
    try {
      const h = await analysisApi.checkHypothesis(project.project_id, statement);
      setStatement("");
      setOpen(h.hypothesis_id);
      list.reload();
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-prose text-muted-foreground">
        Test a statement against the corpus. YakHack searches about 100 passages, judges each one (supports, contradicts,
        neutral) with the words that show it, counts them per recording and speaker, and summarises both sides with the
        passages cited. It gives no verdict of its own: the passages are the result.
      </p>
      {error && <Banner>{error}</Banner>}
      {list.error && <Banner>{list.error.message}</Banner>}
      {can("editor") && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-0 flex-1">
            <Field id="hyp-statement" label="Statement" help="E.g. „Die Sprecher argumentieren eher mit Datenschutz als mit Sicherheit.“">
              <Input id="hyp-statement" value={statement} onChange={(e) => setStatement(e.target.value)} />
            </Field>
          </div>
          <Button variant="primary" disabled={statement.trim().length < 5} onClick={() => void check()}>
            Check
          </Button>
        </div>
      )}
      <ul className="flex flex-col gap-2">
        {list.data?.map((h) => (
          <li key={h.hypothesis_id} className="rounded-md border border-border bg-card px-3 py-2">
            <button type="button" className="w-full text-left" onClick={() => setOpen(open === h.hypothesis_id ? null : h.hypothesis_id)}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="type-label">{h.statement}</span>
                <StatusBadge tone={h.status === "done" ? "success" : h.status === "failed" ? "danger" : "info"}>
                  {h.status === "running" ? `${h.step}${h.total ? ` ${h.done}/${h.total}` : ""}` : h.status}
                </StatusBadge>
              </div>
              <p className="type-caption text-muted-foreground">
                {formatDate(h.created_at)} · {h.created_by} · {h.model}
                {h.counts && ` · ${sidesText(h.counts.total)}`}
              </p>
            </button>
            {open === h.hypothesis_id && h.status !== "running" && <HypothesisDetail projectId={project.project_id} id={h.hypothesis_id} />}
            {h.error && <p className="type-caption text-danger">{h.error}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function sidesText(c: { supports: number; contradicts: number; neutral: number }): string {
  return `${c.supports} support, ${c.contradicts} contradict, ${c.neutral} neutral`;
}

const verdictLabel: Record<string, string> = { supports: "Supports", contradicts: "Contradicts", neutral: "Neutral" };
const verdictTone = { supports: "success", contradicts: "danger", neutral: "neutral" } as const;

function HypothesisDetail({ projectId, id }: { projectId: string; id: string }) {
  const h = useAsync(() => analysisApi.hypothesis(projectId, id), [projectId, id]);
  if (h.error) return <Banner>{h.error.message}</Banner>;
  if (!h.data) return h.slow ? <Spinner label="Loading the passages" /> : null;
  return <HypothesisResult check={h.data} />;
}

export function HypothesisResult({ check }: { check: HypothesisCheck }) {
  const passages = check.passages ?? [];
  const byId = Object.fromEntries(passages.map((p) => [p.segment_id, p]));
  const sides = (["supports", "contradicts", "neutral"] as const).map((v) => ({ v, items: passages.filter((p) => p.judgement.verdict === v) }));
  const dropped = passages.filter((p) => !["supports", "contradicts", "neutral"].includes(p.judgement.verdict)).length;
  const relevant = check.counts ? check.counts.total.supports + check.counts.total.contradicts + check.counts.total.neutral : 0;
  return (
    <div className="mt-3 flex flex-col gap-3">
      {check.counts && (
        <p>
          <span className="type-label">{sidesText(check.counts.total)}</span>{" "}
          <span className="type-caption text-muted-foreground">
            of {passages.length} passages found; {dropped} irrelevant or without evidence. Searched for: {check.queries?.join(" · ")}
          </span>
        </p>
      )}
      {check.counts && relevant > 0 && (
        <p className="type-caption text-muted-foreground" data-testid="side-shares">
          Of the {relevant} relevant passages found: supports {shareText(check.counts.total.supports, relevant)}, contradicts{" "}
          {shareText(check.counts.total.contradicts, relevant)}, neutral {shareText(check.counts.total.neutral, relevant)}. The intervals
          (Wilson) only cover chance among the passages found, not what the search missed.
        </p>
      )}
      {check.counts && (
        <p className="max-w-[70ch] rounded-md bg-warning-soft px-3 py-2 type-caption text-foreground" data-testid="recall-note">
          <b className="font-medium">Completeness not measured.</b> The search looks at up to 100 passages and can miss relevant ones, so these
          counts are not the share of the corpus that supports or contradicts the statement. A passage it did not find is no evidence against
          it. Each passage was judged by a language model{check.model ? ` (${check.model})` : ""}, which can be wrong: read the passages.
        </p>
      )}
      {check.summary_statements && check.summary_statements.length > 0 && (
        <section>
          <h3 className="type-section-title">Both sides, from the passages</h3>
          <SummaryStatements
            statements={check.summary_statements}
            judge={check.model}
            source={(e) => {
              const p = byId[e.segment_id];
              return p ? (
                <Link
                  to={`/episodes/${encodeURIComponent(p.episode_id)}?t=${Math.floor(p.start)}`}
                  className={cn(
                    "ml-1 rounded-sm bg-muted px-1 align-baseline type-caption tabular text-foreground hover:underline",
                    e.snapped && "border border-dashed border-border",
                  )}
                  title={`${e.snapped ? "Found nearby (not cited by the model). " : ""}${p.episode_title ?? p.episode_id} · ${p.speaker}: “${p.text}”`}
                >
                  {formatTimestamp(p.start)}
                </Link>
              ) : null;
            }}
          />
        </section>
      )}
      {check.counts && check.counts.episodes.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          <SideTable title="Per recording" rows={check.counts.episodes.map((e) => ({ name: e.title ?? e.episode_id, ...e }))} />
          <SideTable title="Per speaker" rows={check.counts.speakers.map((s) => ({ name: s.speaker, ...s }))} />
        </div>
      )}
      {sides.map(({ v, items }) =>
        items.length ? (
          <details key={v}>
            <summary className="cursor-pointer type-label">
              {verdictLabel[v]} ({items.length})
            </summary>
            <ul className="mt-2 flex flex-col gap-2">
              {items.map((p: JudgedPassage) => (
                <li key={p.segment_id} className="rounded-md border border-border bg-card px-3 py-2">
                  <div className="flex flex-wrap items-center gap-2 type-caption text-muted-foreground">
                    <StatusBadge tone={verdictTone[v]}>{verdictLabel[v]}</StatusBadge>
                    <Link to={`/episodes/${encodeURIComponent(p.episode_id)}?t=${Math.floor(p.start)}`} className="text-primary hover:underline">
                      {p.episode_title ?? p.episode_id} · {formatTimestamp(p.start)}
                    </Link>
                    <span>{p.speaker}</span>
                  </div>
                  <p className="mt-1">
                    <MarkedText text={p.text} quotes={[p.judgement.quote]} />
                  </p>
                  {p.judgement.reason && <p className="type-caption text-muted-foreground">{p.judgement.reason}</p>}
                </li>
              ))}
            </ul>
          </details>
        ) : null,
      )}
    </div>
  );
}

function SideTable({ title, rows }: { title: string; rows: { name: string; supports: number; contradicts: number; neutral: number }[] }) {
  return (
    <table className="w-full text-left">
      <caption className="text-left type-label">{title}</caption>
      <thead>
        <tr className="type-caption text-muted-foreground">
          <th className="py-1 pr-2 font-medium" />
          <th className="py-1 pr-2 font-medium">Supports</th>
          <th className="py-1 pr-2 font-medium">Contradicts</th>
          <th className="py-1 pr-2 font-medium">Neutral</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.name} className="border-t border-border tabular">
            <td className="py-1 pr-2">{r.name}</td>
            <td className="py-1 pr-2">{r.supports}</td>
            <td className="py-1 pr-2">{r.contradicts}</td>
            <td className="py-1 pr-2">{r.neutral}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
