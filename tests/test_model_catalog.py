"""YakHack provides no models: nothing is downloaded without a yes to the license shown."""
import json
import sys
import types
from pathlib import Path

import pytest

import model_catalog as catalog
from runner.models import HardwareConfig

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


@pytest.fixture
def empty_cache(monkeypatch, tmp_path):
    from huggingface_hub import constants

    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path / "hub"))
    return tmp_path


def cached(root: Path, model: str, *files: str) -> None:
    repo = root / "hub" / ("models--" + model.replace("/", "--"))
    (repo / "refs").mkdir(parents=True)
    (repo / "refs" / "main").write_text("abc")
    for name in files:
        path = repo / "snapshots" / "abc" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")


def test_importing_the_settings_switches_hugging_face_to_offline():
    import subprocess

    code = "import config, huggingface_hub.constants as c; print(c.HF_HUB_OFFLINE)"
    root = Path(__file__).resolve().parent.parent
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(root)}
    out = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True)
    assert out.stdout.strip().endswith("True"), out.stderr


def test_a_model_counts_as_there_only_with_its_weights(empty_cache):
    assert not catalog.installed("a/b")
    cached(empty_cache, "a/b", "config.json")  # an interrupted download
    assert not catalog.installed("a/b")
    cached(empty_cache, "a/c", "config.json", "model.bin")
    assert catalog.installed("a/c")
    assert catalog.installed(str(empty_cache))  # a folder the user filled


def test_a_missing_model_names_the_command_and_every_part(empty_cache):
    with pytest.raises(catalog.ModelNotInstalled, match="scripts/models.py download") as error:
        catalog.require("pyannote/speaker-diarization-3.1")
    assert "pyannote/segmentation-3.0" in str(error.value)


def test_transcription_stops_before_the_work_when_a_model_is_missing(monkeypatch):
    import runner.transcription_service as ts

    monkeypatch.setattr(catalog, "installed", lambda model: "german" not in model)
    monkeypatch.setattr(ts, "_load_whisperx", lambda: pytest.fail("work started"))
    with pytest.raises(catalog.ModelNotInstalled, match="xlsr-53-german"):
        ts.transcribe("a.wav", HardwareConfig(device="cpu"), "de", "whisper")


def test_the_word_time_model_is_always_named(monkeypatch):
    """WhisperX's own defaults for German, French, Spanish and Italian are non-commercial."""
    import runner.transcription_service as ts

    calls = []
    fake = types.SimpleNamespace(load_align_model=lambda **kw: calls.append(kw["model_name"]))
    monkeypatch.setattr(catalog, "installed", lambda model: True)
    monkeypatch.setattr(ts, "_load_whisperx", lambda: fake)
    monkeypatch.setattr(ts.hardware_manager, "get_or_load", lambda key, loader: loader())
    for language in ("de", "fr", "es", "it"):
        ts._load_alignment_model(language, "cpu")
    assert calls == [f"jonatasgrosman/wav2vec2-large-xlsr-53-{x}" for x in ("german", "french", "spanish", "italian")]
    monkeypatch.setenv("ALIGN_MODEL_DE", "/models/mine")
    assert catalog.alignment_model("de") == "/models/mine" and catalog.alignment_model("he") == ""


@pytest.mark.parametrize("name, kind", [
    ("apache-2.0", catalog.OPEN), ("MIT", catalog.OPEN), ("cc-by-4.0", catalog.OPEN), ("cc-by-nc-4.0", catalog.NON_COMMERCIAL),
    ("not stated", catalog.UNCLEAR), ("Gemma Terms of Use", catalog.UNCLEAR)])
def test_license_kinds(name, kind):
    assert catalog.License(name, "u").kind == kind


def test_nothing_is_accepted_by_itself():
    said = []
    nc, free = catalog.License("cc-by-nc-4.0", "u"), catalog.License("mit", "u", "the text")
    assert not catalog.agree("m", free, say=said.append)  # nobody to ask
    assert catalog.agree("m", free, accept_open=True, say=said.append)
    assert not catalog.agree("m", nc, accept_open=True, say=said.append)
    assert any("NON-COMMERCIAL" in line for line in said)
    assert not catalog.agree("m", free, ask=lambda q: "", say=said.append)  # Enter is no
    answers = iter(["l", "y"])
    assert catalog.agree("m", free, ask=lambda q: next(answers), say=said.append) and "the text" in said


def test_ollama_license_is_read_from_the_registry_without_the_model():
    asked = []

    def get(url, accept=""):
        asked.append(url)
        if "/manifests/" in url:
            return json.dumps({"layers": [{"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:big"},
                                          {"mediaType": "application/vnd.ollama.image.license", "digest": "sha256:lic"}]}).encode()
        return b"Gemma Terms of Use\n\nLast modified: ..."

    found = catalog.ollama_license("gemma3:4b", get)
    assert (found.name, found.kind) == ("Gemma Terms of Use", catalog.UNCLEAR)
    assert asked == ["https://registry.ollama.ai/v2/library/gemma3/manifests/4b",
                     "https://registry.ollama.ai/v2/library/gemma3/blobs/sha256:lic"]


def test_flm_models_are_pulled_only_after_a_yes():
    from setup_wizard.flm_models import provide, served_models

    models = served_models(["gemma3:4b", "--ctx-len", "16384", "--asr", "whisper-v3:turbo"])
    assert models == ["gemma3:4b", "whisper-v3:turbo"] and served_models(["--asr", "whisper-v3:turbo"]) == models[1:]
    pulled = []
    pull = lambda cmd: pulled.append(cmd) or 0  # noqa: E731
    assert not provide(models, ["gemma3:4b"], say=lambda s: None, pull=pull) and pulled == []
    assert provide(models, ["gemma3:4b"], accept_open=True, say=lambda s: None, pull=pull)
    assert pulled == [["flm", "pull", "whisper-v3:turbo"]]


def test_the_download_tool_takes_only_the_files_yakhack_loads():
    import models

    files = ["config.json", "pytorch_model.bin", "model.safetensors", "flax_model.msgpack", "language_model/lm.binary"]
    assert models.wanted_files("a/b", files) == ["config.json", "model.safetensors"]
    parakeet = ["config.json", "vocab.txt", "encoder-model.onnx", "encoder-model.onnx.data", "encoder-model.int8.onnx"]
    assert models.wanted_files(catalog.PARAKEET, parakeet) == ["config.json", "vocab.txt", "encoder-model.int8.onnx"]


def test_ollama_names_the_configured_models_and_pulls_none(monkeypatch):
    import setup_ollama

    client = types.SimpleNamespace(list=lambda: {"models": [{"model": "mistral:latest"}]},
                                   pull=lambda name: pytest.fail("pulled without a yes"))
    monkeypatch.setattr(setup_ollama, "get_ollama_client", lambda: client)
    monkeypatch.setattr(setup_ollama, "test_ollama_connection", lambda: (True, "ok"))
    monkeypatch.setattr(setup_ollama, "required_models", lambda: [{"name": "mistral"}, {"name": "gemma3:4b"}])
    assert setup_ollama.missing_models() == ["gemma3:4b"] and not setup_ollama.ensure_ollama_ready(1, 0)
