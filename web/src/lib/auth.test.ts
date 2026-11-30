import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { getEventStream } from "@/a2ui/stream";
import { authHeaders, hasRole, onUnauthorized, safeReturnPath, setAccessToken } from "@/lib/auth";

afterEach(() => {
  setAccessToken(null);
  vi.unstubAllGlobals();
});

describe("roles", () => {
  it("a higher role includes the lower ones", () => {
    expect(hasRole({ role: "admin" }, "editor")).toBe(true);
    expect(hasRole({ role: "editor" }, "editor")).toBe(true);
    expect(hasRole({ role: "reviewer" }, "editor")).toBe(false);
    expect(hasRole({ role: null }, "viewer")).toBe(false);
    expect(hasRole(undefined, "viewer")).toBe(false);
  });
});

describe("return path after sign-in", () => {
  it.each([
    ["/podcasts/Brandt?x=1", "/podcasts/Brandt?x=1"],
    ["https://evil.test/", "/"],
    ["//evil.test/", "/"],
    ["/auth/callback?code=1", "/"],
    [undefined, "/"],
  ])("%s → %s", (state, expected) => {
    expect(safeReturnPath(state)).toBe(expected);
  });
});

describe("the token in API calls", () => {
  it("is sent as a bearer header once set", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ podcasts: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    expect(authHeaders()).toEqual({});
    setAccessToken("t-1");
    await api.podcasts();
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer t-1");
  });

  it("a 401 ends the session and keeps the server's message", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Your sign-in has expired. Sign in again." }), { status: 401 })));
    const ended = vi.fn();
    const off = onUnauthorized(ended);
    await expect(api.podcasts()).rejects.toThrow("Your sign-in has expired. Sign in again.");
    expect(ended).toHaveBeenCalledOnce();
    off();
  });

  it("event streams carry the token too", async () => {
    const fetchMock = vi.fn(async () => new Response('data: {"type":"log","data":{"message":"hi"}}\n\n', { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("t-2");
    const events: unknown[] = [];
    const opened = vi.fn();
    await getEventStream("/api/logs/stream", (e) => events.push(e), undefined, opened);
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer t-2");
    expect(init.method).toBe("GET");
    expect(opened).toHaveBeenCalledOnce();
    expect(events).toEqual([{ type: "log", data: { message: "hi" } }]);
  });
});
