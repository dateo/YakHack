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


def test_one_check_per_statement_reads_the_cited_passages_together():
    ask, asked = run_with(["supports"])
    supported = st.build_statements("Das Parlament stellt sich gegen die Mehrheit [1, 2].", SEGMENTS, ask)[0]
    assert supported["status"] == "supported" and len(asked) == 1
    assert supported["support"] == {"verdict": "supports", "confidence": 0.8}
    prompt = asked[0]
    assert "[1] Anna: 87 Prozent" in prompt and "[2] Ben: Das Parlament" in prompt
    assert prompt.index("[1] Anna") < prompt.index("[2] Ben") < prompt.index("Claim: Das Parlament stellt sich")


@pytest.mark.parametrize("verdict, status", [("not_addressed", "unsupported"), ("contradicts", "contradicted")])
def test_verdict_decides_the_status(verdict, status):
    ask, _ = run_with([verdict])
    assert st.build_statements("Noser stimmte zu [4].", SEGMENTS, ask)[0]["status"] == status


def test_neighbouring_passages_are_read_as_context():
    ask, asked = run_with(["supports"])
    st.build_statements("Das Parlament will eine private Lösung [2].", SEGMENTS, ask)
    assert "[1] Anna: 87 Prozent" in asked[0]  # the passage before the cited one
    assert st.context_indices([1], 4) == [0, 1, 2] and st.context_indices([0, 3], 4) == [0, 1, 2, 3]


def test_uncited_statements_are_not_sent_to_the_check():
    ask, asked = run_with(["supports"])
    assert st.build_statements("Ohne Beleg.", SEGMENTS, ask)[0]["status"] == "uncited" and asked == []


def test_a_failing_check_leaves_the_statement_unchecked_and_long_passages_are_cut():
    def fail(prompt):
        raise RuntimeError("server down")

    statement = st.build_statements("Alles hängt zusammen [1, 2, 4].", SEGMENTS, fail)[0]
    assert statement["status"] == "unchecked" and statement["support"]["verdict"] == "unchecked"
    asked = []
    st.build_statements("Alles hängt zusammen [1, 2, 4].", SEGMENTS, lambda p: asked.append(p) or "{}", max_chars=60)
    assert "[1] Anna" in asked[0] and "[4] Carla" not in asked[0]


def test_quotes_may_run_over_passage_boundaries_and_titles_are_not_quotes():
    segments = [{"text": 'Ihr Fazit war: "Burn it with'}, {"text": 'fire." Das war deutlich.'}]
    across = st.build_statements('Das Fazit war „Burn it with fire“ [1].', segments)[0]
    assert across["quote_check"]["status"] == "passed"  # the next passage completes the quote
    titled = st.build_statements('Die Folge „Schweiz: Netzpolitik“ handelt davon [1].', segments,
                                 titles=["Schweiz: Netzpolitik zwischen Bodensee und Matterhorn"])[0]
    assert titled["quote_check"]["status"] == "none"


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
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "0")  # the fake judge decides by what one neighbour shows
    text, found = summarization.summarize_episode_with_statements(
        {"segments": SEGMENTS}, PodcastEntry(podcast_name="Netzpolitik"), None, True, language="deutsch")

    assert text == "Die Mehrheit will eine staatliche E-ID. Noser stimmte dafür."
    assert [s["status"] for s in found] == ["supported", "unsupported"]
    summary_prompt = prompts[0][0]
    assert "[1] Anna: 87 Prozent" in summary_prompt and "Belege jeden Satz" in summary_prompt
    assert all(kw.get("temperature") == 0.0 for _, kw in prompts)
    assert summarization.summarize_episode({"segments": SEGMENTS}, PodcastEntry(podcast_name="N"), None, True) == text



@pytest.mark.parametrize("metadata, expected", [
    (None, ["Netzpolitik"]),
    ("Titel: Schweiz", ["Netzpolitik", "Titel: Schweiz"]),  # a plain string: str.title is a method, not a title
])
def test_quotable_titles(metadata, expected):
    import summarization
    from runner.models import PodcastEntry

    assert summarization.quotable_titles(PodcastEntry(podcast_name="Netzpolitik"), metadata) == expected
    episode = type("Meta", (), {"title": "E-ID im Parlament"})()
    assert summarization.quotable_titles(PodcastEntry(podcast_name="Netzpolitik"), episode) == ["Netzpolitik", "E-ID im Parlament"]


def test_summary_with_a_string_description_runs_through(monkeypatch):
    from types import SimpleNamespace

    import summarization
    from runner.models import PodcastEntry

    reply = 'Die Folge \u201eSchweiz\u201c handelt von der E-ID [1].'
    monkeypatch.setattr(summarization, "get_llm_client", lambda: SimpleNamespace(
        complete=lambda prompt, **kw: '{"verdict": "supports"}' if prompt.startswith("You check") else reply))
    text, found = summarization.summarize_episode_with_statements(
        {"segments": SEGMENTS}, PodcastEntry(podcast_name="Netzpolitik"), "Titel: Schweiz", False)
    assert found[0]["status"] == "supported" and found[0]["quote_check"]["status"] == "none"


def test_gemma3_judges_by_default_and_qwen_draws_a_warning(monkeypatch, caplog):
    monkeypatch.delenv("SUPPORT_CHECK_MODEL", raising=False)
    assert st.judge_model() == "gemma3:4b"
    assert st.judge_model({"SUPPORT_CHECK_MODEL": "llama3.1:70b"}) == "llama3.1:70b"
    st._warned.clear()
    with caplog.at_level("WARNING"):
        assert st.judge_model({"SUPPORT_CHECK_MODEL": "qwen3-it:4b"}) == "qwen3-it:4b"
    assert "judged unreliably" in caplog.text and "gemma3:4b" in caplog.text


def test_the_check_runs_on_the_judge_model_not_the_summary_model(monkeypatch):
    from types import SimpleNamespace

    import summarization
    from runner.models import PodcastEntry

    calls = []

    def complete(prompt, model=None, **kwargs):
        calls.append((prompt.startswith("You check"), model))
        return '{"verdict": "supports"}' if prompt.startswith("You check") else "Die E-ID kommt [1]."

    monkeypatch.setattr(summarization, "get_llm_client", lambda: SimpleNamespace(complete=complete))
    monkeypatch.setenv("SUPPORT_CHECK_MODEL", "gemma3:4b")
    summarization.summarize_episode_with_statements({"segments": SEGMENTS}, PodcastEntry(podcast_name="N"), None,
                                                    False, model="qwen3-it:4b")
    assert calls == [(False, "qwen3-it:4b"), (True, "gemma3:4b")]


# --- citation snapping -------------------------------------------------------------

SUBTITLES = [{"text": t} for t in [
    "erarbeitet. Das Äquivalent in Deutschland wäre etwa der Ausschuss. Wir hatten auch",
    "einige Unterstützer. Das sind Parlamentarier, die haben unsere Anliegen",
    "nach einer staatlichen und nicht privaten E-ID unterstützt. Die Unterstützung war",
    "allerdings zu knapp. Die Parlamentsmehrheit hat gesagt: Uns ist das",
    "egal, wir wollen eine private Lösung mit diesem Swisser-Konsortium.",
]]
CLAIM = "Die Unterstützung war allerdings zu knapp [1, 2]."


def test_a_near_miss_citation_is_found_and_read_by_the_check():
    """The real case from the comparison: the model cited two passages too early."""
    assert st.snap_candidates(st.strip_citations(CLAIM), [0, 1], SUBTITLES, st.lexical_similarity, 3) == [3]
    ask, asked = run_with(["supports"])
    statement = st.build_statements(CLAIM, SUBTITLES, ask)[0]
    assert "[4] allerdings zu knapp" in asked[0]  # snapped, and [3] comes along as its neighbour
    assert statement["status"] == "supported"
    assert [(e["segment_index"], e.get("snapped", False)) for e in statement["evidence"]] == [(0, False), (1, False), (3, True)]


def test_snapped_passages_stay_out_of_the_evidence_when_the_check_does_not_support():
    ask, _ = run_with(["not_addressed"])
    statement = st.build_statements(CLAIM, SUBTITLES, ask)[0]
    assert [e["segment_index"] for e in statement["evidence"]] == [0, 1]


def test_snapping_can_be_switched_off_and_needs_a_better_match(monkeypatch):
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "0")  # the wider context would show [4] anyway
    ask, asked = run_with(["not_addressed"])
    st.build_statements(CLAIM, SUBTITLES, ask, snap_window=0)
    assert "[4] allerdings" not in asked[0]
    assert st.snap_candidates("Völlig anderes Thema ohne Bezug.", [0], SUBTITLES, st.lexical_similarity, 3) == []
    # a nearby passage that matches only as well as the cited one is no reason to look further
    assert st.snap_candidates("Die Unterstützer [2].", [1], SUBTITLES, st.lexical_similarity, 3) == []


def test_similarity_failures_mean_no_snapping():
    def broken(statement, texts):
        raise RuntimeError("no model")

    assert st.snap_candidates("Unterstützung zu knapp.", [0], SUBTITLES, broken, 3) == []


def test_embedding_similarity_falls_back_to_word_overlap(monkeypatch):
    monkeypatch.setenv("SUPPORT_SNAP_EMBEDDINGS", "off")
    texts = [s["text"] for s in SUBTITLES]
    assert st.embedding_similarity("Die Unterstützung war knapp.", texts) == st.lexical_similarity("Die Unterstützung war knapp.", texts)


def test_short_replies_are_never_snapped():
    """AMI run: "'Kay", "Sure" and "A beagle" were added as sources because a short text scores by chance."""
    replies = [{"text": "Okay uh we now need to discuss the project finance"}, {"text": "Sure"}, {"text": "'Kay"},
               {"text": "Project finance means we sell it for twenty five Euro"}]
    def chance(statement, texts):
        return [0.9 if len(t.split()) < 3 else 0.2 for t in texts]

    assert st.snap_candidates("The project finance is discussed.", [0], replies, chance, 3) == []
    assert st.snap_candidates("The project finance is discussed.", [0], replies, st.lexical_similarity, 3) == []


# --- context by length -------------------------------------------------------------

PARAKEET = [{"text": t} for t in [
    "Okay, uh we now need to discuss the project finance.",
    "Um",
    "So according to the brief, um we're gonna be selling this remote control for twenty five euro. Um and we're",
    "Aiming to make",
    "Fifte million euro.",
    "Um so we're gonna be So in this one and international scale.",
    "And uh we don't want it to cost any more than uh twelve fifty euros.",
]]


def test_short_segments_get_context_until_enough_words(monkeypatch):
    """Parakeet split one sentence over three segments; one neighbour on each side missed 'fifty million'."""
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "20")
    assert st.context_indices([2], len(PARAKEET)) == [1, 2, 3]  # without segments: neighbours only
    assert st.context_indices([2], len(PARAKEET), segments=PARAKEET) == [0, 1, 2, 3, 4, 5, 6]
    assert st.context_indices([2], len(PARAKEET), segments=PARAKEET, min_words=0) == [1, 2, 3]


def test_long_segments_keep_one_neighbour(monkeypatch):
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "20")
    long = [{"text": " ".join(["wort"] * 40)} for _ in range(7)]
    assert st.context_indices([3], 7, segments=long) == [2, 3, 4]


def test_context_never_reaches_further_than_six_passages(monkeypatch):
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "1000")
    tiny = [{"text": "ja"} for _ in range(30)]
    assert st.context_indices([15], 30, segments=tiny) == list(range(9, 22))


def test_one_neighbour_by_default_and_wider_when_set(monkeypatch):
    monkeypatch.delenv("SUPPORT_CONTEXT_WORDS", raising=False)
    assert st.context_indices([2], len(PARAKEET), segments=PARAKEET) == [1, 2, 3]


def test_the_check_reads_the_wider_context(monkeypatch):
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "20")
    ask, asked = run_with(["supports"])
    st.build_statements("They aim to make fifty million euro [3].", PARAKEET, ask)
    assert "Fifte million euro." in asked[0]


def test_chat_passages_are_not_read_as_one_transcript(monkeypatch):
    monkeypatch.setenv("SUPPORT_CONTEXT_WORDS", "20")
    ask, asked = run_with(["supports"])
    st.build_statements("They aim to make fifty million euro [3].", PARAKEET, ask, consecutive=False)
    assert "Fifte million euro." not in asked[0] and "Aiming to make" in asked[0]


def test_passage_numbers_reads_the_marks_of_a_section_joined_into_one_line():
    section = "[530] Erik: Die E-ID soll dezentral sein. [531] Kire: Wie in Island? [5xx] nein [532] Erik: Ja."
    assert st.passage_numbers(section) == {530, 531, 532}
    assert st.passage_numbers(st.numbered_passages(SEGMENTS)) == {1, 2, 4}


def test_fix_citations_repairs_a_dropped_leading_digit_and_drops_the_rest():
    shown = {530, 531, 532, 541}
    text, repaired, dropped = st.fix_citations("Dezentral [32]. Island [531, 41]. Dank [58]. Ganz [530-532].", shown)
    assert text == "Dezentral [532]. Island [531, 541]. Dank. Ganz [530, 531, 532]."
    assert (repaired, dropped) == (2, 1)


def test_fix_citations_drops_numbers_that_match_more_than_one_passage():
    text, repaired, dropped = st.fix_citations("Etwas [31].", {131, 231})
    assert (text, repaired, dropped) == ("Etwas.", 0, 1)


def test_fix_citations_leaves_text_alone_without_known_passages():
    assert st.fix_citations("Etwas [3].", set()) == ("Etwas [3].", 0, 0)


def test_start_up_hint_for_the_small_judge_on_a_big_machine(tmp_path):
    from runner import statements as st

    hint = st.judge_hint("gemma3:4b", 64.0, {})
    assert "39 of 51 planted false statements (76 %)" in hint and "gemma3:12b (50 of 51" in hint
    assert "SUPPORT_CHECK_MODEL=gemma3:12b" in hint
    assert st.judge_hint("gemma3:4b", 16.0, {}) is None  # too little memory for 12B
    assert st.judge_hint("gemma3:12b", 64.0, {}) is None
    assert st.judge_hint("llama3.1:8b", 64.0, {}) is None  # not measured: no claim
    assert st.judge_hint("gemma3:4b", 64.0, {"SUPPORT_CHECK": "off"}) is None
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       65536000 kB\nMemFree: 1 kB\n")
    assert round(st.total_ram_gb(str(meminfo))) == 62
    assert st.total_ram_gb(str(tmp_path / "missing")) == 0.0


def test_hint_and_setup_wizard_agree():
    from runner import statements as st
    from setup_wizard import plan

    assert (st.LARGE_JUDGE, st.LARGE_JUDGE_RAM_GB) == (plan.LARGE_JUDGE, plan.LARGE_JUDGE_RAM_GB)
