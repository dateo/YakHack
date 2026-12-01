"""
Which language model writes YakHack's summaries and categories well enough? (after #31)

Runs YakHack's own prompts (summarization.py: episode summary and
categorization) on openly licensed transcripts against several
OpenAI-compatible servers, and writes the answers side by side with numbers:

    swiss-10min  German, spontaneous, 10 minutes (human subtitles, CC BY 4.0)
    swiss-full   the same talk in full (~6,700 words): does an hour-long episode
                 still fit the context? YakHack sends the whole transcript
    ami-10min    English meeting, 10 minutes (AMI, CC BY 4.0)

Per answer: time, the prompt tokens the server counted (fewer than estimated
means the server cut the transcript), length, the share of German or English
function words (is it in the right language?), and for categories whether the
JSON parses with genre, topics and public_persons. Quality itself needs reading:
the report has every answer in full.

Targets are "label=base_url,model". Defaults: Gemma 3 4B and Qwen3 4B Instruct
on the NPU (FastFlowLM, as the setup wizard starts it) and mistral with Ollama:

    venv/bin/python benchmarks/llm_compare.py
    venv/bin/python benchmarks/llm_compare.py --target npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b \\
        --target ollama-mistral=http://localhost:11434/v1,mistral --only swiss-10min

Ollama must run with mistral pulled:
    docker compose -f docker/docker-compose.local.yml --profile llm up -d ollama
    docker exec yakhack-ollama ollama pull mistral

Report: benchmarks/results/<date>-llm-compare.md (the transcripts are openly
licensed; the answers quote them).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data" / "test-audio"
DEFAULT_TARGETS = [
    "npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b",
    "npu-qwen3=http://127.0.0.1:52625/v1,qwen3-it:4b",
    "ollama-mistral=http://localhost:11434/v1,mistral",
]
FUNCTION_WORDS = {
    "de": {"der", "die", "das", "und", "ist", "nicht", "mit", "von", "zu", "den", "ein", "eine", "auch", "auf", "sich", "für", "wird", "es", "dass", "werden"},
    "en": {"the", "and", "is", "not", "with", "of", "to", "a", "an", "also", "on", "for", "it", "that", "this", "are", "be", "they", "was", "in"},
}
CONTEXT = 8192


def _make_reference():
    spec = importlib.util.spec_from_file_location("yakhack_make_reference", ROOT / "benchmarks" / "make_reference.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def cases() -> List[Dict]:
    found = []
    swiss = DATA / "swiss-36c3.json"
    if swiss.exists():
        ref = json.loads(swiss.read_text(encoding="utf-8"))
        found.append({"name": "swiss-10min", "language": "de", "text": " ".join(s["text"] for s in ref["segments"]),
                      "podcast": "Chaos Communication Congress", "title": "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn (Ausschnitt)"})
    srt = DATA / "sources" / "swiss-36c3.de.srt"
    if srt.exists():
        cues = _make_reference().parse_srt(srt.read_text(encoding="utf-8"))
        found.append({"name": "swiss-full", "language": "de", "text": " ".join(c["text"] for c in cues),
                      "podcast": "Chaos Communication Congress", "title": "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn"})
    ami = DATA / "ami" / "ES2002a-first600s.json"
    if ami.exists():
        ref = json.loads(ami.read_text(encoding="utf-8"))
        found.append({"name": "ami-10min", "language": "en", "text": " ".join(s["text"] for s in ref["segments"]),
                      "podcast": "AMI Meeting Corpus", "title": "ES2002a: remote control design kick-off"})
    return found


def prompts(case: Dict) -> Dict[str, str]:
    """YakHack's prompts, built as in summarization.summarize_episode / categorize_podcast_enhanced."""
    from summarization import build_enhanced_categorization_prompt, build_podcast_summary_prompt

    language = {"de": "deutsch", "en": "english"}[case["language"]]
    podcast_info = (f"Titel des Podcasts: {case['podcast']}\nPodcast-Beschreibung: \nSprache: {case['language']}\nSprecher:\n")
    episode_info = f"Episoden-Metadaten: Titel: {case['title']}\n"
    summary = build_podcast_summary_prompt(podcast_info, episode_info, case["text"], language, False)
    categories = build_enhanced_categorization_prompt(
        case["text"], {"genres": set(), "topics": set(), "public_persons": set()}, [], None)
    return {"summary": summary, "categories": categories}


def ask(base_url: str, model: str, prompt: str, timeout: float) -> Dict:
    import httpx

    from runner.llm import strip_thinking

    t = time.time()
    try:
        response = httpx.post(f"{base_url.rstrip('/')}/chat/completions", timeout=timeout,
                              json={"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False})
        seconds = time.time() - t
        if response.status_code >= 400:
            return {"error": f"HTTP {response.status_code}: {response.text[:300]}", "seconds": seconds}
        data = response.json()
        raw = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        return {"text": strip_thinking(raw).strip(), "thinking": raw.lstrip().startswith("<think>"), "seconds": seconds,
                "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}", "seconds": time.time() - t}


def language_share(text: str, language: str) -> float:
    words = re.findall(r"[a-zäöüß]+", text.lower())
    if not words:
        return 0.0
    own = sum(w in FUNCTION_WORDS[language] for w in words)
    other = sum(w in FUNCTION_WORDS["en" if language == "de" else "de"] for w in words)
    return own / (own + other) if own + other else 0.0


def check_categories(text: str) -> str:
    from summarization import parse_llm_json

    data = parse_llm_json(text)
    if not isinstance(data, dict):
        return "no JSON"
    missing = [k for k in ("genre", "topics", "public_persons") if k not in data]
    if missing:
        return f"JSON without {', '.join(missing)}"
    return f"ok: genre {data.get('genre')!r}, {len(data.get('topics') or [])} topics, {len(data.get('public_persons') or [])} persons"


def write_report(out: Path, rows: List, sections: List, targets: List) -> List[str]:
    lines = [f"# Language models for summaries and categories, {date.today()}", "",
             "`benchmarks/llm_compare.py`: YakHack's prompts on openly licensed transcripts. "
             f"Context configured for YakHack: {CONTEXT} tokens. Prompt tokens: counted by the server / estimated; "
             "far fewer counted than estimated means the server cut the transcript.", "",
             "| Target | Case | Task | Check | Time | Prompt tokens | Answer | Thinking |",
             "|---|---|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    lines += ["", "Targets: " + "; ".join(f"`{l}` = {m} at {u}" for l, u, m in targets), ""]
    for label, case, task, text in sections:
        lines += [f"## {case} · {task} · {label}", "", text, ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", action="append", help="label=base_url,model (repeatable)")
    parser.add_argument("--only", nargs="+", help="case names")
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "results" / f"{date.today()}-llm-compare.md")
    args = parser.parse_args()

    targets = []
    for spec in args.target or DEFAULT_TARGETS:
        label, _, rest = spec.partition("=")
        base_url, _, model = rest.rpartition(",")
        targets.append((label, base_url, model))
    selected = [c for c in cases() if not args.only or c["name"] in args.only]
    if not selected:
        print("No transcripts found (data/test-audio/: swiss-36c3, ami). See scripts/fetch_test_audio.py and benchmarks/make_reference.py.")
        return 1

    rows, sections = [], []
    for label, base_url, model in targets:
        warm = ask(base_url, model, "Antworte mit OK.", args.timeout)  # loads or swaps the model; not timed below
        if "error" in warm:
            print(f"{label}: {warm['error']} (skipped)")
            rows.append((label, "-", "-", f"not reachable: {warm['error'][:80]}", "", "", "", ""))
            continue
        for case in selected:
            for task, prompt in prompts(case).items():
                estimate = len(prompt) // 4 if case["language"] == "en" else int(len(prompt) / 3.2)
                print(f"{label} · {case['name']} · {task} (~{estimate} prompt tokens) …", flush=True)
                answer = ask(base_url, model, prompt, args.timeout)
                if "error" in answer:
                    rows.append((label, case["name"], task, f"error: {answer['error'][:120]}", f"{answer['seconds']:.0f} s", "", "", ""))
                    sections.append((label, case["name"], task, f"**Error:** {answer['error']}"))
                    continue
                text = answer["text"]
                counted = answer.get("prompt_tokens")
                cut = counted is not None and counted < 0.8 * estimate
                check = check_categories(text) if task == "categories" else \
                    f"{language_share(text, case['language']):.0%} {case['language']} function words"
                rows.append((label, case["name"], task, check, f"{answer['seconds']:.0f} s",
                             f"{counted if counted is not None else '?'} / ~{estimate}" + (" **cut?**" if cut else ""),
                             f"{len(text.split())} words", "yes" if answer["thinking"] else ""))
                sections.append((label, case["name"], task, text))
                write_report(args.out, rows, sections, targets)  # readable while the run goes on

    lines = write_report(args.out, rows, sections, targets)
    print("\n" + "\n".join(lines[4:4 + len(rows) + 2]))
    print(f"\nReport: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
