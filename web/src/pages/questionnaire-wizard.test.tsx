// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { copiedQuestions, previewQuestionnaire, starterTemplates, stepProblems } from "@/lib/questionnaire-wizard";
import { questionnaireProblems } from "@/lib/questionnaires";
import { QuestionnaireWizard } from "@/pages/questionnaire-wizard";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// jsdom has no modal dialogs; the sheet's content is in the document either way
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false;
};

const flush = () => act(async () => {});

function type(el: HTMLInputElement | HTMLTextAreaElement, value: string) {
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function pick(el: HTMLSelectElement, value: string) {
  el.value = value;
  el.dispatchEvent(new Event("change", { bubbles: true }));
}

function button(host: HTMLElement, text: string): HTMLButtonElement {
  const found = [...host.querySelectorAll("button")].find((b) => b.textContent?.trim().startsWith(text));
  if (!found) throw new Error(`no button "${text}"`);
  return found;
}

afterEach(() => vi.unstubAllGlobals());

describe("survey wizard rules", () => {
  it("offers starter templates the server accepts", () => {
    expect(starterTemplates.length).toBeGreaterThanOrEqual(3);
    for (const t of starterTemplates) {
      expect(questionnaireProblems({ title: t.title, description: t.description, episode_ids: [], questions: t.questions })).toEqual([]);
      expect(t.questions.every((q) => q.question_id === undefined)).toBe(true);
    }
  });

  it("copies questions without their ids and without sharing options", () => {
    const source = [{ question_id: "q1", text: "Welche?", kind: "single" as const, required: true, options: ["a", "b"] }];
    const copy = copiedQuestions(source);
    expect(copy).toEqual([{ text: "Welche?", kind: "single", required: true, options: ["a", "b"] }]);
    copy[0].options!.push("c");
    expect(source[0].options).toEqual(["a", "b"]);
  });

  it("names what keeps each step from going on", () => {
    const empty = { title: "", description: "", episode_ids: [], questions: [] };
    expect(stepProblems("purpose", "", empty)).toEqual(["Choose a project.", "The questionnaire has no title."]);
    const titled = { ...empty, title: "Feedback" };
    expect(stepProblems("start", "Seminar", titled)).toEqual([]);
    expect(stepProblems("questions", "Seminar", titled)).toEqual(["Add at least one question."]);
    expect(stepProblems("create", "Seminar", { ...titled, questions: [{ text: "", kind: "text", required: false }] })).toEqual(["Question 1 has no text."]);
  });

  it("gives the preview's questions ids so they can be answered", () => {
    const q = previewQuestionnaire("Seminar", { title: "F", description: "", episode_ids: [], questions: starterTemplates[0].questions });
    expect(q.questions.map((x) => x.question_id)).toEqual(["preview-0", "preview-1", "preview-2", "preview-3"]);
  });
});

describe("survey wizard", () => {
  it("walks from purpose to a created questionnaire from a template", async () => {
    const posted: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST") {
          posted.push(JSON.parse(String(init.body)));
          return new Response(JSON.stringify({ questionnaire_id: "qn9" }), { status: 200 });
        }
        if (url.startsWith("/api/questionnaires")) return new Response(JSON.stringify({ questionnaires: [] }), { status: 200 });
        return new Response(JSON.stringify({ podcast_name: "Seminar", episodes: [] }), { status: 200 });
      }),
    );
    const created = vi.fn();
    const host = document.createElement("div");
    document.body.append(host);
    act(() =>
      createRoot(host).render(
        <QuestionnaireWizard open podcastChoices={["Seminar", "Interviews"]} initialPodcast="" onClose={() => {}} onCreated={created} />,
      ),
    );
    await flush();

    expect(button(host, "Next").disabled).toBe(true);
    act(() => pick(host.querySelector<HTMLSelectElement>("#w-project")!, "Seminar"));
    act(() => type(host.querySelector<HTMLInputElement>("#w-title")!, "Nach dem Interview"));
    expect(button(host, "Next").disabled).toBe(false);
    act(() => button(host, "Next").click()); // scope: whole project
    act(() => button(host, "Next").click()); // start
    await act(async () => host.querySelector<HTMLInputElement>("#w-start-session-feedback")!.click());
    expect(host.querySelector<HTMLTextAreaElement>("#w-description")).toBeNull();
    act(() => button(host, "Next").click()); // questions
    expect(host.querySelectorAll('[data-testid="question"]')).toHaveLength(4);
    act(() => button(host, "Next").click()); // try it
    expect(host.textContent).toContain("nothing you enter here is saved");
    act(() => button(host, "Next").click()); // create
    expect(host.textContent).toContain("4, 2 required");
    await act(async () => button(host, "Create questionnaire").click());

    expect(posted).toHaveLength(1);
    const body = posted[0] as { podcast_name: string; title: string; description: string; episode_ids: string[]; questions: { question_id?: string }[] };
    expect(body.podcast_name).toBe("Seminar");
    expect(body.title).toBe("Nach dem Interview");
    expect(body.description).toBe(starterTemplates[0].description);
    expect(body.episode_ids).toEqual([]);
    expect(body.questions).toHaveLength(4);
    expect(body.questions.every((q) => q.question_id === undefined)).toBe(true);
    expect(created).toHaveBeenCalledWith("qn9");
    host.remove();
  });
});
