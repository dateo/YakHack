"""
What this machine has: CPU, memory, GPUs, the AMD NPU, and the tools YakHack needs.

Every probe only reads (files under /proc and /sys, `--version`-style commands,
`flm validate`), never changes anything, and tolerates missing tools. Commands go
through a runner so tests can replay recorded output.
"""

from __future__ import annotations

import glob
import os
import re
import resource
import shutil
import socket
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent

# Integrated AMD GPUs (APUs): measured in #31, not worth it for speech recognition.
INTEGRATED_AMD_TARGETS = {"gfx1035", "gfx1036", "gfx1103", "gfx1150", "gfx1151", "gfx1152", "gfx90c", "gfx902"}


@dataclass
class Run:
    code: int
    out: str


Runner = Callable[[Sequence[str], float], Run]


def run_command(cmd: Sequence[str], timeout: float = 20.0) -> Run:
    if not shutil.which(cmd[0]) and not os.path.exists(cmd[0]):
        return Run(127, "")
    try:
        done = subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout)
        return Run(done.returncode, (done.stdout or "") + (done.stderr or ""))
    except (OSError, subprocess.TimeoutExpired):
        return Run(124, "")


@dataclass
class Cpu:
    model: str = ""
    cores: int = 0
    avx512: bool = False
    ram_gb: float = 0.0


@dataclass
class NvidiaGpu:
    name: str
    vram_gb: float
    driver: str


@dataclass
class AmdGpu:
    target: str
    name: str = ""

    @property
    def integrated(self) -> bool:
        return self.target in INTEGRATED_AMD_TARGETS


@dataclass
class Npu:
    device: bool = False
    driver: bool = False
    firmware: str = ""
    memlock_unlimited: bool = False
    flm: str = ""            # path of the flm program
    flm_validates: bool = False

    @property
    def firmware_ok(self) -> bool:
        parts = [int(p) for p in re.findall(r"\d+", self.firmware)[:4]]
        return bool(parts) and parts >= [1, 1, 0, 0]

    @property
    def ready(self) -> bool:
        return self.device and self.driver and self.firmware_ok and self.memlock_unlimited and bool(self.flm) and self.flm_validates


@dataclass
class Tools:
    python: str = ""          # a Python 3.12 for the venv
    uv: str = ""
    venv: bool = False        # venv/bin/python exists
    venv_complete: bool = False  # and imports the transcription stack
    ffmpeg: str = ""
    docker: str = ""
    compose: bool = False
    docker_running: bool = False
    nvidia_container: bool = False
    node: str = ""
    containers: List[str] = field(default_factory=list)  # names of running containers
    web_installed: bool = False
    llmfit: str = ""
    docker0_ip: str = ""
    hf_token: bool = False
    busy_ports: List[int] = field(default_factory=list)


@dataclass
class Hardware:
    cpu: Cpu
    nvidia: List[NvidiaGpu]
    amd_gpus: List[AmdGpu]
    npu: Npu
    tools: Tools

    @property
    def nvidia_vram_gb(self) -> float:
        return max((g.vram_gb for g in self.nvidia), default=0.0)

    @property
    def discrete_amd(self) -> List[AmdGpu]:
        return [g for g in self.amd_gpus if not g.integrated]

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["npu"]["ready"] = self.npu.ready
        return data


# --- probes ------------------------------------------------------------------


def read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def detect_cpu(proc: str = "/proc") -> Cpu:
    info = read(f"{proc}/cpuinfo")
    model = next((line.split(":", 1)[1].strip() for line in info.splitlines() if line.startswith("model name")), "")
    flags = next((line.split(":", 1)[1].split() for line in info.splitlines() if line.startswith("flags")), [])
    mem = re.search(r"MemTotal:\s+(\d+)\s+kB", read(f"{proc}/meminfo"))
    return Cpu(model=model, cores=os.cpu_count() or 0, avx512="avx512f" in flags,
               ram_gb=round(int(mem.group(1)) / 1024 / 1024, 1) if mem else 0.0)


def detect_nvidia(run: Runner) -> List[NvidiaGpu]:
    result = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"], 20)
    gpus = []
    if result.code == 0:
        for line in result.out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 3 and parts[1].replace(".", "").isdigit():
                gpus.append(NvidiaGpu(name=parts[0], vram_gb=round(float(parts[1]) / 1024, 1), driver=parts[2]))
    return gpus


def detect_amd_gpus(run: Runner) -> List[AmdGpu]:
    result = run(["rocminfo"], 20)
    if result.code != 0:
        return []
    gpus, name = [], ""
    for line in result.out.splitlines():
        line = line.strip()
        if line.startswith("Marketing Name:"):
            name = line.split(":", 1)[1].strip()
        match = re.match(r"Name:\s+(gfx[0-9a-f]+)\s*$", line)
        if match and match.group(1) not in {g.target for g in gpus}:
            gpus.append(AmdGpu(target=match.group(1), name=name))
    return gpus


def detect_npu(run: Runner, sys_root: str = "") -> Npu:
    firmware = ""
    for path in glob.glob(f"{sys_root}/sys/bus/pci/drivers/amdxdna/*/fw_version"):
        firmware = read(path).strip() or firmware
    soft, _ = resource.getrlimit(resource.RLIMIT_MEMLOCK)
    npu = Npu(
        device=bool(glob.glob(f"{sys_root}/dev/accel/accel*")),
        driver=os.path.isdir(f"{sys_root}/sys/module/amdxdna"),
        firmware=firmware,
        memlock_unlimited=soft == resource.RLIM_INFINITY,
        flm=shutil.which("flm") or "",
    )
    if npu.flm and npu.device:
        npu.flm_validates = run([npu.flm, "validate"], 60).code == 0
    return npu


def port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def hf_token_set(root: Path = ROOT) -> bool:
    """Whether HUGGING_FACE_TOKEN has a value (in the environment or .env); the value is never shown."""
    if (os.environ.get("HUGGING_FACE_TOKEN") or "").strip():
        return True
    for line in read(str(root / ".env")).splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "HUGGING_FACE_TOKEN":
            value = value.split("#", 1)[0].strip().strip("\"'")
            return bool(value) and value not in ("<>", "your_hf_token")
    return False


def find_uv() -> str:
    """uv on the PATH, or where its installer puts it."""
    found = shutil.which("uv")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "uv"
    return str(local) if local.exists() else ""


def detect_tools(run: Runner, root: Path = ROOT, ports: Sequence[int] = (8000, 5173, 52625)) -> Tools:
    venv_python = root / "venv" / "bin" / "python"
    tools = Tools(
        python=shutil.which("python3.12") or "",
        uv=find_uv(),
        venv=venv_python.exists(),
        ffmpeg=shutil.which("ffmpeg") or "",
        docker=shutil.which("docker") or "",
        node=shutil.which("npm") or "",
        web_installed=(root / "web" / "node_modules").is_dir(),
        llmfit=shutil.which("llmfit") or "",
        hf_token=hf_token_set(root),
    )
    if tools.venv:
        tools.venv_complete = run([str(venv_python), "-c", "import whisperx, onnx_asr, fastapi"], 120).code == 0
    if tools.docker:
        tools.compose = run(["docker", "compose", "version"], 20).code == 0
        info = run(["docker", "info", "--format", "{{json .Runtimes}}"], 20)
        tools.docker_running = info.code == 0
        tools.nvidia_container = tools.docker_running and "nvidia" in info.out
        if tools.docker_running:
            names = run(["docker", "ps", "--format", "{{.Names}}"], 20)
            tools.containers = names.out.split() if names.code == 0 else []
    ip = run(["ip", "-4", "-o", "addr", "show", "docker0"], 10)
    match = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", ip.out) if ip.code == 0 else None
    tools.docker0_ip = match.group(1) if match else ""
    tools.busy_ports = [p for p in ports if port_busy(p)]
    return tools


def detect(run: Runner = run_command) -> Hardware:
    return Hardware(cpu=detect_cpu(), nvidia=detect_nvidia(run), amd_gpus=detect_amd_gpus(run),
                    npu=detect_npu(run), tools=detect_tools(run))
