import type { Statement, StatementStatus } from "@/lib/api";

/*
 * Evidence levels (design: "Accuracy and confidence", slice 1): what the automatic
 * check found for a statement, as a word and a tone, and the checking model's rating
 * of itself as a band. That rating is not calibrated, so it is never called a probability.
 */

export type Tone = "success" | "warning" | "danger" | "neutral";
export type Band = "high" | "medium" | "low";

/** Band limits for a model's self-rating: high from 0.8, medium from 0.6, low below. */
export const BAND_LIMITS = { high: 0.8, medium: 0.6 } as const;

export const EVIDENCE: Record<StatementStatus, { label: string; tone: Tone; meaning: string }> = {
  supported: { label: "supported", tone: "success", meaning: "The automatic check found it in the cited passages." },
  unsupported: { label: "probably not", tone: "warning", meaning: "The automatic check did not find it in the cited passages." },
  contradicted: { label: "contradicted", tone: "danger", meaning: "The cited passages probably say otherwise." },
  quote_failed: { label: "quote not found", tone: "warning", meaning: "Words it quotes are not in its passages." },
  uncited: { label: "no source", tone: "warning", meaning: "No passage cited, so it cannot be checked." },
  unchecked: { label: "not checked", tone: "neutral", meaning: "The automatic check did not run for it." },
};

export const EVIDENCE_ORDER: StatementStatus[] = ["supported", "unsupported", "contradicted", "quote_failed", "uncited", "unchecked"];

/** For a passage whose words the current transcript no longer has. */
export const CHANGED = "no longer in the transcript with these words (transcribed again or deleted since)";

export function band(confidence: number): Band {
  if (confidence >= BAND_LIMITS.high) return "high";
  if (confidence >= BAND_LIMITS.medium) return "medium";
  return "low";
}

/** The self-rating, where the check gave one for a verdict on the passages. */
function rating(s: Statement): number | null {
  const c = s.support?.confidence;
  return c != null && (s.status === "supported" || s.status === "unsupported" || s.status === "contradicted") ? c : null;
}

/** The badge's words: "supported · high". */
export function badgeText(s: Statement): string {
  const c = rating(s);
  return c == null ? EVIDENCE[s.status].label : `${EVIDENCE[s.status].label} · ${band(c)}`;
}

/** "0.90 (high): the checking model's rating of itself, not a probability" */
export function selfRatingText(confidence: number, model = "checking model"): string {
  return `${confidence.toFixed(2)} (${band(confidence)}): the ${model}'s rating of itself, not a probability`;
}

/** A code's self-rating where space is short: "rated high". The number belongs in the detail view. */
export function codeRatingText(confidence: number | null | undefined): string | null {
  return confidence == null ? null : `rated ${band(confidence)}`;
}

/** Everything known about a statement's evidence, one line each, for the detail view. */
export function evidenceDetails(s: Statement): string[] {
  const lines = [EVIDENCE[s.status].meaning];
  const c = rating(s);
  if (c != null) lines.push(`Self-rating ${selfRatingText(c)}.`);
  if (s.quote_check?.status === "failed" && s.quote_check.missing.length)
    lines.push(`Quoted words not in the passages: ${s.quote_check.missing.map((m) => `“${m}”`).join(", ")}.`);
  if (s.invented_citations?.length)
    lines.push(`Cited passage numbers that do not exist: ${s.invented_citations.join(", ")} (left out).`);
  const nearby = s.evidence.filter((e) => e.snapped).length;
  if (nearby) lines.push(`${nearby === 1 ? "1 passage" : `${nearby} passages`} found next to the cited ones, not cited by the model.`);
  const changed = s.evidence.filter((e) => e.changed).length;
  if (changed) lines.push(`${changed === 1 ? "1 source is" : `${changed} sources are`} ${CHANGED}.`);
  const sources = s.evidence.length;
  lines.push(sources ? `${sources === 1 ? "1 source" : `${sources} sources`}: click one to go to it.` : "No source to go to.");
  return lines;
}
