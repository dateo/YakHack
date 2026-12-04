"""
A fake OpenAI-compatible language model for the docs demo: GET /v1/models and
POST /v1/chat/completions (plain and streamed). It recognises YakHack's prompts
(chat answer, follow-ups, support check, summary, coding) and answers from
scripts/docs_demo/demo_data.py. It reads nothing and decides nothing: it only lets
the real YakHack code run without a model server.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Dict, List

from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse

from demo_data import CHAT_ANSWERS, EPISODES, FOLLOW_UPS

MODEL = "demo-model"

CODING_RULES = [
    (r"Millionen|Prozent|Förder|kostet|Kosten", "Kosten und Förderung"),
    (r"Parkpl|Kund|Liefer|Geschäft|Einzelhandel", "Folgen für den Handel"),
    (r"Stadtrat|Fraktion|Streit|2029", "Politischer Streit"),
]


def _passages(text: str) -> Dict[int, str]:
    """[n] header lines with the passage text after them."""
    found: Dict[int, str] = {}
    current = None
    for line in text.splitlines():
        match = re.match(r"^\[(\d+)\]\s*(.*)$", line)
        if match:
            current = int(match.group(1))
            found[current] = match.group(2)
        elif current is not None:
            found[current] += " " + line
    return found


def _cite(template: str, passages: Dict[int, str]) -> str:
    def number(match: "re.Match[str]") -> str:
        phrase = match.group(1).lower()
        hit = next((n for n, t in sorted(passages.items()) if phrase in t.lower()), None)
        return f"[{hit}]" if hit else ""
    return re.sub(r"\s*\{([^}]+)\}", lambda m: (" " + number(m)).rstrip() if number(m) else "", template)


def chat_answer(messages: List[Dict[str, str]]) -> str:
    context = "\n".join(m["content"] for m in messages if m["role"] != "assistant")
    question = messages[-1]["content"].rsplit("Question:", 1)[-1].lower()
    passages = _passages(context)
    for words, template in CHAT_ANSWERS:
        if any(w in question for w in words):
            answer = _cite(template, passages)
            if re.search(r"\[\d+\]", answer):
                return answer
    if passages:
        n, text = next(iter(sorted(passages.items())))
        return f"{text.split(' · ')[-1][:200]} [{n}]"
    return "Die Passagen enthalten dazu keine Antwort."


def coding_answer(prompt: str) -> str:
    unit = prompt.split("UNIT TO CODE", 1)[1].split("Context after", 1)[0]
    unit_text = unit.split("\n", 1)[1].strip() if "\n" in unit else unit
    ids = dict((name.strip(), cid) for cid, name in re.findall(r"^\[(c[0-9a-f]+)\] (.+)$", prompt, re.M))
    codes = []
    for pattern, name in CODING_RULES:
        match = re.search(pattern, unit_text)
        if match and name in ids:
            sentence = next((s for s in re.split(r"(?<=[.!?])\s+", unit_text) if re.search(pattern, s)), unit_text)
            codes.append({"category": ids[name], "quote": sentence.strip(), "confidence": 0.8})
    return json.dumps({"codes": codes, "residual": ""}, ensure_ascii=False)


def summary_answer(prompt: str) -> str:
    for episode in EPISODES:
        if episode["title"] in prompt:
            return episode["summary"]
    return EPISODES[0]["summary"]


def reply_for(messages: List[Dict[str, str]]) -> str:
    last = messages[-1]["content"]
    if '"verdict"' in last:
        return '{"verdict": "supports", "confidence": 0.9}'
    if "UNIT TO CODE" in last:
        return coding_answer(last)
    if "follow-up questions" in last:
        language = "de" if re.search(r"\b(der|die|das|und|ist|wie|was)\b", last.split("Question:", 1)[-1].lower()) else "en"
        return "\n".join(FOLLOW_UPS[language])
    if "Zusammenfassung" in last and "nummerierten Passagen" in last:
        return summary_answer(last)
    if any(m["role"] == "system" and "You answer questions about recordings" in m["content"] for m in messages):
        return chat_answer(messages)
    return "{}"


app = FastAPI()


@app.get("/v1/models")
async def models() -> Dict[str, Any]:
    return {"object": "list", "data": [{"id": MODEL, "object": "model"}]}


@app.post("/v1/chat/completions")
async def completions(body: Dict[str, Any]) -> Any:
    text = reply_for(body.get("messages") or [])
    if not body.get("stream"):
        return JSONResponse({"id": "demo", "object": "chat.completion", "model": MODEL,
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                          "finish_reason": "stop"}]})

    async def events():
        for piece in re.findall(r"\S+\s*", text):
            chunk = {"choices": [{"index": 0, "delta": {"content": piece}}]}
            yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.02)
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
