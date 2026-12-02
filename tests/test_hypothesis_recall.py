"""The recall of a hypothesis check against a list people made (#54)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("hypothesis_recall", ROOT / "benchmarks" / "hypothesis_recall.py")
recall_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recall_tool)


def test_times_and_lists(tmp_path):
    assert recall_tool.seconds("12:34") == 754 and recall_tool.seconds("1:02:05") == 3725 and recall_tool.seconds("7.5") == 7.5
    listed = tmp_path / "relevant.csv"
    listed.write_text("﻿episode_id;time\nep1;0:04\nep1;1:00\n\n", encoding="utf-8")
    assert recall_tool.read_list(listed) == [("ep1", 4.0), ("ep1", 60.0)]


def test_found_and_judged():
    passages = [{"episode_id": "ep1", "start": 6.0, "judgement": {"verdict": "supports"}},
                {"episode_id": "ep1", "start": 58.0, "judgement": {"verdict": "irrelevant"}},
                {"episode_id": "ep2", "start": 100.0, "judgement": {"verdict": "neutral"}}]
    result = recall_tool.recall([("ep1", 4.0), ("ep1", 60.0), ("ep1", 300.0)], passages, tolerance=5)
    assert (result["found"], result["judged"], result["missed"]) == (2, 1, [("ep1", 300.0)])
    assert round(result["recall"], 2) == 0.67
