"""
The language model for summaries, topics and chat answers: which one, on what.

Ollama models come from llmfit (https://github.com/AlexsJones/llmfit, MIT),
which scores open models against this machine's CPU, RAM and GPU and names the
Ollama tag. llmfit does not know the AMD NPU, so FastFlowLM's NPU models are a
short list of our own. Reasoning models are left out by default: their thinking
costs time on every summary (YakHack strips <think> blocks, but still waits for
them).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from setup_wizard.detect import Run, Runner

LLMFIT_VERSION = "1.1.20"  # released 2026-11-03; YakHack pins tools at least two weeks old
FALLBACK_OLLAMA = "mistral"  # YakHack's default (docker/local.env)
CONTEXT = 8192  # tokens; chat answers send several passages
LARGE_CONTEXT = 16384  # an hour-long episode (10-15k tokens) fits one request (benchmarks/results/README.md)
LARGE_CONTEXT_RAM_GB = 24


def context_for(ram_gb: float) -> int:
    """The language model's context: larger where the memory allows; longer transcripts are summarized in sections."""
    return LARGE_CONTEXT if ram_gb >= LARGE_CONTEXT_RAM_GB else CONTEXT

# FastFlowLM NPU models without a thinking phase, multilingual (summaries are often German).
# Not yet measured for YakHack's prompts; the first is the default.
FLM_MODELS = [
    ("gemma3:4b", "Gemma 3 4B: multilingual (140 languages), fast"),
    ("qwen3-it:4b", "Qwen3 4B Instruct: multilingual, no thinking phase"),
    ("llama3.1:8b", "Llama 3.1 8B: larger, mainly English"),
]
REASONING = re.compile(r"(^|[-_:/ ])(r1|qwq|thinking|reason)", re.IGNORECASE)


@dataclass
class LlmOption:
    provider: str        # "ollama" or "flm"
    model: str           # Ollama tag or FastFlowLM model
    why: str
    score: Optional[float] = None
    tps: Optional[float] = None
    size_gb: Optional[float] = None


def llmfit_command(llmfit: str, uv: str) -> List[str]:
    if llmfit:
        return [llmfit]
    if uv:
        uvx = uv[:-2] + "uvx" if uv.endswith("/uv") else "uvx"
        return [uvx, f"llmfit@{LLMFIT_VERSION}"]
    return []


def ollama_options(run: Runner, llmfit: str, uv: str, limit: int = 5, context: int = CONTEXT) -> tuple:
    """(options, note): Ollama models that fit, best first, from llmfit."""
    base = llmfit_command(llmfit, uv)
    if not base:
        return [], "llmfit is not installed (and no uv to run it); using YakHack's default model"
    result = run([*base, "--max-context", str(context), "recommend", "--json", "--use-case", "general",
                  "--min-fit", "good", "--limit", "25"], 180)
    if result.code != 0:
        return [], f"llmfit did not run (exit {result.code}); using YakHack's default model"
    options = parse_llmfit(result.out, limit)
    if not options:
        return [], "llmfit found no Ollama model that fits well; using YakHack's default model"
    return options, f"llmfit found {len(options)} Ollama model(s) that fit this machine"


def parse_llmfit(output: str, limit: int = 5) -> List[LlmOption]:
    # stdout's JSON document may be followed by warnings on stderr: read the first document only
    start = output.find("{")
    try:
        data, _ = json.JSONDecoder().raw_decode(output[start:]) if start >= 0 else ({}, 0)
    except ValueError:
        return []
    options = []
    for model in data.get("models") or []:
        tag = model.get("ollama_name")
        if not tag or REASONING.search(tag) or REASONING.search(str(model.get("name", ""))):
            continue
        if model.get("category") == "reasoning" or model.get("runnable") is False:
            continue
        options.append(LlmOption(
            provider="ollama", model=tag, score=model.get("score"), tps=model.get("estimated_tps") or None,
            size_gb=model.get("disk_size_gb"),
            why=f"{model.get('fit_level', '?')} fit, score {model.get('score', '?')}"
                + (f", about {model['estimated_tps']:.0f} tokens/s" if model.get("estimated_tps") else ""),
        ))
        if len(options) >= limit:
            break
    return options


def flm_options(installed: Sequence[str] = ()) -> List[LlmOption]:
    return [LlmOption(provider="flm", model=m, why=why + (" (already downloaded)" if m in installed else ""))
            for m, why in FLM_MODELS]


def flm_installed_models(run: Runner, flm: str) -> List[str]:
    if not flm:
        return []
    result: Run = run([flm, "list", "--filter", "installed", "--json"], 30)
    if result.code != 0:
        return []
    starts = [i for i in (result.out.find("["), result.out.find("{")) if i >= 0]
    try:
        data = json.loads(result.out[min(starts):]) if starts else []
    except ValueError:
        return []
    items = data if isinstance(data, list) else data.get("models") or data.get("data") or []
    names = []
    for item in items:
        name = item if isinstance(item, str) else (item.get("name") or item.get("id") or item.get("model"))
        if name:
            names.append(str(name))
    return names
