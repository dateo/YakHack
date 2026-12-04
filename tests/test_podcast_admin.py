"""Unit tests for podcast and episode administration (runner/podcast_admin.py)."""
import sys
import types
from urllib.parse import unquote

import pytest

try:
    import magic  # noqa: F401
except ImportError:  # libmagic is missing in some dev containers; metadata only needs the name
    sys.modules["magic"] = types.ModuleType("magic")

from metadata import extract_podcast_name_from_path
from runner.models import podcast_entry_from_dict
from runner.podcast_admin import (
    PODCASTS_INDEX,
    TRANSCRIPTS_INDEX,
    AdminUnavailableError,
    PodcastAdmin,
    PodcastConflictError,
    PodcastNotFoundError,
    PodcastValidationError,
    audio_extension,
    build_podcast_document,
    podcast_folder,
    safe_filename,
    upload_path,
)


class NotFound(Exception):
    status_code = 404


class FakeIndices:
    def __init__(self, client):
        self.client = client
        self.created = []
        self.refreshed = []

    def exists(self, index):
        return index in self.client.docs

    def create(self, index, body):
        self.created.append(index)
        self.client.docs[index] = {}

    def refresh(self, index):
        self.refreshed.append(index)


def _matches(doc_id, doc, query):
    if not query or "match_all" in query:
        return True
    if "term" in query:
        field, value = next(iter(query["term"].items()))
        value_at = doc
        for part in field.removesuffix(".keyword").split("."):
            value_at = value_at.get(part) if isinstance(value_at, dict) else None
        return value_at == value
    if "ids" in query:
        return doc_id in query["ids"]["values"]
    if "bool" in query:
        clause = query["bool"]
        if not all(_matches(doc_id, doc, q) for q in clause.get("filter", [])):
            return False
        if any(_matches(doc_id, doc, q) for q in clause.get("must_not", [])):
            return False
        should = clause.get("should", [])
        if should and not any(_matches(doc_id, doc, q) for q in should):
            return False
        return True
    raise AssertionError(f"unsupported query {query}")


class FakeOpenSearch:
    """Evaluates the query shapes PodcastAdmin sends over in-memory documents."""

    def __init__(self, podcasts=None, transcripts=None, error=None):
        self.docs = {}
        if podcasts is not None:
            self.docs[PODCASTS_INDEX] = dict(podcasts)
        self.docs[TRANSCRIPTS_INDEX] = dict(transcripts or {})
        self.indices = FakeIndices(self)
        self.error = error
        self.indexed = []

    def _check(self):
        if self.error:
            raise self.error

    def search(self, index, body):
        self._check()
        if index not in self.docs:
            raise NotFound("index_not_found_exception")
        hits = [
            {"_id": doc_id, "_source": doc}
            for doc_id, doc in self.docs[index].items()
            if _matches(doc_id, doc, body.get("query"))
        ]
        return {"hits": {"hits": hits[: body.get("size", 10)]}}

    def get(self, index, id):
        self._check()
        if id not in self.docs.get(index, {}):
            raise NotFound("not_found")
        return {"found": True, "_id": id, "_source": self.docs[index][id]}

    def index(self, index, id, body, refresh=False):
        self._check()
        self.indexed.append((index, id, refresh))
        self.docs.setdefault(index, {})[id] = body
        return {"_id": id}

    def update(self, index, id, body, refresh=False):
        self._check()
        if id not in self.docs.get(index, {}):
            raise NotFound("document_missing_exception")
        self.docs[index][id] = {**self.docs[index][id], **body["doc"]}
        return {"_id": id}

    def delete(self, index, id, refresh=False):
        self._check()
        if id not in self.docs.get(index, {}):
            raise NotFound("not_found")
        del self.docs[index][id]
        return {"result": "deleted"}

    def delete_by_query(self, index, body, refresh=False, conflicts=None):
        self._check()
        doomed = [doc_id for doc_id, doc in self.docs[index].items() if _matches(doc_id, doc, body["query"])]
        for doc_id in doomed:
            del self.docs[index][doc_id]
        return {"deleted": len(doomed)}


class FakeStorage:
    def __init__(self, ok=True, files=()):
        self.ok = ok
        self.deleted = []
        self.files = list(files)

    def delete_file(self, path):
        self.deleted.append(path)
        return self.ok

    def find_files_recursive(self, dir_path="", file_extensions=None):
        # like S3: a prefix, so "Pod" also lists "Pod Two/..."
        return [{"path": f, "name": f.rsplit("/", 1)[-1]} for f in self.files if f.startswith(dir_path)]


def episode_docs(episode_id="ep1", source_file="Pod/a.mp3", segments=3, updated_at="2026-11-28T10:00:00+00:00"):
    docs = {
        episode_id: {
            "episode_id": episode_id,
            "source_file": source_file,
            "podcast": {"podcast_name": "Pod"},
            "episodeMetadata": {"display_name": "Folge A", "title": "A"},
        }
    }
    for n in range(segments):
        docs[f"{episode_id}:{n}"] = {
            "document_type": "segment",
            "episode_id": episode_id,
            "segment_id": f"{episode_id}:{n}",
            "podcast_name": "Pod",
            "episode": {"episode_id": episode_id, "updated_at": updated_at, "podcast": {"podcast_name": "Pod"}},
        }
    return docs


# --- validation ---------------------------------------------------------------


def test_build_podcast_document_matches_podcast_entry():
    doc = build_podcast_document(
        "  Mein Podcast ",
        "en",
        " About things ",
        [{"name": " Anna ", "description": "Host"}, {"name": "Ben"}],
    )
    assert doc == {
        "podcast_name": "Mein Podcast",
        "description": "About things",
        "language": "en",
        "asr_engine": "auto",
        "separate_speakers": True,
        "banner": "",
        "default_speakers": [
            {"name": "Anna", "description": "Host", "avatar": "", "voice_sample_segment": None},
            {"name": "Ben", "description": "", "avatar": "", "voice_sample_segment": None},
        ],
        "groups": [],
    }
    entry = podcast_entry_from_dict(doc)
    assert entry.podcast_name == "Mein Podcast"
    assert [speaker.name for speaker in entry.default_speakers] == ["Anna", "Ben"]


@pytest.mark.parametrize(
    "name,message",
    [
        ("", "empty"),
        ("   ", "empty"),
        ("x" * 121, "120"),
        ("a/b", "slash"),
        ("a\\b", "slash"),
        ("..", "dot"),
    ],
)
def test_invalid_podcast_names(name, message):
    with pytest.raises(PodcastValidationError, match=message):
        build_podcast_document(name)


def test_name_of_120_characters_is_allowed():
    assert build_podcast_document("x" * 120)["podcast_name"] == "x" * 120


def test_speakers_need_unique_non_empty_names():
    with pytest.raises(PodcastValidationError, match="needs a name"):
        build_podcast_document("Pod", default_speakers=[{"name": " "}])
    with pytest.raises(PodcastValidationError, match="twice"):
        build_podcast_document("Pod", default_speakers=[{"name": "Anna"}, {"name": "anna"}])


def test_empty_language_defaults_to_german():
    assert build_podcast_document("Pod", language="")["language"] == "de"


# --- upload paths ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["Mein Podcast", "100% Wahr", "Was? #1", "Café Größe", "a%20b"])
def test_podcast_folder_round_trips_through_path_extraction(name):
    path = f"{podcast_folder(name)}/episode.mp3"
    assert extract_podcast_name_from_path(path) == name
    assert unquote(podcast_folder(name)) == name
    assert "?" not in podcast_folder(name) and "#" not in podcast_folder(name)


def test_safe_filename():
    assert safe_filename("Folge 12: Der Anfang!.MP3") == "Folge 12_ Der Anfang.mp3"
    assert safe_filename("../../etc/passwd.mp3") == "passwd.mp3"
    assert safe_filename("C:\\Users\\me\\Größe.wav") == "Größe.wav"
    assert safe_filename("???.mp3") == "episode.mp3"
    assert safe_filename(".hidden.ogg") == "hidden.ogg"


def test_audio_extension():
    assert audio_extension("A.M4A") == ".m4a"
    for bad in ("notes.txt", "noext", None, "x.mp3.exe"):
        with pytest.raises(PodcastValidationError, match="not supported"):
            audio_extension(bad)


def test_upload_path_adds_suffix_when_taken():
    taken = {"Pod/a.mp3"}
    assert upload_path("Pod", "b.mp3", taken.__contains__) == "Pod/b.mp3"
    assert upload_path("Pod", "a.mp3", taken.__contains__, suffix_factory=lambda: "1a2b3c") == "Pod/a-1a2b3c.mp3"


def test_upload_path_gives_up_after_attempts():
    with pytest.raises(PodcastConflictError):
        upload_path("Pod", "a.mp3", lambda path: True, suffix_factory=lambda: "same")


# --- create podcast ---------------------------------------------------------------


def test_create_podcast_creates_missing_index_and_stores_document():
    client = FakeOpenSearch(podcasts=None)
    admin = PodcastAdmin(lambda: client)

    result = admin.create_podcast("Neu", "de", "", [{"name": "Anna", "description": "Host"}])

    assert result == {
        "podcast_name": "Neu",
        "language": "de",
        "asr_engine": "auto",
        "separate_speakers": True,
        "description": "",
        "default_speakers": [{"name": "Anna", "description": "Host"}],
        "teams": [],
    }
    assert client.indices.created == [PODCASTS_INDEX]
    assert client.indexed == [(PODCASTS_INDEX, "Neu", True)]
    assert client.docs[PODCASTS_INDEX]["Neu"]["default_speakers"][0]["voice_sample_segment"] is None


def test_create_podcast_rejects_duplicate_ignoring_case():
    # Stored under a different document id: found by searching, not by id.
    client = FakeOpenSearch(podcasts={"random-id": {"podcast_name": "Mein Podcast"}})
    admin = PodcastAdmin(lambda: client)

    with pytest.raises(PodcastConflictError, match="A project named mein podcast already exists."):
        admin.create_podcast("mein podcast")
    assert client.indexed == []


def test_create_podcast_validates_before_touching_opensearch():
    client = FakeOpenSearch(error=RuntimeError("down"))
    with pytest.raises(PodcastValidationError):
        PodcastAdmin(lambda: client).create_podcast("a/b")


def test_create_podcast_unavailable():
    client = FakeOpenSearch(podcasts={}, error=ConnectionError("connection refused"))
    with pytest.raises(AdminUnavailableError, match="connection refused"):
        PodcastAdmin(lambda: client).create_podcast("Pod")

    def broken():
        raise ConnectionError("no host")

    with pytest.raises(AdminUnavailableError, match="no host"):
        PodcastAdmin(broken).create_podcast("Pod")


def test_find_podcast_prefers_exact_then_case_insensitive():
    client = FakeOpenSearch(podcasts={"1": {"podcast_name": "Pod"}, "2": {"podcast_name": "POD"}})
    admin = PodcastAdmin(lambda: client)
    assert admin.find_podcast("POD")["podcast_name"] == "POD"
    assert admin.find_podcast("pod")["podcast_name"] == "Pod"
    with pytest.raises(PodcastNotFoundError):
        admin.find_podcast("Other")


def test_find_podcast_with_missing_index_is_not_found():
    with pytest.raises(PodcastNotFoundError):
        PodcastAdmin(lambda: FakeOpenSearch(podcasts=None)).find_podcast("Pod")


# --- source lookup ---------------------------------------------------------------


def test_find_episode_source_from_episode_document():
    admin = PodcastAdmin(lambda: FakeOpenSearch(transcripts=episode_docs()))
    assert admin.find_episode_source("ep1") == {
        "episode_id": "ep1",
        "source_file": "Pod/a.mp3",
        "podcast_name": "Pod",
        "display_name": "Folge A",
        "published_date": None,
    }


def test_find_episode_source_returns_the_stored_date():
    docs = episode_docs()
    docs["ep1"]["episodeMetadata"]["date"] = "2025-03-02"
    admin = PodcastAdmin(lambda: FakeOpenSearch(transcripts=docs))
    assert admin.find_episode_source("ep1")["published_date"] == "2025-03-02"


def test_find_episode_source_without_source_file():
    docs = episode_docs()
    del docs["ep1"]  # only segment documents, which carry no source file
    admin = PodcastAdmin(lambda: FakeOpenSearch(transcripts=docs))
    with pytest.raises(PodcastNotFoundError, match="no stored audio file"):
        admin.find_episode_source("ep1")


def test_find_episode_source_from_segment_episode_block():
    docs = episode_docs()
    del docs["ep1"]
    docs["ep1:0"]["episode"]["source_file"] = "Pod/a.mp3"
    admin = PodcastAdmin(lambda: FakeOpenSearch(transcripts=docs))
    assert admin.find_episode_source("ep1")["source_file"] == "Pod/a.mp3"


def test_find_episode_source_unknown_episode():
    admin = PodcastAdmin(lambda: FakeOpenSearch(transcripts=episode_docs()))
    with pytest.raises(PodcastNotFoundError, match="No recording with id nope"):
        admin.find_episode_source("nope")


def test_find_processed_episode_by_source_file():
    client = FakeOpenSearch(transcripts=episode_docs())
    admin = PodcastAdmin(lambda: client)
    assert admin.find_processed_episode("Pod/a.mp3") == "ep1"
    assert admin.find_processed_episode("Pod/other.mp3") is None
    assert client.indices.refreshed == [TRANSCRIPTS_INDEX, TRANSCRIPTS_INDEX]


def test_find_processed_episode_since_requires_fresh_segments():
    client = FakeOpenSearch(transcripts=episode_docs(updated_at="2026-11-28T10:00:00.500000+00:00"))
    admin = PodcastAdmin(lambda: client)
    assert admin.find_processed_episode("Pod/a.mp3", since="2026-11-28T10:00:00+00:00") == "ep1"
    assert admin.find_processed_episode("Pod/a.mp3", since="2026-11-28T11:00:00+00:00") is None


# --- delete ---------------------------------------------------------------------


def test_delete_episode_removes_episode_and_segments_only():
    docs = {**episode_docs(), **episode_docs("ep2", "Pod/b.mp3", segments=2)}
    client = FakeOpenSearch(transcripts=docs)
    storage = FakeStorage()
    admin = PodcastAdmin(lambda: client, lambda: storage)

    result = admin.delete_episode("ep1")

    assert result == {"episode_id": "ep1", "deleted_documents": 4, "audio_deleted": False}
    assert sorted(client.docs[TRANSCRIPTS_INDEX]) == ["ep2", "ep2:0", "ep2:1"]
    assert storage.deleted == []


def test_delete_episode_with_audio():
    client = FakeOpenSearch(transcripts=episode_docs())
    storage = FakeStorage()
    result = PodcastAdmin(lambda: client, lambda: storage).delete_episode("ep1", delete_audio=True)
    assert result["audio_deleted"] is True
    assert storage.deleted == ["Pod/a.mp3"]


def test_delete_episode_reports_audio_failure():
    client = FakeOpenSearch(transcripts=episode_docs())
    result = PodcastAdmin(lambda: client, lambda: FakeStorage(ok=False)).delete_episode("ep1", delete_audio=True)
    assert result["deleted_documents"] == 4
    assert result["audio_deleted"] is False


def test_delete_unknown_episode_is_not_found():
    client = FakeOpenSearch(transcripts=episode_docs())
    with pytest.raises(PodcastNotFoundError):
        PodcastAdmin(lambda: client).delete_episode("nope")
    assert len(client.docs[TRANSCRIPTS_INDEX]) == 4


def test_delete_unavailable():
    client = FakeOpenSearch(transcripts=episode_docs(), error=ConnectionError("timeout"))
    with pytest.raises(AdminUnavailableError, match="timeout"):
        PodcastAdmin(lambda: client).delete_episode("ep1")


# --- deleting a podcast -------------------------------------------------------


def _two_podcasts():
    transcripts = {**episode_docs("ep1", "Pod/a.mp3", 2), **episode_docs("ep2", "Pod/b.mp3", 2)}
    other = episode_docs("ep9", "Pod Two/z.mp3", 1)
    for doc in other.values():
        if "podcast_name" in doc:
            doc["podcast_name"] = "Pod Two"
        doc.get("podcast", {})["podcast_name"] = "Pod Two"
        if "episode" in doc:
            doc["episode"]["podcast"]["podcast_name"] = "Pod Two"
    transcripts.update(other)
    podcasts = {"Pod": {"podcast_name": "Pod"}, "Pod Two": {"podcast_name": "Pod Two"}}
    return FakeOpenSearch(podcasts=podcasts, transcripts=transcripts)


def test_delete_podcast_removes_definition_episodes_and_segments_only_of_that_podcast():
    client, storage = _two_podcasts(), FakeStorage()
    admin = PodcastAdmin(lambda: client, lambda: storage)

    result = admin.delete_podcast("pod", delete_audio=True)

    assert result == {"podcast_name": "Pod", "deleted_documents": 6, "audio_files_deleted": 2}
    assert sorted(storage.deleted) == ["Pod/a.mp3", "Pod/b.mp3"]
    assert set(client.docs[PODCASTS_INDEX]) == {"Pod Two"}
    assert set(client.docs[TRANSCRIPTS_INDEX]) == {"ep9", "ep9:0"}


def test_delete_podcast_keeps_audio_unless_asked():
    client, storage = _two_podcasts(), FakeStorage()

    result = PodcastAdmin(lambda: client, lambda: storage).delete_podcast("Pod")

    assert result["audio_files_deleted"] == 0 and storage.deleted == []


def test_delete_unknown_podcast_is_not_found():
    with pytest.raises(PodcastNotFoundError, match="No project named Nope"):
        PodcastAdmin(lambda: _two_podcasts()).delete_podcast("Nope")


def test_delete_podcast_without_episodes_removes_the_definition():
    client = FakeOpenSearch(podcasts={"Empty": {"podcast_name": "Empty"}}, transcripts={})

    result = PodcastAdmin(lambda: client).delete_podcast("Empty")

    assert result["deleted_documents"] == 0
    assert client.docs[PODCASTS_INDEX] == {}


# --- speech recognition per podcast (#13) -------------------------------------------


def test_new_podcast_stores_its_asr_engine():
    client = FakeOpenSearch(podcasts={})
    result = PodcastAdmin(lambda: client).create_podcast("Talk", "en", asr_engine="Whisper")
    assert result["asr_engine"] == "whisper"
    assert podcast_entry_from_dict(client.docs[PODCASTS_INDEX]["Talk"]).asr_engine == "whisper"


def test_unknown_asr_engine_is_a_validation_error():
    with pytest.raises(PodcastValidationError, match="auto, whisper, parakeet"):
        build_podcast_document("Talk", asr_engine="kaldi")


def test_set_podcast_asr_engine_updates_the_document():
    client = FakeOpenSearch(podcasts={"Talk": {"podcast_name": "Talk", "language": "en"}})
    admin = PodcastAdmin(lambda: client)
    assert admin.set_podcast_asr_engine("talk", "parakeet") == {"podcast_name": "Talk", "asr_engine": "parakeet"}
    assert client.docs[PODCASTS_INDEX]["Talk"] == {"podcast_name": "Talk", "language": "en", "asr_engine": "parakeet"}


def test_set_podcast_asr_engine_rewrites_hand_made_documents_under_the_name():
    client = FakeOpenSearch(podcasts={"random-id": {"podcast_name": "Talk"}})
    PodcastAdmin(lambda: client).set_podcast_asr_engine("Talk", "whisper")
    assert client.docs[PODCASTS_INDEX]["Talk"]["asr_engine"] == "whisper"


def test_set_podcast_asr_engine_errors():
    client = FakeOpenSearch(podcasts={"Talk": {"podcast_name": "Talk"}})
    with pytest.raises(PodcastValidationError):
        PodcastAdmin(lambda: client).set_podcast_asr_engine("Talk", "kaldi")
    with pytest.raises(PodcastNotFoundError):
        PodcastAdmin(lambda: client).set_podcast_asr_engine("Nope", "auto")


def test_old_or_hand_edited_podcasts_fall_back_to_auto():
    assert podcast_entry_from_dict({"podcast_name": "Old"}).asr_engine == "auto"
    assert podcast_entry_from_dict({"podcast_name": "Odd", "asr_engine": "kaldi"}).asr_engine == "auto"


# --- single-speaker podcasts ----------------------------------------------------------


def test_new_podcast_can_be_single_speaker():
    client = FakeOpenSearch(podcasts={})
    result = PodcastAdmin(lambda: client).create_podcast("Solo", separate_speakers=False)
    assert result["separate_speakers"] is False
    assert podcast_entry_from_dict(client.docs[PODCASTS_INDEX]["Solo"]).separate_speakers is False
    assert podcast_entry_from_dict({"podcast_name": "Old"}).separate_speakers is True


def test_update_podcast_settings_changes_only_what_is_sent():
    client = FakeOpenSearch(podcasts={"Solo": {"podcast_name": "Solo", "asr_engine": "whisper"}})
    admin = PodcastAdmin(lambda: client)
    result = admin.update_podcast_settings("solo", {"separate_speakers": False})
    assert result == {"podcast_name": "Solo", "asr_engine": "whisper", "separate_speakers": False}
    assert client.docs[PODCASTS_INDEX]["Solo"] == {"podcast_name": "Solo", "asr_engine": "whisper", "separate_speakers": False}


@pytest.mark.parametrize("settings", [{"separate_speakers": "no"}, {"asr_engine": "kaldi"}, {"banner": "x"}])
def test_update_podcast_settings_rejects_bad_values(settings):
    client = FakeOpenSearch(podcasts={"Solo": {"podcast_name": "Solo"}})
    with pytest.raises(PodcastValidationError):
        PodcastAdmin(lambda: client).update_podcast_settings("Solo", settings)
    assert client.docs[PODCASTS_INDEX]["Solo"] == {"podcast_name": "Solo"}


def test_delete_podcast_also_deletes_uploads_without_an_episode():
    """An upload whose processing failed has no episode; its audio must not stay behind."""
    client = _two_podcasts()
    storage = FakeStorage(files=["Pod/a.mp3", "Pod/failed-upload.mp3", "Pod Two/c.mp3", "Podcast/x.mp3"])

    result = PodcastAdmin(lambda: client, lambda: storage).delete_podcast("Pod", delete_audio=True)

    assert sorted(storage.deleted) == ["Pod/a.mp3", "Pod/b.mp3", "Pod/failed-upload.mp3"]
    assert result["audio_files_deleted"] == 3


def test_delete_podcast_survives_a_failing_folder_listing():
    class Broken(FakeStorage):
        def find_files_recursive(self, dir_path="", file_extensions=None):
            raise ConnectionError("NAS unreachable")

    storage = Broken()
    PodcastAdmin(lambda: _two_podcasts(), lambda: storage).delete_podcast("Pod", delete_audio=True)
    assert sorted(storage.deleted) == ["Pod/a.mp3", "Pod/b.mp3"]


def test_cleanup_finds_only_prefixed_folders_without_a_podcast():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("cleanup", Path(__file__).parent.parent / "scripts" / "cleanup_orphan_audio.py")
    cleanup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cleanup)
    files = ["e2e-de-1a2b/conversation-de.mp3", "e2e-en-3c4d/conversation-en.mp3", "e2e-en-3c4d/again.mp3",
             "e2e-live/kept.mp3", "Real Podcast/ep1.mp3", "loose-file.mp3"]
    found = cleanup.orphans(files, defined_folders={"e2e-live", "Real Podcast"}, prefix="e2e-")
    assert found == {"e2e-de-1a2b": ["e2e-de-1a2b/conversation-de.mp3"],
                     "e2e-en-3c4d": ["e2e-en-3c4d/conversation-en.mp3", "e2e-en-3c4d/again.mp3"]}
