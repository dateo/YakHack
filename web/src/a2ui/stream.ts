import { ApiError } from "@/lib/api";
import { authHeaders, reportUnauthorized } from "@/lib/auth";

/**
 * Split server-sent events out of a text buffer. Returns the JSON payload of
 * every complete event and the unfinished rest of the buffer.
 */
export function takeEvents(buffer: string): { events: unknown[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: unknown[] = [];
  for (const block of blocks) {
    const data = block
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).replace(/^ /, ""))
      .join("\n");
    if (!data) continue;
    try {
      events.push(JSON.parse(data));
    } catch {
      /* skip a malformed event; the surface stays as it was */
    }
  }
  return { events, rest };
}

/**
 * POST a JSON body and read the response as server-sent events (EventSource
 * cannot POST). Errors before the stream starts carry the server's message.
 */
export function postEventStream(
  url: string,
  body: unknown,
  onEvent: (event: unknown) => void,
  signal?: AbortSignal,
): Promise<void> {
  return eventStream(url, { method: "POST", body: JSON.stringify(body) }, onEvent, signal);
}

/**
 * GET server-sent events with the sign-in token (EventSource cannot send
 * headers). `onOpen` runs once the server has accepted the stream.
 */
export function getEventStream(
  url: string,
  onEvent: (event: unknown) => void,
  signal?: AbortSignal,
  onOpen?: () => void,
): Promise<void> {
  return eventStream(url, { method: "GET" }, onEvent, signal, onOpen);
}

async function eventStream(
  url: string,
  init: RequestInit,
  onEvent: (event: unknown) => void,
  signal?: AbortSignal,
  onOpen?: () => void,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: { "Content-Type": "application/json", Accept: "text/event-stream", ...authHeaders() },
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "The YakHack server could not be reached. Check that it is running.");
  }
  if (res.status === 401) reportUnauthorized();
  if (!res.ok || !res.body) {
    let detail = "";
    try {
      const parsed = await res.json();
      detail = typeof parsed?.detail === "string" ? parsed.detail : "";
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail || `The server answered ${res.status}.`);
  }
  onOpen?.();
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = takeEvents(buffer);
    buffer = rest;
    events.forEach(onEvent);
  }
  const { events } = takeEvents(buffer + "\n\n");
  events.forEach(onEvent);
}
