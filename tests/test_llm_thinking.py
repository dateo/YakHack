"""Reasoning models' <think> blocks never reach summaries or answers."""
import pytest

from runner.llm import _ThinkFilter, strip_thinking


@pytest.mark.parametrize("text, expected", [
    ("<think>Let me see.</think>\n\nDie Folge handelt von X.", "Die Folge handelt von X."),
    ("  <think>\nmulti\nline\n</think>Antwort", "Antwort"),
    ("Keine Gedanken hier.", "Keine Gedanken hier."),
    ("Text mit <think>mitten drin</think> bleibt.", "Text mit <think>mitten drin</think> bleibt."),
    ("<think>never closed", ""),
])
def test_strip_thinking(text, expected):
    assert strip_thinking(text) == expected


def run(pieces):
    f = _ThinkFilter()
    return "".join(f.feed(p) for p in pieces) + f.flush()


def test_stream_filter_drops_a_leading_block_split_across_pieces():
    assert run(["<th", "ink>plan", "ning</th", "ink>\n", "Hallo", " Welt"]) == "Hallo Welt"


def test_stream_filter_passes_normal_text_at_once():
    f = _ThinkFilter()
    assert f.feed("Hallo") == "Hallo" and f.feed(" Welt") == " Welt"


def test_stream_filter_keeps_text_that_only_looks_like_a_tag_start():
    assert run(["<", "b>fett</b>"]) == "<b>fett</b>"
    assert run(["<th"]) == "<th"
    assert run(["<think>unfinished"]) == ""
