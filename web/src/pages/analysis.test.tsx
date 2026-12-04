// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { alphaText, decisionsFrom, freezeProblems, kappaText, runProgress, shareText, showValue, wilson, type Comparison, type HistoryEntry, type Run } from "@/lib/analysis";
import { AgreementTable, CategoryChanges, CodingRatingLegend, ComparisonView, HistoryList, HypothesisResult, MarkedText, PromptPreview, sidesText } from "@/pages/analysis";
import { MemoryRouter } from "react-router-dom";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function render(node: React.ReactNode): HTMLElement {
  const host = document.createElement("div");
  act(() => createRoot(host).render(node));
  return host;
}

const category = (name: string, definition = "d") => ({
  name, definition, anchor_example: "", coding_rule: "", origin: "deductive" as const,
});

describe("codebook rules (#52)", () => {
  it("names what keeps the draft from being frozen", () => {
    expect(freezeProblems([])).toEqual(["The codebook has no categories."]);
    expect(freezeProblems([category("Trust", ""), category("trust"), category(" ")])).toEqual([
      "Trust has no definition.", "Two categories are called trust.", "A category has no name.",
    ]);
    expect(freezeProblems([category("Trust")])).toEqual([]);
  });
});

describe("runs and values", () => {
  const run = (over: Partial<Run>): Run => ({
    run_id: "r1", project_id: "p1", version: 1, status: "running", created_at: "", created_by: "anna",
    started_at: null, finished_at: null, total_units: 33, done_units: 12, failed_units: 0, error: null,
    model: "gemma3:12b", prompt_version: "coding-2", ...over,
  });

  it("says how far a run is", () => {
    expect(runProgress(run({}))).toBe("12 of 33 units");
    expect(runProgress(run({ status: "done", done_units: 33, failed_units: 1 }))).toBe("33 units, 1 failed");
    expect(runProgress(run({ status: "queued", total_units: null }))).toBe("waiting to start");
  });

  it("shows history values in words", () => {
    expect(showValue({ podcasts: ["A", "B"], from: "2019-01-01", to: null })).toBe("A, B (2019-01-01 to …)");
    expect(showValue(null)).toBe("–");
    expect(showValue("turn")).toBe("turn");
    expect(showValue([{ text: "Das Vertrauen liegt beim Staat" }, { text: "Banken", reason: "nicht der Staat" }])).toBe(
      "“Das Vertrauen liegt beim Staat”; “Banken” (nicht der Staat)",
    );
  });
});

describe("coded words and history", () => {
  it("marks the quoted words in the unit, case aside", () => {
    const host = render(<MarkedText text="Das Vertrauen liegt beim Staat. Nicht bei Konzernen." quotes={["das vertrauen", "Konzernen", "fehlt"]} />);
    expect([...host.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["Das Vertrauen", "Konzernen"]);
    expect(host.textContent).toBe("Das Vertrauen liegt beim Staat. Nicht bei Konzernen.");
  });

  it("lists changes newest first with before and after", () => {
    const entries: HistoryEntry[] = [
      { at: "2026-12-02T10:00:00+00:00", actor: "anna", action: "project.create", summary: "Created the analysis E-ID.", changes: [] },
      {
        at: "2026-12-02T11:00:00+00:00", actor: "ben", action: "codebook.draft", summary: "Codebook draft: 1 changed.",
        changes: [{ category_id: "c1", name: "Trust in state institutions", change: "changed",
                    fields: [{ field: "name", before: "Trust in the state", after: "Trust in state institutions" }] }],
      },
    ];
    const host = render(<HistoryList entries={entries} />);
    const items = host.querySelectorAll("li");
    expect(items[0].textContent).toContain("Codebook draft: 1 changed.");
    expect(items[0].textContent).toContain("ben");
    expect(host.querySelector("del")?.textContent).toBe("Trust in the state");
    expect(host.querySelector("ins")?.textContent).toBe("Trust in state institutions");
  });

  it("says when versions do not differ", () => {
    expect(render(<CategoryChanges changes={[]} />).textContent).toBe("No changes.");
  });
});

describe("agreement with people (#52 slice 5)", () => {
  const row = (over: Partial<Comparison>): Comparison => ({
    a: "AI", b: "anna", n: 40, kappa: 0.62, observed: 0.9, both: 8, only_a: 2, only_b: 2, neither: 28,
    strength: "substantial", ...over,
  });

  it("says kappa in numbers and words, and when it is undefined", () => {
    expect(kappaText(row({}))).toBe("0.62 (substantial)");
    expect(kappaText(row({ kappa: null, observed: 1, strength: "not defined" }))).toBe("not defined (agreement 100 %)");
    expect(kappaText(row({ n: 0 }))).toBe("no units coded by both");
    expect(kappaText(row({ kappa_low: 0.41, kappa_high: 0.8 }))).toBe("0.62 (substantial), 95 % CI 0.41–0.80");
    expect([alphaText(row({ alpha: 0.6 })), alphaText(row({ alpha: null }))]).toEqual(["0.60", "–"]);
  });

  it("gives Wilson intervals for shares (the plan's example: 12 of 40)", () => {
    expect(shareText(12, 40)).toBe("12 of 40 (30 %, 95 % CI 18–45 %)");
    const [low, high] = wilson(0, 10)!;
    expect(low).toBe(0);
    expect(high).toBeCloseTo(0.2775, 3);
    expect(wilson(0, 0)).toBeNull();
  });

  it("lists each category's comparisons with their counts", () => {
    const host = render(
      <AgreementTable
        agreement={{
          units: 40,
          coded_by: { anna: 40, ben: 12 },
          categories: [{ category_id: "c1", name: "Trust", comparisons: [row({}), row({ a: "anna", b: "ben", n: 12, kappa: 0.4, strength: "fair" })] }],
        }}
      />,
    );
    expect(host.textContent).toContain("anna 40 of 40 · ben 12 of 40");
    const cells = [...host.querySelectorAll("tbody tr")].map((tr) => [...tr.querySelectorAll("td")].map((td) => td.textContent));
    expect(cells[0]).toEqual(["Trust", "AI – anna", "0.62 (substantial)", "–", "8 · 2 · 2 · 28"]);
    expect(cells[1].slice(0, 3)).toEqual(["", "anna – ben", "0.40 (fair)"]);
  });

  it("says when nobody has coded yet", () => {
    expect(render(<AgreementTable agreement={{ units: 40, coded_by: {}, categories: [] }} />).textContent).toBe(
      "Nobody has coded this sample yet.",
    );
  });
});

describe("run comparison and flags (#53)", () => {
  it("flags categories below the target with a reason", () => {
    const host = render(
      <AgreementTable
        agreement={{
          units: 10, coded_by: { anna: 10 }, target: 0.7,
          categories: [{ category_id: "c1", name: "Trust", below_target: true, note: "Kappa against anna below 0.7: sharpen the definition.",
                         comparisons: [{ a: "AI", b: "anna", n: 10, kappa: 0.4, observed: 0.8, both: 2, only_a: 1, only_b: 1, neither: 6, strength: "fair" }] }],
        }}
      />,
    );
    expect(host.querySelector("[role=alert]")?.textContent).toContain("Trust: kappa against people below 0.7");
    expect(host.querySelector("td span[title]")?.getAttribute("title")).toContain("sharpen the definition");
  });

  it("shows what changed between two runs", () => {
    const settings = { run_id: "r1", version: 1, model: "gemma3:12b", prompt_version: "coding-2", unit: "segment", context_unit: 1 };
    const host = render(
      <MemoryRouter>
        <ComparisonView
          comparison={{
            a: settings, b: { ...settings, run_id: "r2", version: 2 }, settings_changed: ["version"],
            common_units: 4, only_a: 0, only_b: 1, identical: 0.5, target: 0.8, changed_total: 1,
            categories: [
              { category_id: "c1", name: "Trust", in: "both", n: 4, kappa: 0.5, observed: 0.75, both: 1, only_a: 0, only_b: 1, neither: 2, strength: "moderate", below_target: true },
              { category_id: "c3", name: "Cost", in: "b" },
            ],
            changed: [{ unit_id: "u4", episode_id: "ep1", start: 12, speaker: "Ben", text: "Das kostet.", a: [], b: ["Trust"] }],
          }}
        />
      </MemoryRouter>,
    );
    expect(host.textContent).toContain("Changed between the runs: version (1 → 2).");
    expect(host.textContent).toContain("50 % of the 4 units coded in both have the same codes.");
    const rows = [...host.querySelectorAll("tbody tr")].map((tr) => tr.textContent);
    expect(rows[0]).toContain("0.50 (moderate)");
    expect(rows[0]).toContain("below 0.8");
    expect(rows[1]).toContain("only in the second run's codebook");
    expect(host.querySelector("del")?.textContent).toBe("no category");
  });
});

describe("review queue (#53 slice 2)", () => {
  it("turns the form into decisions and asks for a reason on rejections", () => {
    expect(decisionsFrom(["c1"], {}, {}, []).problem).toBe("Decide on at least one code, or add a category.");
    expect(decisionsFrom(["c1"], { c1: "rejected" }, {}, []).problem).toBe("Say why a rejected code does not fit.");
    const { decisions, problem } = decisionsFrom(["c1"], { c1: "rejected" }, { c1: " Only the survey. ", c2: "" }, ["c2"]);
    expect(problem).toBe("");
    expect(decisions).toEqual([
      { category_id: "c1", verdict: "rejected", reason: "Only the survey." },
      { category_id: "c2", verdict: "added", reason: "" },
    ]);
  });
});

describe("prompt templates (#53 slice 4)", () => {
  it("labels fixed parts, the editors' guidance and the project's material", () => {
    const host = render(
      <PromptPreview
        title="Coding"
        parts={[
          { kind: "fixed", text: "You code a transcript excerpt." },
          { kind: "guidance", key: "coding_guidance", text: "Guidance from the project's editors:\nBe strict." },
          { kind: "material", text: "Research question: Why?" },
        ]}
      />,
    );
    const items = [...host.querySelectorAll("li")];
    expect(items.map((li) => li.getAttribute("data-kind"))).toEqual(["fixed", "guidance", "material"]);
    expect(items[1].textContent).toContain("your guidance");
    expect(items[1].textContent).toContain("Be strict.");
  });
});

describe("coding self-ratings (accuracy plan)", () => {
  it("explains the bands and points to agreement as the measure", () => {
    const host = render(<CodingRatingLegend />);
    expect(host.querySelector("summary")?.textContent).toBe("How to read the codes");
    expect(host.textContent).toContain("It is not a probability");
    expect(host.textContent).toContain("high from 0.8, medium from 0.6");
    expect(host.textContent).toContain("agreement with people (kappa per category)");
  });
});

describe("hypothesis check (#54)", () => {
  it("shows counts, the cited summary and the passages per side", () => {
    const passage = (id: string, verdict: string, text: string) => ({
      segment_id: id, episode_id: "ep1", episode_title: "Folge 1", speaker: "Ben", start: 4, text,
      judgement: { verdict: verdict as "supports", quote: text.split(" ").slice(0, 2).join(" "), reason: "r" },
    });
    const host = render(
      <MemoryRouter>
        <HypothesisResult
          check={{
            hypothesis_id: "h1", statement: "s", status: "done", step: "done", done: 0, total: 0, created_at: "", created_by: "anna",
            error: null, model: "gemma3:12b", queries: ["Vertrauen Staat"],
            passages: [passage("s1", "supports", "Das Vertrauen liegt beim Staat."), passage("s2", "irrelevant", "Heute regnet es.")],
            counts: { total: { supports: 1, contradicts: 0, neutral: 0 }, episodes: [{ episode_id: "ep1", title: "Folge 1", supports: 1, contradicts: 0, neutral: 0 }],
                      speakers: [{ speaker: "Ben", supports: 1, contradicts: 0, neutral: 0 }] },
            summary_statements: [{ text: "Ein Sprecher vertraut dem Staat.", status: "supported", evidence: [{ segment_id: "s1", start: 4, end: 6, speaker: "Ben", quote: "" }],
                                   quote_check: { status: "none", missing: [] }, support: { verdict: "supports", confidence: 0.9 } }],
          }}
        />
      </MemoryRouter>,
    );
    expect(host.textContent).toContain("1 support, 0 contradict, 0 neutral");
    expect(host.textContent).toContain("of 2 passages found; 1 irrelevant or without evidence");
    expect(host.querySelector("section a")?.getAttribute("href")).toBe("/episodes/ep1?t=4");
    expect([...host.querySelectorAll("details summary")].map((x) => x.textContent)).toEqual(["How to read the checks", "Supports (1)"]);
    expect(host.querySelector("[data-badge]")?.textContent).toBe("supported · high");
    expect(host.textContent).toContain("(gemma3:12b)");
    expect(host.querySelector('[data-testid="recall-note"]')?.textContent).toContain("Completeness not measured.");
    expect(host.querySelector('[data-testid="side-shares"]')?.textContent).toContain("Of the 1 relevant passages found: supports 1 of 1 (100 %, 95 % CI 21–100 %)");
    expect(host.querySelector("mark")?.textContent).toBe("Das Vertrauen");
    expect(sidesText({ supports: 2, contradicts: 1, neutral: 0 })).toBe("2 support, 1 contradict, 0 neutral");
  });
});
