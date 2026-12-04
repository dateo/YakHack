from runner.languages import normalize_language, output_language


def test_output_language_names_the_language_and_asks_in_it():
    assert output_language("de") == ("Deutsch", "Schreibe deine Antwort auf Deutsch.")
    for configured in ("en", "english", "en-US", "Englisch"):
        name, write_in = output_language(configured)
        assert name == "Englisch"
        assert write_in.startswith("Write your answer in English")
    assert output_language(None)[0] == "Deutsch"
    assert output_language("sv") == ("sv", "Schreibe deine Antwort auf sv (Sprachcode sv).")


def test_transcription_still_offers_normalize_language():
    from runner.transcription_service import normalize_language as reexported

    assert reexported is normalize_language


def test_summary_prompts_end_with_the_language_instruction():
    import summarization

    full = summarization.build_podcast_summary_prompt("info", "", "[1] A: hi", "en", False)
    assert "auf Englisch" in full and "auf En." not in full
    assert full.rstrip().endswith("even though these instructions are in German.")
    for prompt in (summarization.summary_section_prompt("h", "[1] A: hi", 1, 2, "en"),
                   summarization.summary_combine_prompt("h", ["x"], "en")):
        assert prompt.rstrip().endswith("even though these instructions are in German.")
    assert summarization.build_podcast_summary_prompt("info", "", "[1] A: hi", "deutsch", False).rstrip().endswith(
        "Schreibe deine Antwort auf Deutsch.")
