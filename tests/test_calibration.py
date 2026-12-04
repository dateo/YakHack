import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def cal():
    spec = importlib.util.spec_from_file_location("calibration_test", ROOT / "benchmarks" / "calibration.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wilson_matches_the_web_ui(cal):
    # web/src/lib/analysis.ts shareText: "12 of 40 (30 %, 95 % CI 18–45 %)"
    low, high = cal.wilson(12, 40)
    assert round(low, 3) == 0.181 and round(high, 3) == 0.454
    assert cal.wilson(0, 0) == (None, None)
    assert cal.wilson(5, 5)[1] == 1.0


def test_reliability_bins_ratings(cal):
    pairs = [(0.95, True), (0.9, False), (1.0, True), (0.85, True), (0.3, False)]
    rows = {r["bin"]: r for r in cal.reliability(pairs)}
    assert list(rows) == ["below 0.5", "0.8–0.9", "0.9–1.0"]
    top = rows["0.9–1.0"]
    assert (top["n"], top["right"], round(top["mean"], 3)) == (3, 2, 0.95)
    assert round(top["high"], 3) == 0.939 and not top["covered"]  # 2 of 3 right never supports 0.95
    assert rows["0.8–0.9"]["covered"]


def test_brier_and_ece(cal):
    assert cal.brier([]) is None and cal.ece([]) is None
    assert cal.brier([(1.0, True), (0.0, False)]) == 0
    assert cal.brier([(0.5, True), (0.5, False)]) == 0.25
    # one bin: mean rating 0.9, share right 0.5
    assert cal.ece([(0.9, True), (0.9, False)]) == pytest.approx(0.4)


def test_gate(cal):
    assert cal.gate([(0.9, True)] * 50).startswith("too few pairs (50 of 100)")
    assert cal.gate([(0.9, True)] * 90 + [(0.9, False)] * 10) == "calibrated"
    overconfident = cal.gate([(0.92, True)] * 76 + [(0.92, False)] * 24)
    assert overconfident.startswith("not calibrated: ECE 0.160")
    assert "outside the interval in 0.9–1.0" in overconfident


REPORT = """# Negative control for the support check, 2026-12-01

| Judge | Case | Result | Time |
|---|---|---|---|
| npu-gemma3 | swiss-10min | true supported 1 of 1; false caught 1 of 2 | 44 s |

## swiss-10min · npu-gemma3

- right · true · supported 0.95 · Ein früheres E-ID-Projekt des Bundes ist gescheitert.
    - [3] “Das Projekt ist gescheitert.”
- **wrong** · wrong number · supported 0.90 · 78 Prozent wollen eine E-ID.
- right · negation · quote failed 0.70 · Das Projekt war ein Erfolg.
- anchor missing · true · anchor missing · Nicht gefunden.

## ami-10min · ollama-gemma3-12b

- right · wrong actor · contradicted 1.00 · Der Designer eröffnet das Meeting.
"""


def test_pairs_from_a_negative_control_report(cal):
    assert cal.pairs_from_report(REPORT) == {
        "npu-gemma3": [(0.95, True), (0.9, False), (0.7, True)],
        "ollama-gemma3-12b": [(1.0, True)],
    }


def test_pairs_from_reviewed_statements(cal):
    rows = [
        {"check": "supported", "check_confidence": "0.9", "review": "accepted", "judge_model": "gemma3:4b"},
        {"check": "supported", "check_confidence": "0.95", "review": "rejected", "judge_model": "gemma3:4b"},
        {"check": "contradicted", "check_confidence": "0.8", "review": "rejected", "judge_model": "gemma3:4b"},
        {"check": "unsupported", "check_confidence": "0.6", "review": "accepted", "judge_model": ""},
        {"check": "supported", "check_confidence": "0.9", "review": "open", "judge_model": "gemma3:4b"},
        {"check": "supported", "check_confidence": "0.9", "review": "corrected", "judge_model": "gemma3:4b"},
        {"check": "uncited", "check_confidence": "", "review": "rejected", "judge_model": "gemma3:4b"},
        {"check": "supported", "check_confidence": "90", "review": "accepted", "judge_model": "gemma3:4b"},
    ]
    assert cal.pairs_from_statements(rows) == {
        "gemma3:4b": [(0.9, True), (0.95, False), (0.8, True)],
        "unknown judge": [(0.6, False)],
    }


def test_pairs_from_reviewed_codings(cal):
    rows = [
        {"confidence": "0.9", "review": "accepted", "model": "gemma3:12b"},
        {"confidence": "0.7", "review": "rejected", "model": "gemma3:12b"},
        {"confidence": "", "review": "added", "model": ""},
        {"confidence": "0.8", "review": "open", "model": "gemma3:12b"},
        {"confidence": "0.85", "review": "not decided", "model": "gemma3:12b"},
    ]
    assert cal.pairs_from_codings(rows) == {"gemma3:12b": [(0.9, True), (0.7, False)]}


def test_report_section_names_the_gate(cal):
    lines = cal.section("Support check · test", [(0.92, True)] * 3 + [(0.92, False)])
    text = "\n".join(lines)
    assert "**too few pairs (4 of 100).**" in text
    assert "| 0.9–1.0 | 4 | 0.92 | 3 | 75 % (30 %–95 %) | yes |" in text
    assert cal.section("empty", [])[-2] == "No pairs."


def test_reads_both_export_delimiters_and_quoted_newlines(cal):
    comma = '﻿check,check_confidence,review,judge_model\nsupported,0.9,accepted,gemma3:4b\n'
    semicolon = 'check;check_confidence;review;judge_model\n"supported";"0,9";accepted;gemma3:4b\n'
    assert cal.read_csv(comma) == [{"check": "supported", "check_confidence": "0.9", "review": "accepted", "judge_model": "gemma3:4b"}]
    assert cal.pairs_from_statements(cal.read_csv(semicolon)) == {"gemma3:4b": [(0.9, True)]}
    quoted = 'quote,confidence,review,model\n"line one\nline two",0.8,rejected,m\n'
    assert cal.pairs_from_codings(cal.read_csv(quoted)) == {"m": [(0.8, False)]}


def test_reports_are_never_overwritten(cal, tmp_path):
    out = tmp_path / "2026-12-04-calibration.md"
    assert cal.free_path(out) == out
    out.write_text("earlier")
    assert cal.free_path(out).name == "2026-12-04-calibration-2.md"
