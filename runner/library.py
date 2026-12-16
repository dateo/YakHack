"""
Read-only podcast library for the web app: podcasts, episodes, transcripts.

Backs three endpoints in api_server.py:

    GET /podcasts                          -> list_podcasts()
    GET /podcasts/{podcast_name}/episodes  -> list_episodes(podcast_name)
    GET /episodes/{episode_id}             -> get_episode(episode_id)

Everything is read from segment documents in yakhack_index (document_type
"segment", written by OpenSearchService.build_segment_documents). Each segment
carries a copy of its episode's `episode` block (Episode.to_ui_document) and
`summary`, so one segment per episode is enough to describe the episode.
Podcast definitions come from yakhack-podcasts.

Known gaps in the data, deliberately not worked around here:

- Podcasts are grouped by the top-level podcast_name field. Older segment
  documents that only carry episode.podcast.podcast_name (before migration
  001) are not listed.
- Episode-level documents written by main.py (the whole Result, id =
  episode_id, no document_type) are not read. An episode that exists only in
  that form does not appear.
- published_at is episode.metadata.date. Metadata extraction falls back to
  the processing date when the audio file has no date tag, so it can be the
  ingest date rather than the real publish date.

Query construction and hit mapping are pure functions so they can be tested
without a cluster; LibraryService only adds paging and error handling.
"""

from __future__ import annotations

import os
from collections import Counter
from typing import Any, Callable, Dict, Iterator, List, Optional

from logger import logger

PODCASTS_INDEX = "yakhack-podcasts"
TRANSCRIPTS_INDEX = "yakhack_index"

# Page size for composite aggregations (one bucket per episode) and for
# search_after paging through an episode's segments. Paging continues until
# the data is exhausted, so neither is a cap on the result.
EPISODE_PAGE_SIZE = 500
SEGMENT_PAGE_SIZE = 1000
# yakhack-podcasts holds podcast definitions maintained by hand; it is read in
# one request, as metadata.load_podcasts does.
PODCAST_DEFINITIONS_LIMIT = 1000
# A segment-speaker fallback list is only used when an episode has no speaker
# summaries; more distinct labels than this would be diarization noise.
SEGMENT_SPEAKER_LIMIT = 50
SUMMARY_SHORT_CHARS = 280

ROLE_REGULAR = "regular"
ROLE_GUEST = "guest"

_SEGMENT_FILTER = {"term": {"document_type": "segment"}}
_UNKNOWN_GENRES = {"", "unknown"}


class LibraryError(Exception):
    """Base class for library lookups that cannot be answered."""


class LibraryNotFoundError(LibraryError, LookupError):
    """The requested podcast or episode does not exist."""


class LibraryUnavailableError(LibraryError):
    """OpenSearch could not be queried."""


# --- query bodies -----------------------------------------------------------


def build_episode_buckets_body(
    *,
    podcast_name: Optional[str] = None,
    source_fields: List[str],
    after: Optional[Dict[str, Any]] = None,
    page_size: int = EPISODE_PAGE_SIZE,
) -> Dict[str, Any]:
    """
    Composite aggregation yielding one bucket per (podcast_name, episode_id).

    Each bucket carries one sample segment (top_hits) restricted to
    source_fields, the episode's last segment end and its distinct segment
    speakers. Composite paging via `after` makes the walk complete no matter
    how many episodes exist, unlike a terms aggregation or hit window.
    """
    filters: List[Dict[str, Any]] = [_SEGMENT_FILTER]
    if podcast_name is not None:
        filters.append({"term": {"podcast_name": podcast_name}})

    composite: Dict[str, Any] = {
        "size": page_size,
        "sources": [
            {"podcast_name": {"terms": {"field": "podcast_name"}}},
            {"episode_id": {"terms": {"field": "episode_id"}}},
        ],
    }
    if after:
        composite["after"] = after

    return {
        "size": 0,
        "query": {"bool": {"filter": filters}},
        "aggs": {
            "episodes": {
                "composite": composite,
                "aggs": {
                    "sample": {"top_hits": {"size": 1, "_source": {"includes": source_fields}}},
                    "last_end": {"max": {"field": "end"}},
                    "speakers": {"terms": {"field": "speaker", "size": SEGMENT_SPEAKER_LIMIT}},
                },
            }
        },
    }


def build_episode_header_body(episode_id: str) -> Dict[str, Any]:
    """One segment of the episode, carrying its episode and summary blocks."""
    return {
        "size": 1,
        "query": {"bool": {"filter": [_SEGMENT_FILTER, {"term": {"episode_id": episode_id}}]}},
        "_source": {"includes": ["episode_id", "podcast_name", "episode_title", "episode", "summary"]},
    }


def build_segments_body(
    episode_id: str,
    *,
    search_after: Optional[List[Any]] = None,
    page_size: int = SEGMENT_PAGE_SIZE,
) -> Dict[str, Any]:
    """
    One page of an episode's segments in transcript order.

    segment_id breaks ties between equal start times so search_after never
    skips or repeats a segment across pages.
    """
    body: Dict[str, Any] = {
        "size": page_size,
        "query": {"bool": {"filter": [_SEGMENT_FILTER, {"term": {"episode_id": episode_id}}]}},
        "sort": [{"start": {"order": "asc"}}, {"segment_id": {"order": "asc"}}],
        "_source": {
            "includes": ["segment_id", "speaker", "start", "end", "text_current", "text_original", "updated"]
        },
    }
    if search_after is not None:
        body["search_after"] = search_after
    return body


# --- hit mapping ------------------------------------------------------------


def _bucket_source(bucket: Dict[str, Any]) -> Dict[str, Any]:
    hits = bucket.get("sample", {}).get("hits", {}).get("hits", [])
    return hits[0].get("_source", {}) if hits else {}


def _episode_block(source: Dict[str, Any]) -> Dict[str, Any]:
    return source.get("episode") or {}


def _metadata(source: Dict[str, Any]) -> Dict[str, Any]:
    return _episode_block(source).get("metadata") or {}


def _published_at(source: Dict[str, Any]) -> Optional[str]:
    return (_metadata(source).get("date") or "").strip() or None


def _duration(source: Dict[str, Any], fallback_end: Optional[float]) -> Optional[float]:
    """
    metadata.duration_seconds, or the last segment's end when it is unset.

    Metadata defaults duration to 0.0, which means unknown, not zero length.
    """
    value = _metadata(source).get("duration_seconds")
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    if isinstance(fallback_end, (int, float)) and fallback_end > 0:
        return float(fallback_end)
    return None


def _title(source: Dict[str, Any], episode_id: str) -> str:
    metadata = _metadata(source)
    return (
        source.get("episode_title")
        or metadata.get("title")
        or metadata.get("display_name")
        or episode_id
    )


def _summary_text(source: Dict[str, Any]) -> Optional[str]:
    summary = source.get("summary")
    if isinstance(summary, dict):
        summary = summary.get("episode")
    text = (summary or "").strip() if isinstance(summary, str) else ""
    return text or None


def shorten(text: Optional[str], limit: int = SUMMARY_SHORT_CHARS) -> Optional[str]:
    """Cut text at a word boundary near limit, marking the cut with an ellipsis."""
    if not text or len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return f"{cut}…"


def _role(value: Any) -> str:
    return ROLE_GUEST if str(value or "").strip().lower() == ROLE_GUEST else ROLE_REGULAR


def episode_speakers(source: Dict[str, Any], segment_speakers: List[str]) -> List[Dict[str, Any]]:
    """
    Speakers of an episode as {name, role, summary}.

    Uses the speaker summaries in episode.speakers, where guest detection
    stores role. Episodes without them (speaker assignment disabled) fall back
    to the distinct segment speaker labels, all regular.
    """
    speakers: List[Dict[str, Any]] = []
    seen = set()
    for item in _episode_block(source).get("speakers") or []:
        name = (item.get("name") or item.get("id") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        speakers.append(
            {"name": name, "role": _role(item.get("role")), "summary": (item.get("summary") or "").strip() or None,
             "identification": item.get("identification") or None}
        )
    if speakers:
        return speakers
    for label in segment_speakers:
        if label and label not in seen:
            seen.add(label)
            speakers.append({"name": label, "role": ROLE_REGULAR, "summary": None, "identification": None})
    return speakers


def _bucket_segment_speakers(bucket: Dict[str, Any]) -> List[str]:
    return [b.get("key") for b in bucket.get("speakers", {}).get("buckets", []) if b.get("key")]


def map_episode_bucket(bucket: Dict[str, Any]) -> Dict[str, Any]:
    """Map one composite bucket to an entry of the episode list contract."""
    episode_id = bucket.get("key", {}).get("episode_id", "")
    source = _bucket_source(bucket)
    speakers = episode_speakers(source, _bucket_segment_speakers(bucket))
    return {
        "episode_id": episode_id,
        "title": _title(source, episode_id),
        "published_at": _published_at(source),
        "duration_seconds": _duration(source, bucket.get("last_end", {}).get("value")),
        "speakers": [speaker["name"] for speaker in speakers],
        "guest_count": sum(1 for speaker in speakers if speaker["role"] == ROLE_GUEST),
        "summary_short": shorten(_summary_text(source)),
    }


def sort_newest_first(episodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Newest published first; undated episodes last, then by title.

    published_at is an ISO date (YYYY-MM-DD) so string order is date order.
    """
    by_title = sorted(episodes, key=lambda episode: (episode["title"] or "").lower())
    return sorted(by_title, key=lambda episode: episode["published_at"] or "", reverse=True)


def _genre(podcast_doc: Dict[str, Any], episode_sources: List[Dict[str, Any]]) -> Optional[str]:
    """
    Podcast genre: the definition's own genre field if set, otherwise the most
    common audio-tag genre among its episodes, then the most common LLM
    categorization genre. PodcastEntry has no genre field today.
    """
    explicit = (podcast_doc.get("genre") or "").strip()
    if explicit:
        return explicit
    for read in (
        lambda source: _metadata(source).get("genre"),
        lambda source: (_episode_block(source).get("categorize") or {}).get("genre"),
    ):
        counts = Counter(
            value.strip()
            for value in (read(source) for source in episode_sources)
            if isinstance(value, str) and value.strip().lower() not in _UNKNOWN_GENRES
        )
        if counts:
            return counts.most_common(1)[0][0]
    return None


def merge_podcasts(
    podcast_docs: List[Dict[str, Any]],
    episode_buckets: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Combine podcast definitions with per-episode buckets into the podcast list.

    Defined podcasts without episodes appear with episode_count 0; podcasts
    that only exist in transcripts appear too, so nothing indexed is hidden.
    """
    definitions: Dict[str, Dict[str, Any]] = {}
    for doc in podcast_docs:
        name = (doc.get("podcast_name") or "").strip()
        if name and name not in definitions:
            definitions[name] = doc

    sources_by_podcast: Dict[str, List[Dict[str, Any]]] = {}
    for bucket in episode_buckets:
        name = bucket.get("key", {}).get("podcast_name") or ""
        if name:
            sources_by_podcast.setdefault(name, []).append(_bucket_source(bucket))

    podcasts = []
    for name in sorted(set(definitions) | set(sources_by_podcast), key=str.lower):
        doc = definitions.get(name, {})
        sources = sources_by_podcast.get(name, [])
        dates = [date for date in (_published_at(source) for source in sources) if date]
        language = doc.get("language")
        if not language:
            language = next(
                (
                    (_episode_block(source).get("podcast") or {}).get("language")
                    for source in sources
                    if (_episode_block(source).get("podcast") or {}).get("language")
                ),
                None,
            )
        podcasts.append(
            {
                "podcast_name": name,
                "language": language or None,
                "genre": _genre(doc, sources),
                "episode_count": len(sources),
                "last_published_at": max(dates) if dates else None,
                "teams": sorted({str(t) for t in doc.get("groups") or [] if str(t).strip()}),
                "asr_engine": doc.get("asr_engine") or "auto",
                "separate_speakers": doc.get("separate_speakers") is not False,
            }
        )
    return podcasts


def map_segment_hit(hit: Dict[str, Any]) -> Dict[str, Any]:
    """Map a segment hit to the transcript contract; edited text wins."""
    source = hit.get("_source", {})
    return {
        "segment_id": source.get("segment_id", ""),
        "speaker": source.get("speaker", ""),
        "start": source.get("start", 0.0),
        "end": source.get("end", 0.0),
        "text": source.get("text_current") or source.get("text_original") or "",
        "updated": bool(source.get("updated", False)),
        "min_word_score": source.get("min_word_score"),
        "uncertain_words": source.get("uncertain_words") or [],
    }


def transcript_quality(provenance: Optional[Dict[str, Any]], segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    How good the transcript is likely to be (accuracy plan, slice 3): the engine and
    language it was made with, YakHack's measured word error rate for that engine
    and language (runner/quality.py, empty when not measured), and the share of
    words the alignment scored below the uncertainty threshold. Engines without
    word scores (Parakeet) give word_scores False: unknown, not certain. Edited
    segments are left out of the share, as a person has corrected them.
    """
    from runner import quality

    transcription = (provenance or {}).get("transcription") or {}
    engine = transcription.get("asr_engine") or None
    language = transcription.get("language") or None
    model = transcription.get("asr_model") or None
    scored = [s for s in segments if s.get("min_word_score") is not None and not s.get("updated")]
    words = sum(len(str(s.get("text") or "").split()) for s in scored)
    uncertain = sum(len(s.get("uncertain_words") or []) for s in scored)
    return {
        "engine": None if engine == "unknown" else engine,
        "model": model,
        "language": language,
        "wer": [{k: f[k] for k in ("condition", "value", "material", "date")} for f in quality.wer(engine, language, model)],
        "word_scores": bool(scored),
        "words": words,
        "uncertain_words": uncertain,
        "uncertain_share": round(uncertain / words, 4) if words else None,
        "uncertain_below": float(os.getenv("TRANSCRIPT_UNCERTAIN_SCORE") or 0.5),
        "edited_segments": sum(1 for s in segments if s.get("updated")),
    }


def build_episode_detail(
    episode_id: str,
    header: Dict[str, Any],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Assemble the episode detail contract from a header segment and all segments."""
    ordered = sorted(segments, key=lambda segment: (segment["start"] or 0.0, segment["segment_id"]))
    segment_speakers = list(dict.fromkeys(segment["speaker"] for segment in ordered if segment["speaker"]))
    last_end = max((segment["end"] or 0.0 for segment in ordered), default=None)
    topics = (_episode_block(header).get("categorize") or {}).get("topics") or []
    podcast_name = (
        header.get("podcast_name")
        or (_episode_block(header).get("podcast") or {}).get("podcast_name")
        or ""
    )
    return {
        "episode_id": episode_id,
        "podcast_name": podcast_name,
        "title": _title(header, episode_id),
        "published_at": _published_at(header),
        "duration_seconds": _duration(header, last_end),
        "summary": _summary_text(header),
        "topics": [str(topic) for topic in topics if topic],
        "speakers": episode_speakers(header, segment_speakers),
        "segments": ordered,
        "provenance": _episode_block(header).get("provenance") or None,
        "transcript_quality": transcript_quality(_episode_block(header).get("provenance"), ordered),
        "summary_statements": summary_statements(episode_id, header, ordered),
    }


def summary_statements(episode_id: str, header: Dict[str, Any], segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The summary's statements with their evidence, each passage addressed by its segment id (#51);
    passages the current transcript no longer has are marked changed."""
    from runner.current_quotes import mark_changed

    summary = header.get("summary")
    found = summary.get("statements") if isinstance(summary, dict) else None
    result = []
    for statement in found or []:
        evidence = [
            {**item, "segment_id": f"{episode_id}:{item.get('segment_index')}"}
            for item in statement.get("evidence") or []
        ]
        result.append({**statement, "evidence": mark_changed(evidence, segments)})
    return result


# --- service ----------------------------------------------------------------


def _is_missing_index(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    return status == 404 or "index_not_found" in str(exc)


def _default_client() -> Any:
    # _load_client, not init(): init() also loads the embedding model, which
    # a read-only listing does not need.
    from runner.opensearch_service import open_search_service

    return open_search_service._load_client()


class LibraryService:
    """
    Read podcasts, episodes and transcripts for the web app.

    Args:
        client_factory: returns an OpenSearch client; injectable for tests
        transcripts_index: index holding segment documents
        podcasts_index: index holding podcast definitions
    """

    def __init__(
        self,
        client_factory: Callable[[], Any] = _default_client,
        *,
        transcripts_index: str = TRANSCRIPTS_INDEX,
        podcasts_index: str = PODCASTS_INDEX,
    ) -> None:
        self.client_factory = client_factory
        self.transcripts_index = transcripts_index
        self.podcasts_index = podcasts_index

    def _search(self, client: Any, index: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """Run a search; a missing index reads as empty, anything else is unavailable."""
        try:
            return client.search(index=index, body=body)
        except Exception as exc:
            if _is_missing_index(exc):
                logger.warning(f" [LIBRARY] Index {index} does not exist; treating it as empty")
                return {}
            logger.error(f" [LIBRARY] Search on {index} failed: {exc}")
            raise LibraryUnavailableError(str(exc)) from exc

    def _client(self) -> Any:
        try:
            return self.client_factory()
        except Exception as exc:
            logger.error(f" [LIBRARY] Could not create OpenSearch client: {exc}")
            raise LibraryUnavailableError(str(exc)) from exc

    def _podcast_docs(self, client: Any) -> List[Dict[str, Any]]:
        response = self._search(
            client,
            self.podcasts_index,
            {"size": PODCAST_DEFINITIONS_LIMIT, "query": {"match_all": {}}},
        )
        return [hit.get("_source", {}) for hit in response.get("hits", {}).get("hits", [])]

    def _episode_buckets(
        self, client: Any, *, podcast_name: Optional[str], source_fields: List[str]
    ) -> Iterator[Dict[str, Any]]:
        after: Optional[Dict[str, Any]] = None
        while True:
            body = build_episode_buckets_body(
                podcast_name=podcast_name,
                source_fields=source_fields,
                after=after,
                page_size=EPISODE_PAGE_SIZE,
            )
            aggregation = self._search(client, self.transcripts_index, body).get("aggregations", {}).get("episodes", {})
            buckets = aggregation.get("buckets", [])
            yield from buckets
            after = aggregation.get("after_key")
            if len(buckets) < EPISODE_PAGE_SIZE or not after:
                return

    def list_podcasts(self) -> Dict[str, Any]:
        """All podcasts, defined or transcribed, with episode counts."""
        client = self._client()
        podcast_docs = self._podcast_docs(client)
        buckets = list(
            self._episode_buckets(
                client,
                podcast_name=None,
                source_fields=[
                    "episode.metadata.date",
                    "episode.metadata.genre",
                    "episode.categorize.genre",
                    "episode.podcast.language",
                ],
            )
        )
        return {"podcasts": merge_podcasts(podcast_docs, buckets)}

    def list_episodes(self, podcast_name: str) -> Dict[str, Any]:
        """
        A podcast's episodes, newest first.

        Raises:
            LibraryNotFoundError: the podcast is neither defined nor transcribed.
        """
        client = self._client()
        buckets = self._episode_buckets(
            client,
            podcast_name=podcast_name,
            source_fields=["episode_title", "episode.metadata", "episode.speakers", "summary"],
        )
        episodes = [map_episode_bucket(bucket) for bucket in buckets]
        if not episodes:
            defined = {(doc.get("podcast_name") or "").strip() for doc in self._podcast_docs(client)}
            if podcast_name not in defined:
                raise LibraryNotFoundError(f"No project named {podcast_name}.")
        return {"podcast_name": podcast_name, "episodes": sort_newest_first(episodes)}

    def get_episode(self, episode_id: str) -> Dict[str, Any]:
        """
        One episode with its complete transcript in order.

        Segments are paged with search_after until exhausted, so long
        episodes are never truncated.

        Raises:
            LibraryNotFoundError: no segments exist for the episode.
        """
        client = self._client()
        header_hits = (
            self._search(client, self.transcripts_index, build_episode_header_body(episode_id))
            .get("hits", {})
            .get("hits", [])
        )
        if not header_hits:
            raise LibraryNotFoundError(f"No recording with id {episode_id}.")

        segments: List[Dict[str, Any]] = []
        search_after: Optional[List[Any]] = None
        while True:
            body = build_segments_body(episode_id, search_after=search_after, page_size=SEGMENT_PAGE_SIZE)
            hits = self._search(client, self.transcripts_index, body).get("hits", {}).get("hits", [])
            segments.extend(map_segment_hit(hit) for hit in hits)
            if len(hits) < SEGMENT_PAGE_SIZE:
                break
            search_after = hits[-1].get("sort")
            if not search_after:
                break

        return build_episode_detail(episode_id, header_hits[0].get("_source", {}), segments)
