// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Statement } from "@/lib/api";
import { badgeText, band, codeRatingText, evidenceDetails, selfRatingText } from "@/lib/evidence";
import { SummaryStatements } from "@/pages/library";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const evidence = (over: object = {}) => ({ segment_id: "ep:1", speaker: "Anna", start: 754, end: 760, quote: "87 Prozent", ...over });
const statement = (over: Partial<Statement>): Statement => ({
  text: "87 Prozent wollen eine staatliche E-ID.", status: "supported", evidence: [evidence()],
  quote_check: { status: "passed", missing: [] }, support: { verdict: "supports", confidence: 0.9 }, ...over,
});

describe("evidence levels (accuracy and confidence, slice 1)", () => {
  it("puts self-ratings into bands and never calls them a probability", () => {
    expect([band(0.95), band(0.8), band(0.79), band(0.6), band(0.5)]).toEqual(["high", "high", "medium", "medium", "low"]);
    expect(selfRatingText(0.9)).toBe("0.90 (high): the checking model's rating of itself, not a probability");
    expect(selfRatingText(0.65, "coding model")).toBe("0.65 (medium): the coding model's rating of itself, not a probability");
    expect([codeRatingText(0.91), codeRatingText(0.6), codeRatingText(0.2), codeRatingText(null)]).toEqual(["rated high", "rated medium", "rated low", null]);
  });

  it("names the result in words, with the band where the check rated itself", () => {
    expect(badgeText(statement({}))).toBe("supported · high");
    expect(badgeText(statement({ status: "unsupported", support: { verdict: "not_addressed", confidence: 0.6 } }))).toBe("probably not · medium");
    expect(badgeText(statement({ status: "uncited", evidence: [], support: undefined }))).toBe("no source");
    expect(badgeText(statement({ status: "quote_failed" }))).toBe("quote not found");
  });

  it("marks a source the transcript no longer has", async () => {
    const s = statement({ evidence: [evidence(), evidence({ segment_id: "ep:2", changed: true })] });
    expect(evidenceDetails(s)).toContain("1 source is no longer in the transcript with these words (transcribed again or deleted since).");
    expect(evidenceDetails(statement({})).join()).not.toContain("no longer");
    const host = document.createElement("div");
    await act(async () => createRoot(host).render(<MemoryRouter><SummaryStatements statements={[s]} /></MemoryRouter>));
    const marked = host.querySelectorAll("[data-changed]");
    expect(marked).toHaveLength(1);
    expect(marked[0].getAttribute("title")).toContain("no longer in the transcript");
  });

  it("lists everything known about the evidence", () => {
    const s = statement({
      status: "quote_failed", quote_check: { status: "failed", missing: ["mehr als 90 Prozent"] }, invented_citations: [612],
      evidence: [evidence(), evidence({ segment_id: "ep:2", snapped: true })],
    });
    expect(evidenceDetails(s)).toEqual([
      "Words it quotes are not in its passages.",
      "Quoted words not in the passages: “mehr als 90 Prozent”.",
      "Cited passage numbers that do not exist: 612 (left out).",
      "1 passage found next to the cited ones, not cited by the model.",
      "2 sources: click one to go to it.",
    ]);
  });

  it("shows a badge after every statement and its details on click, with a legend", () => {
    const host = document.createElement("div");
    act(() =>
      createRoot(host).render(
        <MemoryRouter>
          <SummaryStatements judge="gemma3:4b" statements={[statement({}), statement({ text: "Ohne Beleg.", status: "uncited", evidence: [], support: undefined })]} />
        </MemoryRouter>,
      ),
    );
    const badges = [...host.querySelectorAll<HTMLButtonElement>("[data-badge]")];
    expect(badges.map((b) => b.textContent)).toEqual(["supported · high", "no source"]);
    expect(host.querySelector("[role=region]")).toBeNull();
    act(() => badges[0].click());
    expect(badges[0].getAttribute("aria-expanded")).toBe("true");
    expect(host.querySelector("[role=region]")?.textContent).toContain("Self-rating 0.90 (high): the checking model's rating of itself, not a probability.");
    act(() => badges[0].click());
    expect(host.querySelector("[role=region]")).toBeNull();
    const legend = host.querySelector("[data-testid=evidence-legend]")!.textContent;
    expect(legend).toContain("It is not a probability");
    expect(legend).toContain("(gemma3:4b)");
  });
});
