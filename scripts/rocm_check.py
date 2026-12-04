"""
Does the speech model run on this AMD GPU, and does it get the same words?

Runs faster-whisper (CTranslate2) on the GPU and on the CPU for the test
conversations in tests/fixtures/audio and prints, per conversation and device,
the word error rate against the reference and the time taken. Only
CTranslate2 needs the GPU here; torch is not involved. See #31.

Setup (a separate environment; the project venv stays untouched). The ROCm
wheels of CTranslate2 need ROCm 7 on the host (libamdhip64.so.7):

    uv venv --python 3.12 venv-rocm
    uv pip install --python venv-rocm/bin/python faster-whisper==1.2.1 av numpy
    curl -L -o /tmp/ct2-rocm.zip \
        https://github.com/OpenNMT/CTranslate2/releases/download/v4.9.0/rocm-python-wheels-Linux.zip
    unzip -o -j /tmp/ct2-rocm.zip 'temp-linux/ctranslate2-4.9.0-cp312-*' -d /tmp/ct2-rocm
    uv pip install --python venv-rocm/bin/python --reinstall --no-deps /tmp/ct2-rocm/ctranslate2-4.9.0-cp312-*.whl

Without ROCm 7 on the host, run it in AMD's ROCm 7.2 container instead
(only the kernel driver is needed on the host): scripts/rocm_check_docker.sh

Run from the repository root:

    venv-rocm/bin/python scripts/rocm_check.py
    HSA_OVERRIDE_GFX_VERSION=11.5.0 venv-rocm/bin/python scripts/rocm_check.py   # gfx1152 as gfx1150

    --model tiny       quicker first try (default large-v2, as in YakHack)
    --compute float16  GPU compute type (default float16; int8_float16 also worth a try)
    --batch 8          batched inference, as YakHack does through whisperx
    --repeat 5         each clip strung together 5 times (about 3 minutes of audio)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "tests" / "fixtures" / "audio"


def host_info() -> None:
    version_file = Path("/opt/rocm/.info/version")
    print(f"ROCm on the host: {version_file.read_text().strip() if version_file.exists() else 'not found in /opt/rocm'}")
    print(f"HSA_OVERRIDE_GFX_VERSION: {os.getenv('HSA_OVERRIDE_GFX_VERSION') or '(not set)'}")


def gpu_info():
    try:
        import ctranslate2
    except Exception as exc:  # noqa: BLE001
        print(f"ctranslate2 cannot be loaded: {exc}")
        print("  The ROCm wheel needs ROCm 7 libraries (libamdhip64.so.7, libhipblas.so.3, libhiprand.so.1).")
        return None
    print(f"ctranslate2 {ctranslate2.__version__}")
    try:
        count = ctranslate2.get_cuda_device_count()
    except Exception as exc:  # noqa: BLE001
        print(f"  GPU query failed: {exc}")
        return None
    print(f"  GPUs visible to CTranslate2: {count}")
    if count:
        print(f"  compute types on the GPU: {sorted(ctranslate2.get_supported_compute_types('cuda'))}")
    return ctranslate2 if count else None


def _word_error_rate():
    """runner/evaluation.py loaded on its own: importing the runner package needs the whole YakHack stack."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("yakhack_evaluation", ROOT / "runner" / "evaluation.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    spec.loader.exec_module(module)
    return module.word_error_rate


def load_audio(path: Path):
    """16 kHz mono float32 samples, decoded with PyAV (YakHack hands the model samples, not files)."""
    import av
    import numpy as np

    container = av.open(str(path))
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = [f.to_ndarray().reshape(-1) for frame in container.decode(audio=0) for f in resampler.resample(frame)]
    return np.concatenate(chunks).astype(np.float32)


def run(model_name: str, device: str, compute_type: str, batch: int = 0, repeat: int = 1) -> None:
    import numpy as np
    from faster_whisper import BatchedInferencePipeline, WhisperModel

    word_error_rate = _word_error_rate()

    t = time.time()
    try:
        model = WhisperModel(model_name, device=device, compute_type=compute_type)
    except Exception as exc:  # noqa: BLE001
        print(f"  {device}/{compute_type}: the model did not load: {exc}")
        return
    mode = f"batched x{batch}" if batch else "sequential"
    print(f"  {device}/{compute_type} ({mode}): model loaded in {time.time() - t:.1f} s")
    engine = BatchedInferencePipeline(model=model) if batch else model
    for ref_path in sorted(FIXTURES.glob("conversation-*.json")):
        ref = json.loads(ref_path.read_text(encoding="utf-8"))
        audio = np.tile(load_audio(FIXTURES / ref["audio"]), repeat)  # longer audio: start-up costs matter less
        reference = " ".join([" ".join(s["text"] for s in ref["segments"])] * repeat)
        options = {"language": ref["language"], "beam_size": 5}
        if batch:
            options["batch_size"] = batch
        t = time.time()
        try:
            segments, _ = engine.transcribe(audio, **options)
            text = " ".join(s.text for s in segments)
        except Exception as exc:  # noqa: BLE001
            print(f"    {ref['name']}: transcription failed: {exc}")
            continue
        seconds = time.time() - t
        audio_seconds = len(audio) / 16000
        wer = word_error_rate(reference, text)
        print(f"    {ref['name']} ({audio_seconds:.0f} s audio): WER {wer.wer:.1%} in {seconds:.1f} s "
              f"({audio_seconds / seconds:.1f}x real time)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="large-v2")
    parser.add_argument("--compute", default="float16", help="compute type on the GPU")
    parser.add_argument("--skip-cpu", action="store_true", help="only the GPU run")
    parser.add_argument("--batch", type=int, default=0, help="batched inference with this batch size, as YakHack (whisperx) does")
    parser.add_argument("--repeat", type=int, default=1, help="string each clip together this many times (longer audio)")
    args = parser.parse_args()

    host_info()
    on_gpu = gpu_info() is not None
    try:
        import faster_whisper  # noqa: F401  (imports ctranslate2)
    except Exception as exc:  # noqa: BLE001
        print(f"\nfaster-whisper cannot be loaded, so neither run is possible: {exc}")
        return 1
    print(f"\nmodel {args.model}")
    if on_gpu:
        run(args.model, "cuda", args.compute, args.batch, args.repeat)
    if not args.skip_cpu:
        run(args.model, "cpu", "int8", args.batch, args.repeat)
    if not on_gpu:
        print("\nNo GPU run: see the messages above.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
