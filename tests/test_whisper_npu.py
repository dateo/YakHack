"""Whisper on the AMD NPU through FastFlowLM (#31)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from runner import flm_client
from runner.asr_engines import resolve_engine
from runner.models import HardwareConfig

# --- which engine ------------------------------------------------------------


@pytest.mark.parametrize(
    "setting, language, ready, expected",
    [
        ("auto", "de", True, "whisper-npu"),
        ("auto", "de", False, "whisper"),
        ("auto", "en", True, "parakeet"),  # English stays on Parakeet
        ("whisper-npu", "en", True, "whisper-npu"),
        ("whisper-npu", "de", False, "whisper"),  # no server: CPU Whisper
        ("whisper", "de", True, "whisper"),
    ],
)
def test_resolve_engine_with_the_npu(setting, language, ready, expected):
    assert resolve_engine(setting, language, env={}, npu_ready=lambda: ready) == expected


def test_asr_engine_env_can_force_the_npu():
    assert resolve_engine("parakeet", "en", env={"ASR_ENGINE": "whisper-npu"}, npu_ready=lambda: True) == "whisper-npu"


# --- the FastFlowLM client ---------------------------------------------------


@pytest.fixture
def flm_server():
    state = SimpleNamespace(answer=None, status=200, bodies=[])

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data": [{"id": "whisper-v3"}]}')

        def do_POST(self):
            state.bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(state.status)
            self.end_headers()
            self.wfile.write(json.dumps(state.answer).encode())

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.env = {"FLM_URL": f"http://127.0.0.1:{server.server_port}/v1"}
    flm_client._checked.update(url=None, at=0.0, ok=False)
    yield state
    server.shutdown()


def test_transcribe_returns_timed_segments(flm_server):
    flm_server.answer = {"text": "Hallo Welt. Wie geht's?", "segments": [
        {"id": 0, "start": 0.0, "end": 1.5, "text": " Hallo Welt."},
        {"id": 1, "start": 1.8, "end": 3.0, "text": " Wie geht's?"},
        {"id": 2, "start": 3.0, "end": 3.2, "text": "  "},
    ]}
    result = flm_client.transcribe([0.0, 0.5, -0.5] * 100, "de", env=flm_server.env)
    assert result == {"language": "de", "segments": [
        {"start": 0.0, "end": 1.5, "text": "Hallo Welt."}, {"start": 1.8, "end": 3.0, "text": "Wie geht's?"}]}
    body = flm_server.bodies[0]
    assert b'name="language"\r\n\r\nde' in body and b'name="model"\r\n\r\nwhisper-v3' in body and b"RIFF" in body


def test_text_without_segments_is_an_error(flm_server):
    flm_server.answer = {"text": "whole file", "segments": []}
    with pytest.raises(flm_client.FlmError, match="without timed segments"):
        flm_client.transcribe([0.0] * 100, "de", env=flm_server.env)


def test_an_empty_answer_is_an_error_so_cpu_whisper_takes_over(flm_server):
    """FastFlowLM without a speech model (started without --asr) answered null; that crashed the job."""
    flm_server.answer = None
    with pytest.raises(flm_client.FlmError, match="started with --asr"):
        flm_client.transcribe([0.0] * 100, "de", env=flm_server.env)
    flm_server.answer = {"segments": [None, {"start": 0.0, "end": 1.0, "text": "Hallo"}]}
    assert flm_client.transcribe([0.0] * 100, "de", env=flm_server.env)["segments"] == [
        {"start": 0.0, "end": 1.0, "text": "Hallo"}]


def test_http_errors_and_unreachable_servers_raise(flm_server):
    flm_server.status, flm_server.answer = 500, {"error": "boom"}
    with pytest.raises(flm_client.FlmError, match="HTTP 500"):
        flm_client.transcribe([0.0] * 100, "de", env=flm_server.env)
    with pytest.raises(flm_client.FlmError, match="could not be reached"):
        flm_client.transcribe([0.0] * 100, "de", env={"FLM_URL": "http://127.0.0.1:9/v1"})
    with pytest.raises(flm_client.FlmError, match="FLM_URL is not set"):
        flm_client.transcribe([0.0] * 100, "de", env={})


def test_available_checks_the_server_and_remembers_the_answer(flm_server):
    assert flm_client.available(env=flm_server.env, now=100.0) is True
    assert flm_client.available(env={}, now=100.0) is False
    flm_client._checked.update(url="http://127.0.0.1:9/v1", at=0.0, ok=False)
    down = {"FLM_URL": "http://127.0.0.1:9/v1"}
    assert flm_client.available(env=down, now=1000.0) is False
    flm_client._checked["ok"] = True  # remembered for a minute, then asked again
    assert flm_client.available(env=down, now=1030.0) is True
    assert flm_client.available(env=down, now=1061.0) is False


# --- the NPU path in the transcription service -------------------------------


@pytest.fixture
def service(monkeypatch):
    from runner import transcription_service

    seen = SimpleNamespace(aligned=None, cpu_whisper=False)

    def align(segments, model, metadata, audio, device, return_char_alignments=False):
        seen.aligned = (segments, device)
        return {"segments": [dict(s, words=[{"word": s["text"].split()[0], "start": s["start"], "end": s["end"]}])
                             for s in segments], "word_segments": []}

    whisperx = SimpleNamespace(load_audio=lambda path: [0.0] * 16000, align=align)
    monkeypatch.setattr(transcription_service, "_load_whisperx", lambda: whisperx)
    monkeypatch.setattr(transcription_service, "_load_alignment_model", lambda language, device: ("model", {}))

    class CpuWhisper:
        def transcribe(self, audio, batch_size, language):
            seen.cpu_whisper = True
            return {"segments": [{"start": 0.0, "end": 1.0, "text": "Von der CPU."}], "language": language}

    monkeypatch.setattr(transcription_service, "_select_transcription_model",
                        lambda hw, language: (CpuWhisper(), HardwareConfig(device="cpu")))
    seen.module = transcription_service
    return seen


def test_npu_segments_are_aligned_on_the_cpu(service, monkeypatch):
    monkeypatch.setattr(flm_client, "transcribe",
                        lambda audio, language: {"segments": [{"start": 0.0, "end": 2.0, "text": "Vom NPU."}], "language": language})
    _, result, config = service.module.transcribe("demo.wav", HardwareConfig(device="cpu"), "de", "whisper-npu")
    assert service.aligned == ([{"start": 0.0, "end": 2.0, "text": "Vom NPU."}], "cpu")
    assert result["asr_engine"] == "whisper-npu" and not service.cpu_whisper
    assert result["segments"][0]["words"][0]["word"] == "Vom"
    assert config.device == "cpu"  # diarization runs on the CPU


def test_npu_failure_falls_back_to_cpu_whisper(service, monkeypatch):
    def fail(audio, language):
        raise flm_client.FlmError("FastFlowLM at http://x could not be reached")

    monkeypatch.setattr(flm_client, "transcribe", fail)
    _, result, _ = service.module.transcribe("demo.wav", HardwareConfig(device="cpu"), "de", "whisper-npu")
    assert service.cpu_whisper and result["asr_engine"] == "whisper"
    assert result["segments"][0]["text"] == "Von der CPU."
