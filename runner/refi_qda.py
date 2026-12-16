"""
REFI-QDA project export (.qdpx) for MAXQDA, ATLAS.ti, NVivo, QualCoder (#54, slice 3).

A .qdpx file is a zip with project.qde, an XML document after the REFI-QDA project
schema (QDA-XML 1.0, urn:QDA-XML:project:1.0), and the sources it refers to. YakHack
writes:

- one plain-text source per episode of the run (sources/<guid>.txt): a header with
  podcast and episode, then one line per transcript segment, "[12:34] Speaker: text";
- the codebook of the run's codebook version: one code per category, its description
  holding definition, coding rule and anchor example;
- one text selection per coded unit, spanning its segments' text, with one coding per
  category that counts after review: the AI's codes minus the rejected ones, plus the
  categories reviewers added. The selection's description keeps the AI's quotes;
- users: the AI (with its model) and every reviewer, as the creators of the codings.

Positions are counted in characters of the plain text (Unicode code points), as the
standard says. GUIDs are derived from YakHack's ids, so exporting again gives the
same GUIDs.
"""

from __future__ import annotations

import io
import uuid
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

from runner.citations import clock
from runner.current_quotes import find_quote

NAMESPACE = "urn:QDA-XML:project:1.0"
_NS = uuid.UUID("6f1c4b2e-8a1d-4c7e-9b3a-2d5e7f9a0c41")  # YakHack's namespace for derived GUIDs


def guid(*parts: Any) -> str:
    return str(uuid.uuid5(_NS, ":".join(str(p) for p in parts)))


def episode_text(episode: Dict[str, Any]) -> Tuple[str, Dict[str, Tuple[int, int]]]:
    """
    The episode as plain text, and for each segment id the character span of its text
    (not of its time stamp and speaker), to place selections on.
    """
    header = f"{episode.get('podcast_name') or ''}: {episode.get('title') or episode.get('episode_id')}\n\n"
    parts, spans, pos = [header], {}, len(header)
    for segment in episode.get("segments") or []:
        prefix = f"[{clock(segment.get('start'))}] {segment.get('speaker') or 'Unknown speaker'}: "
        text = " ".join(str(segment.get("text") or "").split())
        spans[segment.get("segment_id")] = (pos + len(prefix), pos + len(prefix) + len(text))
        line = prefix + text + "\n"
        parts.append(line)
        pos += len(line)
    return "".join(parts), spans


def final_codes(unit: Dict[str, Any], review: Optional[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """(category id, who) for every category that counts after review."""
    decisions = {d["category_id"]: d for d in (review or {}).get("decisions", [])}
    out = [(c["category_id"], "ai") for c in unit.get("codes") or []
           if (decisions.get(c["category_id"]) or {}).get("verdict") != "rejected"]
    out += [(cid, "reviewer") for cid, d in decisions.items() if d["verdict"] == "added"]
    return out


def _description(c: Dict[str, Any]) -> str:
    lines = [c.get("definition") or ""]
    if c.get("coding_rule"):
        lines.append(f"Coding rule: {c['coding_rule']}")
    if c.get("anchor_example"):
        lines.append(f"Anchor example: {c['anchor_example']}")
    lines.append(f"Origin: {c.get('origin', 'deductive')}")
    return "\n".join(line for line in lines if line)


def _when(value: Any) -> str:
    text = str(value or "")
    if not text:
        return ""
    return text if ("+" in text[10:] or text.endswith("Z")) else text + "Z"


def project_xml(project: Dict[str, Any], run: Dict[str, Any], categories: Sequence[Dict[str, Any]],
                units: Sequence[Dict[str, Any]], reviews: Dict[str, Dict[str, Any]],
                episodes: Dict[str, Dict[str, Any]], *, yakhack_version: str = "", now: str = "") -> Tuple[str, Dict[str, str]]:
    """project.qde and the source files ({path in the zip: text})."""
    pid = project["project_id"]
    ai_user = guid(pid, "user", "ai")
    users = {ai_user: f"YakHack AI ({run.get('model')})"}
    for review in reviews.values():
        if review.get("reviewer"):
            users.setdefault(guid(pid, "user", review["reviewer"]), review["reviewer"])
    code_guid = {c["id"]: guid(pid, "code", c["id"]) for c in categories}

    sources, files, left_out = [], {}, 0
    by_episode: Dict[str, List[Dict[str, Any]]] = {}
    for unit in units:
        if unit.get("status") == "coded":
            by_episode.setdefault(unit.get("episode_id"), []).append(unit)
    for episode_id, episode_units in by_episode.items():
        episode = episodes.get(episode_id)
        if not episode:
            continue
        text, spans = episode_text(episode)
        source = guid(pid, "source", episode_id)
        files[f"sources/{source}.txt"] = text
        selections = []
        for unit in sorted(episode_units, key=lambda u: u.get("start") or 0):
            review = reviews.get(unit["unit_id"])
            codes = [(cid, who) for cid, who in final_codes(unit, review) if cid in code_guid]
            if not codes:
                continue
            # by its words, not its segment ids: after a new transcription an id names other words
            found = find_quote(unit.get("text", ""), episode.get("segments") or [], unit.get("start"), unit.get("end"))
            if not found:
                left_out += 1
                continue
            placed = [spans[s.get("segment_id")] for s in found]
            start, end = placed[0][0], placed[-1][1]
            quotes = "; ".join(f"{c.get('category_name')}: \"{c.get('quote')}\""
                               + (f" ({c['confidence']})" if c.get("confidence") is not None else "")
                               for c in unit.get("codes") or [])
            codings = []
            for cid, who in codes:
                creator = ai_user if who == "ai" else guid(pid, "user", (review or {}).get("reviewer", ""))
                when = _when(unit.get("created_at") if who == "ai" else (review or {}).get("reviewed_at"))
                codings.append(
                    f'<Coding guid="{guid(pid, "coding", run["run_id"], unit["unit_id"], cid)}" creatingUser="{creator}"'
                    + (f' creationDateTime="{when}"' if when else "")
                    + f'><CodeRef targetGUID="{code_guid[cid]}"/></Coding>')
            selections.append(
                f'<PlainTextSelection guid="{guid(pid, "selection", run["run_id"], unit["unit_id"])}" '
                f'name={quoteattr(f"{clock(unit.get("start"))} {unit.get("speaker") or ""}".strip())} '
                f'startPosition="{start}" endPosition="{end}" creatingUser="{ai_user}">'
                + (f"<Description>{escape(quotes)}</Description>" if quotes else "")
                + "".join(codings) + "</PlainTextSelection>")
        description = f"{episode.get('podcast_name') or ''}, {episode.get('published_at') or ''}".strip(", ")
        sources.append(
            f'<TextSource guid="{source}" name={quoteattr(str(episode.get("title") or episode_id))} '
            f'plainTextPath="internal://{source}.txt">'
            + (f"<Description>{escape(description)}</Description>" if description else "")
            + "".join(selections) + "</TextSource>")

    codes_xml = "".join(
        f'<Code guid="{code_guid[c["id"]]}" name={quoteattr(c["name"])} isCodable="true">'
        f"<Description>{escape(_description(c))}</Description></Code>" for c in categories)
    users_xml = "".join(f'<User guid="{g}" name={quoteattr(name)}/>' for g, name in users.items())
    about = (f"Research question: {project.get('research_question')}\n"
             f"Codebook version {run.get('version')}, coding run {run['run_id']}, model {run.get('model')}, "
             f"prompt {run.get('prompt_version')}. Codings after review by people. Exported from YakHack.")
    if left_out:
        about += (f"\nLeft out: {left_out} coded passage(s) whose words the transcript no longer has, because the "
                  "recording was transcribed again after the coding run.")
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<Project xmlns="{NAMESPACE}" name={quoteattr(str(project.get("title") or pid))} '
        f'origin={quoteattr(("YakHack " + yakhack_version).strip())} creatingUserGUID="{ai_user}"'
        + (f' creationDateTime="{_when(now)}"' if now else "") + ">"
        f"<Users>{users_xml}</Users>"
        + (f"<CodeBook><Codes>{codes_xml}</Codes></CodeBook>" if categories else "")
        + (f"<Sources>{''.join(sources)}</Sources>" if sources else "")
        + f"<Description>{escape(about)}</Description>"
        "</Project>\n")
    return xml, files


def qdpx(*args: Any, **kwargs: Any) -> bytes:
    """The .qdpx file: project.qde and sources/*.txt, zipped."""
    xml, files = project_xml(*args, **kwargs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("project.qde", xml)
        for path, text in files.items():
            archive.writestr(path, text)
    return out.getvalue()
