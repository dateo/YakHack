// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import type { Segment } from "@/lib/api";
import { ProvenancePanel, SegmentText, provenanceLine } from "@/pages/library";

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
