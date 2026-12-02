// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import type { Segment, Statement } from "@/lib/api";
import { ProvenancePanel, SegmentText, SummaryStatements, flagTitle, provenanceLine, statementCounts } from "@/pages/library";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function render(node: React.ReactNode): HTMLElement {
  const host = document.createElement("div");
  act(() => createRoot(host).render(node));
  return host;
}

const segment = (over: Partial<Segment>): Segment => ({
  segment_id: "ep1:0", speaker: "Anna", start: 0, end: 2, text: "Die E-ID kommt, die E-ID.", updated: false, ...over,
});

describe("uncertain words (#50)", () => {
  it("marks the uncertain words in spoken order, not every repetition", () => {
    const host = render(<SegmentText segment={segment({ uncertain_words: [{ word: "E-ID", start: 0.3, end: 0.9, score: 0.22 }] })} />);
    const marks = host.querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks[0].textContent).toBe("E-ID");
    expect(marks[0].getAttribute("title")).toContain("22 %");
    expect(host.textContent).toBe("Die E-ID kommt, die E-ID.");
  });

  it("matches words despite punctuation and leaves edited segments alone", () => {
    const words = [{ word: "kommt", start: 0.9, end: 1.4, score: 0.4 }];
    expect(render(<SegmentText segment={segment({ uncertain_words: words })} />).querySelector("mark")?.textContent).toBe("kommt,");
    expect(render(<SegmentText segment={segment({ uncertain_words: words, updated: true })} />).querySelector("mark")).toBeNull();
  });
});

describe("how this was made (#50)", () => {
  it("names model, prompt, settings and versions per result", () => {
    const line = provenanceLine("summary", {
      model: "gemma3:4b", prompt_version: "summary-3", temperature: 0, context_tokens: 16384,
      server: "http://127.0.0.1:52625/v1", transcript_version: "sha256:abc", yakhack_version: "1.2.3",
    });
    expect(line).toBe("gemma3:4b · prompt summary-3 · temperature 0 · context 16384 · http://127.0.0.1:52625/v1 · transcript sha256:abc · YakHack 1.2.3");
    expect(provenanceLine("transcription", { asr_engine: "whisper-npu", language: "de" })).toBe("engine whisper-npu · language de");
  });

  it("shows nothing for episodes processed before provenance existed", () => {
    expect(render(<ProvenancePanel provenance={null} />).innerHTML).toBe("");
    expect(render(<ProvenancePanel provenance={{ summary: { model: "gemma3:4b" } }} />).textContent).toContain("How this was made");
  });
});

describe("summary statements (#51)", () => {
  const statement = (over: Partial<Statement>): Statement => ({
    text: "Die Mehrheit will eine staatliche E-ID.", status: "supported", quote_check: { status: "none", missing: [] },
    evidence: [{ segment_id: "ep1:0", speaker: "Anna", start: 754, end: 760, quote: "87 Prozent wollen eine E-ID vom Staat." }],
    ...over,
  });

  it("counts the statements by check result", () => {
    const list = [statement({}), statement({ status: "unsupported" }), statement({ status: "uncited", evidence: [] }), statement({ status: "unchecked" })];
    expect(statementCounts(list)).toBe("4 statements, automatic check · 1 supported by their passages · 1 probably not · 1 without a source · 1 not checked");
  });

  it("links each source to its moment and marks doubtful sentences", () => {
    const host = render(
      <MemoryRouter>
        <SummaryStatements statements={[statement({}), statement({ text: "Noser stimmte dafür.", status: "contradicted" })]} />
      </MemoryRouter>,
    );
    const links = host.querySelectorAll("a");
    expect(links).toHaveLength(2);
    expect(links[0].getAttribute("href")).toBe("/?t=754");
    expect(links[0].getAttribute("title")).toContain("87 Prozent wollen");
    expect(host.querySelector("[data-status='supported']")?.getAttribute("title")).toBeNull();
    expect(host.querySelector("[data-status='contradicted']")?.getAttribute("title")).toBe(
      "Automatic check: its passages probably say otherwise. Check the sources before relying on it.",
    );
  });
});

describe("sources found nearby (#51)", () => {
  it("marks a passage the check found next to the model's citation", () => {
    const statement: Statement = {
      text: "Die Unterstützung war zu knapp.", status: "supported", quote_check: { status: "none", missing: [] },
      evidence: [
        { segment_id: "ep1:1", speaker: "Anna", start: 10, end: 12, quote: "einige Unterstützer." },
        { segment_id: "ep1:3", speaker: "Anna", start: 16, end: 18, quote: "allerdings zu knapp.", snapped: true },
      ],
    };
    const links = render(<MemoryRouter><SummaryStatements statements={[statement]} /></MemoryRouter>).querySelectorAll("a");
    expect(links[0].getAttribute("data-snapped")).toBeNull();
    expect(links[1].getAttribute("data-snapped")).toBe("true");
    expect(links[1].getAttribute("title")).toBe("Found nearby (not cited by the model). Anna: \u201callerdings zu knapp.\u201d");
  });
});

describe("automatic check wording (#51)", () => {
  it("names the confidence where the check gave one and asks to verify", () => {
    const base = { text: "x", evidence: [], quote_check: { status: "none" as const, missing: [] } };
    expect(flagTitle({ ...base, status: "unsupported", support: { verdict: "not_addressed", confidence: 0.6 } })).toBe(
      "Automatic check: probably not supported by its passages (confidence 60 %). Check the sources before relying on it.",
    );
    expect(flagTitle({ ...base, status: "supported" })).toBeUndefined();
    expect(flagTitle({ ...base, status: "uncited" })).toBe("No source given: verify it before relying on it.");
  });
});
