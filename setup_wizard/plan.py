"""
From what the machine has to how YakHack should run: a plan with a reason per choice.

Pure logic, no side effects: detect.Hardware and the user's choices in, a Plan
out. apply.py carries it out.

Choices, per #13 and #31 measurements (benchmarks/results/README.md):
- Speech, German and other non-English: Whisper on an NVIDIA GPU (8 GB+), else
  on the AMD NPU through FastFlowLM, else Whisper on the CPU. English: Parakeet
  on the CPU, which beats the alternatives here.
- Integrated AMD GPUs are not used (measured: no gain, needs an unsupported override).
- Language model: on the NPU (FastFlowLM, same server as speech) when the NPU
  is ready and there is no NVIDIA GPU; otherwise Ollama, on the NVIDIA GPU if
  there is one, with the model llmfit picks for this machine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from setup_wizard.detect import Hardware
from setup_wizard.llm_choice import FALLBACK_OLLAMA, LlmOption, context_for

FLM_PORT = 52625
MIN_NVIDIA_VRAM_GB = 8.0
# The support check's judge (#51). With 106 planted statements Gemma 3 4B caught 76 % of the false ones, Gemma 3 12B
# 98 %; 4B kept all 55 true ones, 12B 54 (benchmarks/results/README.md). 12B needs about 9 GB while it judges (Ollama
# unloads it when idle) and took about 10 s per statement on the CPU.
SMALL_JUDGE = "gemma3:4b"
LARGE_JUDGE = "gemma3:12b"  # runner/statements.py has the same two for its start-up hint
LARGE_JUDGE_RAM_GB = 24.0
LARGE_JUDGE_VRAM_GB = 12.0
LARGE_JUDGE_CONTEXT_WORDS = 20  # more context helped 12B (split sentences in Parakeet's short segments), not 4B


@dataclass
class Fix:
    what: str
    why: str
    commands: List[str]
    blocking: bool = False   # YakHack cannot run in the chosen mode without it


@dataclass
class Plan:
    mode: str                                # "host" or "docker"
    image: str = "cpu"                       # Docker API image: "cpu" or "gpu"
    speech: List[str] = field(default_factory=list)     # one line per language group, with the reason
    npu_speech: bool = False
    llm: Optional[LlmOption] = None
    llm_on_gpu: bool = False
    judge: str = SMALL_JUDGE                 # SUPPORT_CHECK_MODEL
    judge_on_ollama: bool = False            # the judge runs on Ollama
    judge_on_gpu: bool = False
    judge_why: str = ""
    flm_host: str = "127.0.0.1"
    context: int = 8192                      # language model context, tokens
    env: Dict[str, str] = field(default_factory=dict)   # docker/setup.env
    compose_override: str = ""                           # docker/setup.compose.yml (Docker mode)
    flm_command: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    fixes: List[Fix] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return any(f.blocking for f in self.fixes)


def recommend_mode(hw: Hardware) -> str:
    """Host when a complete venv exists (the developer setup); otherwise Docker, which needs no Python setup."""
    if hw.tools.venv_complete:
        return "host"
    return "docker" if hw.tools.docker else "host"


def speech_plan(hw: Hardware, plan: Plan) -> None:
    if hw.nvidia_vram_gb >= MIN_NVIDIA_VRAM_GB:
        gpu = max(hw.nvidia, key=lambda g: g.vram_gb)
        plan.speech.append(f"German and other languages: Whisper large-v2 on the NVIDIA GPU ({gpu.name}, {gpu.vram_gb:g} GB)")
        if plan.mode == "docker":
            plan.image = "gpu"
    elif hw.npu.ready:
        plan.npu_speech = True
        plan.speech.append("German and other languages: Whisper large-v3-turbo on the AMD NPU (FastFlowLM): "
                           "16.4 % WER at about 10x real time, against 15.1 % at 2-4x on the CPU")
    else:
        plan.speech.append("German and other languages: Whisper large-v2 on the CPU (2-4x real time)")
        if hw.npu.device:
            plan.notes.append("The AMD NPU is there but not ready for FastFlowLM; see the fixes to use it.")
    plan.speech.append("English: Parakeet v3 on the CPU (11-14x real time, more accurate than Whisper on conversations)")
    for gpu in hw.amd_gpus:
        if gpu.integrated:
            plan.notes.append(f"AMD GPU {gpu.target} ({gpu.name or 'integrated'}) is not used: on integrated GPUs "
                              "speech recognition gains at most ~20 % and needs an unsupported override (#31).")


def llm_plan(hw: Hardware, plan: Plan, ollama: List[LlmOption], flm: List[LlmOption],
             choice: Optional[LlmOption]) -> None:
    if choice is not None:
        plan.llm = choice
    elif hw.npu.ready and not hw.nvidia:
        plan.llm = flm[0] if flm else None
    elif ollama:
        plan.llm = ollama[0]
    else:
        plan.llm = LlmOption(provider="ollama", model=FALLBACK_OLLAMA, why="YakHack's default model")
    plan.llm_on_gpu = plan.llm is not None and plan.llm.provider == "ollama" and bool(hw.nvidia)
    if plan.llm and plan.llm.provider == "ollama" and hw.discrete_amd and not hw.nvidia:
        plan.notes.append("A dedicated AMD GPU is there: Ollama's ROCm image could run the language model on it "
                          "(docker image ollama/ollama:rocm); the wizard keeps Ollama on the CPU.")


def judge_plan(hw: Hardware, plan: Plan) -> None:
    """The model that checks summary and chat statements against their passages (#51)."""
    if plan.llm is None:
        return
    if hw.nvidia_vram_gb >= LARGE_JUDGE_VRAM_GB or hw.cpu.ram_gb >= LARGE_JUDGE_RAM_GB:
        plan.judge, plan.judge_on_ollama = LARGE_JUDGE, True
        plan.judge_on_gpu = hw.nvidia_vram_gb >= LARGE_JUDGE_VRAM_GB
        where = "the NVIDIA GPU" if hw.nvidia_vram_gb >= LARGE_JUDGE_VRAM_GB else f"the CPU ({hw.cpu.ram_gb:g} GB RAM)"
        plan.judge_why = (f"Gemma 3 12B with Ollama on {where}: caught 98 % of planted false statements against 76 % "
                          f"for 4B; about 10 s per statement on a CPU")
    else:
        plan.judge, plan.judge_on_ollama = SMALL_JUDGE, plan.llm.provider == "ollama"
        plan.judge_why = (f"Gemma 3 4B {'on the NPU' if plan.llm.provider == 'flm' else 'with Ollama'}: "
                          f"{LARGE_JUDGE} catches more false statements but needs {LARGE_JUDGE_RAM_GB:g} GB RAM")


def fixes(hw: Hardware, plan: Plan) -> None:
    t, n = hw.tools, hw.npu
    if not t.ffmpeg and plan.mode == "host":
        plan.fixes.append(Fix("ffmpeg", "YakHack converts and reads audio with the ffmpeg program.",
                              ["sudo apt install ffmpeg"], blocking=True))
    if not t.docker or not t.compose:
        plan.fixes.append(Fix("Docker with Compose", "OpenSearch, SeaweedFS and Keycloak run as containers in both modes.",
                              ["https://docs.docker.com/engine/install/"], blocking=True))
    elif not t.docker_running:
        plan.fixes.append(Fix("Docker daemon", "Docker is installed but not running, or you lack access to it.",
                              ["sudo systemctl start docker", "sudo usermod -aG docker $USER   # then log in again"],
                              blocking=True))
    if plan.mode == "host" and not t.venv_complete:
        python = "--python 3.12"
        plan.fixes.append(Fix(
            "Python environment (venv)", "The API runs on the host from venv/ with the packages in requirements.txt.",
            [f"uv venv {python} venv", "uv pip install --python venv/bin/python -r requirements.txt"] if t.uv else
            ["python3.12 -m venv venv", "venv/bin/pip install -r requirements.txt"],
            blocking=True))
    if 52625 in t.busy_ports and flm_needed(plan):
        plan.fixes.append(Fix("Port 52625", "Something already listens there, probably an earlier `flm serve`; "
                              "the wizard starts its own FastFlowLM with the right models.",
                              ["pkill -f 'flm serve'   # or stop it in its terminal"], blocking=True))
    if 8000 in t.busy_ports and not (plan.mode == "docker" and "yakhack-api" in t.containers):
        ours = "yakhack-api" in t.containers
        plan.fixes.append(Fix("Port 8000", "The API listens there and something else already does"
                              + (" (the yakhack-api container)." if ours else " (an API started earlier?)."),
                              ["docker stop yakhack-api"] if ours else ["ss -ltnp 'sport = :8000'   then: kill <pid>"],
                              blocking=True))
    if not t.hf_token:
        plan.fixes.append(Fix(
            "Hugging Face token", "Speaker separation uses pyannote's gated model; without a token every episode "
            "is one speaker.", ["Accept https://huggingface.co/pyannote/speaker-diarization-community-1",
                                "Create a Read token at https://huggingface.co/settings/tokens",
                                "Add HUGGING_FACE_TOKEN=<token> to .env (only scripts/models.py uses it, to download)"]))
    if plan.image == "gpu" and not t.nvidia_container:
        plan.fixes.append(Fix("NVIDIA Container Toolkit", "Containers need it to use the NVIDIA GPU.",
                              ["https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html"],
                              blocking=True))
    if n.device and not n.ready:
        steps = []
        if not n.driver:
            steps.append("Linux 7.0+ has the amdxdna driver built in; on older kernels: sudo apt install amdxdna-dkms")
        if not n.firmware_ok:
            steps.append(f"NPU firmware is {n.firmware or 'unknown'}, needs 1.1.0.0+: sudo apt install --only-upgrade linux-firmware")
        if not n.memlock_unlimited:
            steps.append("echo -e '* soft memlock unlimited\\n* hard memlock unlimited' | sudo tee -a /etc/security/limits.conf   # then log in again")
        if not n.flm:
            steps += ["sudo add-apt-repository ppa:lemonade-team/stable && sudo apt install libxrt-npu2",
                      "Download the FastFlowLM .deb from https://github.com/ROCm/FastFlowLM/releases, then: sudo apt install ./<file>.deb"]
        elif not n.flm_validates:
            steps.append("flm validate   # shows what is missing")
        plan.fixes.append(Fix("AMD NPU for FastFlowLM", "German transcription 3-5x faster with the CPU left free.", steps,
                              blocking=flm_needed(plan)))


def flm_needed(plan: Plan) -> bool:
    return plan.npu_speech or (plan.llm is not None and plan.llm.provider == "flm")


def runtime(hw: Hardware, plan: Plan) -> None:
    """Settings for the API and how to start FastFlowLM."""
    host = "127.0.0.1"
    if plan.mode == "docker" and flm_needed(plan):
        # FastFlowLM has no authentication: bind it to the Docker bridge, which containers reach but the network doesn't
        host = hw.tools.docker0_ip or "127.0.0.1"
        if not hw.tools.docker0_ip:
            plan.fixes.append(Fix("Docker bridge address", "The API container reaches FastFlowLM on the host through docker0.",
                                  ["ip -4 addr show docker0   # docker0 should have an address once Docker runs"], blocking=True))
    plan.flm_host = host
    flm_url_from_api = f"http://{'host.docker.internal' if plan.mode == 'docker' else '127.0.0.1'}:{FLM_PORT}/v1"
    env: Dict[str, str] = {}
    if plan.npu_speech:
        env["FLM_URL"] = flm_url_from_api
    if plan.llm and plan.llm.provider == "flm":
        env["LLM_BASE_URL"] = flm_url_from_api
        env["LLM_MODEL"] = plan.llm.model
    elif plan.llm:
        ollama = "http://ollama:11434" if plan.mode == "docker" else "http://localhost:11434"
        env["OLLAMA_ENDPOINT"] = ollama
        env["LLM_BASE_URL"] = f"{ollama}/v1"
        env["LLM_MODEL"] = plan.llm.model
    if plan.llm:
        env["LLM_CONTEXT_TOKENS"] = str(plan.context)
        env["SUPPORT_CHECK_MODEL"] = plan.judge
        if plan.judge == LARGE_JUDGE:
            env["SUPPORT_CONTEXT_WORDS"] = str(LARGE_JUDGE_CONTEXT_WORDS)
        if plan.judge_on_ollama and plan.llm.provider != "ollama":
            # summaries on the NPU, the judge on Ollama
            env["SUPPORT_CHECK_URL"] = f"{'http://ollama:11434' if plan.mode == 'docker' else 'http://localhost:11434'}/v1"
    plan.env = env
    if flm_needed(plan):
        cmd = ["flm", "serve"]
        if plan.llm and plan.llm.provider == "flm":
            cmd += [plan.llm.model, "--ctx-len", str(plan.context)]
        if plan.npu_speech:
            cmd += ["--asr", "whisper-v3:turbo"]
        plan.flm_command = cmd + ["--host", host, "--port", str(FLM_PORT)]
        # scripts/dev-api.sh starts FastFlowLM with these when it is not running (#31)
        plan.env["FLM_SERVE_ARGS"] = " ".join(plan.flm_command[2:])
    if plan.mode == "docker" or uses_ollama(plan):
        plan.compose_override = compose_override(plan)


def compose_override(plan: Plan) -> str:
    """docker/setup.compose.yml: the API's settings, the GPU image, and the way to FastFlowLM on the host."""
    lines = ["# Written by scripts/setup.py; run it again to change. Used with docker-compose.local.yml.",
             "services:"]
    if plan.mode == "docker":
        lines += _api_service(plan)
    if uses_ollama(plan):
        lines += ["  ollama:", "    environment:", f"      OLLAMA_CONTEXT_LENGTH: \"{plan.context}\""]
        if plan.llm_on_gpu or plan.judge_on_gpu:
            lines += _nvidia_devices("    ")
    return "\n".join(lines) + "\n"


def uses_ollama(plan: Plan) -> bool:
    return plan.llm is not None and (plan.llm.provider == "ollama" or plan.judge_on_ollama)


def ollama_models(plan: Plan) -> List[str]:
    """What the wizard downloads into Ollama: the summary model if it runs there, and the judge if it does."""
    models = [plan.llm.model] if plan.llm and plan.llm.provider == "ollama" else []
    return list(dict.fromkeys(models + ([plan.judge] if plan.judge_on_ollama else [])))


def _api_service(plan: Plan) -> List[str]:
    lines = ["  api:"]
    if plan.image == "gpu":
        lines += ["    build:", "      context: ..", "      dockerfile: docker/Dockerfile.gpu", "    image: yakhack-api:gpu",
                  *_nvidia_devices("    ")]
    if plan.env:
        lines.append("    environment:")
        lines += [f"      {key}: \"{value}\"" for key, value in sorted(plan.env.items())]
    if flm_needed(plan):
        lines += ["    extra_hosts:", "      - \"host.docker.internal:host-gateway\""]
    return lines


def _nvidia_devices(indent: str) -> List[str]:
    return [f"{indent}deploy:", f"{indent}  resources:", f"{indent}    reservations:", f"{indent}      devices:",
            f"{indent}        - driver: nvidia", f"{indent}          count: all", f"{indent}          capabilities: [gpu]"]


def make_plan(hw: Hardware, mode: Optional[str] = None, ollama: Optional[List[LlmOption]] = None,
              flm: Optional[List[LlmOption]] = None, llm_choice: Optional[LlmOption] = None) -> Plan:
    plan = Plan(mode=mode or recommend_mode(hw), context=context_for(hw.cpu.ram_gb))
    speech_plan(hw, plan)
    llm_plan(hw, plan, ollama or [], flm or [], llm_choice)
    judge_plan(hw, plan)
    fixes(hw, plan)
    runtime(hw, plan)
    return plan
