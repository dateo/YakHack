import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { MessageSquareText, Plus, FolderOpen as PodcastIcon, RotateCw, Upload } from "lucide-react";
import { CreatePodcastSheet, DeletePodcastAction, EpisodeActions, PodcastSettingsAction, PodcastTeamsAction, UploadSheet } from "@/pages/manage";
import { Page } from "@/components/app-shell";
import { RequireRole, useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Textarea } from "@/components/ui/form";
import { SideSheet } from "@/components/ui/sheet";
import { Banner, Chip, EmptyState, Skeleton } from "@/components/ui/status";
import { api, type EpisodeDetail, type ProvenanceRecord, type Segment, type Statement, type TranscriptQuality } from "@/lib/api";
import { formatCount, formatDate, formatDuration, formatTimestamp } from "@/lib/format";
import { BAND_LIMITS, CHANGED, EVIDENCE, EVIDENCE_ORDER, badgeText, band, evidenceDetails } from "@/lib/evidence";
import { qualityParts, qualitySource, speakerNote } from "@/lib/transcript-quality";
import { useAsync } from "@/lib/use-async";
import { cn } from "@/lib/utils";

/* Podcasts, a podcast's episodes and one episode's transcript (dateo DataTable rows are links). */

const th = "h-9 px-3 text-left type-label text-muted-foreground bg-muted border-b border-border";
const td = "h-[var(--row-h)] px-3 type-table border-b border-border";

const normWord = (word: string) => word.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** The segment text with the words the transcript is unsure of marked, matched in spoken order (#50). */
export function SegmentText({ segment }: { segment: Segment }) {
  const uncertain = segment.uncertain_words ?? [];
  if (segment.updated || uncertain.length === 0) return <>{segment.text}</>;
  let next = 0;
  return (
    <>
      {segment.text.split(/(\s+)/).map((token, i) => {
        const hit = next < uncertain.length && normWord(token) !== "" && normWord(token) === normWord(uncertain[next].word);
        if (!hit) return <span key={i}>{token}</span>;
        const word = uncertain[next++];
        return (
          <mark key={i} className="rounded-sm bg-warning-soft px-0.5 text-foreground underline decoration-dotted"
            title={`Uncertain transcription (confidence ${Math.round(word.score * 100)} %): listen before quoting`}>
            {token}
          </mark>
        );
      })}
    </>
  );
}

const FLAGGED: Partial<Record<Statement["status"], string>> = {
  unsupported: "Automatic check: probably not supported by its passages",
  contradicted: "Automatic check: its passages probably say otherwise",
  quote_failed: "Automatic check: quoted words not found in its passages",
  uncited: "No source given",
};

/** The mark's tooltip: what the automatic check found, with its confidence; a hint to verify, not a verdict. */
export function flagTitle(s: Statement): string | undefined {
  const flag = FLAGGED[s.status];
  if (!flag) return undefined;
  const confidence = s.support?.confidence;
  return confidence != null && s.status !== "uncited" && s.status !== "quote_failed"
    ? `${flag} (check rated ${band(confidence)}). Check the sources before relying on it.`
    : s.status === "uncited"
      ? `${flag}: verify it before relying on it.`
      : `${flag}. Check the sources before relying on it.`;
}

/** "12 statements · 10 supported by their passages · 1 not supported · 1 without a source" */
export function statementCounts(statements: Statement[]): string {
  const count = (status: Statement["status"]) => statements.filter((s) => s.status === status).length;
  const parts = [`${statements.length} ${statements.length === 1 ? "statement" : "statements"}, automatic check`];
  if (count("supported")) parts.push(`${count("supported")} supported by their passages`);
  const flagged = count("unsupported") + count("contradicted") + count("quote_failed");
  if (flagged) parts.push(`${flagged} probably not`);
  if (count("uncited")) parts.push(`${count("uncited")} without a source`);
  if (count("unchecked")) parts.push(`${count("unchecked")} not checked`);
  return parts.join(" · ");
}

/** The summary sentence by sentence, each with its sources; doubtful sentences are marked (#51). */
/** A person's decision on a statement, in words (#53). */
export function reviewText(r: NonNullable<Statement["review"]>): string {
  const who = `${r.reviewer}, ${formatDate(r.reviewed_at)}`;
  const base =
    r.verdict === "accepted"
      ? `Accepted by ${who}`
      : r.verdict === "corrected"
        ? `Corrected by ${who}: other passages show it. ${r.reason}`
        : `Rejected by ${who}: ${r.reason}`;
  return r.outdated ? `${base} (for an earlier wording of the summary)` : base;
}

const badgeTone = {
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger",
  neutral: "bg-muted text-muted-foreground",
} as const;

/** What the badges, bands and marks mean, and that the check itself can be wrong. */
/** "Transcript quality": engine and language, measured error rate, uncertain words (accuracy plan, slice 3). */
export function TranscriptQualityLine({ quality }: { quality?: TranscriptQuality }) {
  if (!quality) return null;
  const source = qualitySource(quality);
  return (
    <div className="border-b border-border px-4 py-2 type-caption text-muted-foreground" data-testid="transcript-quality">
      <p>
        <b className="font-medium text-foreground">Transcript quality:</b> {qualityParts(quality).join(" · ")}
        {quality.edited_segments > 0 && ` · ${quality.edited_segments} segment${quality.edited_segments === 1 ? "" : "s"} corrected by hand`}
      </p>
      <details className="mt-1">
        <summary className="cursor-pointer text-subtle-foreground hover:text-foreground">What this means</summary>
        <ul className="mt-1 flex flex-col gap-1">
          <li>
            Word error rate: the share of words the engine gets wrong (substituted, missing or added).{" "}
            {source ?? "YakHack has not measured this engine in this language, so no figure is given."}
          </li>
          <li>
            Uncertain words: words the alignment scored below {quality.uncertain_below}, marked in the text. Listen before quoting them.
            Words not marked can still be wrong.
          </li>
          <li>Speaker names marked &quot;name uncertain&quot; were matched to a voice sample, but not closely enough to be sure.</li>
        </ul>
      </details>
    </div>
  );
}

/** The speakers, with how sure their names are. */
export function SpeakerList({ speakers }: { speakers: EpisodeDetail["speakers"] }) {
  return (
    <ul className="mt-1 flex flex-col gap-1">
      {speakers.map((s) => {
        const note = speakerNote(s.identification);
        return (
          <li key={s.name} data-testid="speaker">
            <span className="flex items-center gap-2">
              <span>{s.name}</span>
              {s.role === "guest" && <Chip>Guest</Chip>}
              {note?.uncertain && <span className="rounded-sm bg-warning-soft px-1 type-caption text-foreground">name uncertain</span>}
            </span>
            {note && <span className="block type-caption text-muted-foreground">{note.text}</span>}
          </li>
        );
      })}
    </ul>
  );
}

export function EvidenceLegend({ judge }: { judge?: string }) {
  return (
    <details className="mt-1 type-caption text-muted-foreground" data-testid="evidence-legend">
      <summary className="cursor-pointer text-subtle-foreground hover:text-foreground">How to read the checks</summary>
      <ul className="mt-1 flex flex-col gap-1">
        {EVIDENCE_ORDER.map((status) => (
          <li key={status}>
            <span className={cn("mr-1 rounded-sm px-1", badgeTone[EVIDENCE[status].tone])}>{EVIDENCE[status].label}</span>
            {EVIDENCE[status].meaning}
          </li>
        ))}
        <li>
          <b className="font-medium text-foreground">high, medium, low</b>: the checking model&apos;s rating of itself (high from{" "}
          {BAND_LIMITS.high}, medium from {BAND_LIMITS.medium}). It is not a probability: the model is not calibrated. Click a badge
          for the number.
        </li>
        <li>
          The check is made by a language model{judge ? ` (${judge})` : ""} and can be wrong itself. Listen to the sources before
          quoting a statement.
        </li>
        <li>A time with a dashed border: a passage found next to the cited one, not cited by the model.</li>
        <li>✓, rejected, corrected: a person&apos;s review. It outranks the automatic check.</li>
      </ul>
    </details>
  );
}

export function SummaryStatements({
  statements,
  review,
  judge,
  source,
}: {
  statements: Statement[];
  /** how a source is shown; default: its time, linked to the transcript on this page */
  source?: (e: Statement["evidence"][number]) => ReactNode;
  /** with it, reviewers can decide on each statement (#53) */
  review?: { episodeId: string; segments: Segment[]; onReviewed: () => void };
  /** the model that made the automatic check, for the legend */
  judge?: string;
}) {
  const [reviewing, setReviewing] = useState<number | null>(null);
  const [details, setDetails] = useState<number | null>(null);
  const rejected = statements.filter((s) => s.review?.verdict === "rejected" && !s.review.outdated).length;
  return (
    <div className="mt-1 max-w-[70ch]">
      <p className="type-caption text-subtle-foreground">
        {statementCounts(statements)}
        {rejected > 0 && ` · ${rejected} rejected by a reviewer`}
      </p>
      <EvidenceLegend judge={judge} />
      <p className="mt-1 text-muted-foreground">
        {statements.map((s, i) => {
          const flag = flagTitle(s);
          const r = s.review && !s.review.outdated ? s.review : null;
          return (
            <span key={i}>
              <span
                data-status={s.status}
                data-review={r?.verdict}
                className={cn(
                  flag && !r && "rounded-sm bg-warning-soft text-foreground underline decoration-warning decoration-wavy",
                  r?.verdict === "rejected" && "text-danger line-through decoration-danger",
                )}
                title={s.review ? reviewText(s.review) : flag}
              >
                {s.text}
              </span>
              <button
                type="button"
                data-badge={s.status}
                aria-expanded={details === i}
                aria-label={`Check result: ${badgeText(s)}. Show details.`}
                onClick={() => setDetails(details === i ? null : i)}
                className={cn("ml-1 rounded-sm px-1 align-baseline type-caption hover:underline", badgeTone[EVIDENCE[s.status].tone])}
              >
                {badgeText(s)}
              </button>
              {r?.verdict === "accepted" && (
                <span className="ml-1 type-caption text-success" title={reviewText(r)}>
                  ✓
                </span>
              )}
              {r?.verdict === "rejected" && (
                <span className="ml-1 rounded-sm bg-danger-soft px-1 type-caption text-danger" title={reviewText(r)}>
                  rejected
                </span>
              )}
              {r?.verdict === "corrected" &&
                r.passages?.map((p) => (
                  <Link
                    key={`c-${p.segment_id}`}
                    to={`?t=${p.start}`}
                    className="ml-1 rounded-sm border border-success px-1 align-baseline type-caption tabular text-foreground hover:underline"
                    title={`Named by ${r.reviewer}: ${p.speaker || "Unknown speaker"}: \u201c${p.text}\u201d`}
                    data-corrected
                  >
                    {formatTimestamp(p.start)}
                  </Link>
                ))}
              {s.evidence.map((e) => source ? <span key={e.segment_id} className="contents">{source(e)}</span> : (
                <Link
                  key={e.segment_id}
                  to={`?t=${e.start}`}
                  className={cn(
                    "ml-1 rounded-sm bg-muted px-1 align-baseline type-caption tabular text-foreground hover:underline",
                    e.snapped && "border border-dashed border-border",
                    e.changed && "text-warning line-through",
                  )}
                  data-snapped={e.snapped || undefined}
                  data-changed={e.changed || undefined}
                  title={`${e.changed ? `This passage is ${CHANGED}. ` : ""}${e.snapped ? "Found nearby (not cited by the model). " : ""}${e.speaker || "Unknown speaker"}: \u201c${e.quote}\u201d`}
                >
                  {formatTimestamp(e.start)}
                </Link>
              ))}
              {review && (
                <ReviewStatementButton onClick={() => setReviewing(i)} label={`Review: ${s.text}`} />
              )}{" "}
            </span>
          );
        })}
      </p>
      {details !== null && statements[details] && (
        <div role="region" aria-label="Check details" className="mt-2 rounded-md border border-border bg-muted/40 p-2 type-caption">
          <p className="text-foreground">
            Statement {details + 1}: {"\u201c"}{statements[details].text}{"\u201d"}
          </p>
          <ul className="mt-1 list-disc pl-4 text-muted-foreground">
            {evidenceDetails(statements[details]).map((line) => (
              <li key={line}>{line}</li>
            ))}
            {statements[details].review && <li>{reviewText(statements[details].review!)}</li>}
          </ul>
        </div>
      )}
      {review && reviewing !== null && (
        <StatementReviewSheet
          episodeId={review.episodeId}
          index={reviewing}
          statement={statements[reviewing]}
          segments={review.segments}
          onClose={() => setReviewing(null)}
          onSaved={() => {
            setReviewing(null);
            review.onReviewed();
          }}
        />
      )}
    </div>
  );
}

function ReviewStatementButton({ onClick, label }: { onClick: () => void; label: string }) {
  const { can } = useAuth();
  if (!can("reviewer")) return null;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title="Accept, correct or reject this statement"
      className="ml-1 rounded-sm px-1 align-baseline type-caption text-subtle-foreground hover:bg-accent hover:text-foreground"
    >
      review
    </button>
  );
}

function StatementReviewSheet({
  episodeId,
  index,
  statement,
  segments,
  onClose,
  onSaved,
}: {
  episodeId: string;
  index: number;
  statement: Statement;
  segments: Segment[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const prior = statement.review && !statement.review.outdated ? statement.review : null;
  const [verdict, setVerdict] = useState<"accepted" | "corrected" | "rejected">(prior?.verdict ?? "accepted");
  const [reason, setReason] = useState(prior?.reason ?? "");
  const [chosen, setChosen] = useState<number[]>(prior?.segment_indices ?? []);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const matches = useMemo(() => {
    const q = search.trim().toLowerCase();
    return segments
      .map((s, i) => ({ s, i }))
      .filter(({ s, i }) => chosen.includes(i) || (q.length >= 2 && s.text.toLowerCase().includes(q)))
      .slice(0, 30);
  }, [segments, search, chosen]);

  async function save() {
    setError("");
    try {
      await api.reviewStatement(episodeId, index, { verdict, reason, segment_indices: verdict === "corrected" ? chosen : [] });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <SideSheet
      open
      onClose={onClose}
      title="Review this statement"
      description="Your decision is kept with your name and the time. A rejected statement stays in the summary, marked."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => void save()}>
            Save decision
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <blockquote className="border-l-2 border-border pl-2">{statement.text}</blockquote>
        {error && <Banner>{error}</Banner>}
        <fieldset className="flex flex-col gap-2">
          <legend className="type-label">Decision</legend>
          {(
            [
              ["accepted", "Accept: its passages say this"],
              ["corrected", "Correct: right, but other passages show it"],
              ["rejected", "Reject: wrong or not supported"],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="flex items-center gap-2">
              <input type="radio" name="verdict" value={value} checked={verdict === value} onChange={() => setVerdict(value)} />
              {label}
            </label>
          ))}
        </fieldset>
        {verdict !== "accepted" && (
          <Field id="sr-reason" label="Why" help={verdict === "rejected" ? "Required: what is wrong with it." : "Required: what the other passages show."}>
            <Textarea id="sr-reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
        )}
        {verdict === "corrected" && (
          <div className="flex flex-col gap-2">
            <Field id="sr-search" label="Find the passages that show it" help="Type a few words from the transcript; pick up to 10.">
              <Input id="sr-search" value={search} onChange={(e) => setSearch(e.target.value)} />
            </Field>
            <ul className="flex flex-col gap-1">
              {matches.map(({ s, i }) => (
                <li key={s.segment_id}>
                  <Checkbox
                    id={`sr-seg-${i}`}
                    label={`${formatTimestamp(s.start)} ${s.speaker || ""}: ${s.text}`}
                    checked={chosen.includes(i)}
                    onChange={(e) => setChosen((c) => (e.target.checked ? [...c, i] : c.filter((x) => x !== i)))}
                  />
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </SideSheet>
  );
}

const PROVENANCE_LABELS: Record<string, string> = {
  transcription: "Transcript",
  summary: "Summary",
  categories: "Topics and persons",
  speaker_summaries: "Speaker summaries",
  support_check: "Source check",
};

/** One line per result: what produced it, then the versions it rests on. */
export function provenanceLine(task: string, r: ProvenanceRecord): string {
  const made =
    task === "transcription"
      ? [r.asr_engine && `engine ${r.asr_engine}`, r.language && `language ${r.language}`]
      : [
          r.model,
          r.prompt_version && `prompt ${r.prompt_version}`,
          r.temperature != null && `temperature ${r.temperature}`,
          r.context_tokens && `context ${r.context_tokens}`,
          r.server,
        ];
  const versions = [
    r.transcript_version && `transcript ${r.transcript_version}`,
    r.yakhack_version && `YakHack ${r.yakhack_version}`,
    r.created_at && new Date(r.created_at).toLocaleString(),
  ];
  return [...made, ...versions].filter(Boolean).join(" · ");
}

/** "How this was made": model, prompt version, settings and versions behind each result (#50). */
export function ProvenancePanel({ provenance }: { provenance?: Record<string, ProvenanceRecord> | null }) {
  if (!provenance || Object.keys(provenance).length === 0) return null;
  return (
    <details className="mt-3 type-caption text-muted-foreground">
      <summary className="cursor-pointer select-none">How this was made</summary>
      <dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[10rem_1fr]">
        {Object.entries(provenance).map(([task, r]) => (
          <div key={task} className="contents">
            <dt className="type-label text-foreground">{PROVENANCE_LABELS[task] ?? task}</dt>
            <dd className="tabular">{provenanceLine(task, r)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

function TableFrame({ children }: { children: React.ReactNode }) {
  return <div className="overflow-x-auto rounded-lg border border-border bg-card shadow-sm">{children}</div>;
}

function LoadingRows({ cols }: { cols: number }) {
  return (
    <>
      {Array.from({ length: 5 }, (_, r) => (
        <tr key={r}>
          {Array.from({ length: cols }, (_, c) => (
            <td key={c} className={td}>
              <Skeleton className="h-3.5 w-3/4" />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

export function PodcastsPage() {
  const navigate = useNavigate();
  const { data, error, loading, slow, reload } = useAsync(() => api.podcasts(), []);
  const [creating, setCreating] = useState(false);
  const { can } = useAuth();
  return (
    <Page
      title="Projects"
      breadcrumb="Library"
      actions={
        <RequireRole role="editor">
          <Button variant="primary" onClick={() => setCreating(true)}>
            <Plus aria-hidden /> Create project
          </Button>
        </RequireRole>
      }
    >
      <CreatePodcastSheet
        open={creating}
        onClose={() => setCreating(false)}
        knownTeams={[...new Set((data ?? []).flatMap((p) => p.teams ?? []))]}
        onCreated={(name) => {
          setCreating(false);
          navigate(`/podcasts/${encodeURIComponent(name)}`);
        }}
      />
      {error && (
        <Banner>
          The project list could not be loaded. {error.message}{" "}
          <Button variant="link" onClick={reload}>
            Try again
          </Button>
        </Banner>
      )}
      <TableFrame>
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={th}>Project</th>
              <th className={cn(th, "text-right")}>Recordings</th>
              <th className={th}>Last recording</th>
              <th className={th}>Language</th>
              <th className={th}>Genre</th>
              <th className={th}>Teams</th>
            </tr>
          </thead>
          <tbody>
            {loading && slow && !data && <LoadingRows cols={6} />}
            {(data ?? []).map((p) => {
              const href = `/podcasts/${encodeURIComponent(p.podcast_name)}`;
              return (
                <tr key={p.podcast_name} className="cursor-pointer hover:bg-accent" onClick={() => navigate(href)}>
                  <td className={td}>
                    <Link to={href} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
                      {p.podcast_name}
                    </Link>
                  </td>
                  <td className={cn(td, "text-right tabular")}>{formatCount(p.episode_count)}</td>
                  <td className={cn(td, "tabular")}>{formatDate(p.last_published_at)}</td>
                  <td className={td}>{p.language?.toUpperCase() ?? "–"}</td>
                  <td className={td}>{p.genre ?? "–"}</td>
                  <td className={td}>
                    {p.teams?.length ? (
                      <span className="flex flex-wrap gap-1">
                        {p.teams.map((t) => (
                          <Chip key={t}>{t}</Chip>
                        ))}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">Admins only</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!loading && !error && data?.length === 0 && (
          <EmptyState
            icon={PodcastIcon}
            title="No projects yet"
            action={
              can("editor") && (
                <Button variant="primary" onClick={() => setCreating(true)}>
                  <Plus aria-hidden /> Create project
                </Button>
              )
            }
          >
            {can("editor") ? "Create a project, then upload its recordings." : "Projects appear here once an editor has created them."}
          </EmptyState>
        )}
      </TableFrame>
    </Page>
  );
}

export function EpisodesPage() {
  const { podcast = "" } = useParams();
  const navigate = useNavigate();
  const { data, error, loading, slow, reload } = useAsync(() => api.episodes(podcast), [podcast]);
  const [uploading, setUploading] = useState(false);
  const { can } = useAuth();
  return (
    <Page
      title={podcast}
      breadcrumb={
        <Link to="/podcasts" className="hover:underline">
          Projects
        </Link>
      }
      actions={
        <div className="flex flex-wrap justify-end gap-2">
          <RequireRole role="admin">
            <DeletePodcastAction podcast={podcast} episodeCount={data?.length} />
            <PodcastTeamsAction podcast={podcast} />
          </RequireRole>
          <Button asChild>
            <Link to={`/ask?podcast=${encodeURIComponent(podcast)}`}>
              <MessageSquareText aria-hidden /> Ask about this project
            </Link>
          </Button>
          <RequireRole role="editor">
            <PodcastSettingsAction podcast={podcast} />
            <Button variant="primary" onClick={() => setUploading(true)}>
              <Upload aria-hidden /> Upload recordings
            </Button>
          </RequireRole>
        </div>
      }
    >
      <UploadSheet
        podcast={podcast}
        open={uploading}
        onClose={() => {
          setUploading(false);
          reload();
        }}
      />
      {error && (
        <Banner>
          The recordings of {podcast} could not be loaded. {error.message}{" "}
          <Button variant="link" onClick={reload}>
            Try again
          </Button>
        </Banner>
      )}
      <TableFrame>
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={th}>Recording</th>
              <th className={th}>Published</th>
              <th className={cn(th, "text-right")}>Length</th>
              <th className={th}>Speakers</th>
            </tr>
          </thead>
          <tbody>
            {loading && slow && !data && <LoadingRows cols={4} />}
            {(data ?? []).map((e) => {
              const href = `/episodes/${encodeURIComponent(e.episode_id)}`;
              return (
                <tr key={e.episode_id} className="cursor-pointer align-top hover:bg-accent" onClick={() => navigate(href)}>
                  <td className={cn(td, "py-2")}>
                    <Link to={href} className="font-medium hover:underline" onClick={(ev) => ev.stopPropagation()}>
                      {e.title}
                    </Link>
                    {e.summary_short && <p className="mt-0.5 line-clamp-2 type-caption text-muted-foreground">{e.summary_short}</p>}
                  </td>
                  <td className={cn(td, "tabular whitespace-nowrap")}>{formatDate(e.published_at)}</td>
                  <td className={cn(td, "text-right tabular whitespace-nowrap")}>{formatDuration(e.duration_seconds)}</td>
                  <td className={td}>
                    <span>{e.speakers.join(", ") || "–"}</span>
                    {e.guest_count > 0 && <Chip className="ml-2">{e.guest_count === 1 ? "1 guest" : `${e.guest_count} guests`}</Chip>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!loading && !error && data?.length === 0 && (
          <EmptyState
            icon={PodcastIcon}
            title="No recordings yet"
            action={
              can("editor") && (
                <Button variant="primary" onClick={() => setUploading(true)}>
                  <Upload aria-hidden /> Upload recordings
                </Button>
              )
            }
          >
            {can("editor")
              ? `Upload audio files of ${podcast}. They appear here once transcribed.`
              : "Recordings appear here once an editor has uploaded them and they are transcribed."}
          </EmptyState>
        )}
      </TableFrame>
    </Page>
  );
}

export function EpisodePage() {
  const { episodeId = "" } = useParams();
  const [params] = useSearchParams();
  const t = Number(params.get("t") ?? NaN);
  const { data, error, loading, slow, reload } = useAsync(() => api.episode(episodeId), [episodeId]);

  const focusIndex = useMemo(() => {
    if (!data || !Number.isFinite(t)) return -1;
    return data.segments.findIndex((s) => s.start <= t && t < Math.max(s.end, s.start + 1));
  }, [data, t]);

  useEffect(() => {
    if (focusIndex >= 0) document.getElementById(`seg-${focusIndex}`)?.scrollIntoView({ block: "center" });
  }, [focusIndex]);

  const guests = new Set(data?.speakers.filter((s) => s.role === "guest").map((s) => s.name));
  const unsure = new Set(data?.speakers.filter((s) => s.identification?.uncertain).map((s) => s.name));

  return (
    <Page
      title={data?.title ?? (loading ? "Recording" : "Recording not found")}
      breadcrumb={
        <span>
          <Link to="/podcasts" className="hover:underline">
            Projects
          </Link>
          {data && (
            <>
              {" › "}
              <Link to={`/podcasts/${encodeURIComponent(data.podcast_name)}`} className="hover:underline">
                {data.podcast_name}
              </Link>
            </>
          )}
        </span>
      }
      actions={
        data && (
          <div className="flex flex-wrap justify-end gap-2">
            <RequireRole role="editor">
              <EpisodeActions episodeId={data.episode_id} podcast={data.podcast_name} title={data.title} />
            </RequireRole>
            <Button variant="primary" asChild>
            <Link
              to={`/ask?podcast=${encodeURIComponent(data.podcast_name)}&episode=${encodeURIComponent(data.episode_id)}&title=${encodeURIComponent(data.title)}`}
            >
                <MessageSquareText aria-hidden /> Ask about this recording
              </Link>
            </Button>
          </div>
        )
      }
    >
      {error && (
        <Banner>
          {error.message}{" "}
          <Button variant="link" onClick={reload}>
            <RotateCw aria-hidden /> Try again
          </Button>
        </Banner>
      )}
      {loading && slow && !data && (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      )}
      {data && (
        <>
          <div className="flex flex-wrap gap-x-4 gap-y-1 type-caption text-muted-foreground">
            <span className="tabular">{formatDate(data.published_at)}</span>
            <span className="tabular">{formatDuration(data.duration_seconds)}</span>
            <span>{formatCount(data.segments.length)} segments</span>
          </div>
          {(data.summary || data.speakers.length > 0) && (
            <section className="grid gap-4 rounded-lg border border-border bg-card p-4 shadow-sm md:grid-cols-[2fr_1fr]">
              <div className="min-w-0">
                <h2 className="type-section-title">Summary</h2>
                {data.summary_statements?.length ? (
                  <SummaryStatements
                    statements={data.summary_statements}
                    review={{ episodeId, segments: data.segments, onReviewed: reload }}
                    judge={data.provenance?.support_check?.model}
                  />
                ) : (
                  <p className="mt-1 max-w-[70ch] whitespace-pre-wrap text-muted-foreground">{data.summary || "No summary yet."}</p>
                )}
                <ProvenancePanel provenance={data.provenance} />
                {data.topics.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {data.topics.map((topic) => (
                      <Chip key={topic}>{topic}</Chip>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <h2 className="type-section-title">Speakers</h2>
                <SpeakerList speakers={data.speakers} />
              </div>
            </section>
          )}
          <section aria-label="Transcript" className="rounded-lg border border-border bg-card shadow-sm">
            <h2 className="border-b border-border bg-muted px-4 py-2 type-section-title">Transcript</h2>
            <TranscriptQualityLine quality={data.transcript_quality} />
            {data.segments.length === 0 && <EmptyState title="No transcript yet">This recording has no transcribed segments.</EmptyState>}
            <ol>
              {data.segments.map((s, i) => (
                <li
                  key={s.segment_id}
                  id={`seg-${i}`}
                  className={cn(
                    "grid grid-cols-[4.5rem_10rem_1fr] gap-3 border-b border-border px-4 py-2 last:border-b-0 max-md:grid-cols-[4rem_1fr]",
                    i === focusIndex && "bg-selected",
                  )}
                >
                  <span className="type-data text-subtle-foreground tabular">{formatTimestamp(s.start)}</span>
                  <span className="truncate type-label max-md:col-start-2">
                    {s.speaker || "Unknown speaker"}
                    {guests.has(s.speaker) && <span className="ml-1 type-caption text-muted-foreground">(guest)</span>}
                    {unsure.has(s.speaker) && <span className="ml-1 type-caption text-muted-foreground">(name uncertain)</span>}
                  </span>
                  <p className="min-w-0 max-md:col-span-2">
                    <SegmentText segment={s} />
                    {s.updated && <span className="ml-2 type-caption text-subtle-foreground">edited</span>}
                  </p>
                </li>
              ))}
            </ol>
          </section>
        </>
      )}
    </Page>
  );
}
