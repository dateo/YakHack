"""
FastFlowLM's models: which are missing, what their licenses say, and `flm pull` after a yes.

`flm serve` downloads a missing model by itself, so the wizard and scripts/dev-api.sh run
this first and do not start the server while one is missing:

    python3 -m setup_wizard.flm_models gemma3:4b --ctx-len 16384 --asr whisper-v3:turbo
"""

from __future__ import annotations

import subprocess
import sys
from typing import Callable, List, Optional, Sequence

from model_catalog import License, agree
from setup_wizard.detect import run_command
from setup_wizard.llm_choice import flm_installed_models

# FastFlowLM has no license command; these are the original models' licenses
LICENSES = {
    "gemma3": License("Gemma Terms of Use", "https://ai.google.dev/gemma/terms"),
    "qwen3-it": License("apache-2.0", "https://huggingface.co/Qwen/Qwen3-4B"),
    "llama3.1": License("Llama 3.1 Community License", "https://www.llama.com/llama3_1/license/"),
    "whisper-v3": License("mit", "https://huggingface.co/openai/whisper-large-v3-turbo"),
}


def served_models(serve_args: Sequence[str]) -> List[str]:
    """The models in `flm serve`'s arguments: the language model first, then --asr's."""
    args = list(serve_args)
    models = args[:1] if args and not args[0].startswith("-") else []
    if "--asr" in args[:-1]:
        models.append(args[args.index("--asr") + 1])
    return models


def provide(models: Sequence[str], installed: Sequence[str], *, flm: str = "flm", accept_open: bool = False,
            accept: Sequence[str] = (), ask: Optional[Callable[[str], str]] = None,
            say: Callable[[str], None] = print,
            pull: Callable[[List[str]], int] = lambda cmd: subprocess.run(cmd).returncode) -> bool:
    """Download what is missing after its license was accepted; False while any is missing."""
    complete = True
    for model in models:
        if model in installed:
            continue
        terms = LICENSES.get(model.partition(":")[0], License("not known to YakHack", "https://fastflowlm.com/docs/models/"))
        agreed = agree(model, terms, purpose="FastFlowLM on the NPU", accept_open=accept_open,
                       accepted=model in accept, ask=ask, say=say)
        complete = (agreed and pull([flm, "pull", model]) == 0) and complete
    return complete


def main(serve_args: Sequence[str]) -> int:
    ask = input if sys.stdin.isatty() else None
    if provide(served_models(serve_args), flm_installed_models(run_command, "flm"), ask=ask):
        return 0
    print("FastFlowLM is not started: it would download the missing models by itself. Download them with "
          "`flm pull <model>`, or run this in a terminal.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
