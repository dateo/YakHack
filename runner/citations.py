"""
Quotes from recordings, formatted for a thesis (#54).

Two styles, chosen per analysis (`citation_style`):

- "apa" (APA 7, the default): the project as author, since speakers are not always known.
    Reference: Netzpolitik Podcast. (2019, December 28). Schweiz: Netzpolitik zwischen
               Bodensee und Matterhorn [Audio recording].
    In text:   (Netzpolitik Podcast, 2019, 12:34)
- "de" (a common German author-date style):
    Reference: Netzpolitik Podcast (28.12.2019): Schweiz: Netzpolitik zwischen Bodensee und
               Matterhorn. Audioaufnahme.
    In text:   (Netzpolitik Podcast 2019, Min. 12:34)

Without a date: "n.d." in APA, "o. J." in German. YakHack takes the date from the
audio file's tags; without them it is the processing date (runner/library.py), so a
citation should be checked against the source's own listing before submission.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Optional

STYLES = ("apa", "de")
DEFAULT_STYLE = "apa"
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December")


def clock(seconds: Any) -> str:
    """12.3 -> "0:12", 754 -> "12:34", 3725 -> "1:02:05"."""
    total = max(0, int(float(seconds or 0)))
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _day(published: Optional[str]) -> Optional[date]:
    if not published:
        return None
    try:
        return date.fromisoformat(str(published)[:10])
    except ValueError:
        return None


def _end(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "?", "!")) else text + "."


def reference(style: str, podcast: str, title: str, published: Optional[str]) -> str:
    """The entry for the list of references."""
    day = _day(published)
    podcast, title = (podcast or "").strip() or "Unknown source", (title or "").strip() or "Untitled recording"
    if style == "de":
        when = day.strftime("%d.%m.%Y") if day else "o. J."
        return f"{podcast} ({when}): {_end(title)} Audioaufnahme."
    when = f"{day.year}, {MONTHS_EN[day.month - 1]} {day.day}" if day else "n.d."
    return f"{_end(podcast)} ({when}). {title} [Audio recording]."


def in_text(style: str, podcast: str, published: Optional[str], seconds: Any) -> str:
    """The short citation after a quote, with the time in the recording."""
    day = _day(published)
    podcast = (podcast or "").strip() or "Unknown source"
    if style == "de":
        return f"({podcast} {day.year if day else 'o. J.'}, Min. {clock(seconds)})"
    return f"({podcast}, {day.year if day else 'n.d.'}, {clock(seconds)})"


def cite(style: str, episode: Dict[str, Any], seconds: Any) -> Dict[str, str]:
    """Both forms for a passage of a recording ({podcast_name, title, published_at})."""
    style = style if style in STYLES else DEFAULT_STYLE
    return {"in_text": in_text(style, episode.get("podcast_name", ""), episode.get("published_at"), seconds),
            "reference": reference(style, episode.get("podcast_name", ""), episode.get("title", ""),
                                   episode.get("published_at"))}
