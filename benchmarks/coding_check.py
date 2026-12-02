"""
Does AI coding (#52) apply a codebook sensibly? A quick real-model check.

Codes the Swiss 36C3 talk as YakHack transcribed it
(data/test-audio/yakhack/swiss-36c3.json, from benchmarks/transcribe_reference.py)
with a small codebook about the e-voting and e-ID debate, through YakHack's own
coding code (runner/coding.py), without OpenSearch. Writes every unit with its
codes, quotes and residual for reading, plus counts.

    venv/bin/python benchmarks/coding_check.py
    venv/bin/python benchmarks/coding_check.py --target ollama-gemma3-12b=http://localhost:11434/v1,gemma3:12b --unit turn

Report: benchmarks/results/<date>-coding-check-<label>.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TRANSCRIPT = ROOT / "data" / "test-audio" / "yakhack" / "swiss-36c3.json"

QUESTION = "How do the speakers argue about e-voting and a state-issued electronic identity (e-ID) in Switzerland?"
CODEBOOK = [
    {"id": "c1", "name": "Security flaws of e-voting",
     "definition": "The speaker names concrete security weaknesses or failures of an e-voting system.",
     "anchor_example": "Die Zero-Knowledge-Proofs, die hatten alle Fehler drin.",
     "coding_rule": "Concrete flaws or their consequences; not general distrust of technology."},
    {"id": "c2", "name": "Civil society pressure",
     "definition": "Activists or organisations act to influence politics: pressure, lobbying, referendums, initiatives.",
     "anchor_example": "Man ergreift das Referendum, und das haben wir dann auch gemacht.",
     "coding_rule": "An action by civil society, not a decision by parliament."},
    {"id": "c3", "name": "Trust in the state for identity",
     "definition": "The e-ID should come from the state, or people trust the state more than companies with it.",
     "anchor_example": "Das Vertrauen liegt bei einer elektronischen Identität beim Staat.",
     "coding_rule": "Explicit preference or trust; survey results count."},
    {"id": "c4", "name": "Parliamentary decision",
     "definition": "A decision, vote or majority in parliament or its chambers and committees.",
     "anchor_example": "Die Parlamentsmehrheit hat gesagt, wir wollen eine private Lösung.",
     "coding_rule": "What parliament decided or will decide, not what activists did."},
]


class OneEpisode:
    """A library with only the transcript file."""

    def __init__(self, segments):
        self.segments = segments

    def list_episodes(self, podcast):
        return {"episodes": [{"episode_id": "swiss", "published_at": None, "title": "Schweiz: Netzpolitik"}]}

    def get_episode(self, episode_id):
        return {"title": "Schweiz: Netzpolitik", "segments": self.segments}


class MemoryStore:
    def __init__(self):
        self.docs = {}

    def put(self, doc_id, doc):
        self.docs[doc_id] = doc

    def runs(self, project_id):
        return [d for d in self.docs.values() if d.get("doc_type") == "run"]

    def coded_unit_ids(self, run_id):
        return set()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", default="npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b")
    parser.add_argument("--unit", default="segment", choices=["segment", "turn", "passage"])
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--no-suggest", action="store_true", help="skip the category suggestions from the residuals")
    args = parser.parse_args()
    if not TRANSCRIPT.exists():
        print("Run benchmarks/transcribe_reference.py first.")
        return 1

    import importlib.util

    spec = importlib.util.spec_from_file_location("yakhack_llm_compare", ROOT / "benchmarks" / "llm_compare.py")
    compare = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compare)
    from runner.coding import CODING_MAX_TOKENS, CodingRunner

    label, _, rest = args.target.partition("=")
    base_url, _, model = rest.rpartition(",")
    client = compare.TargetClient(base_url, model, args.timeout)
    segments = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))["segments"]
    for i, s in enumerate(segments):
        s["segment_id"] = f"swiss:{i}"
    store = MemoryStore()
    runner = CodingRunner(store, OneEpisode(segments),
                          lambda prompt, m: client.complete(prompt, temperature=0, max_tokens=CODING_MAX_TOKENS),
                          model_name=lambda m: model)
    project = {"project_id": "check", "research_question": QUESTION, "unit": args.unit, "context_unit": 1,
               "model": None, "corpus": {"podcasts": ["swiss"]}}
    version = {"version": 1, "categories": CODEBOOK}
    started = time.time()
    run = asyncio.run(runner.execute(project, version, runner.start(project, version, "check")))
    seconds = time.time() - started
    units = sorted((d for d in store.docs.values() if d.get("doc_type") == "unit"), key=lambda d: d["start"])
    counts = {c["name"]: sum(c["id"] in u["category_ids"] for u in units) for c in CODEBOOK}
    lines = [f"# AI coding check, {date.today()} ({label}, unit {args.unit})", "",
             f"`benchmarks/coding_check.py`: {len(units)} units of the Swiss 36C3 talk (YakHack transcript), "
             f"{run['failed_units']} failed, {seconds:.0f} s, prompt {run['prompt_version']}. "
             f"{sum(len(u.get('rejected') or []) for u in units)} codes rejected because their quote is not in the "
             f"unit; {sum(bool(u.get('residual')) for u in units)} units with a residual.", "",
             "| Category | Units |", "|---|---|", *[f"| {k} | {v} |" for k, v in counts.items()], "",
             f"Research question: {QUESTION}", ""]
    for u in units:
        minutes, secs = divmod(int(u["start"]), 60)
        codes = "; ".join(f"**{c['category_name']}** {c['confidence']} “{c['quote']}”"
                          for c in u["codes"]) or "-"
        if u.get("rejected"):
            codes += " · rejected (quote not in unit): " + "; ".join(
                f"{c['category_name']} \u201c{c['quote']}\u201d" for c in u["rejected"])
        lines.append(f"- {minutes:02d}:{secs:02d} {u['speaker'] or '?'} · {u['status']} · {codes}"
                     + (f" · residual: {u['residual']}" if u.get("residual") else ""))
        lines.append(f"    > {u['text'][:400]}")
    if not args.no_suggest:
        from runner.suggestions import SUGGESTIONS_MAX_TOKENS, suggest

        started = time.time()
        found = suggest(project, CODEBOOK, units,
                        lambda prompt: client.complete(prompt, temperature=0, max_tokens=SUGGESTIONS_MAX_TOKENS))
        lines += ["", f"## Suggested categories ({len(found)}, {time.time() - started:.0f} s)", ""]
        for s in found:
            lines += [f"- **{s['name']}** ({len(s['units'])} units): {s['definition']}",
                      f"    - Coding rule: {s['coding_rule'] or '-'}",
                      f"    - Anchor example: \u201c{s['anchor_example']}\u201d",
                      "    - Notes: " + " | ".join(u["note"] for u in s["units"])]
    out = ROOT / "benchmarks" / "results" / f"{date.today()}-coding-check-{label}-{args.unit}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:10 + len(CODEBOOK)]))
    if "## Suggested categories" in "\n".join(lines):
        print("\n".join(lines[lines.index(next(l for l in lines if l.startswith("## Suggested"))):]))
    print(f"\nReport: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
