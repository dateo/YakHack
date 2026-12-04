// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import type { TranscriptQuality } from "@/lib/api";
import { qualityParts, qualitySource, speakerNote } from "@/lib/transcript-quality";
import { SpeakerList, TranscriptQualityLine } from "@/pages/library";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const whisper: TranscriptQuality = {
  engine: "whisper", language: "de", word_scores: true, words: 800, uncertain_words: 12, uncertain_share: 0.015,
  uncertain_below: 0.5, edited_segments: 2,
  wer: [
    { condition: "read", value: 0.039, material: "read German speech", date: "2026-11-30" },
    { condition: "spontaneous", value: 0.151, material: "36C3 talk, 3 speakers, 10 min", date: "2026-12-01" },
  ],
};

function render(node: React.ReactNode): HTMLDivElement {
  const host = document.createElement("div");
  document.body.append(host);
  act(() => createRoot(host).render(node));
  return host;
}

describe("transcript quality (accuracy and confidence, slice 3)", () => {
  it("names engine, measured error and uncertain words", () => {
    expect(qualityParts(whisper)).toEqual([
      "Whisper large-v2, German",
      "measured word error rate 3.9 % on read speech, 15.1 % on spontaneous speech",
      "1.5 % of words uncertain (12 of 800, marked in the text)",
    ]);
    expect(qualitySource(whisper)).toContain("not on this one");
  });

  it("says what is unknown instead of implying certainty", () => {
    const parakeet = { ...whisper, engine: "parakeet", language: "en", word_scores: false, uncertain_share: null, wer: [] };
    expect(qualityParts(parakeet)).toEqual([
      "Parakeet v3, English",
      "error rate not measured for this engine and language",
      "no word scores from this engine, so uncertain words are not marked",
    ]);
    expect(qualitySource(parakeet)).toBeNull();
    expect(qualityParts({ ...parakeet, engine: null, language: null })[0]).toBe("engine not recorded, language not recorded");
  });

  it("shows the line with its explanation, and nothing for old servers", () => {
    const host = render(<TranscriptQualityLine quality={whisper} />);
    const line = host.querySelector('[data-testid="transcript-quality"]')!;
    expect(line.textContent).toContain("Transcript quality: Whisper large-v2, German");
    expect(line.textContent).toContain("2 segments corrected by hand");
    expect(line.querySelector("details summary")?.textContent).toBe("What this means");
    expect(render(<TranscriptQualityLine />).textContent).toBe("");
  });
});

describe("speaker names", () => {
  const ids = { identify_threshold: 0.75, review_threshold: 0.85, method: "voice samples" as const };

  it("marks names below the review threshold as uncertain, with the similarity", () => {
    expect(speakerNote({ ...ids, role: "regular", similarity: 0.8, uncertain: true })).toEqual({
      uncertain: true, text: "name uncertain: voice similarity 0.80, named from 0.75, sure from 0.85" });
    expect(speakerNote({ ...ids, role: "regular", similarity: 0.91, uncertain: false })?.text).toBe("named from voice samples, similarity 0.91");
    expect(speakerNote({ ...ids, role: "guest", similarity: 0.6, closest_match: "Ben" })?.text).toBe(
      "not matched to a regular speaker: closest Ben at 0.60, needs 0.75");
    expect(speakerNote({ method: "labels only" })?.text).toBe("numbered, not named from voice samples");
    expect(speakerNote(null)).toBeNull();
  });

  it("shows the mark next to the name", () => {
    const host = render(
      <SpeakerList speakers={[
        { name: "Ben", role: "regular", summary: null, identification: { ...ids, role: "regular", similarity: 0.8, uncertain: true } },
        { name: "Guest 1", role: "guest", summary: null },
      ]} />,
    );
    const [ben, guest] = [...host.querySelectorAll('[data-testid="speaker"]')];
    expect(ben.textContent).toContain("name uncertain");
    expect(ben.textContent).toContain("voice similarity 0.80");
    expect(guest.textContent).toBe("Guest 1Guest"); // no note for speakers processed before identification was kept
  });
});
