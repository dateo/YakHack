// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AnswerSurface, createAnswerProcessor } from "@/a2ui/answer-surface";
import { CATALOG_ID } from "@/a2ui/catalog";
import { takeEvents } from "@/a2ui/stream";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// The same messages runner/a2ui.py sends (opening_messages + updates).
const S = "answer-test";
const opening = [
  { version: "1.0", createSurface: { surfaceId: S, catalogId: CATALOG_ID } },
  {
    version: "1.0",
    updateComponents: {
      surfaceId: S,
      components: [
        { id: "root", component: "AnswerCard", children: ["step", "answer", "check", "passages", "followUps"] },
        { id: "step", component: "StepLine", text: { "@path": "/step/text" }, state: { "@path": "/step/state" } },
        { id: "answer", component: "AnswerText", text: { "@path": "/answer" }, passageCount: { "@path": "/passageCount" } },
        { id: "check", component: "AnswerCheck", statements: { "@path": "/statements" }, judge: { "@path": "/judge" } },
        { id: "passages", component: "PassageList", children: { path: "/passages", componentId: "passage" } },
        {
          id: "passage", component: "Passage", number: { "@path": "number" }, speaker: { "@path": "speaker" },
          start: { "@path": "start" }, end: { "@path": "end" }, text: { "@path": "text" },
          episodeTitle: { "@path": "episodeTitle" }, episodeId: { "@path": "episodeId" }, podcastName: { "@path": "podcastName" },
          kind: { "@path": "kind" }, question: { "@path": "question" }, questionnaireTitle: { "@path": "questionnaireTitle" },
        },
        { id: "followUps", component: "FollowUpList", children: { path: "/followUps", componentId: "followUp" } },
        {
          id: "followUp", component: "FollowUp", text: { "@path": "text" },
          action: { event: { name: "ask", context: { question: { "@path": "text" } } } },
        },
      ],
    },
  },
  { version: "1.0", updateDataModel: { surfaceId: S, path: "/", value: { step: { text: "Searching the transcripts…", state: "running" }, answer: "", passages: [], passageCount: 0, statements: [], judge: "", followUps: [] } } },
];
const passages = [
  { number: 1, speaker: "Weber", start: 754.4, end: 782, text: "Ich halte das für überschätzt.", episodeTitle: "Folge 42", episodeId: "ep-42", podcastName: "Brandt & Weber" },
  { number: 2, speaker: "Brandt", start: 790, end: 801.5, text: "Warum?", episodeTitle: "Folge 42", episodeId: "ep-42", podcastName: "Brandt & Weber" },
];
const update = (path: string, value: unknown) => ({ version: "1.0", updateDataModel: { surfaceId: S, path, value } });

function feed(processor: ReturnType<typeof createAnswerProcessor>, messages: unknown[]) {
  let errors: unknown[] = [];
  act(() => {
    // copies: the processor keeps (and later mutates) the data objects it is given
    errors = processor.processMessagesWithErrors(structuredClone(messages));
  });
  expect(errors).toEqual([]);
}

function mount(onAction?: Parameters<typeof createAnswerProcessor>[0]) {
  const processor = createAnswerProcessor(onAction);
  const host = document.createElement("div");
  document.body.appendChild(host);
  act(() => createRoot(host).render(<MemoryRouter><AnswerSurface processor={processor} surfaceId={S} /></MemoryRouter>));
  return { processor, host };
}

describe("A2UI answer surface", () => {
  it("renders nothing until the surface exists, then the running step", () => {
    const { processor, host } = mount();
    expect(host.textContent).toBe("");
    feed(processor, opening);
    expect(host.textContent).toContain("Searching the transcripts…");
  });

  it("shows passages, a growing answer with citation buttons, and the finished step", () => {
    const { processor, host } = mount();
    feed(processor, [...opening, update("/passages", passages), update("/passageCount", 2), update("/answer", "Weber hält")]);
    expect(host.querySelectorAll("li")).toHaveLength(2);
    expect(host.textContent).toContain("[1] Weber");
    expect(host.querySelector('a[href="/episodes/ep-42?t=754"]')?.textContent).toContain("12:34");

    feed(processor, [update("/answer", "Weber hält das für überschätzt [1]. Brandt fragt nach [2]. [7]"), update("/step", { text: "Read 2 passages · 1.4 s", state: "done" })]);
    const cites = [...host.querySelectorAll('button[aria-label^="Passage"]')].map((b) => b.textContent);
    expect(cites).toEqual(["1", "2"]);
    expect(host.textContent).toContain("[7]");
    expect(host.textContent).toContain("Read 2 passages · 1.4 s");
  });

  it("shows the check sentence by sentence with the summary's badges, once it arrives", () => {
    const { processor, host } = mount();
    feed(processor, [...opening, update("/passages", passages), update("/passageCount", 2),
      update("/answer", "Weber hält das für überschätzt [1]. Brandt fragt nach [2].")]);
    expect(host.querySelector('[data-testid="answer-check"]')).toBeNull();
    const ev = (n: number, over: object = {}) => ({ segment_index: n - 1, segment_id: `s${n}`, passage: n, speaker: "Weber", start: 754, end: 782, quote: "Ich halte das für überschätzt.", ...over });
    feed(processor, [update("/judge", "gemma3:12b"), update("/statements", [
      { text: "Weber hält das für überschätzt.", status: "supported", evidence: [ev(1)], quote_check: { status: "none", missing: [] },
        support: { verdict: "supports", confidence: 0.92 } },
      { text: "Brandt fragt nach.", status: "unsupported", evidence: [ev(2, { speaker: "Brandt" }), ev(1, { snapped: true })],
        quote_check: { status: "none", missing: [] }, support: { verdict: "not_addressed", confidence: 0.55 } },
    ])]);
    const check = host.querySelector('[data-testid="answer-check"]')!;
    expect(check.textContent).toContain("Checked sentence by sentence");
    expect([...check.querySelectorAll("[data-badge]")].map((b) => b.textContent)).toEqual(["supported · high", "probably not · low"]);
    expect(check.textContent).toContain("How to read the checks");
    expect(check.textContent).toContain("(gemma3:12b)");
    const sources = [...check.querySelectorAll('button[aria-label^="Passage"]')];
    expect(sources.map((b) => b.textContent)).toEqual(["1", "2", "1"]);
    expect(sources[2].className).toContain("border-dashed");
  });

  it("marks questionnaire answers as such, without a link into the audio (#85)", () => {
    const { processor, host } = mount();
    const feedback = {
      number: 1, speaker: "", start: 0, end: 0, text: "Mehr Gäste aus der Verwaltung.", episodeTitle: "", episodeId: "",
      podcastName: "Brandt & Weber", kind: "questionnaire_answer", question: "Was fehlt dir?", questionnaireTitle: "Hörerumfrage",
    };
    feed(processor, [...opening, update("/passages", [feedback, { ...passages[0], number: 2, kind: "transcript", question: "", questionnaireTitle: "" }])]);
    const [first, second] = [...host.querySelectorAll("li")];
    expect(first.textContent).toContain("[1] Questionnaire answer");
    expect(first.textContent).toContain("Question: Was fehlt dir?");
    expect(first.querySelector("a")?.getAttribute("href")).toBe("/questionnaires?podcast=Brandt%20%26%20Weber");
    expect(first.querySelector('a[href^="/episodes/"]')).toBeNull();
    expect(second.textContent).toContain("[2] Weber");
  });

  it("reports a failed step as an alert", () => {
    const { processor, host } = mount();
    feed(processor, [...opening, update("/step", { text: "The language model could not answer. Timeout.", state: "failed" })]);
    expect(host.querySelector('[role="alert"]')?.textContent).toContain("could not answer");
  });
});

describe("takeEvents", () => {
  it("returns complete events and keeps the unfinished rest", () => {
    const { events, rest } = takeEvents('data: {"a":1}\n\ndata: {"b":\r\n\r\ndata: {"c":3}');
    expect(events).toEqual([{ a: 1 }]);
    expect(rest).toBe('data: {"c":3}');
  });
});

describe("follow-up questions", () => {
  it("suggested follow-ups send the ask action with the resolved question", async () => {
    const onAction = vi.fn();
    const { processor, host } = mount(onAction);
    feed(processor, [...opening, update("/answer", "Weber hält das für überschätzt [1]."),
      update("/followUps", [{ text: "Was sagt Brandt dazu?" }, { text: "Warum überschätzt?" }])]);
    const buttons = [...host.querySelectorAll('ul[aria-label="Suggested follow-up questions"] button')];
    expect(buttons.map((b) => b.textContent)).toEqual(["Was sagt Brandt dazu?", "Warum überschätzt?"]);
    await act(async () => {
      (buttons[1] as HTMLButtonElement).click();
    });
    expect(onAction).toHaveBeenCalledWith({ name: "ask", question: "Warum überschätzt?" });
  });

  it("shows no follow-up block while there are none", () => {
    const { processor, host } = mount();
    feed(processor, opening);
    expect(host.textContent).not.toContain("Ask next");
  });
});
