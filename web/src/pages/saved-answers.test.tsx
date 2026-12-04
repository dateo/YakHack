// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CATALOG_ID } from "@/a2ui/catalog";
import { SavedAnswerPage, SavedAnswersPage, checkCounts, scopeText } from "@/pages/saved-answers";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const flush = () => act(async () => {});
afterEach(() => vi.unstubAllGlobals());

function render(path: string, routes: React.ReactNode): HTMLElement {
  const host = document.createElement("div");
  document.body.append(host);
  act(() => createRoot(host).render(<MemoryRouter initialEntries={[path]}><Routes>{routes}</Routes></MemoryRouter>));
  return host;
}

function serve(routes: Record<string, unknown>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    const key = Object.keys(routes).find((k) => url.startsWith(k));
    return new Response(JSON.stringify(key ? routes[key] : {}), { status: 200 });
  }));
  return calls;
}

const summary = {
  answer_id: "a1", asked_at: "2026-12-04T10:00:00+00:00", asked_by: "anna", mine: false,
  question: "Was hält Weber von KI?", scope: "podcast", podcast_name: "Newsroom Daily", episode_id: null,
  podcasts: ["Newsroom Daily"], statements: { supported: 2, contradicted: 1 },
};

describe("saved answer texts", () => {
  it("counts checked sentences in the legend's order", () => {
    expect(checkCounts({ contradicted: 1, supported: 2 })).toBe("2 supported, 1 contradicted");
    expect(checkCounts({})).toBe("no checked sentences");
  });

  it("says where the question was asked", () => {
    expect(scopeText({ scope: "podcast", podcast_name: "Lab Notes", podcasts: ["Lab Notes"] })).toBe("Lab Notes");
    expect(scopeText({ scope: "episode", podcast_name: null, podcasts: ["Lab Notes"] })).toBe("a recording of Lab Notes");
    expect(scopeText({ scope: "global", podcast_name: null, podcasts: ["A", "B"] })).toBe("all projects (quotes 2)");
  });
});

describe("saved answers pages", () => {
  it("lists answers with who asked and the worst check", async () => {
    const calls = serve({ "/api/chat/answers": { saving: true, answers: [summary, { ...summary, answer_id: "a2", mine: true, statements: {} }] }, "/api/podcasts": { podcasts: [] } });
    const host = render("/ask/saved?mine=1", <Route path="/ask/saved" element={<SavedAnswersPage />} />);
    await flush();
    const rows = host.querySelectorAll('[data-testid="saved-answer"]');
    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toContain("2 supported, 1 contradicted");
    expect(rows[0].textContent).toContain("asked by anna");
    expect(rows[1].textContent).toContain("asked by you");
    expect(rows[0].querySelector("a")!.getAttribute("href")).toBe("/ask/saved/a1");
    expect(calls).toContain("GET /api/chat/answers?mine=true");
  });

  it("says so when the server keeps no answers", async () => {
    serve({ "/api/chat/answers": { saving: false, answers: [] }, "/api/podcasts": { podcasts: [] } });
    const host = render("/ask/saved", <Route path="/ask/saved" element={<SavedAnswersPage />} />);
    await flush();
    expect(host.textContent).toContain("CHAT_SAVE=off");
  });

  it("draws a saved answer from its surface and offers delete only when allowed", async () => {
    const S = "saved-a1";
    const surface = [
      { version: "1.0", createSurface: { surfaceId: S, catalogId: CATALOG_ID } },
      { version: "1.0", updateComponents: { surfaceId: S, components: [
        { id: "root", component: "AnswerCard", children: ["answer"] },
        { id: "answer", component: "AnswerText", text: { "@path": "/answer" }, passageCount: { "@path": "/passageCount" } },
      ] } },
      { version: "1.0", updateDataModel: { surfaceId: S, path: "/", value: { answer: "Weber hält das für überschätzt.", passageCount: 0 } } },
    ];
    serve({ "/api/chat/answers/a1": { ...summary, answer: "Weber hält das für überschätzt.", mine: false, can_delete: false, surface } });
    const host = render("/ask/saved/a1", <Route path="/ask/saved/:answerId" element={<SavedAnswerPage />} />);
    await flush();
    const detail = host.querySelector('[data-testid="saved-answer-detail"]')!;
    expect(detail.textContent).toContain("Was hält Weber von KI?");
    expect(detail.textContent).toContain("Weber hält das für überschätzt.");
    expect(detail.textContent).not.toContain("could not be shown");
    const outsideDialog = [...host.querySelectorAll("button")].filter((b) => !b.closest("dialog"));
    expect(outsideDialog.some((b) => b.textContent?.includes("Delete"))).toBe(false);
  });
});
