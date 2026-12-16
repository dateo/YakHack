import type { SpeakerIdentification, TranscriptQuality } from "@/lib/api";

/*
 * How sure a transcript and its speaker names are (design: "Accuracy and confidence",
 * slice 3). Measured error rates come from YakHack's own benchmarks on the material
 * named, not from this recording: they show the order of magnitude, not this transcript's error.
 */

const ENGINES: Record<string, string> = {
  whisper: "Whisper large-v2",
  parakeet: "Parakeet v3",
  "whisper-npu": "Whisper large-v3-turbo (NPU)",
};
const LANGUAGES: Record<string, string> = { de: "German", en: "English", fr: "French", it: "Italian", es: "Spanish" };

const percent = (x: number) => `${(Math.round(x * 1000) / 10).toLocaleString("en", { maximumFractionDigits: 1 })} %`;

/** the models ENGINES names; with another one set, its id is shown instead */
const DEFAULT_MODELS = ["Systran/faster-whisper-large-v2", "istupakov/parakeet-tdt-0.6b-v3-onnx"];

export function engineName(engine: string | null, model?: string | null): string {
  if (engine && model && !DEFAULT_MODELS.includes(model)) return model.split("/").filter(Boolean).pop() ?? engine;
  return engine ? (ENGINES[engine] ?? engine) : "engine not recorded";
}

export function languageName(language: string | null): string {
  if (!language) return "language not recorded";
  return LANGUAGES[language.slice(0, 2).toLowerCase()] ?? language;
}

/** "about 4 % of words wrong on read speech, 15 % on spontaneous speech", or that it was not measured. */
export function werText(q: TranscriptQuality): string {
  if (!q.engine || q.wer.length === 0) return "error rate not measured for this engine and language";
  const by = Object.fromEntries(q.wer.map((f) => [f.condition, f]));
  const parts = [
    by.read && `${percent(by.read.value)} on read speech`,
    by.spontaneous && `${percent(by.spontaneous.value)} on spontaneous speech`,
  ].filter(Boolean);
  return `measured word error rate ${parts.join(", ")}`;
}

/** The share of words the alignment was unsure of, or why it is unknown. */
export function uncertainText(q: TranscriptQuality): string {
  if (!q.word_scores) return "no word scores from this engine, so uncertain words are not marked";
  if (!q.words || q.uncertain_share == null) return "no words to score";
  return `${percent(q.uncertain_share)} of words uncertain (${q.uncertain_words} of ${q.words}, marked in the text)`;
}

/** The parts of the "Transcript quality" line. */
export function qualityParts(q: TranscriptQuality): string[] {
  return [`${engineName(q.engine, q.model)}, ${languageName(q.language)}`, werText(q), uncertainText(q)];
}

/** Where the measured figures come from: what the line's "measured" means. */
export function qualitySource(q: TranscriptQuality): string | null {
  if (!q.wer.length) return null;
  const materials = [...new Set(q.wer.map((f) => f.material))].join("; ");
  return `Measured by YakHack on other recordings (${materials}), not on this one: expect the same order of magnitude, not the same figure.`;
}

const two = (x: number) => x.toFixed(2);

/** What to say about a speaker's name; uncertain names get a visible mark. */
export function speakerNote(id: SpeakerIdentification | null | undefined): { uncertain: boolean; text: string } | null {
  if (!id) return null;
  if (id.method === "single speaker") return { uncertain: false, text: "the project's only speaker" };
  if (id.method === "labels only") return { uncertain: false, text: "numbered, not named from voice samples" };
  const sim = id.similarity;
  if (sim == null) return { uncertain: false, text: "not compared with voice samples" };
  if (id.uncertain) {
    return {
      uncertain: true,
      text: `name uncertain: voice similarity ${two(sim)}, named from ${two(id.identify_threshold ?? 0)}, sure from ${two(id.review_threshold ?? 0)}`,
    };
  }
  if (id.role === "guest") {
    return {
      uncertain: false,
      text: `not matched to a regular speaker: closest ${id.closest_match ?? "?"} at ${two(sim)}, needs ${two(id.identify_threshold ?? 0)}`,
    };
  }
  return { uncertain: false, text: `named from voice samples, similarity ${two(sim)}` };
}
