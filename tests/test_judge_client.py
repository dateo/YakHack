"""The support check may run on its own server (SUPPORT_CHECK_URL), e.g. a larger judge on Ollama (#51)."""
from runner import llm


def test_the_judge_uses_the_summary_server_by_default(monkeypatch):
    monkeypatch.delenv("SUPPORT_CHECK_URL", raising=False)
    assert llm.judge_base_url() == llm.LLM_BASE_URL
    assert llm.get_judge_client() is llm.get_llm_client()


def test_the_judge_server_can_be_set_and_gets_no_foreign_key(monkeypatch):
    monkeypatch.setenv("SUPPORT_CHECK_URL", "http://judge.local:11434/v1")
    monkeypatch.delenv("SUPPORT_CHECK_API_KEY", raising=False)
    client = llm.get_judge_client()
    assert client is not llm.get_llm_client()
    assert client.settings.base_url == "http://judge.local:11434/v1"
    assert client.settings.api_key is None
    assert llm.get_judge_client() is client


def test_chat_checks_on_the_judge_server_when_set(monkeypatch):
    from runner.chat_answer import ChatAnswerer

    injected = object()
    answerer = ChatAnswerer(llm=injected)
    monkeypatch.delenv("SUPPORT_CHECK_URL", raising=False)
    assert answerer.judge_llm() is injected
    monkeypatch.setenv("SUPPORT_CHECK_URL", "http://judge.local:11434/v1")
    assert answerer.judge_llm().settings.base_url == "http://judge.local:11434/v1"


def test_provenance_names_the_judge_server(monkeypatch):
    from runner import provenance

    monkeypatch.setenv("SUPPORT_CHECK_URL", "http://judge.local:11434/v1")
    block = provenance.episode_provenance({"segments": []}, summary=True, categories=False, speaker_summaries=False,
                                          support_check=True)
    assert block["support_check"]["server"].startswith("http://judge.local:11434")


def test_the_summary_check_goes_to_the_judge_server_when_set(monkeypatch):
    import summarization
    from types import SimpleNamespace

    calls = []
    judge = SimpleNamespace(complete=lambda prompt, **kw: calls.append(("judge", kw["model"])) or "{}")
    summary = SimpleNamespace(complete=lambda prompt, **kw: calls.append(("summary", kw["model"])) or "{}")
    monkeypatch.setattr(summarization, "get_judge_client", lambda: judge)
    monkeypatch.setattr(summarization, "get_llm_client", lambda: summary)
    monkeypatch.delenv("SUPPORT_CHECK_URL", raising=False)
    summarization._support("p", "gemma3:12b")
    monkeypatch.setenv("SUPPORT_CHECK_URL", "http://judge.local:11434/v1")
    summarization._support("p", "gemma3:12b")
    assert calls == [("summary", "gemma3:12b"), ("judge", "gemma3:12b")]
