"""
Carry out a plan: write the settings, start what YakHack needs, wait until it answers.

Files (both git-ignored, rewritten on every run; .env with its secrets is never touched):
  docker/setup.env           read by scripts/dev-api.sh (host mode) and shown to the user
  docker/setup.compose.yml   merged over docker-compose.local.yml (Docker mode, GPU Ollama)

Processes the wizard starts itself (FastFlowLM, the host API, which also serves the built web app)
run while it stays in the foreground; Ctrl-C stops them. Containers keep running.
"""

from __future__ import annotations

import difflib
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from model_catalog import agree, ollama_license
from setup_wizard.detect import ROOT, run_command
from setup_wizard.flm_models import provide, served_models
from setup_wizard.llm_choice import flm_installed_models
from setup_wizard.plan import FLM_PORT, Plan, ollama_models, uses_ollama

SETUP_ENV = ROOT / "docker" / "setup.env"
SETUP_COMPOSE = ROOT / "docker" / "setup.compose.yml"
LOGS = ROOT / "logs"


def render_env(plan: Plan) -> str:
    lines = ["# Written by scripts/setup.py; run it again to change. scripts/dev-api.sh loads it",
             "# after docker/local.env. Secrets stay in .env.",
             f"# Mode: {plan.mode}" + (f", API image: {plan.image}" if plan.mode == "docker" else "")]
    lines += [f"{key}={value}" for key, value in sorted(plan.env.items())]
    return "\n".join(lines) + "\n"


def changes(path: Path, new: str) -> List[str]:
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old == new:
        return []
    return [line for line in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
            if line[:1] in "+-" and not line.startswith(("+++", "---", "+#", "-#"))]


def write_config(plan: Plan, say: Callable[[str], None] = print) -> None:
    for path, content in ((SETUP_ENV, render_env(plan)), (SETUP_COMPOSE, plan.compose_override)):
        rel = path.relative_to(ROOT)
        if not content:
            if path.exists():
                path.unlink()
                say(f"  removed {rel} (not needed any more)")
            continue
        diff = changes(path, content)
        path.write_text(content, encoding="utf-8")
        say(f"  {rel}: " + ("unchanged" if not diff and path.exists() else "written"))
        for line in diff:
            say(f"      {line}")


def compose(plan: Plan) -> List[str]:
    cmd = ["docker", "compose", "-f", "docker/docker-compose.local.yml"]
    if plan.compose_override:
        cmd += ["-f", "docker/setup.compose.yml"]
    return cmd


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3):
            return True
    except urllib.error.HTTPError:
        return True  # any HTTP answer: the server is up (S3 answers 403)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_for(url: str, what: str, timeout: float, process: Optional[subprocess.Popen] = None,
             log: Optional[Path] = None, say: Callable[[str], None] = print) -> bool:
    say(f"  waiting for {what} ({url}) …")
    deadline = time.monotonic() + timeout
    shown, next_progress = "", time.monotonic() + 10
    while time.monotonic() < deadline:
        if answers(url):
            say(f"  {what} answers")
            return True
        if process is not None and process.poll() is not None:
            break
        if log and time.monotonic() >= next_progress:  # e.g. FastFlowLM downloading a model
            latest = last_line(log)
            if latest and latest != shown:
                say(f"    {latest}")
                shown = latest
            next_progress = time.monotonic() + 10
        time.sleep(2)
    say(f"  {what} did not come up" + (f"; last lines of {log.relative_to(ROOT)}:" if log else ""))
    if log and log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]:
            say(f"      {line}")
    return False


def last_line(log: Path) -> str:
    """The newest line of a log, also from progress bars that rewrite one line with \r."""
    try:
        with open(log, "rb") as handle:
            handle.seek(max(0, log.stat().st_size - 4096))
            tail = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    lines = [re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", part).strip() for part in re.split(r"[\r\n]", tail)]
    return next((line for line in reversed(lines) if line), "")[:120]


def run(cmd: List[str], say: Callable[[str], None] = print) -> bool:
    say(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=ROOT).returncode == 0


class Supervisor:
    """Processes started for this session; stopped together on Ctrl-C or failure."""

    def __init__(self) -> None:
        self.children: List[tuple] = []

    def start(self, name: str, cmd: List[str], log: Path, cwd: Path = ROOT) -> subprocess.Popen:
        LOGS.mkdir(exist_ok=True)
        handle = open(log, "a", encoding="utf-8")
        handle.write(f"\n--- {time.strftime('%F %T')} {' '.join(cmd)}\n")
        handle.flush()
        process = subprocess.Popen(cmd, cwd=cwd, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        self.children.append((name, process, handle))
        return process

    def stop(self, say: Callable[[str], None] = print) -> None:
        for name, process, handle in reversed(self.children):
            if process.poll() is None:
                say(f"  stopping {name}")
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
            handle.close()
        self.children.clear()


@dataclass
class Consent:
    """Who agrees to model licenses: the person at the terminal, or the command line."""
    accept_licenses: bool = False  # all that allow commercial use
    accept: List[str] = field(default_factory=list)  # these models, whatever their license says
    ask: Optional[Callable[[str], str]] = None  # None: nobody to ask

    def arguments(self) -> List[str]:
        return (["--accept-licenses"] if self.accept_licenses else []) + [x for m in self.accept for x in ("--accept", m)]


def start(plan: Plan, web: bool, consent: Consent, say: Callable[[str], None] = print) -> int:
    sup = Supervisor()
    try:
        return _start(plan, web, sup, consent, say)
    except KeyboardInterrupt:
        say("")
        return 0
    finally:
        sup.stop(say)


def _start(plan: Plan, web: bool, sup: Supervisor, consent: Consent, say: Callable[[str], None]) -> int:
    ollama = uses_ollama(plan)
    profiles = ["--profile", "llm"] if ollama else []

    say("\n1. Stack (OpenSearch, SeaweedFS, Keycloak" + (", Ollama" if ollama else "") + ")")
    services = ["opensearch", "seaweedfs", "keycloak"] + (["ollama"] if ollama else [])
    if not run(compose(plan) + profiles + ["up", "-d", *services], say):
        return 1
    for url, what in (("http://localhost:9200", "OpenSearch"), ("http://localhost:8333", "SeaweedFS S3"),
                      ("http://localhost:8888", "SeaweedFS filer")):
        if not wait_for(url, what, 180, say=say):
            return 1
    if ollama:
        if not wait_for("http://localhost:11434", "Ollama", 120, say=say):
            return 1
        for model in ollama_models(plan):  # the summary model and the judge (#51), where they run on Ollama
            if run_command(["docker", "exec", "yakhack-ollama", "ollama", "show", model], 30).code == 0:
                continue
            if not agree(model, ollama_license(model), purpose="Ollama", accept_open=consent.accept_licenses,
                         accepted=model in consent.accept, ask=consent.ask, say=say):
                say(f"  Continuing without {model}; what needs it will not work.")
            elif not run(["docker", "exec", "yakhack-ollama", "ollama", "pull", model], say):
                return 1

    if plan.flm_command:
        say("\n2. FastFlowLM on the NPU (stops when you stop this wizard)")
        flm_program = plan.flm_command[0]
        if not provide(served_models(plan.flm_command[2:]), flm_installed_models(run_command, flm_program),
                       flm=flm_program, accept_open=consent.accept_licenses, accept=consent.accept, ask=consent.ask, say=say):
            say("  Not started: FastFlowLM would download the missing models by itself.")
            return 1
        say(f"  $ {' '.join(plan.flm_command)}   (log: logs/flm.log)")
        flm = sup.start("FastFlowLM", plan.flm_command, LOGS / "flm.log")
        if not wait_for(f"http://{plan.flm_host}:{FLM_PORT}/v1/models", "FastFlowLM", 1800, flm, LOGS / "flm.log", say):
            return 1

    web_url = ""
    if web and plan.mode == "host":
        say("\n3. Web app (served by the API on the same port)")
        if run(["scripts/build-web.sh"], say) and (ROOT / "web" / "dist" / "index.html").is_file():
            web_url = "http://localhost:8000"

    say("\n4. Models for speech, speakers and search (each license is shown before a download)")
    models = ["scripts/models.py", "download", *consent.arguments()]
    if plan.mode == "host":
        complete = run(["venv/bin/python", *models], say)
    else:
        if not run(compose(plan) + profiles + ["--profile", "api", "build", "api"], say):
            return 1
        complete = run(compose(plan) + profiles + ["--profile", "api", "run", "--rm", "--no-deps", "api", "python", *models], say)
    if not complete:
        say("  Some models are missing: YakHack starts, and what needs them says so.")

    say(f"\n5. YakHack API ({plan.mode})")
    if plan.mode == "host":
        say("  $ scripts/dev-api.sh AUTH_MODE=off   (log: logs/api.log)")
        api = sup.start("the API", ["scripts/dev-api.sh", "AUTH_MODE=off"], LOGS / "api.log")
        if not wait_for("http://127.0.0.1:8000/health", "the API", 600, api, LOGS / "api.log", say):
            return 1
    else:
        if not run(compose(plan) + profiles + ["--profile", "api", "up", "-d", "--build", "api"], say):
            return 1
        if not wait_for("http://127.0.0.1:8000/health", "the API container", 900, say=say):
            say("  docker compose -f docker/docker-compose.local.yml logs api   # shows why")
            return 1

    say("\nYakHack is running.")
    say(f"  API: http://localhost:8000/docs" + (f"   Web: {web_url}" if web_url else
                                                "   Web: not built (install Node.js, then scripts/build-web.sh)"))
    say("  Next time, one command starts everything: scripts/yakhack.sh AUTH_MODE=off")
    if plan.mode == "docker":
        say("  Containers keep running after this wizard: docker compose -f docker/docker-compose.local.yml --profile api down")
    if not sup.children:
        return 0
    say("  Press Ctrl-C to stop " + ", ".join(name for name, _, _ in sup.children) + ".")
    while all(p.poll() is None for _, p, _ in sup.children):
        time.sleep(1)
    for name, process, _ in sup.children:
        if process.poll() is not None:
            say(f"  {name} stopped unexpectedly (exit {process.returncode}); see logs/.")
    return 1
