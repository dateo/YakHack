import { authHeaders, reportUnauthorized, type Me } from "@/lib/auth";

/**
 * The YakHack API as the web app sees it. All calls go to /api/*, which the
 * dev server (and the production reverse proxy) forwards to FastAPI.
 */

export type Scope = "global" | "podcast" | "episode";

/**
 * Speech recognition of a podcast: "auto" picks by language (Whisper for German, on the NPU
 * when FastFlowLM is set up; Parakeet for English).
 */
export type AsrEngine = "auto" | "whisper" | "parakeet" | "whisper-npu";

export interface Podcast {
  podcast_name: string;
  language: string | null;
  genre: string | null;
  episode_count: number;
  last_published_at: string | null;
  /** teams that may see the podcast; empty: admins only */
  teams: string[];
  /** missing from older servers: treat as "auto" */
  asr_engine?: AsrEngine;
  /** false: single-speaker show, speaker separation skipped; missing: true */
  separate_speakers?: boolean;
}

export interface PodcastSettings {
  asr_engine: AsrEngine;
  separate_speakers: boolean;
}

export interface EpisodeSummary {
  episode_id: string;
  title: string;
  published_at: string | null;
  duration_seconds: number | null;
  speakers: string[];
  guest_count: number;
  summary_short: string | null;
}

export interface Segment {
  segment_id: string;
  speaker: string;
  start: number;
  end: number;
  text: string;
  updated: boolean;
  /** lowest word score in the segment (alignment confidence); null = the engine gives none (#50) */
  min_word_score?: number | null;
  /** words below the uncertainty threshold, in spoken order */
  uncertain_words?: { word: string; start: number | null; end: number | null; score: number }[];
}

/** How one AI result came about (#50). */
export interface ProvenanceRecord {
  task?: string;
  prompt_version?: string;
  model?: string;
  server?: string;
  temperature?: number | null;
  max_tokens?: number | null;
  context_tokens?: number;
  transcript_version?: string | null;
  yakhack_version?: string;
  created_at?: string;
  asr_engine?: string;
  language?: string | null;
  segments?: number;
}

export type StatementStatus = "supported" | "unsupported" | "contradicted" | "quote_failed" | "uncited" | "unchecked";

/** A sentence of the summary with the passages it rests on and the result of its checks (#51). */
/** A person's decision on a summary statement (#53); rejected statements stay, marked. */
export interface StatementReview {
  verdict: "accepted" | "corrected" | "rejected";
  reason: string;
  segment_indices: number[];
  reviewer: string;
  reviewed_at: string;
  /** reviewed for an earlier wording of the summary */
  outdated?: boolean;
  /** the passages a correction names */
  passages?: { segment_index: number; segment_id: string; start: number; speaker: string; text: string }[];
}

export interface Statement {
  review?: StatementReview | null;
  text: string;
  status: StatementStatus;
  evidence: {
    segment_id: string;
    speaker: string;
    start: number;
    end: number;
    quote: string;
    /** not cited by the model: a passage close to its citation that the check found better matching (#51) */
    snapped?: boolean;
    /** the current transcript no longer has these words here: the recording was transcribed again */
    changed?: boolean;
    /** chat answers: the [n] of the passage under the answer */
    passage?: number;
    support?: { verdict: "supports" | "contradicts" | "not_addressed" | "unchecked"; confidence: number | null };
  }[];
  quote_check: { status: "passed" | "failed" | "none"; missing: string[] };
  invented_citations?: number[];
  /** the automatic check over all cited passages together (#51) */
  support?: { verdict: "supports" | "contradicts" | "not_addressed" | "unchecked"; confidence: number | null };
}

/** How a speaker's name came about, as recorded when the recording was processed. */
export interface SpeakerIdentification {
  method: "voice samples" | "single speaker" | "labels only";
  role?: "regular" | "guest";
  /** voice similarity to the closest regular speaker (0–1); null when nothing was compared */
  similarity?: number | null;
  closest_match?: string | null;
  /** named from a voice sample below the review threshold */
  uncertain?: boolean;
  identify_threshold?: number;
  review_threshold?: number;
}

export interface TranscriptQuality {
  engine: string | null;
  /** the speech model's id or folder; missing for transcripts made before it was recorded */
  model?: string | null;
  language: string | null;
  /** YakHack's own measurements for this engine and language; empty when not measured */
  wer: { condition: "read" | "spontaneous"; value: number; material: string; date: string }[];
  /** false: the engine gives no word scores, so uncertainty is unknown */
  word_scores: boolean;
  words: number;
  uncertain_words: number;
  uncertain_share: number | null;
  uncertain_below: number;
  edited_segments: number;
}

export interface EpisodeDetail {
  episode_id: string;
  podcast_name: string;
  title: string;
  published_at: string | null;
  duration_seconds: number | null;
  summary: string | null;
  topics: string[];
  speakers: { name: string; role: "regular" | "guest"; summary: string | null; identification?: SpeakerIdentification | null }[];
  segments: Segment[];
  /** engine, measured error rate and uncertain words; missing on servers before the accuracy plan's slice 3 */
  transcript_quality?: TranscriptQuality;
  /** transcription, summary, categories, speaker_summaries; missing for episodes processed before #50 */
  provenance?: Record<string, ProvenanceRecord> | null;
  /** the summary as statements with evidence; empty for episodes processed before #51 */
  summary_statements?: Statement[];
}

export interface ChatSource {
  number: number;
  speaker: string;
  timestamp: number;
  start: number;
  end: number;
  text: string;
  podcast_name: string;
  episode_title: string;
  episode_id: string;
  segment_id: string;
}

export interface ChatResponse {
  answer: string;
  context: ChatSource[];
}

export interface Health {
  status: "healthy" | "warning" | "error" | string;
  message: string;
  timestamp: string;
  details?: Record<string, unknown> | null;
}

export interface ProcessingStatus {
  is_processing: boolean;
  current_file: string | null;
  progress: Record<string, unknown>;
  start_time: string | null;
  estimated_completion: string | null;
  last_error: string | null;
}

/** An API failure with the server's own explanation as the message. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...authHeaders(), ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "The YakHack server could not be reached. Check that it is running.");
  }
  if (res.status === 401) reportUnauthorized();
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = typeof body?.detail === "string" ? body.detail : "";
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(res.status, detail || `The server answered ${res.status}.`);
  }
  return res.json() as Promise<T>;
}

export interface NewPodcast {
  podcast_name: string;
  language: string;
  description: string;
  default_speakers: { name: string; description: string }[];
  teams: string[];
  asr_engine: AsrEngine;
  separate_speakers: boolean;
}

export type JobStatus = "queued" | "processing" | "done" | "failed";

export interface Job {
  job_id: string;
  kind: "upload" | "reprocess";
  podcast_name: string;
  file_path: string;
  display_name: string | null;
  status: JobStatus;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  episode_id: string | null;
  position: number | null;
}

export interface UploadOptions {
  display_name?: string;
  /** name speakers from the podcast's regular speakers; speakers are separated either way */
  name_speakers: boolean;
  with_ai_summary: boolean;
}

/**
 * Upload one audio file to a podcast; reports progress 0–1 while sending.
 * Uses XMLHttpRequest because fetch cannot report upload progress.
 */
function uploadEpisode(podcast: string, file: File, opts: UploadOptions, onProgress: (fraction: number) => void): Promise<Job> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    if (opts.display_name) form.append("display_name", opts.display_name);
    form.append("name_speakers", String(opts.name_speakers));
    form.append("with_ai_summary", String(opts.with_ai_summary));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/podcasts/${encodeURIComponent(podcast)}/episodes`);
    Object.entries(authHeaders()).forEach(([name, value]) => xhr.setRequestHeader(name, value));
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError(0, "The YakHack server could not be reached. Check that it is running."));
    xhr.onload = () => {
      let body: { job?: Job; detail?: unknown } = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* not JSON */
      }
      if (xhr.status === 401) reportUnauthorized();
      if (xhr.status >= 200 && xhr.status < 300 && body.job) resolve(body.job);
      else reject(new ApiError(xhr.status, typeof body.detail === "string" ? body.detail : `The server answered ${xhr.status}.`));
    };
    xhr.send(form);
  });
}

export interface AuditEvent {
  timestamp: string;
  actor: { kind: string; subject: string; username: string; name: string; role: string | null };
  action: string;
  summary: string;
  outcome: "allowed" | "denied" | "failed";
  status: number;
  method: string;
  route: string;
  target: { podcast?: string; episode_id?: string };
  ip: string;
}

export interface AuditFilter {
  person?: string;
  outcome?: "" | "allowed" | "denied" | "failed";
  before?: string;
}

export interface SavedAnswerSummary {
  answer_id: string;
  asked_at: string;
  asked_by: string | null;
  mine: boolean;
  question: string;
  scope: Scope;
  podcast_name: string | null;
  episode_id: string | null;
  podcasts: string[];
  /** statements per check status */
  statements: Partial<Record<StatementStatus, number>>;
}

export interface SavedAnswer extends Omit<SavedAnswerSummary, "statements"> {
  answer: string;
  statements: Statement[];
  judge: string;
  can_delete: boolean;
  /** the chat's A2UI messages for this answer */
  surface: unknown[];
}

export const api = {
  audit: (f: AuditFilter) => {
    const q = new URLSearchParams();
    if (f.person) q.set("person", f.person);
    if (f.outcome) q.set("outcome", f.outcome);
    if (f.before) q.set("before", f.before);
    return request<{ events: AuditEvent[]; next_before: string | null }>(`/audit?${q.toString()}`);
  },
  me: () => request<Me>("/auth/me"),
  savedAnswers: (opts: { podcast?: string; mine?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (opts.podcast) q.set("podcast_name", opts.podcast);
    if (opts.mine) q.set("mine", "true");
    return request<{ answers: SavedAnswerSummary[]; saving: boolean }>(`/chat/answers?${q.toString()}`);
  },
  savedAnswer: (id: string) => request<SavedAnswer>(`/chat/answers/${encodeURIComponent(id)}`),
  deleteSavedAnswer: (id: string) => request<{ deleted: string }>(`/chat/answers/${encodeURIComponent(id)}`, { method: "DELETE" }),
  createPodcast: (body: NewPodcast) => request<NewPodcast>("/podcasts", { method: "POST", body: JSON.stringify(body) }),
  setPodcastTeams: (podcast: string, teams: string[]) =>
    request<{ podcast_name: string; teams: string[] }>(`/podcasts/${encodeURIComponent(podcast)}/teams`, {
      method: "PUT",
      body: JSON.stringify({ teams }),
    }),
  updatePodcastSettings: (podcast: string, settings: Partial<PodcastSettings>) =>
    request<PodcastSettings & { podcast_name: string }>(`/podcasts/${encodeURIComponent(podcast)}`, {
      method: "PATCH",
      body: JSON.stringify(settings),
    }),
  uploadEpisode,
  jobs: () => request<{ jobs: Job[]; status: ProcessingStatus }>("/jobs"),
  reprocess: (episodeId: string) =>
    request<{ job: Job }>(`/episodes/${encodeURIComponent(episodeId)}/reprocess`, { method: "POST" }).then((r) => r.job),
  deletePodcast: (podcast: string, deleteAudio: boolean) =>
    request<{ podcast_name: string; deleted_documents: number; audio_files_deleted: number }>(
      `/podcasts/${encodeURIComponent(podcast)}?delete_audio=${deleteAudio}`,
      { method: "DELETE" },
    ),
  deleteEpisode: (episodeId: string, deleteAudio: boolean) =>
    request<{ episode_id: string; deleted_documents: number; audio_deleted: boolean }>(
      `/episodes/${encodeURIComponent(episodeId)}?delete_audio=${deleteAudio}`,
      { method: "DELETE" },
    ),
  podcasts: () => request<{ podcasts: Podcast[] }>("/podcasts").then((r) => r.podcasts),
  episodes: (podcast: string) =>
    request<{ podcast_name: string; episodes: EpisodeSummary[] }>(
      `/podcasts/${encodeURIComponent(podcast)}/episodes`,
    ).then((r) => r.episodes),
  episode: (id: string) => request<EpisodeDetail>(`/episodes/${encodeURIComponent(id)}`),
  reviewStatement: (episodeId: string, index: number, body: { verdict: StatementReview["verdict"]; reason: string; segment_indices: number[] }) =>
    request<StatementReview>(`/episodes/${encodeURIComponent(episodeId)}/statements/${index}/review`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  chat: (body: { question: string; scope: Scope; podcast_name?: string; episode_id?: string; top_n?: number }) =>
    request<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(body) }),
  status: () => request<ProcessingStatus>("/status"),
  health: (component: "opensearch" | "llm" | "seaweedfs") => request<Health>(`/health/${component}`),
};
