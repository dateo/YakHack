"""The setup wizard's detection, recommendations and settings (scripts/setup.py)."""
from dataclasses import replace

import pytest

from setup_wizard import apply as applier
from setup_wizard.detect import AmdGpu, Cpu, Hardware, Npu, NvidiaGpu, Run, Tools, detect_amd_gpus, detect_cpu, \
    detect_nvidia, hf_token_set
from setup_wizard.llm_choice import LlmOption, flm_installed_models, flm_options, parse_llmfit
from setup_wizard.plan import make_plan

READY_NPU = Npu(device=True, driver=True, firmware="1.1.2.64", memlock_unlimited=True, flm="/usr/bin/flm", flm_validates=True)
TOOLS = Tools(python="/usr/bin/python3.12", uv="/usr/bin/uv", venv=True, venv_complete=True, ffmpeg="/usr/bin/ffmpeg",
              docker="/usr/bin/docker", compose=True, docker_running=True, docker0_ip="172.17.0.1", hf_token=True)
OLLAMA = [LlmOption(provider="ollama", model="qwen2.5:7b", why="Good fit, score 81")]


def machine(**changes):
    hw = Hardware(cpu=Cpu("AMD Ryzen AI 7 PRO 350", 16, True, 30.0), nvidia=[], amd_gpus=[], npu=Npu(), tools=TOOLS)
    return replace(hw, **changes)


# --- recommendations ---------------------------------------------------------


def test_ryzen_ai_laptop_runs_german_and_the_language_model_on_the_npu():
    hw = machine(npu=READY_NPU, amd_gpus=[AmdGpu("gfx1152", "AMD Radeon 860M")])
    plan = make_plan(hw, ollama=OLLAMA, flm=flm_options())
    assert plan.mode == "host" and plan.npu_speech and not plan.blocked
    assert plan.llm.provider == "flm" and plan.llm.model == "gemma3:4b"
    assert plan.env == {"FLM_URL": "http://127.0.0.1:52625/v1", "LLM_BASE_URL": "http://127.0.0.1:52625/v1",
                        "LLM_MODEL": "gemma3:4b", "LLM_CONTEXT_TOKENS": "16384",
                        "SUPPORT_CHECK_MODEL": "gemma3:12b", "SUPPORT_CHECK_URL": "http://localhost:11434/v1",
                        "SUPPORT_CONTEXT_WORDS": "20",
                        "FLM_SERVE_ARGS": "gemma3:4b --ctx-len 16384 --asr whisper-v3:turbo --host 127.0.0.1 --port 52625"}
    assert plan.flm_command == ["flm", "serve", "gemma3:4b", "--ctx-len", "16384", "--asr", "whisper-v3:turbo",
                                "--host", "127.0.0.1", "--port", "52625"]
    assert any("gfx1152" in note and "not used" in note for note in plan.notes)
    # summaries on the NPU, the larger judge on Ollama (30 GB RAM): Ollama runs as a container
    assert "  ollama:" in plan.compose_override and "driver: nvidia" not in plan.compose_override


def test_docker_mode_binds_fastflowlm_to_the_docker_bridge_only():
    plan = make_plan(machine(npu=READY_NPU), mode="docker", flm=flm_options())
    assert plan.flm_host == "172.17.0.1" and "--host" in plan.flm_command and "172.17.0.1" in plan.flm_command
    assert plan.env["FLM_URL"] == "http://host.docker.internal:52625/v1"
    assert 'FLM_URL: "http://host.docker.internal:52625/v1"' in plan.compose_override
    assert "host.docker.internal:host-gateway" in plan.compose_override
    assert "Dockerfile.gpu" not in plan.compose_override


def test_nvidia_desktop_uses_the_gpu_image_and_ollama_on_the_gpu():
    hw = machine(nvidia=[NvidiaGpu("RTX 4070", 12.0, "570.1")], tools=replace(TOOLS, nvidia_container=True))
    plan = make_plan(hw, mode="docker", ollama=OLLAMA)
    assert plan.image == "gpu" and plan.llm.model == "qwen2.5:7b" and plan.llm_on_gpu
    assert "dockerfile: docker/Dockerfile.gpu" in plan.compose_override
    assert "  ollama:" in plan.compose_override and "driver: nvidia" in plan.compose_override
    assert plan.env["LLM_BASE_URL"] == "http://ollama:11434/v1" and not plan.blocked


def test_gpu_image_without_the_container_toolkit_is_blocked():
    hw = machine(nvidia=[NvidiaGpu("RTX 4070", 12.0, "570.1")])
    plan = make_plan(hw, mode="docker", ollama=OLLAMA)
    assert plan.blocked and any(f.what == "NVIDIA Container Toolkit" for f in plan.fixes)


def test_small_nvidia_gpu_is_not_used_for_speech():
    plan = make_plan(machine(nvidia=[NvidiaGpu("GT 1030", 2.0, "570.1")]), mode="docker")
    assert plan.image == "cpu" and "on the CPU" in plan.speech[0]


def test_plain_cpu_machine_without_docker_gets_the_needed_fixes():
    hw = machine(tools=replace(TOOLS, docker="", compose=False, docker_running=False, venv=False, venv_complete=False,
                               ffmpeg="", hf_token=False))
    plan = make_plan(hw)
    needed = {f.what for f in plan.fixes if f.blocking}
    assert needed == {"ffmpeg", "Docker with Compose", "Python environment (venv)"}
    assert any(f.what == "Hugging Face token" and not f.blocking for f in plan.fixes)
    assert plan.llm.model == "mistral"  # no llmfit: YakHack's default


def test_npu_without_fastflowlm_is_explained_and_only_blocks_when_needed():
    hw = machine(npu=Npu(device=True, driver=True, firmware="1.0.9.0", memlock_unlimited=False))
    plan = make_plan(hw, ollama=OLLAMA)
    fix = next(f for f in plan.fixes if f.what == "AMD NPU for FastFlowLM")
    assert not fix.blocking and not plan.npu_speech
    assert any("1.0.9.0" in step for step in fix.commands) and any("memlock" in step for step in fix.commands)
    forced = make_plan(hw, llm_choice=flm_options()[0])
    assert forced.blocked


def test_choice_of_ollama_on_an_npu_machine_keeps_speech_on_the_npu():
    plan = make_plan(machine(npu=READY_NPU), ollama=OLLAMA, flm=flm_options(), llm_choice=OLLAMA[0])
    assert plan.npu_speech and plan.llm.provider == "ollama"
    assert plan.flm_command[:3] == ["flm", "serve", "--asr"]
    assert plan.env["LLM_MODEL"] == "qwen2.5:7b" and plan.env["FLM_URL"].startswith("http://127.0.0.1")


# --- language models ---------------------------------------------------------


def test_llmfit_output_keeps_ollama_models_without_reasoning():
    output = """warning: something on stderr
{"system": {}, "models": [
 {"name": "deepseek-ai/DeepSeek-R1-Distill-Qwen-7B", "ollama_name": "deepseek-r1:7b", "score": 90, "fit_level": "Good"},
 {"name": "Qwen/Qwen2.5-7B-Instruct", "ollama_name": "qwen2.5:7b", "score": 85, "fit_level": "Good", "estimated_tps": 14.2,
  "category": "general", "disk_size_gb": 4.7},
 {"name": "some/model", "ollama_name": null, "score": 80},
 {"name": "Qwen/QwQ-32B", "ollama_name": "qwq:32b", "score": 79},
 {"name": "google/gemma-3-4b-it", "ollama_name": "gemma3:4b", "score": 70, "fit_level": "Perfect", "category": "chat"}
]}"""
    options = parse_llmfit(output)
    assert [o.model for o in options] == ["qwen2.5:7b", "gemma3:4b"]
    assert "about 14 tokens/s" in options[0].why
    assert parse_llmfit("not json") == []


def test_flm_installed_models_reads_lists_and_objects():
    def run(output):
        return lambda cmd, timeout: Run(0, output)
    assert flm_installed_models(run('["gemma3:4b", "whisper-v3:turbo"]'), "flm") == ["gemma3:4b", "whisper-v3:turbo"]
    assert flm_installed_models(run('{"models": [{"name": "qwen3-it:4b"}]}'), "flm") == ["qwen3-it:4b"]
    assert flm_installed_models(run("garbage"), "flm") == []
    assert "already downloaded" in flm_options(["gemma3:4b"])[0].why


# --- detection ---------------------------------------------------------------


def test_detect_cpu_from_proc(tmp_path):
    (tmp_path / "cpuinfo").write_text("model name\t: AMD Ryzen AI 7 PRO 350\nflags\t\t: fpu sse avx2 avx512f\n")
    (tmp_path / "meminfo").write_text("MemTotal:       31336448 kB\n")
    cpu = detect_cpu(str(tmp_path))
    assert cpu.model == "AMD Ryzen AI 7 PRO 350" and cpu.avx512 and cpu.ram_gb == 29.9


def test_detect_gpus_from_tool_output():
    smi = lambda cmd, timeout: Run(0, "NVIDIA GeForce RTX 4070, 12282, 570.124\n")
    assert detect_nvidia(smi)[0] == NvidiaGpu("NVIDIA GeForce RTX 4070", 12.0, "570.124")
    assert detect_nvidia(lambda cmd, timeout: Run(127, "")) == []
    rocm = "Agent 2\n  Name:                    gfx1152\n  Marketing Name:          AMD Radeon 860M\n" \
           "Agent 3\n  Marketing Name:          AMD Radeon RX 7900 XTX\n  Name:                    gfx1100\n" \
           "  Name:                    gfx11-generic\n"
    gpus = detect_amd_gpus(lambda cmd, timeout: Run(0, rocm))
    assert [(g.target, g.integrated) for g in gpus] == [("gfx1152", True), ("gfx1100", False)]


@pytest.mark.parametrize("line, expected", [("HUGGING_FACE_TOKEN=hf_abc", True), ("HUGGING_FACE_TOKEN=<>", False),
                                            ("HUGGING_FACE_TOKEN=", False), ("OTHER=1", False)])
def test_hugging_face_token_presence(tmp_path, monkeypatch, line, expected):
    monkeypatch.delenv("HUGGING_FACE_TOKEN", raising=False)
    (tmp_path / ".env").write_text(line + "\n")
    assert hf_token_set(tmp_path) is expected


def test_npu_firmware_check():
    assert Npu(firmware="1.1.2.64").firmware_ok and not Npu(firmware="1.0.9.9").firmware_ok and not Npu().firmware_ok


# --- settings files ----------------------------------------------------------


def test_settings_file_and_its_changes(tmp_path):
    plan = make_plan(machine(npu=READY_NPU), flm=flm_options())
    text = applier.render_env(plan)
    assert "FLM_URL=http://127.0.0.1:52625/v1" in text and text.startswith("# Written by scripts/setup.py")
    path = tmp_path / "setup.env"
    assert "+FLM_URL=http://127.0.0.1:52625/v1" in applier.changes(path, text)  # first run: everything is new
    path.write_text(text)
    assert applier.changes(path, text) == []
    other = applier.render_env(make_plan(machine(), ollama=OLLAMA))
    diff = applier.changes(path, other)
    assert "-FLM_URL=http://127.0.0.1:52625/v1" in diff and "+LLM_MODEL=qwen2.5:7b" in diff


def test_llmfit_json_followed_by_warnings_is_read():
    output = '{"system": {}, "models": [{"name": "Qwen/Qwen2.5-7B-Instruct", "ollama_name": "qwen2.5:7b", "score": 85}]}' \
             "\nwarning: GPU memory estimate is approximate\n"
    assert [o.model for o in parse_llmfit(output)] == ["qwen2.5:7b"]


def test_ports_in_use_block_only_when_they_would_clash():
    old_flm = machine(npu=READY_NPU, tools=replace(TOOLS, busy_ports=[52625]))
    assert any(f.what == "Port 52625" and f.blocking for f in make_plan(old_flm, flm=flm_options()).fixes)
    # Ollama for the language model, but speech still needs FastFlowLM on that port
    assert make_plan(old_flm, ollama=OLLAMA, flm=flm_options(), llm_choice=OLLAMA[0]).blocked
    api_container = machine(tools=replace(TOOLS, busy_ports=[8000], containers=["yakhack-api"]))
    assert not make_plan(api_container, mode="docker", ollama=OLLAMA).blocked  # compose replaces it
    host = make_plan(api_container, mode="host", ollama=OLLAMA)
    assert host.blocked and any("docker stop yakhack-api" in c for f in host.fixes for c in f.commands)


def test_last_line_of_a_progress_log(tmp_path):
    log = tmp_path / "flm.log"
    log.write_text("\x1b[?25l\n\x1b[K[FLM]  Downloading: 1.2% (43.4MB)\r\x1b[K[FLM]  Downloading: 19.2% (689.7MB / 3593.7MB)\r")
    assert applier.last_line(log) == "[FLM]  Downloading: 19.2% (689.7MB / 3593.7MB)"
    assert applier.last_line(tmp_path / "missing.log") == ""


def test_context_follows_memory_and_reaches_every_server():
    small = make_plan(machine(cpu=Cpu("small", 4, False, 16.0)), ollama=OLLAMA)
    assert small.context == 8192 and small.env["LLM_CONTEXT_TOKENS"] == "8192"
    big = make_plan(machine(), ollama=OLLAMA)  # 30 GB
    assert big.context == 16384
    assert 'OLLAMA_CONTEXT_LENGTH: "16384"' in big.compose_override  # host mode too: Ollama runs as a container
    npu = make_plan(machine(npu=READY_NPU), flm=flm_options())
    assert "--ctx-len 16384" in npu.env["FLM_SERVE_ARGS"]


# --- the support check's judge (#51) ------------------------------------------------


def test_the_judge_is_gemma3_12b_where_memory_allows():
    from setup_wizard.plan import ollama_models, uses_ollama

    npu = make_plan(machine(npu=READY_NPU), flm=flm_options())  # 30 GB
    assert (npu.judge, npu.judge_on_ollama) == ("gemma3:12b", True)
    assert uses_ollama(npu) and ollama_models(npu) == ["gemma3:12b"]
    assert "91 %" in npu.judge_why

    docker = make_plan(machine(npu=READY_NPU), mode="docker", flm=flm_options())
    assert docker.env["SUPPORT_CHECK_URL"] == "http://ollama:11434/v1"

    ollama = make_plan(machine(), ollama=OLLAMA)
    assert ollama.env["SUPPORT_CHECK_MODEL"] == "gemma3:12b" and "SUPPORT_CHECK_URL" not in ollama.env  # same server
    assert ollama_models(ollama) == ["qwen2.5:7b", "gemma3:12b"]


def test_small_machines_keep_the_4b_judge_on_the_summary_server():
    from setup_wizard.plan import ollama_models, uses_ollama

    small = Cpu("small", 8, False, 16.0)
    npu = make_plan(machine(cpu=small, npu=READY_NPU), flm=flm_options())
    assert (npu.judge, npu.judge_on_ollama) == ("gemma3:4b", False)
    assert npu.env["SUPPORT_CHECK_MODEL"] == "gemma3:4b" and "SUPPORT_CHECK_URL" not in npu.env
    assert "SUPPORT_CONTEXT_WORDS" not in npu.env  # 4B keeps one neighbouring passage
    assert not uses_ollama(npu) and npu.compose_override == ""
    ollama = make_plan(machine(cpu=small), ollama=OLLAMA)
    assert ollama_models(ollama) == ["qwen2.5:7b", "gemma3:4b"]


def test_a_large_nvidia_gpu_runs_the_judge_there():
    hw = machine(cpu=Cpu("desk", 8, False, 16.0), nvidia=[NvidiaGpu("RTX 4070", 12.0, "570.1")],
                 tools=replace(TOOLS, nvidia_container=True))
    plan = make_plan(hw, mode="docker", ollama=OLLAMA)
    assert plan.judge == "gemma3:12b" and plan.judge_on_gpu and "NVIDIA GPU" in plan.judge_why
