#!/usr/bin/env bash
# Run benchmarks/asr_compare.py on the AMD GPU, inside AMD's ROCm 7.2 container
# (the host needs only the amdgpu kernel driver, /dev/kfd and /dev/dri). See #13, #31.
#
#   benchmarks/asr_compare_rocm.sh                       # both engines on the GPU
#   benchmarks/asr_compare_rocm.sh --repeat 5            # extra arguments go to asr_compare.py
#   ROCM_GFX_OVERRIDE= benchmarks/asr_compare_rocm.sh    # without HSA_OVERRIDE_GFX_VERSION
#
# Engines on the GPU:
#   whisper   CTranslate2's ROCm wheel, float16
#   parakeet  ONNX Runtime with AMD's MIGraphX provider (onnxruntime-migraphx for ROCm 7.2)
#
# gfx1152 (Radeon 860M) is not among the targets of these builds, so by default
# the GPU runs as gfx1150 (HSA_OVERRIDE_GFX_VERSION=11.5.0); scripts/rocm_check.py
# showed that this computes correctly for CTranslate2.
#
# Models are downloaded to ~/.cache/yakhack/hf-rocm (the container runs as root,
# so it does not write into your own Hugging Face cache). Reports go to
# benchmarks/results/ as usual.
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE="${ROCM_IMAGE:-rocm/dev-ubuntu-24.04:7.2}"
CT2_VERSION=4.9.0
ORT_WHEEL="onnxruntime_migraphx-1.23.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
ORT_URL="https://repo.radeon.com/rocm/manylinux/rocm-rel-7.2/$ORT_WHEEL"
CACHE="$HOME/.cache/yakhack"
GFX_OVERRIDE="${ROCM_GFX_OVERRIDE-11.5.0}"

mkdir -p "$CACHE/ct2-rocm" "$CACHE/ort-migraphx" "$CACHE/hf-rocm" benchmarks/results
if ! ls "$CACHE"/ct2-rocm/ctranslate2-$CT2_VERSION-cp312-*.whl >/dev/null 2>&1; then
  echo "Downloading CTranslate2 $CT2_VERSION ROCm wheels (about 430 MB, once) …"
  curl -fL -o "$CACHE/ct2-rocm/wheels.zip" \
    "https://github.com/OpenNMT/CTranslate2/releases/download/v$CT2_VERSION/rocm-python-wheels-Linux.zip"
  unzip -o -j "$CACHE/ct2-rocm/wheels.zip" "temp-linux/ctranslate2-$CT2_VERSION-cp312-*" -d "$CACHE/ct2-rocm"
  rm -f "$CACHE/ct2-rocm/wheels.zip"
fi
if [ ! -f "$CACHE/ort-migraphx/$ORT_WHEEL" ]; then
  echo "Downloading ONNX Runtime with MIGraphX for ROCm 7.2 (once) …"
  curl -fL -o "$CACHE/ort-migraphx/$ORT_WHEEL" "$ORT_URL"
fi

render_gid="$(getent group render | cut -d: -f3 || true)"
video_gid="$(getent group video | cut -d: -f3 || true)"

docker run --rm -it \
  --device=/dev/kfd --device=/dev/dri \
  ${video_gid:+--group-add "$video_gid"} ${render_gid:+--group-add "$render_gid"} \
  --security-opt seccomp=unconfined \
  -v "$PWD":/work -w /work \
  -v "$CACHE/ct2-rocm":/ct2:ro -v "$CACHE/ort-migraphx":/ort:ro \
  -v "$CACHE/hf-rocm":/hf -e HF_HOME=/hf \
  -e HSA_OVERRIDE_GFX_VERSION="$GFX_OVERRIDE" \
  "$IMAGE" bash -c '
    set -e
    echo "Installing ROCm libraries and Python packages in the container …"
    apt-get update -qq
    apt-get install -y -qq hipblas hiprand rocrand rocblas hipblaslt migraphx python3-venv >/dev/null
    ldconfig
    python3 -m venv /tmp/v
    /tmp/v/bin/pip install -q faster-whisper==1.2.1 onnx-asr==0.12.0 huggingface_hub av numpy
    # GPU builds replace the CPU ones that came with the packages above
    /tmp/v/bin/pip uninstall -q -y onnxruntime ctranslate2 || true
    /tmp/v/bin/pip install -q --no-deps /ct2/ctranslate2-*-cp312-*.whl /ort/*.whl
    /tmp/v/bin/python -c "import onnxruntime as o; print(\"ONNX Runtime providers:\", o.get_available_providers())"
    echo "HSA_OVERRIDE_GFX_VERSION: ${HSA_OVERRIDE_GFX_VERSION:-(not set)}"
    /tmp/v/bin/python benchmarks/asr_compare.py \
      --whisper-device cuda --whisper-compute float16 \
      --parakeet-providers MIGraphXExecutionProvider,CPUExecutionProvider \
      --out benchmarks/results/$(date +%F-%H%M)-rocm.md "$@"
    chown -R '"$(id -u):$(id -g)"' benchmarks/results
  ' asr-compare-rocm "$@"
