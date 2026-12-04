"""Long transcripts in a fixed context window: sections, then combine (runner/chunking.py, summarization.py)."""
import json
from types import SimpleNamespace

import pytest

from runner import chunking


def sentences(n, words=12):
    return " ".join(f"Satz {i} hat " + " ".join(["Wort"] * words) + "." for i in range(n))


# --- splitting ----------------------------------------------------------------


def test_split_keeps_sections_within_the_budget_at_sentence_ends():
    text = sentences(200)
    parts = chunking.split(text, 300)
    assert len(parts) > 1
    assert all(chunking.estimate_tokens(p) <= 300 + 1 for p in parts)
    assert all(p.endswith(".") for p in parts)
    assert " ".join(parts) == text  # nothing lost, order kept


def test_split_cuts_text_without_punctuation():
    text = " ".join(["wort"] * 3000)  # unpunctuated ASR output
    parts = chunking.split(text, 200)
    assert len(parts) > 1 and all(len(p) <= 600 for p in parts)
    assert " ".join(parts).split() == text.split()


def test_context_setting():
    assert chunking.context_tokens({}) == 8192
    assert chunking.context_tokens({"LLM_CONTEXT_TOKENS": "16384"}) == 16384
    assert chunking.context_tokens({"LLM_CONTEXT_TOKENS": "lots"}) == 8192


# --- map-reduce ----------------------------------------------------------------


class Recorder:
    def __init__(self, fail=lambda prompt: False):
        self.prompts = []
        self.fail = fail

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if self.fail(prompt):
            return ""
        return f"Ergebnis {len(self.prompts)}. " + "kurz " * 30


def run(text, ask, context=4096):
    return chunking.map_reduce(
        text,
        single=lambda t: f"GANZ\n{t}",
        section=lambda t, i, n: f"TEIL {i}/{n}\n{t}",
        combine=lambda parts: "ZUSAMMEN\n" + "\n".join(parts),
        ask=ask, context=context)


def test_a_transcript_that_fits_is_one_request():
    ask = Recorder()
    run(sentences(20), ask)
    assert len(ask.prompts) == 1 and ask.prompts[0].startswith("GANZ")


def test_a_long_transcript_is_summarized_in_sections_then_combined():
    ask = Recorder()
    result = run(sentences(600), ask)
    sections = [p for p in ask.prompts if p.startswith("TEIL")]
    assert len(sections) > 2 and ask.prompts[-1].startswith("ZUSAMMEN")
    assert all(chunking.estimate_tokens(p) <= 4096 - chunking.ANSWER_RESERVE for p in ask.prompts)  # every prompt fits
    assert result.startswith("Ergebnis")


def test_too_many_section_results_are_combined_in_groups():
    ask = Recorder()
    run(sentences(3000), ask, context=2048)
    combines = [p for p in ask.prompts if p.startswith("ZUSAMMEN")]
    assert len(combines) > 1  # groups first, then the final combination
    assert all(chunking.estimate_tokens(p) <= 2048 for p in ask.prompts)


def test_failed_sections_are_skipped_and_all_failing_gives_empty():
    ask = Recorder(fail=lambda p: p.startswith("TEIL 1/"))
    assert run(sentences(600), ask)
    assert run(sentences(600), Recorder(fail=lambda p: True)) == ""


# --- in summarization.py ----------------------------------------------------------


@pytest.fixture
def llm(monkeypatch):
    import summarization

    calls, caps, temperatures = [], [], []

    def chat(messages, model=None, max_tokens=None, temperature=None):
        prompt = messages[0]["content"]
        calls.append(prompt)
        caps.append(max_tokens)
        temperatures.append(temperature)
        if "return ONLY JSON" in prompt:  # section findings for categories
            index = len([c for c in calls if "return ONLY JSON" in c])
            return json.dumps({"topics": ["E-Voting", f"Thema {index}"], "public_persons": ["Sarah Jamie Lewis"]})
        return "Zusammenfassung."

    client = SimpleNamespace(chat=chat, complete=lambda prompt, model=None, **kw: chat([{"content": prompt}], model, **kw))
    monkeypatch.setattr(summarization, "get_llm_client", lambda: client)
    monkeypatch.setenv("LLM_CONTEXT_TOKENS", "4096")
    return SimpleNamespace(calls=calls, caps=caps, temperatures=temperatures, module=summarization)


def episode(text):
    return {"segments": [{"text": text}]}


def podcast():
    from runner.models import PodcastEntry
    return PodcastEntry(podcast_name="Netzpolitik", description="", language="de")


def test_short_episode_summary_is_one_request_with_the_length_target(llm):
    llm.module.summarize_episode(episode(sentences(30)), podcast(), None, False, language="deutsch")
    assert len(llm.calls) == 1
    assert "150 bis 300 Wörter" in llm.calls[0] and "keine Rückfragen" in llm.calls[0]


def test_long_episode_summary_covers_every_section(llm):
    text = sentences(600)
    llm.module.summarize_episode(episode(text), podcast(), None, False, language="deutsch")
    sections = [c for c in llm.calls if "Dies ist Abschnitt" in c]
    assert len(sections) > 2 and "Abschnitt 1:" in llm.calls[-1]
    assert "Satz 599" in " ".join(sections)  # the end of the episode is included, not cut off


def test_categories_see_the_whole_episode(llm):
    assert llm.module.categorization_material(sentences(30)) == sentences(30)  # fits: the transcript itself
    material = llm.module.categorization_material(sentences(600))
    assert "findings from its" in material
    assert material.index("E-Voting") < material.index("Thema 1")  # most frequent first
    assert "Sarah Jamie Lewis" in material
    assert "Not the people taking part" in llm.calls[0]


def test_speaker_summary_of_a_long_speaker_is_chunked_too(llm):
    llm.module.summarize_speaker_opinion("Anna", sentences(600), "Die Folge.", language="deutsch")
    assert len(llm.calls) > 2 and any("Teil 1 von" in c for c in llm.calls)


def test_every_request_has_an_output_cap_and_the_combination_hides_the_sections(llm):
    llm.module.summarize_episode(episode(sentences(600)), podcast(), None, False, language="deutsch")
    assert set(llm.caps) == {llm.module.SUMMARY_MAX_TOKENS}
    assert "Erwähne keine Abschnitte" in llm.calls[-1]
    llm.caps.clear()
    llm.module.categorization_material(sentences(600))
    assert set(llm.caps) == {llm.module.CATEGORIES_MAX_TOKENS}


def test_analysis_requests_run_at_temperature_zero(llm):
    """Same transcript, prompt and model give a comparable result (#50)."""
    llm.module.summarize_episode(episode(sentences(600)), podcast(), None, False, language="deutsch")
    llm.module.categorization_material(sentences(600))
    llm.module.summarize_speaker_opinion("Anna", sentences(30), "Die Folge.", language="deutsch")
    assert llm.temperatures and set(llm.temperatures) == {0.0}


def test_check_cleans_each_reply_against_the_text_it_was_built_from():
    seen = []

    def check(source, reply):
        seen.append(source)
        return reply.replace("Ergebnis", "Geprüft")

    text = sentences(600)
    result = chunking.map_reduce(
        text, single=lambda t: f"GANZ\n{t}", section=lambda t, i, n: f"TEIL {i}/{n}\n{t}",
        combine=lambda parts: "ZUSAMMEN\n" + "\n".join(parts), ask=Recorder(), context=4096, check=check)
    assert result.startswith("Geprüft")
    assert seen[-1] == text and all(s in text for s in seen) and len(set(seen)) > 2  # sections, then the whole
