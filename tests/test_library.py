"""
Unit tests for the read-only library endpoints (runner/library.py).

FakeOpenSearch evaluates the handful of query shapes LibraryService sends
(term filters, composite aggregation with after_key, sort + search_after) over
in-memory documents, so paging is exercised as well as mapping.
"""
import pytest

from runner import library
from runner.library import (
    LibraryNotFoundError,
    LibraryService,
    LibraryUnavailableError,
    build_segments_body,
    shorten,
)


def _pick(source, includes):
    """Apply a _source includes list (dotted paths, prefix match) to a document."""
    result = {}
    for path in includes:
        node, target = source, result
        parts = path.split(".")
        for i, part in enumerate(parts):
            if not isinstance(node, dict) or part not in node:
                break
            if i == len(parts) - 1:
                target[part] = node[part]
            else:
                target = target.setdefault(part, {})
                node = node[part]
    return result


class FakeOpenSearch:
    def __init__(self, segments=(), podcasts=(), missing_indices=(), error=None):
        self.docs = {
            library.TRANSCRIPTS_INDEX: list(segments),
            library.PODCASTS_INDEX: list(podcasts),
        }
        self.missing_indices = set(missing_indices)
        self.error = error
        self.calls = []

    def search(self, index, body):
        self.calls.append((index, body))
        if self.error:
            raise self.error
        if index in self.missing_indices:
            exc = Exception("index_not_found_exception")
            exc.status_code = 404
            raise exc
        docs = [doc for doc in self.docs[index] if self._matches(doc, body.get("query", {}))]
        if "aggs" in body:
            return {"aggregations": {"episodes": self._composite(docs, body["aggs"]["episodes"])}}
        if "sort" in body:
            keys = [next(iter(clause)) for clause in body["sort"]]
            docs.sort(key=lambda doc: tuple(doc.get(key) for key in keys))
            if "search_after" in body:
                cursor = tuple(body["search_after"])
                docs = [doc for doc in docs if tuple(doc.get(key) for key in keys) > cursor]
            hits = [
                {"_source": _pick(doc, body["_source"]["includes"]), "sort": [doc.get(key) for key in keys]}
                for doc in docs[: body["size"]]
            ]
            return {"hits": {"hits": hits}}
        includes = (body.get("_source") or {}).get("includes")
        return {"hits": {"hits": [{"_source": _pick(doc, includes) if includes else doc} for doc in docs[: body["size"]]]}}

    @staticmethod
    def _matches(doc, query):
        for clause in query.get("bool", {}).get("filter", []):
            (field, value), = clause["term"].items()
            if doc.get(field) != value:
                return False
        return True

    @staticmethod
    def _composite(docs, spec):
        composite = spec["composite"]
        fields = [next(iter(source)) for source in composite["sources"]]
        groups = {}
        for doc in docs:
            if any(doc.get(field) is None for field in fields):
                continue
            groups.setdefault(tuple(doc[field] for field in fields), []).append(doc)
        keys = sorted(groups)
        if "after" in composite:
            after = tuple(composite["after"][field] for field in fields)
            keys = [key for key in keys if key > after]
        keys = keys[: composite["size"]]
        includes = spec["aggs"]["sample"]["top_hits"]["_source"]["includes"]
        buckets = []
        for key in keys:
            members = groups[key]
            buckets.append(
                {
                    "key": dict(zip(fields, key)),
                    "doc_count": len(members),
                    "sample": {"hits": {"hits": [{"_source": _pick(members[0], includes)}]}},
                    "last_end": {"value": max(doc["end"] for doc in members)},
                    "speakers": {"buckets": [{"key": s} for s in sorted({d["speaker"] for d in members if d.get("speaker")})]},
                }
            )
        result = {"buckets": buckets}
        if buckets:
            result["after_key"] = buckets[-1]["key"]
        return result


def _segment(episode_id, index, *, podcast="Lage der Nation", start=None, date="2024-05-01",
             title=None, speaker="Ulf", text_current=None, text_original="original",
             updated=False, speakers=None, summary="Eine Folge über Politik.", duration=3600.0,
             topics=("Politik",), genre="News"):
    start = float(index * 10) if start is None else start
    return {
        "document_type": "segment",
        "episode_id": episode_id,
        "segment_id": f"{episode_id}:{index}",
        "podcast_name": podcast,
        "episode_title": title or f"Folge {episode_id}",
        "text_current": text_current,
        "text_original": text_original,
        "updated": updated,
        "start": start,
        "end": start + 9.5,
        "speaker": speaker,
        "embedding": [0.1, 0.2],
        "episode": {
            "episode_id": episode_id,
            "podcast": {"podcast_name": podcast, "language": "de"},
            "metadata": {"title": title or f"Folge {episode_id}", "date": date,
                         "duration_seconds": duration, "genre": genre},
            "categorize": {"genre": "politics", "topics": list(topics)},
            "speakers": speakers if speakers is not None else [
                {"id": "spk_1", "name": "Ulf", "summary": "Moderiert.", "role": "regular"},
            ],
        },
        "summary": {"episode": summary},
    }


def _service(client):
    return LibraryService(lambda: client)


# --- GET /podcasts ----------------------------------------------------------


def test_list_podcasts_includes_defined_podcast_without_episodes():
    client = FakeOpenSearch(
        segments=[
            _segment("ep1", 0, date="2024-05-01"),
            _segment("ep1", 1, date="2024-05-01"),
            _segment("ep2", 0, date="2024-06-01"),
        ],
        podcasts=[
            {"podcast_name": "Lage der Nation", "language": "de"},
            {"podcast_name": "Apokalypse und Filterkaffee", "language": "de"},
        ],
    )

    result = _service(client).list_podcasts()

    assert result == {
        "podcasts": [
            {"podcast_name": "Apokalypse und Filterkaffee", "language": "de", "genre": None,
             "episode_count": 0, "last_published_at": None, "teams": [], "asr_engine": "auto", "separate_speakers": True},
            {"podcast_name": "Lage der Nation", "language": "de", "genre": "News",
             "episode_count": 2, "last_published_at": "2024-06-01", "teams": [], "asr_engine": "auto", "separate_speakers": True},
        ]
    }


def test_list_podcasts_lists_transcribed_podcast_missing_from_definitions():
    client = FakeOpenSearch(segments=[_segment("ep1", 0, podcast="Undefined Pod", genre="Unknown")])

    podcasts = _service(client).list_podcasts()["podcasts"]

    assert podcasts == [{"podcast_name": "Undefined Pod", "language": "de", "genre": "politics",
                         "episode_count": 1, "last_published_at": "2024-05-01", "teams": [], "asr_engine": "auto", "separate_speakers": True}]


def test_list_podcasts_pages_through_every_episode(monkeypatch):
    monkeypatch.setattr(library, "EPISODE_PAGE_SIZE", 2)
    client = FakeOpenSearch(segments=[_segment(f"ep{i}", 0) for i in range(5)])

    podcasts = _service(client).list_podcasts()["podcasts"]

    assert podcasts[0]["episode_count"] == 5
    composite_calls = [body for _, body in client.calls if "aggs" in body]
    assert len(composite_calls) == 3
    assert composite_calls[1]["aggs"]["episodes"]["composite"]["after"] == {
        "podcast_name": "Lage der Nation", "episode_id": "ep1"}


def test_list_podcasts_treats_missing_indices_as_empty():
    client = FakeOpenSearch(missing_indices={library.PODCASTS_INDEX, library.TRANSCRIPTS_INDEX})

    assert _service(client).list_podcasts() == {"podcasts": []}


def test_list_podcasts_raises_unavailable_when_cluster_unreachable():
    client = FakeOpenSearch(error=ConnectionError("Connection refused"))

    with pytest.raises(LibraryUnavailableError, match="Connection refused"):
        _service(client).list_podcasts()


def test_client_factory_failure_is_unavailable():
    def broken():
        raise RuntimeError("no route to host")

    with pytest.raises(LibraryUnavailableError, match="no route to host"):
        LibraryService(broken).list_podcasts()


# --- GET /podcasts/{podcast_name}/episodes ----------------------------------


def test_list_episodes_newest_first_with_undated_last():
    client = FakeOpenSearch(
        segments=[
            _segment("old", 0, date="2023-01-10"),
            _segment("undated", 0, date=""),
            _segment("new", 0, date="2024-07-02"),
            _segment("other", 0, podcast="Other Pod", date="2025-01-01"),
        ]
    )

    result = _service(client).list_episodes("Lage der Nation")

    assert result["podcast_name"] == "Lage der Nation"
    assert [e["episode_id"] for e in result["episodes"]] == ["new", "old", "undated"]
    assert result["episodes"][2]["published_at"] is None


def test_list_episodes_maps_fields_and_counts_guests():
    long_summary = "Wort " * 100
    speakers = [
        {"id": "spk_1", "name": "Ulf", "summary": "", "role": "regular"},
        {"id": "spk_2", "name": "Gast", "summary": "", "role": "guest"},
    ]
    client = FakeOpenSearch(segments=[_segment("ep1", 0, speakers=speakers, summary=long_summary, duration=0.0)])

    episode = _service(client).list_episodes("Lage der Nation")["episodes"][0]

    assert episode["title"] == "Folge ep1"
    assert episode["speakers"] == ["Ulf", "Gast"]
    assert episode["guest_count"] == 1
    # duration_seconds 0.0 means unknown, so the last segment end is used
    assert episode["duration_seconds"] == 9.5
    assert episode["summary_short"].endswith("…")
    assert len(episode["summary_short"]) <= library.SUMMARY_SHORT_CHARS + 1
    assert set(episode) == {"episode_id", "title", "published_at", "duration_seconds",
                            "speakers", "guest_count", "summary_short"}


def test_list_episodes_falls_back_to_segment_speakers_without_summaries():
    client = FakeOpenSearch(segments=[
        _segment("ep1", 0, speakers=[], speaker="SPEAKER_00", summary=""),
        _segment("ep1", 1, speakers=[], speaker="SPEAKER_01", summary=""),
    ])

    episode = _service(client).list_episodes("Lage der Nation")["episodes"][0]

    assert episode["speakers"] == ["SPEAKER_00", "SPEAKER_01"]
    assert episode["guest_count"] == 0
    assert episode["summary_short"] is None


def test_list_episodes_for_defined_podcast_without_episodes_is_empty():
    client = FakeOpenSearch(podcasts=[{"podcast_name": "Neu"}])

    assert _service(client).list_episodes("Neu") == {"podcast_name": "Neu", "episodes": []}


def test_list_episodes_unknown_podcast_is_not_found():
    client = FakeOpenSearch(segments=[_segment("ep1", 0)], podcasts=[{"podcast_name": "Lage der Nation"}])

    with pytest.raises(LibraryNotFoundError, match="No project named Gibt es nicht."):
        _service(client).list_episodes("Gibt es nicht")


# --- GET /episodes/{episode_id} ---------------------------------------------


def test_get_episode_sorts_segments_falls_back_to_original_text_and_keeps_roles():
    speakers = [
        {"id": "spk_1", "name": "Ulf", "summary": "Moderiert.", "role": "regular"},
        {"id": "spk_2", "name": "Gast", "summary": "Erzählt.", "role": "guest"},
        {"id": "spk_3", "name": "Alt", "summary": ""},  # written before role existed
    ]
    client = FakeOpenSearch(segments=[
        _segment("ep1", 2, start=20.0, speakers=speakers, text_current="bearbeitet", updated=True),
        _segment("ep1", 0, start=0.0, speakers=speakers, text_current=None, text_original="erster"),
        _segment("ep1", 1, start=10.0, speakers=speakers, text_current="", text_original="zweiter"),
        _segment("ep2", 0, start=5.0),
    ])

    episode = _service(client).get_episode("ep1")

    assert [s["segment_id"] for s in episode["segments"]] == ["ep1:0", "ep1:1", "ep1:2"]
    assert [s["text"] for s in episode["segments"]] == ["erster", "zweiter", "bearbeitet"]
    assert [s["updated"] for s in episode["segments"]] == [False, False, True]
    assert episode["speakers"] == [
        {"name": "Ulf", "role": "regular", "summary": "Moderiert.", "identification": None},
        {"name": "Gast", "role": "guest", "summary": "Erzählt.", "identification": None},
        {"name": "Alt", "role": "regular", "summary": None, "identification": None},
    ]
    assert episode["podcast_name"] == "Lage der Nation"
    assert episode["title"] == "Folge ep1"
    assert episode["published_at"] == "2024-05-01"
    assert episode["duration_seconds"] == 3600.0
    assert episode["summary"] == "Eine Folge über Politik."
    assert episode["topics"] == ["Politik"]
    assert set(episode["segments"][0]) == {"segment_id", "speaker", "start", "end", "text", "updated", "min_word_score", "uncertain_words"}


def test_get_episode_pages_through_all_segments(monkeypatch):
    monkeypatch.setattr(library, "SEGMENT_PAGE_SIZE", 1000)  # the default; pinned so the call count holds
    client = FakeOpenSearch(segments=[_segment("long", i) for i in range(2500)])

    episode = _service(client).get_episode("long")

    assert len(episode["segments"]) == 2500
    assert len({s["segment_id"] for s in episode["segments"]}) == 2500
    segment_calls = [body for _, body in client.calls if "sort" in body]
    assert len(segment_calls) == 3
    assert "embedding" not in segment_calls[0]["_source"]["includes"]


def test_get_episode_unknown_id_is_not_found():
    client = FakeOpenSearch(segments=[_segment("ep1", 0)])

    with pytest.raises(LibraryNotFoundError, match="No recording with id nope."):
        _service(client).get_episode("nope")


def test_get_episode_raises_unavailable_on_cluster_error():
    client = FakeOpenSearch(error=RuntimeError("ConnectionTimeout"))

    with pytest.raises(LibraryUnavailableError):
        _service(client).get_episode("ep1")


# --- pure helpers -----------------------------------------------------------


def test_segments_body_sorts_with_tiebreaker_and_filters_segments():
    body = build_segments_body("ep1", search_after=[10.0, "ep1:3"])

    assert body["sort"] == [{"start": {"order": "asc"}}, {"segment_id": {"order": "asc"}}]
    assert body["search_after"] == [10.0, "ep1:3"]
    assert {"term": {"document_type": "segment"}} in body["query"]["bool"]["filter"]


def test_shorten_keeps_short_text_and_cuts_on_word_boundary():
    assert shorten("kurz") == "kurz"
    assert shorten(None) is None
    assert shorten("eins zwei drei", limit=9) == "eins…"
