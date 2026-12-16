"""
YakHack setup wizard: detect the hardware, recommend how to run, start it.

    python3 scripts/setup.py              # ask, then start
    python3 scripts/setup.py --detect     # only show what was found and what would be recommended
    python3 scripts/setup.py --yes        # take every recommendation, no questions
    python3 scripts/setup.py --mode docker --no-start
    python3 scripts/setup.py --json       # findings and plan as JSON (for support or scripts)

Needs only Python 3.10+ from the system (no venv yet). Nothing is installed
without your confirmation; missing pieces come with the commands to add them.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from typing import List, Optional

from setup_wizard import apply as applier
from setup_wizard.detect import Hardware, detect, run_command
from setup_wizard.llm_choice import LlmOption, context_for, flm_installed_models, flm_options, ollama_options
from setup_wizard.plan import Plan, make_plan, recommend_mode


def yes_no(flag: bool) -> str:
    return "yes" if flag else "no"


def show_hardware(hw: Hardware) -> None:
    c, n, t = hw.cpu, hw.npu, hw.tools
    print("This machine")
    print(f"  CPU      {c.model or 'unknown'}: {c.cores} threads, AVX-512 {yes_no(c.avx512)}, {c.ram_gb:g} GB RAM")
    for gpu in hw.nvidia:
        print(f"  NVIDIA   {gpu.name}, {gpu.vram_gb:g} GB, driver {gpu.driver}")
    for gpu in hw.amd_gpus:
        print(f"  AMD GPU  {gpu.name or gpu.target} ({gpu.target}, {'integrated' if gpu.integrated else 'dedicated'})")
    if not hw.nvidia and not hw.amd_gpus:
        print("  GPU      none usable found (nvidia-smi / rocminfo)")
    if n.device:
        print(f"  NPU      AMD XDNA: driver {yes_no(n.driver)}, firmware {n.firmware or '?'}, memlock unlimited "
              f"{yes_no(n.memlock_unlimited)}, FastFlowLM {'installed' if n.flm else 'missing'}"
              + (f", flm validate {'passes' if n.flm_validates else 'fails'}" if n.flm else ""))
    else:
        print("  NPU      none")
    print(f"  Tools    ffmpeg {yes_no(bool(t.ffmpeg))}, Docker {yes_no(bool(t.docker))} (Compose {yes_no(t.compose)}, "
          f"running {yes_no(t.docker_running)}), venv {('complete' if t.venv_complete else 'incomplete') if t.venv else 'missing'}, "
          f"Node {yes_no(bool(t.node))}, llmfit {yes_no(bool(t.llmfit))}")
    print(f"  Hugging Face token {'set' if t.hf_token else 'not set'}" +
          (f"; ports in use: {', '.join(map(str, t.busy_ports))}" if t.busy_ports else ""))


def show_plan(plan: Plan) -> None:
    print(f"\nRecommendation (mode: {plan.mode}" + (f", API image: {plan.image}" if plan.mode == "docker" else "") + ")")
    for line in plan.speech:
        print(f"  Speech   {line}")
    if plan.llm:
        where = "on the NPU (FastFlowLM)" if plan.llm.provider == "flm" else \
            f"with Ollama on the {'NVIDIA GPU' if plan.llm_on_gpu else 'CPU'}"
        print(f"  Summaries and chat: {plan.llm.model} {where}: {plan.llm.why}")
        print(f"  Check    statements are checked by {plan.judge_why}")
        print(f"  Context  {plan.context} tokens" + (" (an hour-long episode fits one request; longer ones are summarized in sections)"
                                                      if plan.context >= 16384 else " (longer episodes are summarized in sections)"))
    for note in plan.notes:
        print(f"  Note     {note}")
    if plan.env:
        print("  Settings (docker/setup.env): " + ", ".join(f"{k}={v}" for k, v in sorted(plan.env.items())))
    if plan.flm_command:
        print(f"  FastFlowLM: {' '.join(plan.flm_command)}")
    if plan.fixes:
        print("\nTo do first" if plan.blocked else "\nRecommended")
        for fix in plan.fixes:
            print(f"  {'[needed]' if fix.blocking else '[optional]'} {fix.what}: {fix.why}")
            for command in fix.commands:
                print(f"      {command}")


def ask(question: str, options: List[str], default: int = 0) -> int:
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}{'   (recommended)' if i - 1 == default else ''}")
    while True:
        answer = input(f"{question} [{default + 1}]: ").strip()
        if not answer:
            return default
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        print(f"  Please enter a number from 1 to {len(options)}.")


def confirm(question: str) -> bool:
    return input(f"{question} [Y/n]: ").strip().lower() in ("", "y", "yes", "j", "ja")


def choose_llm(hw: Hardware, ollama: List[LlmOption], flm: List[LlmOption], interactive: bool) -> Optional[LlmOption]:
    options = ([o for o in flm] if hw.npu.ready else []) + ollama
    if not interactive or len(options) < 2:
        return None  # the plan's default
    default_plan = make_plan(hw, ollama=ollama, flm=flm)
    default = next((i for i, o in enumerate(options) if o.model == default_plan.llm.model and o.provider == default_plan.llm.provider), 0)
    print("\nLanguage model for summaries, topics and chat answers:")
    labels = [f"{o.model} {'on the NPU (FastFlowLM)' if o.provider == 'flm' else 'with Ollama'}: {o.why}" for o in options]
    return options[ask("Which one", labels, default)]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--detect", action="store_true", help="only show findings and the recommendation")
    parser.add_argument("--mode", choices=["host", "docker"], help="run mode (default: recommended)")
    parser.add_argument("--yes", action="store_true", help="take every recommendation without asking")
    parser.add_argument("--accept-licenses", action="store_true",
                        help="download models whose license allows commercial use without asking (--yes does not)")
    parser.add_argument("--accept", action="append", default=[], metavar="MODEL", help="accept this model's license")
    parser.add_argument("--no-start", action="store_true", help="write the settings, start nothing")
    parser.add_argument("--no-llmfit", action="store_true", help="do not ask llmfit for language models")
    parser.add_argument("--no-web", action="store_true", help="do not build the web app (the API then runs alone)")
    parser.add_argument("--json", action="store_true", help="print findings and plan as JSON and exit")
    args = parser.parse_args(argv)
    interactive = not (args.yes or args.detect or args.json) and sys.stdin.isatty()

    if not args.json:
        print("Looking at this machine (read-only) …\n")
    hw = detect()
    ollama, note = ([], "skipped (--no-llmfit)") if args.no_llmfit else \
        ollama_options(run_command, hw.tools.llmfit, hw.tools.uv, context=context_for(hw.cpu.ram_gb))
    flm = flm_options(flm_installed_models(run_command, hw.npu.flm)) if hw.npu.ready else []

    mode = args.mode
    if not args.json:
        show_hardware(hw)
        print(f"  Language models: {note}")
    if mode is None and interactive:
        recommended = recommend_mode(hw)
        print("\nHow should YakHack run?")
        modes = ["host", "docker"]
        labels = ["On this machine (venv; stack in Docker): for development, fastest restart",
                  "Fully in Docker (API image " + ("with NVIDIA GPU" if hw.nvidia else "for the CPU") + "): no Python setup"]
        mode = modes[ask("Mode", labels, modes.index(recommended))]
    llm = choose_llm(hw, ollama, flm, interactive)
    plan = make_plan(hw, mode, ollama, flm, llm)

    if args.json:
        print(json.dumps({"hardware": hw.to_dict(), "plan": asdict(plan), "blocked": plan.blocked}, indent=2))
        return 0
    show_plan(plan)
    if args.detect:
        return 0
    if plan.blocked:
        print("\nRun the steps marked [needed], then start this wizard again.")
        return 1
    if interactive and not confirm(f"\nWrite the settings and start YakHack ({plan.mode})?"):
        return 0
    print("\nSettings")
    applier.write_config(plan)
    if args.no_start:
        print("Not started (--no-start).")
        return 0
    web = not args.no_web and bool(hw.tools.node)
    if not hw.tools.node and not args.no_web:
        print("The web app is not built: npm is not installed (Node.js 22+). The API runs alone.")
    consent = applier.Consent(args.accept_licenses, args.accept, input if sys.stdin.isatty() else None)
    return applier.start(plan, web, consent)
