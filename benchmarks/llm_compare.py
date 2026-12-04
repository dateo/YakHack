"""
Which language model writes YakHack's summaries and categories well enough? (after #31)

Runs YakHack's own prompts (summarization.py: episode summary and
categorization) on openly licensed transcripts against several
OpenAI-compatible servers, and writes the answers side by side with numbers:

    swiss-10min  German, spontaneous, 10 minutes (human subtitles, CC BY 4.0)
    swiss-full   the same talk in full (~6,700 words): does an hour-long episode
                 still fit the context? YakHack sends the whole transcript
    ami-10min    English meeting, 10 minutes (AMI, CC BY 4.0)
    swiss-10min-asr, ami-10min-asr
                 the same 10 minutes as YakHack transcribes them (realistic
                 segments; benchmarks/transcribe_reference.py makes them)

Each task runs as YakHack runs it (summarization.py): long transcripts are
summarized in sections (runner/chunking.py), so a task may take several
requests. Per task: time, requests, the largest prompt the server counted
against the context, the language (share of German or English function words),
and for categories whether the JSON parses with genre, topics and
public_persons. Quality needs reading: the report has every answer in full.

Start the servers with the same context as --context (default 16384):
`flm serve gemma3:4b --ctx-len 16384`, Ollama with OLLAMA_CONTEXT_LENGTH=16384.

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
                      "segments": ref["segments"],
                      "podcast": "Chaos Communication Congress", "title": "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn (Ausschnitt)"})
    srt = DATA / "sources" / "swiss-36c3.de.srt"
    if srt.exists():
        cues = _make_reference().parse_srt(srt.read_text(encoding="utf-8"))
        found.append({"name": "swiss-full", "language": "de", "text": " ".join(c["text"] for c in cues),
                      "segments": cues,
                      "podcast": "Chaos Communication Congress", "title": "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn"})
    ami = DATA / "ami" / "ES2002a-first600s.json"
    if ami.exists():
        ref = json.loads(ami.read_text(encoding="utf-8"))
        found.append({"name": "ami-10min", "language": "en", "text": " ".join(s["text"] for s in ref["segments"]),
                      "segments": [dict(s, speaker_name=s.get("speaker")) for s in ref["segments"]],
                      "podcast": "AMI Meeting Corpus", "title": "ES2002a: remote control design kick-off"})
    # the same recordings as YakHack transcribes them (benchmarks/transcribe_reference.py): real segments, not subtitle cues
    for name, file, podcast, title in [
        ("swiss-10min-asr", "swiss-36c3.json", "Chaos Communication Congress",
         "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn (Ausschnitt)"),
        ("ami-10min-asr", "ES2002a-first600s.json", "AMI Meeting Corpus", "ES2002a: remote control design kick-off"),
    ]:
        path = DATA / "yakhack" / file
        if path.exists():
            asr = json.loads(path.read_text(encoding="utf-8"))
            found.append({"name": name, "language": asr["language"], "text": " ".join(s["text"] for s in asr["segments"]),
                          "segments": [dict(s, speaker_name=s.get("speaker")) for s in asr["segments"]],
                          "podcast": podcast, "title": title})
    return found


class TargetClient:
    """YakHack's language model client, pointed at one target; records every request."""

    def __init__(self, base_url: str, model: str, timeout: float):
        self.base_url, self.model, self.timeout = base_url, model, timeout
        self.requests: List[Dict] = []

    def chat(self, messages, model=None, temperature=None, max_tokens=None, **kwargs) -> str:
        answer = ask(self.base_url, self.model, messages[-1]["content"], self.timeout,
                     temperature=temperature, max_tokens=max_tokens)
        self.requests.append(answer)
        if "error" in answer:
            raise RuntimeError(answer["error"])
        return answer["text"]

    def complete(self, prompt, model=None, **kwargs) -> str:
        return self.chat([{"role": "user", "content": prompt}], **kwargs)


LAST_STATEMENTS: List[Dict] = []


def statement_details(found: List[Dict]) -> str:
    """Each statement with its sources and verdicts, for judging the checks by reading (#51)."""
    if not found:
        return ""
    lines = ["**Statements** (status, check confidence · sentence · cited passages: time, speaker, quote)", ""]
    for i, st in enumerate(found, 1):
        confidence = (st.get("support") or {}).get("confidence")
        lines.append(f"{i}. **{st['status']}**" + (f" {confidence:.2f}" if confidence is not None else "") + f" · {st['text']}")
        if st.get("invented_citations"):
            lines.append(f"    - invented passage numbers: {st['invented_citations']}")
        if st["quote_check"]["status"] == "failed":
            lines.append(f"    - quoted words not in the passage: {st['quote_check']['missing']}")
        for e in st["evidence"]:
            minutes, seconds = divmod(int(e["start"]), 60)
            quote = e["quote"] if len(e["quote"]) <= 220 else e["quote"][:217] + "…"
            nearby = " (found nearby)" if e.get("snapped") else ""
            lines.append(f"    - [{e['segment_index'] + 1}]{nearby} {minutes:02d}:{seconds:02d} {e['speaker'] or '?'} · \u201c{quote}\u201d")
    return "\n".join(lines)


def run_task(case: Dict, task: str, client: TargetClient) -> str:
    """The task as YakHack runs it (summarization.py), sections included when the transcript is long."""
    import summarization
    from runner.models import PodcastEntry

    summarization.get_llm_client = lambda: client
    language = {"de": "deutsch", "en": "english"}[case["language"]]
    if task == "summary":
        podcast = PodcastEntry(podcast_name=case["podcast"], language=case["language"])
        segments = case.get("segments") or [{"text": case["text"]}]
        text, found = summarization.summarize_episode_with_statements(
            {"segments": segments}, podcast, f"Titel: {case['title']}", False, language=language)
        LAST_STATEMENTS[:] = found
        return text
    material = summarization.categorization_material(case["text"])
    prompt = summarization.build_enhanced_categorization_prompt(
        material, {"genres": set(), "topics": set(), "public_persons": set()}, [], None)
    return client.chat([{"role": "user", "content": prompt}])


def ask(base_url: str, model: str, prompt: str, timeout: float,
        temperature: Optional[float] = None, max_tokens: Optional[int] = None) -> Dict:
    """One request. temperature and max_tokens as YakHack sends them (before 2026-12-01 they were dropped)."""
    import httpx

    from runner.llm import strip_thinking

    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}
    if temperature is not None:
        body["temperature"] = temperature
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    t = time.time()
    try:
        response = httpx.post(f"{base_url.rstrip('/')}/chat/completions", timeout=timeout, json=body)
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
             f"Context: {CONTEXT} tokens. Long transcripts go through YakHack's sections (runner/chunking.py): "
             "more than one request per task. Largest prompt: as counted by the server.", "",
             "| Target | Case | Task | Check | Time | Requests | Largest prompt / context | Answer | Thinking |",
             "|---|---|---|---|---|---|---|---|---|"]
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
    parser.add_argument("--context", type=int, default=16384,
                        help="LLM_CONTEXT_TOKENS for YakHack; start the servers with the same (flm --ctx-len, OLLAMA_CONTEXT_LENGTH)")
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "results" / f"{date.today()}-llm-compare.md")
    args = parser.parse_args()
    import os

    os.environ["LLM_CONTEXT_TOKENS"] = str(args.context)
    global CONTEXT
    CONTEXT = args.context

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
            rows.append((label, "-", "-", f"not reachable: {warm['error'][:80]}", "", "", "", "", ""))
            continue
        for case in selected:
            for task in ("summary", "categories"):
                print(f"{label} · {case['name']} · {task} …", flush=True)
                client = TargetClient(base_url, model, args.timeout)
                started = time.time()
                try:
                    text = run_task(case, task, client) or ""
                except Exception as exc:  # noqa: BLE001
                    text = ""
                    print(f"  failed: {exc}")
                seconds = time.time() - started
                done = [r for r in client.requests if "error" not in r]
                failed = [r for r in client.requests if "error" in r]
                largest = max((r.get("prompt_tokens") or 0 for r in done), default=0)
                thinking = any(r.get("thinking") for r in done)
                if not text:
                    check = f"no result ({failed[0]['error'][:100] if failed else 'empty'})"
                elif task == "categories":
                    check = check_categories(text)
                else:
                    from runner.statements import summary_counts

                    counts = summary_counts(LAST_STATEMENTS)
                    check = (f"{language_share(text, case['language']):.0%} {case['language']} function words; "
                             f"statements {', '.join(f'{k} {v}' for k, v in sorted(counts.items())) or 'none'}")
                requests = f"{len(client.requests)}" + (f" ({len(failed)} failed)" if failed else "")
                rows.append((label, case["name"], task, check, f"{seconds:.0f} s", requests,
                             f"{largest} / {args.context}", f"{len(text.split())} words", "yes" if thinking else ""))
                body = text or "**No result.** " + "; ".join(r["error"] for r in failed)
                if task == "summary" and text:
                    body += "\n\n" + statement_details(LAST_STATEMENTS)
                sections.append((label, case["name"], task, body))
                write_report(args.out, rows, sections, targets)  # readable while the run goes on

    lines = write_report(args.out, rows, sections, targets)
    print("\n" + "\n".join(lines[4:4 + len(rows) + 2]))
    print(f"\nReport: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
