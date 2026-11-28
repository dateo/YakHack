/** 12 -> "0:12", 754.4 -> "12:34", 3725 -> "1:02:05" (same rule as the backend). */
export function formatTimestamp(seconds: number | null | undefined): string {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

/** 3725 -> "1 h 2 min", 754 -> "13 min", null -> "–". */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "–";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** ISO date -> "28 Nov 2026", invalid or empty -> "–". */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

/** 8412 -> "8,412" (thousands separators, tabular in the UI). */
export function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

/**
 * Split an answer into text and citation parts: "A [1][2] b" ->
 * ["A ", {n:1}, {n:2}, " b"]. Only numbers that exist in the context count.
 */
export type AnswerPart = string | { cite: number };
export function splitCitations(answer: string, maxNumber: number): AnswerPart[] {
  const parts: AnswerPart[] = [];
  const re = /\[(\d{1,3})\]/g;
  let last = 0;
  for (let m = re.exec(answer); m; m = re.exec(answer)) {
    const n = Number(m[1]);
    if (n < 1 || n > maxNumber) continue;
    if (m.index > last) parts.push(answer.slice(last, m.index));
    parts.push({ cite: n });
    last = m.index + m[0].length;
  }
  if (last < answer.length) parts.push(answer.slice(last));
  return parts;
}
