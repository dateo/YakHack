import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def jc():
    spec = importlib.util.spec_from_file_location("judge_control_test", ROOT / "benchmarks" / "judge_control.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SEGMENTS = [{"text": t, "start": i, "end": i + 1} for i, t in enumerate([
    "Der blaue Balken ist relativ groß.",
    "87 Prozent der Befragten wollen eine E-ID vom Staat, nur zwei Prozent von privaten Unternehmen.",
    "Ist die E-ID ein Bedürfnis? 43 Prozent sagen ja.",
])]


def test_anchors_find_passages_across_spellings(jc):
    assert jc.find_passages(["wollen eine e id vom staat"], SEGMENTS) == [1]
    assert jc.find_passages(["gibt es nicht|ein bedürfnis", "wollen eine e id"], SEGMENTS) == [1, 2]
    assert jc.find_passages(["gibt es nicht"], SEGMENTS) is None


def test_a_planted_error_counts_as_caught_only_when_rejected(jc):
    false = {"kind": "swapped numbers", "text": "Nur 2 Prozent wollen eine E-ID vom Staat.", "anchors": ["wollen eine e id vom staat"]}
    true = {"kind": "true", "text": "87 Prozent wollen eine E-ID vom Staat.", "anchors": ["wollen eine e id vom staat"]}
    asked = []

    def judge(verdict):
        def ask(prompt):
            asked.append(prompt)
            return f'{{"verdict": "{verdict}", "confidence": 0.8}}'
        return ask

    caught = jc.run_control(false, SEGMENTS, judge("contradicts"))
    assert (caught["status"], caught["right"], caught["cited"]) == ("contradicted", True, [1])
    assert "[2]" in asked[0] and "Nur 2 Prozent" in asked[0]
    assert jc.run_control(false, SEGMENTS, judge("supports"))["right"] is False
    assert jc.run_control(true, SEGMENTS, judge("supports"))["right"] is True
    missing = jc.run_control({**true, "anchors": ["nirgends"]}, SEGMENTS, judge("supports"))
    assert missing["right"] is None
    assert jc.summarize([caught, missing]) == "true supported 0 of 0; false caught 1 of 1; 1 anchors missing"


def test_controls_are_single_sentences_with_anchors(jc):
    for control in jc.SWISS + jc.AMI:
        assert control["anchors"] and control["text"].endswith(".")
        assert control["kind"] == "true" or control["kind"] in {
            "swapped numbers", "changed number", "changed fact", "wrong actor", "negation",
            "wrong purpose", "wrong status", "wrong source"}


def test_enough_distinct_controls_for_the_calibration_gate(jc):
    # benchmarks/calibration.py needs 100 pairs per judge; the two reference transcripts alone must reach it
    controls = jc.SWISS + jc.AMI
    assert len(controls) >= 100
    assert len({c["text"] for c in controls}) == len(controls)
    true = sum(c["kind"] == "true" for c in controls)
    assert 0.4 <= true / len(controls) <= 0.6


def test_each_control_stays_one_statement(jc):
    from runner.statements import split_statements

    for control in jc.SWISS + jc.AMI:
        text = control["text"].rstrip(".") + " [1]."
        assert len(split_statements(text)) == 1, control["text"]
