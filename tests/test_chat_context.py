"""Unit tests for YakHack#7: context construction for chat answers."""
import pytest

from runner.chat_context import SYSTEM_PROMPT, build_context, build_messages, format_timestamp


def _segment(text, speaker="Weber", start=754.4, end=782.0, **extra):
    base = {
        "segment_id": f"seg-{start}",
        "episode_id": "ep-1",
        "podcast_name": "Brandt & Weber",
        "episode_title": "Folge 42",
        "speaker": speaker,
        "start": start,
        "end": end,
        "text": text,
        "score": 0.9,
    }
    base.update(extra)
    return base


@pytest.mark.parametrize("seconds,expected", [(0, "0:00"), (12.0, "0:12"), (754.4, "12:34"), (3725, "1:02:05"), (None, "0:00")])
def test_format_timestamp(seconds, expected):
    assert format_timestamp(seconds) == expected


def test_passages_carry_speaker_and_timestamps_and_are_numbered_in_relevance_order():
    """AC: include speaker names and timestamps in the context."""
    context = build_context([
        _segment("Erste Aussage.", speaker="Weber", start=754.4, end=782.0),
        _segment("Zweite Aussage.", speaker="Brandt", start=12, end=30),
    ])

    assert context.text == (
        "[1] Brandt & Weber · Folge 42 · Weber · 12:34–13:02\nErste Aussage.\n\n"
        "[2] Brandt & Weber · Folge 42 · Brandt · 0:12–0:30\nZweite Aussage."
    )
    assert [s["number"] for s in context.sources] == [1, 2]
    assert [s["speaker"] for s in context.sources] == ["Weber", "Brandt"]


def test_context_stays_within_the_character_budget():
    """AC: limit total context size to avoid exceeding model token limits."""
    segments = [_segment("x" * 400, start=i * 60) for i in range(20)]

    context = build_context(segments, max_chars=1500)

    assert len(context.text) <= 1500
    assert 1 <= len(context.sources) < 20
    assert context.text.count("\n\n") == len(context.sources) - 1


def test_first_passage_is_shortened_rather_than_dropped():
    context = build_context([_segment("y" * 5000)], max_chars=300)

    assert len(context.sources) == 1
    assert len(context.text) <= 300
    assert context.text.endswith("…")


def test_segments_without_text_are_skipped_and_whitespace_is_collapsed():
    context = build_context([_segment("   "), _segment("Zeile eins\n  Zeile   zwei")])

    assert len(context.sources) == 1
    assert context.sources[0]["number"] == 1
    assert context.sources[0]["text"] == "Zeile eins Zeile zwei"


def test_missing_speaker_is_named_as_unknown():
    context = build_context([_segment("Text", speaker="")])

    assert "Unknown speaker" in context.text


def test_no_segments_gives_an_empty_context():
    assert build_context([]).empty


def test_build_messages_returns_single_prompt_ready_for_the_model():
    """AC: return a single prompt ready for the model (system rules + one user turn)."""
    context = build_context([_segment("Aussage.")])

    messages = build_messages("  Was sagt Weber?  ", context)

    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert messages[1]["content"].startswith("Transcript passages:\n\n[1] ")
    assert messages[1]["content"].endswith("\n\nQuestion: Was sagt Weber?")
