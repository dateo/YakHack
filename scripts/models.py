#!/usr/bin/env python3
"""
The AI models YakHack uses: what is there, and downloads after you accept the license.

    venv/bin/python scripts/models.py                       # what is needed, what is there
    venv/bin/python scripts/models.py download              # everything missing, one question each
    venv/bin/python scripts/models.py download --languages de,fr
    venv/bin/python scripts/models.py download ID [ID …]    # only these

YakHack itself never downloads a model (model_catalog.py). Without a terminal, e.g. in a
container build, agree on the command line:

    --accept-licenses   all licenses that allow commercial use
    --accept ID         this model's license, whatever it says (repeatable)

The language model runs in Ollama or another server and is listed here when that is Ollama.
Settings come from the environment, else docker/setup.env, docker/local.env and .env.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load_settings() -> None:
    for name in ("docker/setup.env", "docker/local.env", ".env"):
        path = ROOT / name
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.split(" #")[0].strip().partition("=")
            if sep and key and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_settings()
os.environ["HF_HUB_OFFLINE"] = "0"  # this tool is the one place that downloads; config.py sets 1 elsewhere

import model_catalog as catalog  # noqa: E402

OLLAMA = "ollama:"


def needed(languages: List[str]) -> Dict[str, str]:
    """Model -> what it is for, for recordings in these languages."""
    from runner.asr_engines import parakeet_languages

    models: Dict[str, str] = {}
    english_engine = parakeet_languages(os.environ)
    for language in languages:
        if language in english_engine:
            models[catalog.parakeet_model()] = "speech recognition"
            models[catalog.SILERO_VAD] = "finds speech for Parakeet"
            continue
        models[catalog.whisper_model()] = "speech recognition"
        align = catalog.alignment_model(language)
        if align:
            models[align] = f"word times, {language}"
            models[catalog.PUNKT] = "sentence splitting"
        else:
            print(f"No word-time model is set for {language} (ALIGN_MODEL_{language.upper()}): "
                  "its transcripts get times per segment only.")
    for part in catalog.with_parts(catalog.diarization_model()):
        models[part] = "speaker separation"
    models[catalog.embedding_model()] = "search"
    for model, purpose in ollama_needed().items():
        models[OLLAMA + model] = purpose
    return models


def ollama_needed() -> Dict[str, str]:
    from setup_ollama import required_models

    return {m["name"]: m["description"] for m in required_models()}


def is_installed(model: str) -> Optional[bool]:
    if not model.startswith(OLLAMA):
        return catalog.installed(model)
    from setup_ollama import installed_names, is_installed as in_ollama

    names = installed_names()
    return None if names is None else in_ollama(model[len(OLLAMA):], names)


def wanted_files(model: str, files: List[str]) -> List[str]:
    """The files YakHack loads: one weight format, no language models, TensorFlow or ONNX copies."""
    if model == catalog.SILERO_VAD:
        return [f for f in files if f in ("config.json", "silero_vad.onnx", "LICENSE.txt")]
    if model == catalog.parakeet_model():
        quantization = (os.getenv("PARAKEET_QUANTIZATION") or "int8").strip().lower()
        int8 = quantization not in ("fp32", "none")
        return [f for f in files if ".onnx" not in f or ((f".{quantization}." in f) if int8 else ".int8." not in f)]
    skip = ["*.msgpack", "*.h5", "*.ot", "language_model/*", "onnx/*", "openvino/*", "log_*", "*.py", "*.sh"]
    if "model.safetensors" in files:
        skip.append("pytorch_model.bin")
    return [f for f in files if not any(fnmatch.fnmatch(f, pattern) for pattern in skip)]


def size_text(size: float) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{max(size / 1e6, 1):.0f} MB"


def download(model: str, purpose: str, args: argparse.Namespace) -> bool:
    consent = {
        "purpose": purpose,
        "accept_open": args.accept_licenses,
        "accepted": model in args.accept or model.removeprefix(OLLAMA) in args.accept,
        "ask": input if sys.stdin.isatty() else None,
    }
    if model.startswith(OLLAMA):
        from setup_ollama import pull_model

        name = model[len(OLLAMA):]
        return catalog.agree(model, catalog.ollama_license(name), **consent) and pull_model(name)
    if model == catalog.PUNKT:
        import nltk

        terms = catalog.License("not stated", "https://github.com/nltk/nltk_data/blob/gh-pages/DATASET-LICENSES.md")
        return catalog.agree(model, terms, **consent) and bool(
            nltk.download(model, download_dir=os.getenv("NLTK_DATA") or None, quiet=True))
    return _download_hugging_face(model, consent)


def _download_hugging_face(model: str, consent: dict) -> bool:
    from huggingface_hub import HfApi, snapshot_download
    from huggingface_hub.errors import GatedRepoError, HfHubHTTPError, RepositoryNotFoundError

    token = (os.getenv("HUGGING_FACE_TOKEN") or "").strip("<> ") or None
    terms = f"https://huggingface.co/{model}"
    try:
        info = HfApi(token=token).model_info(model, files_metadata=True)
        sizes = {s.rfilename: s.size or 0 for s in info.siblings or []}
        files = wanted_files(model, list(sizes))
        card = info.card_data.to_dict() if info.card_data else {}
        if not catalog.agree(model, catalog.hugging_face_license(model, card),
                             size=size_text(sum(sizes[f] for f in files)), **consent):
            return False
        snapshot_download(model, token=token, allow_patterns=files)
        return True
    except GatedRepoError:
        print(f"  Hugging Face asks for more: accept the terms at {terms}, create a Read token at "
              "https://huggingface.co/settings/tokens with the same account, and put it in .env as HUGGING_FACE_TOKEN.")
    except RepositoryNotFoundError:
        print(f"  {model}: no such model, or HUGGING_FACE_TOKEN is wrong, expired or may not read it.")
    except (HfHubHTTPError, OSError) as exc:
        print(f"  {model} could not be downloaded: {exc}")
    return False


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["list", "download"], default="list")
    parser.add_argument("models", nargs="*", metavar="ID", help="only these models")
    parser.add_argument("--languages", default="de,en", help="languages of your recordings (default: de,en)")
    parser.add_argument("--accept-licenses", action="store_true", help="accept licenses that allow commercial use")
    parser.add_argument("--accept", action="append", default=[], metavar="ID", help="accept this model's license")
    args = parser.parse_args(argv)

    known = needed([x.strip().lower() for x in args.languages.split(",") if x.strip()])
    models = {m: known.get(m, "") for m in args.models} or known
    state = {m: is_installed(m) for m in models}
    if args.command == "list":
        for model, purpose in models.items():
            print(f"  {'there' if state[model] else 'unknown' if state[model] is None else 'MISSING':8}{model}   {purpose}")
        if None in state.values():
            print("Ollama does not answer, so its models are unknown.")
        if False in state.values():
            print("\nTo see the licenses and download: python scripts/models.py download")
        return 0 if all(state.values()) else 1

    failed = []
    for model, purpose in models.items():
        if state[model]:
            print(f"{model}: there")
        elif state[model] is None:
            print(f"{model}: Ollama does not answer; start it, then run this again")
            failed.append(model)
        elif not download(model, purpose, args):
            failed.append(model)
    if failed:
        print(f"\nStill missing: {', '.join(failed)}")
        return 1
    print("\nAll models are there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
