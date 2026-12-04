#!/usr/bin/env bash
# Run scripts/rocm_check.py inside AMD's ROCm 7.2 container, so the host needs
# no ROCm install (only the amdgpu kernel driver, /dev/kfd and /dev/dri). See #31.
#
#   scripts/rocm_check_docker.sh                 # large-v2, without and with HSA_OVERRIDE_GFX_VERSION=11.5.0
#   scripts/rocm_check_docker.sh --model tiny    # extra arguments go to rocm_check.py
#   ROCM_CHECK_NATIVE=0 scripts/rocm_check_docker.sh --batch 8 --repeat 5   # only the override run
#
# The container runs as root, so your Hugging Face cache (~/.cache/huggingface)
# is mounted read-only and used offline: large-v2 is there after the end-to-end
# test. For other models set ROCM_CHECK_ONLINE=1; they are then downloaded to
# ~/.cache/yakhack/hf-rocm instead. The CTranslate2 ROCm wheel is downloaded
# once to ~/.cache/yakhack/ct2-rocm.
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE="${ROCM_IMAGE:-rocm/dev-ubuntu-24.04:7.2}"
CT2_VERSION=4.9.0
CT2_DIR="$HOME/.cache/yakhack/ct2-rocm"
mkdir -p "$CT2_DIR" "$HOME/.cache/huggingface"
if [ "${ROCM_CHECK_ONLINE:-0}" = "1" ]; then
  mkdir -p "$HOME/.cache/yakhack/hf-rocm"
  HF_MOUNT=(-v "$HOME/.cache/yakhack/hf-rocm":/hf -e HF_HOME=/hf)
else
  HF_MOUNT=(-v "$HOME/.cache/huggingface":/hf:ro -e HF_HOME=/hf -e HF_HUB_OFFLINE=1)
fi
if ! ls "$CT2_DIR"/ctranslate2-$CT2_VERSION-cp312-*.whl >/dev/null 2>&1; then
  echo "Downloading CTranslate2 $CT2_VERSION ROCm wheels (about 430 MB, once) …"
  curl -fL -o "$CT2_DIR/wheels.zip" \
    "https://github.com/OpenNMT/CTranslate2/releases/download/v$CT2_VERSION/rocm-python-wheels-Linux.zip"
  unzip -o -j "$CT2_DIR/wheels.zip" "temp-linux/ctranslate2-$CT2_VERSION-cp312-*" -d "$CT2_DIR"
  rm -f "$CT2_DIR/wheels.zip"
fi

render_gid="$(getent group render | cut -d: -f3 || true)"
video_gid="$(getent group video | cut -d: -f3 || true)"

docker run --rm -it -e ROCM_CHECK_NATIVE="${ROCM_CHECK_NATIVE:-1}" \
  --device=/dev/kfd --device=/dev/dri \
  ${video_gid:+--group-add "$video_gid"} ${render_gid:+--group-add "$render_gid"} \
  --security-opt seccomp=unconfined \
  -v "$PWD":/work:ro -w /work \
  -v "$CT2_DIR":/ct2:ro \
  "${HF_MOUNT[@]}" \
  "$IMAGE" bash -c '
    set -e
    echo "Installing hipblas, hiprand and Python packages in the container …"
    # hiprand needs rocrand at runtime, hipblas needs rocblas and hipblaslt; the packages do not pull them in
    apt-get update -qq && apt-get install -y -qq hipblas hiprand rocrand rocblas hipblaslt python3-venv >/dev/null
    ldconfig
    python3 -m venv /tmp/v
    /tmp/v/bin/pip install -q faster-whisper==1.2.1 av numpy
    /tmp/v/bin/pip install -q --force-reinstall --no-deps /ct2/ctranslate2-'"$CT2_VERSION"'-cp312-*.whl
    missing="$(ldd /tmp/v/lib/python3.12/site-packages/ctranslate2.libs/libctranslate2-*.so* | grep "not found" || true)"
    if [ -n "$missing" ]; then echo "Still missing for CTranslate2:"; echo "$missing"; exit 1; fi
    echo "All libraries for CTranslate2 found."
    if [ "${ROCM_CHECK_NATIVE:-1}" = "1" ]; then
      echo; echo "=== run 1: gfx1152 as it is ==="
      /tmp/v/bin/python scripts/rocm_check.py "$@" || true
    fi
    echo; echo "=== run 2: HSA_OVERRIDE_GFX_VERSION=11.5.0 (as gfx1150) ==="
    HSA_OVERRIDE_GFX_VERSION=11.5.0 /tmp/v/bin/python scripts/rocm_check.py "$@" || true
  ' rocm-check "$@"
