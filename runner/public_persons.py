"""
Which names the language model returns as "public persons" are kept.

The prompt asks for publicly known people only, but the models follow it in
part (benchmarks/results/README.md, 2026-12-01): they list the episode's own
speakers and meeting participants, institutions (Bundeskanzlei, Post,
Nationalrat) and now and then a name that is not in the transcript at all.
A name is dropped when it

1. is one of the episode's speakers (the names YakHack gave the voices),
2. looks like an organisation (legal forms, institutions, an all-caps
   abbreviation),
3. is a single word, unless the library already knows it as a public person
   (public figures are named in full; a lone first name is mostly a participant),
4. does not occur in the transcript (an invented name).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Optional, Set

# Words that mark an organisation, not a person (German, English, French; lower case)
ORGANISATION_WORDS = {
    "ag", "gmbh", "mbh", "kg", "se", "sa", "sàrl", "sarl", "ltd", "inc", "llc", "corp", "corporation", "co", "plc",
    "e.v.", "ev", "verein", "verband", "gesellschaft", "society", "association", "foundation", "stiftung",
    "institut", "institute", "universität", "university", "hochschule", "eth", "akademie", "academy",
    "bank", "banken", "versicherung", "versicherungen", "post", "konsortium", "consortium", "group", "gruppe",
    "company", "firma", "unternehmen", "konzern", "holding", "partei", "party", "fraktion",
    "bundeskanzlei", "bundesamt", "bundesrat", "bundestag", "bundesregierung", "bundesverwaltung", "bund",
    "nationalrat", "ständerat", "parlament", "parliament", "regierung", "government", "ministerium", "ministry",
    "kommission", "commission", "committee", "ausschuss", "rat", "council", "behörde", "agency", "amt",
    "gericht", "court", "polizei", "police", "armee", "army", "kanton", "gemeinde", "stadt", "city",
    "zeitung", "newspaper", "verlag", "radio", "tv", "fernsehen", "sender", "media", "medien",
    "research", "lab", "labs", "projekt", "project", "initiative", "network", "netzwerk", "team",
}
ACRONYM = re.compile(r"^[A-ZÄÖÜ0-9&.\-]{2,}$")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s.\-]", " ", text)).strip()


def looks_like_organisation(name: str) -> bool:
    words = name.split()
    if any(ACRONYM.match(word) for word in words) and len(words) <= 2:
        return True  # SBB, CCC, "EU Kommission"
    return any(_norm(word).strip(".") in ORGANISATION_WORDS or _norm(word) in ORGANISATION_WORDS for word in words)


def in_transcript(name: str, transcript_norm: str) -> bool:
    """The surname (last word) or the whole name occurs; spelling of the rest may vary in transcripts."""
    words = [w for w in _norm(name).split() if len(w) >= 3]
    if not words:
        return False
    return words[-1] in transcript_norm or _norm(name) in transcript_norm


def clean_public_persons(
    names: Iterable[str],
    transcript: str,
    speaker_names: Iterable[str] = (),
    known_persons: Iterable[str] = (),
    log: Optional[callable] = None,
) -> List[str]:
    transcript_norm = _norm(transcript)
    speakers = {_norm(s) for s in speaker_names if s and not _norm(s).startswith("speaker")}
    speaker_words = {w for s in speakers for w in s.split() if len(w) >= 3}
    known: Set[str] = {_norm(k) for k in known_persons if k}
    kept, seen = [], set()
    for raw in names:
        name = re.sub(r"\s+", " ", str(raw)).strip(" .,;:-\"'")
        key = _norm(name)
        if not name or key in seen:
            continue
        seen.add(key)
        reason = None
        if key in speakers or (len(key.split()) == 1 and key in speaker_words):
            reason = "a speaker of the recording"
        elif looks_like_organisation(name):
            reason = "an organisation"
        elif len(key.split()) == 1 and key not in known:
            reason = "a single word, not a known public person"
        elif not in_transcript(name, transcript_norm):
            reason = "not in the transcript"
        if reason:
            if log:
                log(f"dropped public person {name!r}: {reason}")
            continue
        kept.append(name)
    return kept


__all__ = ["clean_public_persons", "in_transcript", "looks_like_organisation"]
