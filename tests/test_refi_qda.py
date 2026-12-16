"""REFI-QDA export (.qdpx): valid against the QDA-XML schema, selections on the right words (#54, slice 3)."""
import asyncio
import io
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from runner.refi_qda import NAMESPACE, episode_text, final_codes, project_xml, qdpx
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, SEGMENTS, FakeLibrary, runner  # noqa: F401 - the coding runner fixture

SCHEMA = Path(__file__).parent / "fixtures" / "refi_qda" / "Project-mrt2019.xsd"
NS = {"q": NAMESPACE}
DOC = {"project_id": "p1", "title": "E-ID & Vertrauen", "research_question": "Why a state e-ID?"}
RUN = {"run_id": "r1", "version": 1, "model": "gemma3:12b", "prompt_version": "coding-4"}
EPISODE = {"episode_id": "ep1", "podcast_name": "Newsroom Daily", "title": "Folge <1>", "published_at": "2019-05-01",
           "segments": SEGMENTS}
UNITS = [
    {"unit_id": "ep1:1", "episode_id": "ep1", "segment_ids": ["ep1:1", "ep1:2"], "status": "coded", "start": 4.0, "end": 12.0,
     "text": "Das Vertrauen liegt beim Staat. Nicht bei Konzernen.",
     "speaker": "Ben", "created_at": "2026-12-02T10:00:00+00:00", "category_ids": ["c1"],
     "codes": [{"category_id": "c1", "category_name": "Trust in the state", "quote": "Das Vertrauen liegt beim Staat",
                "confidence": 0.9}]},
    {"unit_id": "ep1:4", "episode_id": "ep1", "segment_ids": ["ep1:4"], "status": "coded", "start": 15.0, "text": "Was kostet das?",
     "speaker": "Anna", "created_at": "2026-12-02T10:00:00+00:00", "category_ids": ["c1"],
     "codes": [{"category_id": "c1", "category_name": "Trust in the state", "quote": "Was kostet das?", "confidence": 0.4}]},
    {"unit_id": "ep1:0", "episode_id": "ep1", "segment_ids": ["ep1:0"], "status": "coded", "start": 0.0, "category_ids": [],
     "codes": []},
]
REVIEWS = {
    "ep1:1": {"reviewer": "anna", "reviewed_at": "2026-12-02T11:00:00+00:00", "decisions": [
        {"category_id": "c1", "verdict": "accepted", "reason": ""},
        {"category_id": "c2", "verdict": "added", "reason": "Nicht bei Konzernen."}]},
    "ep1:4": {"reviewer": "anna", "reviewed_at": "2026-12-02T11:00:00+00:00", "decisions": [
        {"category_id": "c1", "verdict": "rejected", "reason": "A question about cost."}]},
}


def build():
    return project_xml(DOC, RUN, CATEGORIES, UNITS, REVIEWS, {"ep1": EPISODE}, yakhack_version="1.4.0",
                       now="2026-12-03T09:00:00+00:00")


def test_the_project_is_valid_qda_xml():
    xmlschema = pytest.importorskip("xmlschema", reason="pip install -r requirements-dev.txt")
    xml, _ = build()
    xmlschema.XMLSchema(str(SCHEMA)).validate(xml)


def test_codes_users_and_selections_on_the_right_words():
    xml, files = build()
    root = ET.fromstring(xml)
    assert root.get("name") == "E-ID & Vertrauen" and root.get("origin") == "YakHack 1.4.0"
    codes = root.findall("q:CodeBook/q:Codes/q:Code", NS)
    assert [c.get("name") for c in codes] == ["Trust in the state", "Distrust of companies"]
    assert "Coding rule: Explicit only." in codes[0].find("q:Description", NS).text
    users = {u.get("name") for u in root.findall("q:Users/q:User", NS)}
    assert users == {"YakHack AI (gemma3:12b)", "anna"}

    source = root.find("q:Sources/q:TextSource", NS)
    text = files[source.get("plainTextPath").replace("internal://", "sources/")]
    assert text.startswith("Newsroom Daily: Folge <1>\n\n[0:00] Anna: Willkommen zur Sendung.\n")
    selections = source.findall("q:PlainTextSelection", NS)
    assert len(selections) == 1  # ep1:4's only code was rejected; ep1:0 had none
    selected = text[int(selections[0].get("startPosition")):int(selections[0].get("endPosition"))]
    assert selected.startswith("Das Vertrauen liegt beim Staat.") and selected.endswith("Nicht bei Konzernen.")
    code_by_guid = {c.get("guid"): c.get("name") for c in codes}
    user_by_guid = {u.get("guid"): u.get("name") for u in root.findall("q:Users/q:User", NS)}
    codings = [(code_by_guid[c.find("q:CodeRef", NS).get("targetGUID")], user_by_guid[c.get("creatingUser")])
               for c in selections[0].findall("q:Coding", NS)]
    assert codings == [("Trust in the state", "YakHack AI (gemma3:12b)"), ("Distrust of companies", "anna")]
    assert 'Trust in the state: "Das Vertrauen liegt beim Staat" (0.9)' in selections[0].find("q:Description", NS).text


def selected_texts(segments):
    xml, files = project_xml(DOC, RUN, CATEGORIES, UNITS[:1], {}, {"ep1": {**EPISODE, "segments": segments}})
    source = ET.fromstring(xml).find("q:Sources/q:TextSource", NS)
    text = next(iter(files.values()))
    return [text[int(s.get("startPosition")):int(s.get("endPosition"))] for s in source.findall("q:PlainTextSelection", NS)], xml


def test_after_a_new_transcription_codes_stay_on_their_words_or_are_left_out():
    # one more segment at the start: every id now names the segment before
    moved = [{"segment_id": "ep1:0", "speaker": "Anna", "start": 0.0, "end": 1.0, "text": "Hallo."}] + [
        {**s, "segment_id": f"ep1:{i + 1}"} for i, s in enumerate(SEGMENTS)]
    texts, xml = selected_texts(moved)
    assert len(texts) == 1 and texts[0].startswith("Das Vertrauen") and texts[0].endswith("Nicht bei Konzernen.")
    assert "Left out" not in xml
    texts, xml = selected_texts([{**s, "text": s["text"].replace("Staat", "Start")} for s in SEGMENTS])
    assert texts == [] and "Left out: 1 coded passage(s)" in xml


def test_guids_are_stable_and_the_zip_holds_everything():
    assert build()[0] == build()[0]
    archive = zipfile.ZipFile(io.BytesIO(qdpx(DOC, RUN, CATEGORIES, UNITS, REVIEWS, {"ep1": EPISODE})))
    names = archive.namelist()
    assert names[0] == "project.qde" and len(names) == 2 and names[1].startswith("sources/")


def test_spans_and_final_codes():
    text, spans = episode_text(EPISODE)
    start, end = spans["ep1:1"]
    assert text[start:end] == "Das Vertrauen liegt beim Staat."
    assert final_codes(UNITS[1], REVIEWS["ep1:4"]) == []
    assert final_codes(UNITS[0], None) == [("c1", "ai")]


def test_api_exports_qdpx(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound
    from test_coding import NotFound

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    projects = AnalysisProjects(lambda: client)
    launched = []
    library = FakeLibrary()
    library.get_episode = lambda episode_id: {**EPISODE, "episode_id": episode_id}
    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "get_library_service", lambda: library)
    monkeypatch.setattr(api_server, "_launch", launched.append)
    pid = projects.create({"title": "E-ID", "research_question": "Why?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    run_id = api.post(f"/analysis/projects/{pid}/runs", headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    asyncio.run(launched.pop())

    response = api.get(f"/analysis/projects/{pid}/runs/{run_id}/export.qdpx", headers=as_("news-viewer"))
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].endswith('.qdpx"')
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    root = ET.fromstring(archive.read("project.qde"))
    assert len(root.findall(".//q:PlainTextSelection", NS)) == 2  # the two units the fake judge coded
    assert api.get(f"/analysis/projects/{pid}/runs/{run_id}/export.qdpx", headers=as_("lab-editor")).status_code == 404
