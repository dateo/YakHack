"""
Which AI models YakHack uses, whether they are there, and what their licenses say.

YakHack ships no models and never downloads one by itself: whoever runs it provides
them. scripts/models.py shows each model's license and downloads it after a yes; the
setup wizard does the same for Ollama and FastFlowLM. At run time a missing model is
an error that names the command (ModelNotInstalled), and config.py switches the
Hugging Face libraries to offline, so no library fetches one behind our back.

Every setting takes a Hugging Face id or a folder with the model's files:

    WHISPER_MODEL        speech recognition (CTranslate2 format)
    PARAKEET_MODEL       speech recognition (onnx-asr format)
    ALIGN_MODEL_<LANG>   word times for one language, e.g. ALIGN_MODEL_DE (wav2vec2 CTC)
    DIARIZATION_MODEL    speaker separation (pyannote pipeline)
    EMBEDDING_MODEL      search; changing it means indexing every recording again

Standard library only: the setup wizard runs without YakHack's packages.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional

WHISPER = "Systran/faster-whisper-large-v2"
PARAKEET = "istupakov/parakeet-tdt-0.6b-v3-onnx"
DIARIZATION = "pyannote/speaker-diarization-community-1"
EMBEDDING = "sentence-transformers/all-MiniLM-L6-v2"
SILERO_VAD = "istupakov/silero-vad-onnx"  # finds speech for Parakeet
PUNKT = "punkt_tab"  # NLTK's sentence splitter, used by whisperx.align

# WhisperX's own defaults for de, fr, es and it (VoxPopuli) are CC BY-NC: not for commercial
# use. These are open for it. Languages whose WhisperX default states no license (he, hi, hr,
# gl) or its own terms (da) are left out: set ALIGN_MODEL_<LANG> to use a model for them.
_XLSR = "jonatasgrosman/wav2vec2-large-xlsr-53-"
ALIGNMENT: Dict[str, str] = {
    "de": _XLSR + "german", "fr": _XLSR + "french", "es": _XLSR + "spanish", "it": _XLSR + "italian",
    "nl": _XLSR + "dutch", "pt": _XLSR + "portuguese", "pl": _XLSR + "polish", "ru": _XLSR + "russian",
    "ja": _XLSR + "japanese", "zh": _XLSR + "chinese-zh-cn", "ar": _XLSR + "arabic", "hu": _XLSR + "hungarian",
    "fi": _XLSR + "finnish", "fa": _XLSR + "persian", "el": _XLSR + "greek",
    "en": "facebook/wav2vec2-base-960h",
    "uk": "Yehor/wav2vec2-xls-r-300m-uk-with-small-lm", "cs": "comodoro/wav2vec2-xls-r-300m-cs-250",
    "tr": "mpoyraz/wav2vec2-xls-r-300m-cv7-turkish", "sv": "KBLab/wav2vec2-large-voxrex-swedish",
    "no": "NbAiLab/nb-wav2vec2-1b-bokmaal-v2", "ca": "softcatala/wav2vec2-large-xlsr-catala",
    "ro": "gigant/romanian-wav2vec2", "sk": "comodoro/wav2vec2-xls-r-300m-sk-cv8",
    "sl": "anton-l/wav2vec2-large-xlsr-53-slovenian", "ko": "kresnik/wav2vec2-large-xlsr-korean",
}

# pyannote pipelines that load further models
_PARTS = {"pyannote/speaker-diarization-3.1": ["pyannote/segmentation-3.0", "pyannote/wespeaker-voxceleb-resnet34-LM"]}

_WEIGHTS = (".bin", ".safetensors", ".onnx", ".pt", ".ckpt")


class ModelNotInstalled(RuntimeError):
    """A model YakHack needs is not on this machine."""


def _setting(name: str, default: str, env: Optional[Mapping[str, str]] = None) -> str:
    return ((os.environ if env is None else env).get(name) or "").strip() or default


def whisper_model(env: Optional[Mapping[str, str]] = None) -> str:
    return _setting("WHISPER_MODEL", WHISPER, env)


def parakeet_model(env: Optional[Mapping[str, str]] = None) -> str:
    return _setting("PARAKEET_MODEL", PARAKEET, env)


def diarization_model(env: Optional[Mapping[str, str]] = None) -> str:
    return _setting("DIARIZATION_MODEL", DIARIZATION, env)


def embedding_model(env: Optional[Mapping[str, str]] = None) -> str:
    return _setting("EMBEDDING_MODEL", EMBEDDING, env)


def alignment_model(language: str, env: Optional[Mapping[str, str]] = None) -> str:
    """The model that gives a language's words their times; "" when none is set."""
    return _setting(f"ALIGN_MODEL_{language.upper()}", ALIGNMENT.get(language.lower(), ""), env)


# -- what is there --------------------------------------------------------------------------


def installed(model: str) -> bool:
    """Is the model on this machine: a folder, or complete in the Hugging Face (or NLTK) cache?"""
    if model == PUNKT:
        import nltk

        try:
            nltk.data.find(f"tokenizers/{PUNKT}/")
            return True
        except LookupError:
            return False
    if os.path.isdir(model):
        return True
    from huggingface_hub import snapshot_download

    try:
        folder = Path(snapshot_download(model, local_files_only=True))
    except (OSError, ValueError):  # not in the cache, or not a valid id
        return False
    # an interrupted download has the small files first; a pyannote pipeline may be a config only
    return (folder / "config.yaml").is_file() or any(p.suffix in _WEIGHTS for p in folder.rglob("*"))


def with_parts(model: str) -> List[str]:
    return [model, *_PARTS.get(model, [])]


def require(*models: str) -> None:
    """Raise ModelNotInstalled naming every model that is missing and how to get it."""
    missing = [m for model in models for m in with_parts(model) if not installed(m)]
    if missing:
        raise ModelNotInstalled(
            f"Not on this machine: {', '.join(missing)}. YakHack downloads no models by itself. To see the license "
            f"and download: python scripts/models.py download {' '.join(missing)}"
        )


# -- licenses -------------------------------------------------------------------------------

OPEN, NON_COMMERCIAL, UNCLEAR = "open", "non-commercial", "unclear"

_OPEN_LICENSES = {
    "apache-2.0": "commercial use allowed; pass on the license and notices",
    "mit": "commercial use allowed; pass on the copyright notice",
    "bsd-2-clause": "commercial use allowed; pass on the copyright notice",
    "bsd-3-clause": "commercial use allowed; pass on the copyright notice",
    "cc0-1.0": "commercial use allowed, no conditions",
    "cc-by-4.0": "commercial use allowed; you must credit the authors",
}


@dataclass
class License:
    name: str
    url: str
    text: str = ""

    @property
    def kind(self) -> str:
        name = self.name.lower()
        if name in _OPEN_LICENSES:
            return OPEN
        return NON_COMMERCIAL if "-nc" in name or "non-commercial" in name or "noncommercial" in name else UNCLEAR

    @property
    def meaning(self) -> str:
        if self.kind == NON_COMMERCIAL:
            return "NON-COMMERCIAL USE ONLY: not for a commercial product or paid service"
        return _OPEN_LICENSES.get(self.name.lower(), "read the terms before you use it")


def _get(url: str, accept: str = "*/*") -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": accept}), timeout=30) as response:
        return response.read()


def hugging_face_license(model: str, card: Mapping[str, object]) -> License:
    """The license a Hugging Face model card states (card: the card's metadata)."""
    name = card.get("license") or ""
    if isinstance(name, list):
        name = ", ".join(str(n) for n in name)
    if name == "other":
        name = card.get("license_name") or "other"
    link = str(card.get("license_link") or "")
    url = link if link.startswith("http") else f"https://huggingface.co/{model}"
    return License(str(name) or "not stated", url)


def ollama_license(model: str, get: Callable[..., bytes] = _get) -> License:
    """The license text Ollama's registry ships with a model, read without downloading the model."""
    name, _, tag = model.partition(":")
    page = f"https://ollama.com/library/{name}" if "/" not in name else f"https://ollama.com/{name}"
    repo = name if "/" in name else f"library/{name}"
    base = f"https://registry.ollama.ai/v2/{repo}"
    try:
        manifest = json.loads(get(f"{base}/manifests/{tag or 'latest'}",
                                  "application/vnd.docker.distribution.manifest.v2+json"))
        texts = [get(f"{base}/blobs/{layer['digest']}").decode("utf-8", "replace").strip()
                 for layer in manifest.get("layers", []) if str(layer.get("mediaType", "")).endswith(".license")]
    except (urllib.error.URLError, OSError, ValueError, KeyError):
        return License("could not be read", page)
    text = "\n\n".join(texts)
    return License(_license_title(text), page, text)


def _license_title(text: str) -> str:
    head = " ".join(text[:400].split()).lower()
    if not head:
        return "not stated"
    if "apache license" in head and "version 2.0" in head:
        return "apache-2.0"
    if head.startswith("mit license") or "permission is hereby granted, free of charge" in head:
        return "mit"
    if "noncommercial" in head or "non-commercial" in head or "research license" in head:
        return "non-commercial"
    return next(line.strip() for line in text.splitlines() if line.strip())[:80]


def agree(model: str, license: License, *, purpose: str = "", size: str = "", accept_open: bool = False,
          accepted: bool = False, ask: Optional[Callable[[str], str]] = None,
          say: Callable[[str], None] = print) -> bool:
    """
    Show a model's license and return whether it may be downloaded. accept_open agrees to
    licenses that allow commercial use, accepted to this one whatever it says; otherwise
    `ask` puts the question, and without it (no terminal) the answer is no.
    """
    say(f"\n{model}" + (f"   ({', '.join(x for x in (purpose, size) if x)})" if purpose or size else ""))
    say(f"  License: {license.name}: {license.meaning}")
    say(f"  Read it: {license.url}")
    if accepted or (accept_open and license.kind == OPEN):
        say("  Accepted on the command line.")
        return True
    if ask is None:
        say(f"  Not downloaded: nobody accepted this license (--accept {model})")
        return False
    while True:
        answer = ask("  Accept and download? [y/N" + ("/l = show the license]: " if license.text else "]: ")).strip().lower()
        if answer == "l" and license.text:
            say(license.text)
            continue
        return answer in ("y", "yes", "j", "ja")
