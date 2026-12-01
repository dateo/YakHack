"""Statements with proof: citations, quotes cut by YakHack, quote check, support check (#51)."""
import pytest

from runner import statements as st

SEGMENTS = [
    {"speaker_name": "Anna", "start": 0.0, "end": 4.0, "text": "87 Prozent wollen eine E-ID vom Staat."},
    {"speaker_name": "Ben", "start": 4.0, "end": 8.0, "text": "Das Parlament will trotzdem eine private Lösung."},
    {"speaker_name": "Anna", "start": 8.0, "end": 9.0, "text": ""},
    {"speaker_name": "Carla", "start": 9.0, "end": 14.0, "text": "Ruedi Noser hat im Ständerat dagegen gestimmt."},
]


def test_numbered_passages_skip_empty_segments_and_keep_their_numbers():
    text = st.numbered_passages(SEGMENTS)
    assert text.splitlines() == [
        "[1] Anna: 87 Prozent wollen eine E-ID vom Staat.",
        "[2] Ben: Das Parlament will trotzdem eine private Lösung.",
        "[4] Carla: Ruedi Noser hat im Ständerat dagegen gestimmt.",
    ]


@pytest.mark.parametrize("text, expected", [
    ("A kommt [3]. B auch. [4, 6] C nicht [7-9].", [("A kommt.", [3]), ("B auch.", [4, 6]), ("C nicht.", [7, 8, 9])]),
    ("## Überschrift\n- Ein Punkt [2].\n\nOhne Beleg.", [("Ein Punkt.", [2]), ("Ohne Beleg.", [])]),
    ("Zweimal [1] und [1, 2].", [("Zweimal und.", [1, 2])]),
])
def test_split_statements(text, expected):
    assert st.split_statements(text) == expected


def test_strip_citations_gives_readable_text():
    assert st.strip_citations("Die E-ID kommt [3]. Sie ist umstritten. [4, 6]") == "Die E-ID kommt. Sie ist umstritten."


def test_evidence_quotes_are_cut_from_the_transcript_and_invented_numbers_dropped():
    found = st.build_statements("Die Mehrheit will eine staatliche E-ID [1, 3, 99].", SEGMENTS)
    statement = found[0]
    assert [e["segment_index"] for e in statement["evidence"]] == [0]  # 3 is an empty segment, 99 does not exist
    assert statement["evidence"][0]["quote"] == "87 Prozent wollen eine E-ID vom Staat."
    assert statement["evidence"][0]["speaker"] == "Anna" and statement["evidence"][0]["start"] == 0.0
    assert statement["invented_citations"] == [3, 99]
    assert statement["status"] == "unchecked" and statement["review"] == {"status": "not_reviewed"}


def test_quote_check_catches_words_not_in_the_cited_passage():
    ok = st.build_statements('Anna sagt: „87 Prozent wollen eine E-ID vom Staat“ [1].', SEGMENTS)[0]
    assert ok["quote_check"]["status"] == "passed"
    bad = st.build_statements('Anna sagt: „alle wollen eine E-ID vom Staat“ [1].', SEGMENTS)[0]
    assert bad["quote_check"] == {"status": "failed", "missing": ["alle wollen eine E-ID vom Staat"]}
    assert bad["status"] == "quote_failed"


@pytest.mark.parametrize("reply, verdict, confidence", [
    ('{"verdict": "supports", "confidence": 0.9}', "supports", 0.9),
    ('Sure: {"verdict": "Not addressed", "confidence": "0.4"}', "not_addressed", 0.4),
    ("It contradicts the claim.", "contradicts", None),
    ("I cannot tell.", "unchecked", None),
    ('{"verdict": "supports", "confidence": 7}', "supports", 1.0),
])
def test_parse_support(reply, verdict, confidence):
    assert st.parse_support(reply) == {"verdict": verdict, "confidence": confidence}


def run_with(verdicts):
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return '{"verdict": "%s", "confidence": 0.8}' % verdicts.pop(0)

    return ask, asked


def test_support_check_decides_the_status():
    ask, asked = run_with(["not_addressed", "supports"])
    supported = st.build_statements("Das Parlament stellt sich gegen die Mehrheit [1, 2].", SEGMENTS, ask)[0]
    assert supported["status"] == "supported" and len(asked) == 2
    assert "Claim: Das Parlament stellt sich gegen die Mehrheit." in asked[0] and "(Anna)" in asked[0]

    ask, _ = run_with(["not_addressed"])
    assert st.build_statements("Noser stimmte zu [4].", SEGMENTS, ask)[0]["status"] == "unsupported"
    ask, _ = run_with(["contradicts"])
    assert st.build_statements("Noser stimmte zu [4].", SEGMENTS, ask)[0]["status"] == "contradicted"
    assert st.build_statements("Ohne Beleg.", SEGMENTS, ask)[0]["status"] == "uncited"


def test_support_check_is_capped_and_survives_failures():
    calls = []

    def ask(prompt):
        calls.append(prompt)
        raise RuntimeError("server down")

    statement = st.build_statements("Alles hängt zusammen [1, 2, 4].", SEGMENTS, ask, max_passages=2)[0]
    assert len(calls) == 2
    assert [e.get("support", {}).get("verdict") for e in statement["evidence"]] == ["unchecked", "unchecked", None]
    assert statement["status"] == "unchecked"


def test_support_check_can_be_switched_off():
    assert st.support_enabled({}) and not st.support_enabled({"SUPPORT_CHECK": "off"})



def test_summary_comes_back_readable_with_checked_statements(monkeypatch):
    from types import SimpleNamespace

    import summarization
    from runner.models import PodcastEntry

    prompts = []

    def complete(prompt, model=None, **kwargs):
        prompts.append((prompt, kwargs))
        if prompt.startswith("You check a claim"):
            return '{"verdict": "supports", "confidence": 0.9}' if "87 Prozent" in prompt else '{"verdict": "not_addressed"}'
        return "Die Mehrheit will eine staatliche E-ID [1]. Noser stimmte dafür [4]."

    monkeypatch.setattr(summarization, "get_llm_client", lambda: SimpleNamespace(complete=complete))
    monkeypatch.delenv("SUPPORT_CHECK", raising=False)
    text, found = summarization.summarize_episode_with_statements(
        {"segments": SEGMENTS}, PodcastEntry(podcast_name="Netzpolitik"), None, True, language="deutsch")

    assert text == "Die Mehrheit will eine staatliche E-ID. Noser stimmte dafür."
    assert [s["status"] for s in found] == ["supported", "unsupported"]
    summary_prompt = prompts[0][0]
    assert "[1] Anna: 87 Prozent" in summary_prompt and "Belege jeden Satz" in summary_prompt
    assert all(kw.get("temperature") == 0.0 for _, kw in prompts)
    assert summarization.summarize_episode({"segments": SEGMENTS}, PodcastEntry(podcast_name="N"), None, True) == text
