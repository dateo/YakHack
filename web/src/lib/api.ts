/**
 * The YakHack API as the web app sees it. All calls go to /api/*, which the
 * dev server (and the production reverse proxy) forwards to FastAPI.
 */

export type Scope = "global" | "podcast" | "episode";

export interface Podcast {
  podcast_name: string;
  language: string | null;
  genre: string | null;
  episode_count: number;
  last_published_at: string | null;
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
}

export interface EpisodeDetail {
  episode_id: string;
  podcast_name: string;
  title: string;
  published_at: string | null;
  duration_seconds: number | null;
  summary: string | null;
  topics: string[];
  speakers: { name: string; role: "regular" | "guest"; summary: string | null }[];
  segments: Segment[];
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "The YakHack server could not be reached. Check that it is running.");
  }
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

export const api = {
  podcasts: () => request<{ podcasts: Podcast[] }>("/podcasts").then((r) => r.podcasts),
  episodes: (podcast: string) =>
    request<{ podcast_name: string; episodes: EpisodeSummary[] }>(
      `/podcasts/${encodeURIComponent(podcast)}/episodes`,
    ).then((r) => r.episodes),
  episode: (id: string) => request<EpisodeDetail>(`/episodes/${encodeURIComponent(id)}`),
  chat: (body: { question: string; scope: Scope; podcast_name?: string; episode_id?: string; top_n?: number }) =>
    request<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(body) }),
  status: () => request<ProcessingStatus>("/status"),
  health: (component: "opensearch" | "llm" | "seaweedfs") => request<Health>(`/health/${component}`),
};
