// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { freezeProblems, kappaText, runProgress, showValue, type Comparison, type HistoryEntry, type Run } from "@/lib/analysis";
import { AgreementTable, CategoryChanges, HistoryList, MarkedText } from "@/pages/analysis";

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
      { at: "2026-12-02T10:00:00+00:00", actor: "anna", action: "project.create", summary: "Created the project E-ID.", changes: [] },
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
    expect(cells[0]).toEqual(["Trust", "AI – anna", "0.62 (substantial)", "8 · 2 · 2 · 28"]);
    expect(cells[1].slice(0, 3)).toEqual(["", "anna – ben", "0.40 (fair)"]);
  });

  it("says when nobody has coded yet", () => {
    expect(render(<AgreementTable agreement={{ units: 40, coded_by: {}, categories: [] }} />).textContent).toBe(
      "Nobody has coded this sample yet.",
    );
  });
});
