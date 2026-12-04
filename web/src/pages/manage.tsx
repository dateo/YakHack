import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { FileAudio, Plus, RotateCw, Settings, Trash2, Upload, Users, X } from "lucide-react";
import { useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { ConfirmDialog, SideSheet } from "@/components/ui/sheet";
import { Banner, StatusBadge } from "@/components/ui/status";
import { api, type AsrEngine, type Job } from "@/lib/api";
import { TEAM_NAME } from "@/lib/auth";
import { cn } from "@/lib/utils";

/* Managing the library: create a podcast, upload episodes, process again, delete. */

const LANGUAGES = [
  { value: "de", label: "German" },
  { value: "en", label: "English" },
  { value: "fr", label: "French" },
  { value: "es", label: "Spanish" },
  { value: "it", label: "Italian" },
  { value: "nl", label: "Dutch" },
];

const ASR_ENGINES: { value: AsrEngine; label: string }[] = [
  { value: "auto", label: "By language (recommended)" },
  { value: "whisper", label: "Whisper" },
  { value: "parakeet", label: "Parakeet" },
  { value: "whisper-npu", label: "Whisper on the NPU (FastFlowLM)" },
];

/** Which speech recognition transcribes the podcast's episodes. */
function AsrEngineField({ value, onChange, language }: { value: AsrEngine; onChange: (v: AsrEngine) => void; language?: string }) {
  const resolved =
    value === "auto" && language ? (language === "en" ? "Parakeet" : "Whisper, on the NPU when FastFlowLM is set up") : undefined;
  return (
    <Field
      id="podcast-asr-engine"
      label="Speech recognition"
      help={
        (resolved ? `By language means ${resolved} for this project. ` : "") +
        "Whisper is more accurate for German, Parakeet for English and three to four times faster. Whisper on the NPU needs a FastFlowLM server and falls back to Whisper on the CPU without one. Applies to recordings transcribed from now on."
      }
    >
      <Select id="podcast-asr-engine" value={value} onChange={(e) => onChange(e.target.value as AsrEngine)}>
        {ASR_ENGINES.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </Select>
    </Field>
  );
}

/** Several voices, or one host talking alone (skips speaker separation). */
function SeparateSpeakersField({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  return (
    <Checkbox
      id="podcast-separate-speakers"
      label="Several speakers"
      help="Tells the voices apart in each recording. Turn off for recordings with a single speaker: processing is faster and the whole recording is one speaker."
      checked={value}
      onChange={(e) => onChange(e.target.checked)}
    />
  );
}

/** Editors: change how a podcast's next episodes are processed. */
export function PodcastSettingsAction({ podcast }: { podcast: string }) {
  const [open, setOpen] = useState(false);
  const [engine, setEngine] = useState<AsrEngine>("auto");
  const [separate, setSeparate] = useState(true);
  const [language, setLanguage] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  async function start() {
    setOpen(true);
    setError(undefined);
    setLoaded(false);
    try {
      const found = (await api.podcasts()).find((p) => p.podcast_name === podcast);
      setEngine(found?.asr_engine ?? "auto");
      setSeparate(found?.separate_speakers ?? true);
      setLanguage(found?.language ?? undefined);
      setLoaded(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function save() {
    setBusy(true);
    setError(undefined);
    try {
      await api.updatePodcastSettings(podcast, { asr_engine: engine, separate_speakers: separate });
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button onClick={() => void start()}>
        <Settings aria-hidden /> Settings
      </Button>
      <SideSheet
        open={open}
        onClose={() => setOpen(false)}
        title={`Settings of ${podcast}`}
        description="Apply to recordings processed from now on. Recordings already transcribed keep their transcript; process one again to use the new settings."
        footer={
          <>
            <Button onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => void save()} disabled={busy || !loaded}>
              Save
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          {error && <Banner>{error}</Banner>}
          {loaded && (
            <>
              <AsrEngineField value={engine} onChange={setEngine} language={language} />
              <SeparateSpeakersField value={separate} onChange={setSeparate} />
            </>
          )}
        </div>
      </SideSheet>
    </>
  );
}

const AUDIO_TYPES = ".mp3,.m4a,.mp4,.wav,.flac,.ogg,.opus,.aac";

// --- Teams ----------------------------------------------------------------

/**
 * Which teams may see a podcast: a checkbox per known team; admins can also
 * name a team that no podcast uses yet.
 */
export function TeamPicker({
  value,
  onChange,
  options,
  allowOther,
}: {
  value: string[];
  onChange: (teams: string[]) => void;
  options: string[];
  allowOther: boolean;
}) {
  const [other, setOther] = useState("");
  const all = [...new Set([...options, ...value])].sort((a, b) => a.localeCompare(b));
  const candidate = other.trim();
  const otherError = candidate && !TEAM_NAME.test(candidate) ? "Use letters, digits, spaces, dots, dashes or underscores." : undefined;
  function toggle(team: string, on: boolean) {
    onChange(on ? [...new Set([...value, team])] : value.filter((t) => t !== team));
  }
  function add() {
    if (!candidate || otherError) return;
    onChange([...new Set([...value, candidate])]);
    setOther("");
  }
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="type-label">Teams</legend>
      <p className="type-caption text-muted-foreground">Only members of these teams see the project, its transcripts and its passages in answers. Admins see everything.</p>
      {all.length === 0 && !allowOther && <p className="type-caption text-muted-foreground">No teams yet.</p>}
      {all.map((team) => (
        <Checkbox key={team} id={`team-${team}`} label={team} checked={value.includes(team)} onChange={(e) => toggle(team, e.target.checked)} />
      ))}
      {allowOther && (
        <div className="flex flex-col gap-1">
          <div className="flex gap-2">
            <label htmlFor="team-other" className="sr-only">
              Another team
            </label>
            <Input
              id="team-other"
              value={other}
              placeholder="Another team"
              onChange={(e) => setOther(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  add();
                }
              }}
              aria-invalid={!!otherError}
              maxLength={63}
            />
            <Button size="sm" className="h-[var(--control-h)]" onClick={add} disabled={!candidate || !!otherError}>
              <Plus aria-hidden /> Add
            </Button>
          </div>
          {otherError && <p className="type-caption text-danger">{otherError}</p>}
          <p className="type-caption text-muted-foreground">Use the name of the Keycloak group below /teams/.</p>
        </div>
      )}
      {allowOther && value.length === 0 && <p className="type-caption text-warning">No team chosen: only admins will see this project.</p>}
    </fieldset>
  );
}

/** Admins: change which teams see a podcast. */
export function PodcastTeamsAction({ podcast }: { podcast: string }) {
  const [open, setOpen] = useState(false);
  const [teams, setTeams] = useState<string[]>([]);
  const [known, setKnown] = useState<string[]>([]);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  async function start() {
    setOpen(true);
    setError(undefined);
    setLoaded(false);
    try {
      const podcasts = await api.podcasts();
      setTeams(podcasts.find((p) => p.podcast_name === podcast)?.teams ?? []);
      setKnown([...new Set(podcasts.flatMap((p) => p.teams))]);
      setLoaded(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function save() {
    setBusy(true);
    setError(undefined);
    try {
      await api.setPodcastTeams(podcast, teams);
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button onClick={() => void start()}>
        <Users aria-hidden /> Teams
      </Button>
      <SideSheet
        open={open}
        onClose={() => setOpen(false)}
        title={`Teams of ${podcast}`}
        description="Changes apply at once: people outside these teams no longer see the project."
        footer={
          <>
            <Button onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => void save()} disabled={busy || !loaded}>
              Save teams
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          {error && <Banner>{error}</Banner>}
          {loaded && <TeamPicker value={teams} onChange={setTeams} options={known} allowOther />}
        </div>
      </SideSheet>
    </>
  );
}

// --- Create podcast -------------------------------------------------------

export function CreatePodcastSheet({
  open,
  onClose,
  onCreated,
  knownTeams = [],
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (name: string) => void;
  /** teams already used by podcasts (offered to admins) */
  knownTeams?: string[];
}) {
  const { me, can } = useAuth();
  const isAdmin = can("admin");
  const defaultTeams = me.teams.length === 1 ? me.teams : [];
  const [teams, setTeams] = useState<string[]>(defaultTeams);
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("de");
  const [asrEngine, setAsrEngine] = useState<AsrEngine>("auto");
  const [separateSpeakers, setSeparateSpeakers] = useState(true);
  const [description, setDescription] = useState("");
  const [speakers, setSpeakers] = useState<string[]>([""]);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const trimmed = name.trim();
  const nameError = trimmed.includes("/") ? "A project name cannot contain “/”." : undefined;
  const speakerNames = speakers.map((s) => s.trim()).filter(Boolean);
  const duplicate = speakerNames.find((s, i) => speakerNames.findIndex((t) => t.toLowerCase() === s.toLowerCase()) !== i);
  const noTeamYet = !isAdmin && me.teams.length === 0;
  const teamMissing = !isAdmin && teams.length === 0;

  function reset() {
    setName("");
    setLanguage("de");
    setAsrEngine("auto");
    setSeparateSpeakers(true);
    setDescription("");
    setSpeakers([""]);
    setTeams(defaultTeams);
    setError(undefined);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!trimmed || nameError || duplicate || teamMissing) return;
    setBusy(true);
    setError(undefined);
    try {
      await api.createPodcast({
        podcast_name: trimmed,
        language,
        description: description.trim(),
        default_speakers: speakerNames.map((s) => ({ name: s, description: "" })),
        teams,
        asr_engine: asrEngine,
        separate_speakers: separateSpeakers,
      });
      reset();
      onCreated(trimmed);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SideSheet
      open={open}
      onClose={onClose}
      title="Create project"
      description="Recordings are uploaded into a project. The regular speakers help YakHack name voices."
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="create-podcast" disabled={busy || !trimmed || !!nameError || !!duplicate || teamMissing}>
            Create project
          </Button>
        </>
      }
    >
      <form id="create-podcast" onSubmit={submit} className="flex flex-col gap-4">
        {error && <Banner>{error}</Banner>}
        {noTeamYet && (
          <Banner tone="warning">You are not in a team yet, so nobody could see a project you create. Ask a YakHack admin to add you to a team.</Banner>
        )}
        <Field id="podcast-name" label="Name" error={nameError}>
          <Input id="podcast-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required autoFocus aria-invalid={!!nameError} />
        </Field>
        <Field id="podcast-language" label="Language" help="The language most recordings are spoken in; transcription uses it.">
          <Select id="podcast-language" value={language} onChange={(e) => setLanguage(e.target.value)}>
            {LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </Select>
        </Field>
        <AsrEngineField value={asrEngine} onChange={setAsrEngine} language={language} />
        <SeparateSpeakersField value={separateSpeakers} onChange={setSeparateSpeakers} />
        <Field id="podcast-description" label="Description">
          <Textarea id="podcast-description" value={description} onChange={(e) => setDescription(e.target.value)} rows={3} />
        </Field>
        {!noTeamYet && <TeamPicker value={teams} onChange={setTeams} options={isAdmin ? [...me.teams, ...knownTeams] : me.teams} allowOther={isAdmin} />}
        <fieldset className="flex flex-col gap-2">
          <legend className="type-label">Regular speakers</legend>
          <p className="type-caption text-muted-foreground">
            People who speak in most recordings. Anyone else is marked as a guest. Voice samples can be added later.
          </p>
          {speakers.map((s, i) => (
            <div key={i} className="flex gap-2">
              <label htmlFor={`speaker-${i}`} className="sr-only">
                Speaker {i + 1}
              </label>
              <Input
                id={`speaker-${i}`}
                value={s}
                placeholder="Name"
                onChange={(e) => setSpeakers((list) => list.map((v, j) => (j === i ? e.target.value : v)))}
              />
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Remove speaker ${i + 1}`}
                title="Remove"
                disabled={speakers.length === 1}
                onClick={() => setSpeakers((list) => list.filter((_, j) => j !== i))}
              >
                <X aria-hidden />
              </Button>
            </div>
          ))}
          {duplicate && <p className="type-caption text-danger">“{duplicate}” is listed twice.</p>}
          <div>
            <Button size="sm" onClick={() => setSpeakers((list) => [...list, ""])}>
              <Plus aria-hidden /> Add speaker
            </Button>
          </div>
        </fieldset>
      </form>
    </SideSheet>
  );
}

// --- Upload episodes --------------------------------------------------------

interface UploadItem {
  file: File;
  progress: number;
  state: "waiting" | "uploading" | "queued" | "failed";
  job?: Job;
  error?: string;
}

function formatSize(bytes: number) {
  return bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}

export function UploadSheet({ podcast, open, onClose }: { podcast: string; open: boolean; onClose: () => void }) {
  const [items, setItems] = useState<UploadItem[]>([]);
  const [nameSpeakers, setNameSpeakers] = useState(true);
  const [aiSummary, setAiSummary] = useState(true);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function add(files: FileList | null) {
    if (!files) return;
    const next = Array.from(files).map((file) => ({ file, progress: 0, state: "waiting" as const }));
    setItems((list) => [...list.filter((i) => i.state !== "queued"), ...next]);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    add(e.dataTransfer.files);
  }

  function update(index: number, patch: Partial<UploadItem>) {
    setItems((list) => list.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  async function uploadAll() {
    setBusy(true);
    for (let i = 0; i < items.length; i++) {
      if (items[i].state === "queued") continue;
      update(i, { state: "uploading", progress: 0, error: undefined });
      try {
        const job = await api.uploadEpisode(
          podcast,
          items[i].file,
          { name_speakers: nameSpeakers, with_ai_summary: aiSummary },
          (p) => update(i, { progress: p }),
        );
        update(i, { state: "queued", progress: 1, job });
      } catch (err) {
        update(i, { state: "failed", error: err instanceof Error ? err.message : String(err) });
      }
    }
    setBusy(false);
  }

  const pending = items.filter((i) => i.state === "waiting" || i.state === "failed").length;
  const queued = items.filter((i) => i.state === "queued").length;

  return (
    <SideSheet
      open={open}
      onClose={onClose}
      title="Upload recordings"
      description={`Into ${podcast}. Each file is stored, then transcribed in turn; Processing shows the progress.`}
      footer={
        <>
          {queued > 0 && (
            <Button asChild>
              <Link to="/processing">Show processing</Link>
            </Button>
          )}
          <Button onClick={onClose} disabled={busy}>
            {queued > 0 && pending === 0 ? "Done" : "Cancel"}
          </Button>
          <Button variant="primary" onClick={() => void uploadAll()} disabled={busy || pending === 0}>
            <Upload aria-hidden /> {pending > 1 ? `Upload ${pending} files` : "Upload"}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex flex-col items-center gap-2 rounded-lg border border-dashed border-input px-4 py-8 text-center transition-colors",
            dragging && "border-primary bg-primary-soft",
          )}
        >
          <FileAudio className="size-6 text-subtle-foreground" aria-hidden />
          <p>Drop audio files here</p>
          <p className="type-caption text-muted-foreground">MP3, M4A, WAV, FLAC, OGG, Opus or AAC</p>
          <Button size="sm" onClick={() => input.current?.click()} disabled={busy}>
            Choose files
          </Button>
          <input
            ref={input}
            type="file"
            accept={AUDIO_TYPES}
            multiple
            className="sr-only"
            aria-label="Choose audio files"
            onChange={(e) => {
              add(e.target.files);
              e.target.value = "";
            }}
          />
        </div>

        {items.length > 0 && (
          <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
            {items.map((item, i) => (
              <li key={`${item.file.name}-${i}`} className="flex flex-col gap-1 px-3 py-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate type-label" title={item.file.name}>
                    {item.file.name}
                  </span>
                  <span className="flex shrink-0 items-center gap-2 type-caption text-muted-foreground">
                    <span className="tabular">{formatSize(item.file.size)}</span>
                    {item.state === "queued" && (
                      <StatusBadge tone="info">{item.job?.position ? `Queued, position ${item.job.position}` : "Queued"}</StatusBadge>
                    )}
                    {item.state === "failed" && <StatusBadge tone="danger">Not uploaded</StatusBadge>}
                    {item.state === "waiting" && !busy && (
                      <button type="button" aria-label={`Remove ${item.file.name}`} onClick={() => setItems((l) => l.filter((_, j) => j !== i))}>
                        <X className="size-4" aria-hidden />
                      </button>
                    )}
                  </span>
                </div>
                {item.state === "uploading" && (
                  <div className="h-1.5 overflow-hidden rounded-full bg-sunken" role="progressbar" aria-label={`Uploading ${item.file.name}`} aria-valuenow={Math.round(item.progress * 100)}>
                    <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.round(item.progress * 100)}%` }} />
                  </div>
                )}
                {item.error && <p className="type-caption text-danger">{item.error}</p>}
              </li>
            ))}
          </ul>
        )}

        <fieldset className="flex flex-col gap-3">
          <legend className="sr-only">Processing options</legend>
          <Checkbox
            id="opt-speakers"
            label="Name speakers from the regular speakers"
            help="Matches voices to the project's regular speakers and marks everyone else as a guest. Off: speakers are still told apart, as Speaker 1, Speaker 2 and so on."
            checked={nameSpeakers}
            onChange={(e) => setNameSpeakers(e.target.checked)}
          />
          <Checkbox
            id="opt-summary"
            label="Write a summary"
            help="Summary, topics and genre from the language model. Takes longer."
            checked={aiSummary}
            onChange={(e) => setAiSummary(e.target.checked)}
          />
        </fieldset>
      </div>
    </SideSheet>
  );
}

// --- Episode actions --------------------------------------------------------

export function EpisodeActions({ episodeId, podcast, title }: { episodeId: string; podcast: string; title: string }) {
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState<"reprocess" | "delete" | null>(null);
  const [deleteAudio, setDeleteAudio] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: "danger" | "info"; text: string }>();

  async function run() {
    setBusy(true);
    setMessage(undefined);
    try {
      if (confirm === "reprocess") {
        const job = await api.reprocess(episodeId);
        setConfirm(null);
        setMessage({ tone: "info", text: job.position ? `Queued for processing, position ${job.position}.` : "Processing started." });
      } else if (confirm === "delete") {
        await api.deleteEpisode(episodeId, deleteAudio);
        setConfirm(null);
        navigate(`/podcasts/${encodeURIComponent(podcast)}`, { replace: true });
      }
    } catch (err) {
      setConfirm(null);
      setMessage({ tone: "danger", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button onClick={() => setConfirm("reprocess")}>
        <RotateCw aria-hidden /> Process again
      </Button>
      <Button variant="danger-outline" onClick={() => setConfirm("delete")}>
        <Trash2 aria-hidden /> Delete
      </Button>
      {message && (
        <div className="basis-full">
          <Banner tone={message.tone}>
            {message.text} {message.tone === "info" && <Link to="/processing" className="text-primary hover:underline">Show processing</Link>}
          </Banner>
        </div>
      )}
      <ConfirmDialog
        open={confirm === "reprocess"}
        title="Process this recording again?"
        confirmLabel="Process again"
        busy={busy}
        onConfirm={() => void run()}
        onCancel={() => setConfirm(null)}
      >
        “{title}” is transcribed again from its audio file. Edits made to its transcript are replaced.
      </ConfirmDialog>
      <ConfirmDialog
        open={confirm === "delete"}
        title="Delete this recording?"
        confirmLabel="Delete recording"
        danger
        busy={busy}
        onConfirm={() => void run()}
        onCancel={() => setConfirm(null)}
      >
        <p>“{title}”, its transcript and summary are removed from YakHack. This cannot be undone.</p>
        <div className="mt-3">
          <Checkbox id="delete-audio" label="Also delete the audio file" checked={deleteAudio} onChange={(e) => setDeleteAudio(e.target.checked)} />
        </div>
      </ConfirmDialog>
    </>
  );
}

// --- Delete podcast -----------------------------------------------------------

export function DeletePodcastAction({ podcast, episodeCount }: { podcast: string; episodeCount: number | undefined }) {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [deleteAudio, setDeleteAudio] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function run() {
    setBusy(true);
    setError(undefined);
    try {
      await api.deletePodcast(podcast, deleteAudio);
      setOpen(false);
      navigate("/podcasts", { replace: true });
    } catch (err) {
      setOpen(false);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const episodes = episodeCount === undefined ? "all its recordings" : episodeCount === 1 ? "its 1 recording" : `its ${episodeCount} recordings`;
  return (
    <>
      <Button variant="danger-outline" onClick={() => setOpen(true)}>
        <Trash2 aria-hidden /> Delete project
      </Button>
      {error && (
        <div className="basis-full">
          <Banner>{error}</Banner>
        </div>
      )}
      <ConfirmDialog
        open={open}
        title={`Delete ${podcast}?`}
        confirmLabel="Delete project"
        danger
        busy={busy}
        onConfirm={() => void run()}
        onCancel={() => setOpen(false)}
      >
        <p>The project, {episodes}, their transcripts and summaries are removed from YakHack. This cannot be undone.</p>
        <div className="mt-3">
          <Checkbox id="delete-podcast-audio" label="Also delete the audio files" checked={deleteAudio} onChange={(e) => setDeleteAudio(e.target.checked)} />
        </div>
      </ConfirmDialog>
    </>
  );
}
