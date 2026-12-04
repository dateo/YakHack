"""
Podcast and episode administration for the web app.

Backs these endpoints in api_server.py:

    POST   /podcasts                         -> create_podcast()
    POST   /podcasts/{podcast_name}/episodes -> find_podcast(), upload_path()
    POST   /episodes/{episode_id}/reprocess  -> find_episode_source()
    DELETE /episodes/{episode_id}            -> delete_episode()

and helps the job worker decide whether a run stored its episode
(find_processed_episode).

Storage layout: an upload is stored at "<podcast folder>/<file name>". The
processing paths take the podcast from the parent folder of the audio path
(metadata.extract_podcast_name_from_path, which URL-decodes it), so the folder
is the podcast name with only the characters that decoding or a filer URL
would change ("%", "?", "#", "\\") percent-encoded.

Episodes are stored twice in yakhack_index: an episode document (the whole
Result, id = episode_id, with source_file) and one segment document per
transcript segment (document_type "segment", id "<episode_id>:<n>").

Validation and path building are pure functions; PodcastAdmin adds OpenSearch
and storage access through injectable dependencies.
"""

from __future__ import annotations

import os
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from logger import logger
from runner.asr_engines import EngineSettingError, validate_setting

PODCASTS_INDEX = "yakhack-podcasts"
TRANSCRIPTS_INDEX = "yakhack_index"
PODCAST_DEFINITIONS_LIMIT = 1000

PODCAST_NAME_MAX = 120
ALLOWED_AUDIO_EXTENSIONS = (".mp3", ".m4a", ".mp4", ".wav", ".flac", ".ogg", ".opus", ".aac")
AUDIO_CONTENT_TYPES = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "video/mp4",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".aac": "audio/aac",
}
FILENAME_STEM_MAX = 120

_FOLDER_ESCAPES = {"%": "%25", "?": "%3F", "#": "%23", "\\": "%5C"}
_SEGMENT_FILTER = {"term": {"document_type": "segment"}}

PODCASTS_INDEX_BODY = {
    "mappings": {
        "properties": {
            "podcast_name": {"type": "keyword"},
            "language": {"type": "keyword"},
            "asr_engine": {"type": "keyword"},
            "separate_speakers": {"type": "boolean"},
            "description": {"type": "text"},
            "banner": {"type": "keyword"},
            "default_speakers": {"type": "object", "enabled": True},
            "groups": {"type": "keyword"},
        }
    }
}


class PodcastAdminError(Exception):
    """Base class for administration requests that cannot be carried out."""


class PodcastValidationError(PodcastAdminError, ValueError):
    """The request data is invalid (HTTP 400)."""


class PodcastConflictError(PodcastAdminError):
    """The request clashes with existing data (HTTP 409)."""


class PodcastNotFoundError(PodcastAdminError, LookupError):
    """The podcast or episode does not exist (HTTP 404)."""


class AdminUnavailableError(PodcastAdminError):
    """OpenSearch could not be reached (HTTP 503)."""


# --- validation and documents ------------------------------------------------


def validate_podcast_name(name: Any) -> str:
    """Trimmed podcast name; it becomes a storage folder, so no slashes."""
    text = str(name or "").strip()
    if not text:
        raise PodcastValidationError("The project name must not be empty.")
    if len(text) > PODCAST_NAME_MAX:
        raise PodcastValidationError(f"The project name must be at most {PODCAST_NAME_MAX} characters long.")
    if "/" in text or "\\" in text:
        raise PodcastValidationError("The project name must not contain a slash.")
    if text in (".", ".."):
        raise PodcastValidationError("The project name must not be a dot or two dots.")
    return text


def validate_asr_engine(value: Any) -> str:
    """The podcast's speech recognition setting: auto, whisper or parakeet."""
    try:
        return validate_setting(value)
    except EngineSettingError as exc:
        raise PodcastValidationError(str(exc)) from exc


def validate_separate_speakers(value: Any) -> bool:
    if not isinstance(value, bool):
        raise PodcastValidationError("separate_speakers must be true or false.")
    return value


def build_podcast_document(
    podcast_name: Any,
    language: Any = "de",
    description: Any = "",
    default_speakers: Optional[List[Dict[str, Any]]] = None,
    groups: Optional[List[str]] = None,
    asr_engine: Any = "auto",
    separate_speakers: Any = True,
) -> Dict[str, Any]:
    """
    Validate a new podcast and build its yakhack-podcasts document.
    groups: the teams that may see it, already checked (runner.access).

    The document has the fields of PodcastEntry, so podcast_entry_from_dict
    reads it back.
    """
    name = validate_podcast_name(podcast_name)
    engine = validate_asr_engine(asr_engine)
    speakers: List[Dict[str, Any]] = []
    seen = set()
    for raw in default_speakers or []:
        raw = raw if isinstance(raw, dict) else {}
        speaker_name = str(raw.get("name") or "").strip()
        if not speaker_name:
            raise PodcastValidationError("Every speaker needs a name.")
        if speaker_name.lower() in seen:
            raise PodcastValidationError(f"The speaker {speaker_name} is listed twice.")
        seen.add(speaker_name.lower())
        speakers.append(
            {
                "name": speaker_name,
                "description": str(raw.get("description") or "").strip(),
                "avatar": "",
                "voice_sample_segment": None,
            }
        )
    return {
        "podcast_name": name,
        "description": str(description or "").strip(),
        "language": str(language or "").strip() or "de",
        "asr_engine": engine,
        "separate_speakers": validate_separate_speakers(separate_speakers),
        "banner": "",
        "default_speakers": speakers,
        "groups": list(groups or []),
    }


def podcast_response(document: Dict[str, Any]) -> Dict[str, Any]:
    """The POST /podcasts response body."""
    return {
        "podcast_name": document["podcast_name"],
        "language": document["language"],
        "asr_engine": document.get("asr_engine") or "auto",
        "separate_speakers": document.get("separate_speakers") is not False,
        "description": document["description"],
        "default_speakers": [
            {"name": speaker["name"], "description": speaker["description"]}
            for speaker in document["default_speakers"]
        ],
        "teams": list(document.get("groups") or []),
    }


# --- upload paths -------------------------------------------------------------


def audio_extension(filename: Any) -> str:
    """Lower-case extension of an upload; raises if it is not a supported audio type."""
    extension = os.path.splitext(str(filename or ""))[1].lower()
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        allowed = ", ".join(ALLOWED_AUDIO_EXTENSIONS)
        raise PodcastValidationError(f"This file type is not supported. Upload one of: {allowed}.")
    return extension


def podcast_folder(podcast_name: str) -> str:
    """
    Storage folder for a podcast.

    extract_podcast_name_from_path URL-decodes the folder, and filer URLs are
    built without quoting, so the characters either would change are
    percent-encoded; decoding gives back exactly podcast_name.
    """
    return "".join(_FOLDER_ESCAPES.get(char, char) for char in podcast_name)


def safe_filename(filename: Any) -> str:
    """
    A readable, storage-safe file name keeping the (lower-case) extension.

    Letters (any script), digits, spaces and - _ . , ( ) are kept; anything
    else becomes "_".
    """
    base = os.path.basename(str(filename or "").replace("\\", "/"))
    stem, extension = os.path.splitext(base)
    stem = unicodedata.normalize("NFC", stem)
    stem = re.sub(r"[^\w \-.,()]", "_", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" ._")
    stem = stem[:FILENAME_STEM_MAX].rstrip(" ._") or "episode"
    return f"{stem}{extension.lower()}"


def upload_path(
    podcast_name: str,
    filename: Any,
    exists: Callable[[str], bool],
    suffix_factory: Callable[[], str] = lambda: uuid.uuid4().hex[:6],
    attempts: int = 5,
) -> str:
    """
    Storage path for an upload, "<podcast folder>/<safe file name>".

    If that path is taken, a short random suffix is added before the
    extension so an existing file is never overwritten.
    """
    folder = podcast_folder(podcast_name)
    name = safe_filename(filename)
    path = f"{folder}/{name}"
    if not exists(path):
        return path
    stem, extension = os.path.splitext(name)
    for _ in range(attempts):
        candidate = f"{folder}/{stem}-{suffix_factory()}{extension}"
        if not exists(candidate):
            return candidate
    raise PodcastConflictError("Could not find a free file name for this upload. Rename the file and try again.")


# --- OpenSearch-backed service --------------------------------------------------


def _status(exc: Exception) -> Any:
    return getattr(exc, "status_code", None) or getattr(exc, "status", None)


def _is_missing(exc: Exception) -> bool:
    return _status(exc) == 404 or "index_not_found" in str(exc) or "not_found" in str(exc).lower()


def _default_client() -> Any:
    # _load_client, not init(): init() also loads the embedding model.
    from runner.opensearch_service import open_search_service

    return open_search_service._load_client()


def _parse_time(value: Any) -> Optional[datetime]:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


class PodcastAdmin:
    """
    Create podcasts, look up and delete episodes.

    Args:
        client_factory: returns an OpenSearch client; injectable for tests
        storage_factory: returns the audio storage (SeaweedStorage or a fake);
            only needed for deleting audio
        transcripts_index: index holding episode and segment documents
        podcasts_index: index holding podcast definitions
    """

    def __init__(
        self,
        client_factory: Callable[[], Any] = _default_client,
        storage_factory: Callable[[], Any] = lambda: None,
        *,
        transcripts_index: str = TRANSCRIPTS_INDEX,
        podcasts_index: str = PODCASTS_INDEX,
    ) -> None:
        self.client_factory = client_factory
        self.storage_factory = storage_factory
        self.transcripts_index = transcripts_index
        self.podcasts_index = podcasts_index

    def _client(self) -> Any:
        try:
            return self.client_factory()
        except Exception as exc:
            logger.error(f" [ADMIN] Could not create OpenSearch client: {exc}")
            raise AdminUnavailableError(str(exc)) from exc

    def _search(self, client: Any, index: str, body: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Hits of a search; a missing index reads as empty."""
        try:
            response = client.search(index=index, body=body)
        except Exception as exc:
            if _is_missing(exc):
                return []
            logger.error(f" [ADMIN] Search on {index} failed: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        return response.get("hits", {}).get("hits", [])

    # --- podcasts ---

    def _podcast_docs(self, client: Any) -> List[Dict[str, Any]]:
        hits = self._search(
            client, self.podcasts_index, {"size": PODCAST_DEFINITIONS_LIMIT, "query": {"match_all": {}}}
        )
        return [hit.get("_source", {}) for hit in hits]

    def podcast_definitions(self) -> List[Dict[str, Any]]:
        """Every podcast document (for access checks)."""
        return self._podcast_docs(self._client())

    def set_podcast_teams(self, podcast_name: str, groups: List[str]) -> Dict[str, Any]:
        """
        Replace the teams of a defined podcast (groups already validated).

        Raises:
            PodcastNotFoundError: no such podcast is defined.
        """
        doc = self.find_podcast(podcast_name)
        name = str(doc.get("podcast_name") or "").strip()
        client = self._client()
        try:
            client.indices.put_mapping(index=self.podcasts_index, body={"properties": {"groups": {"type": "keyword"}}})
        except Exception as exc:  # an index created before teams existed; dynamic mapping still works
            logger.debug(f" [ADMIN] groups mapping not updated: {exc}")
        try:
            client.update(index=self.podcasts_index, id=name, body={"doc": {"groups": list(groups)}}, refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                # documents written by hand may use another id: rewrite under the name
                client.index(index=self.podcasts_index, id=name, body={**doc, "groups": list(groups)}, refresh=True)
            else:
                logger.error(f" [ADMIN] Could not change the teams of {name}: {exc}")
                raise AdminUnavailableError(str(exc)) from exc
        logger.info(f" [ADMIN] Teams of {name}: {', '.join(groups) or 'none (admins only)'}")
        return {"podcast_name": name, "teams": list(groups)}

    def update_podcast_settings(self, podcast_name: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        """
        Change processing settings of a podcast; they apply to episodes
        processed afterwards. settings may hold asr_engine and separate_speakers;
        the others stay as they are.

        Raises:
            PodcastValidationError: an unknown setting or value.
            PodcastNotFoundError: no such podcast is defined.
        """
        validators = {"asr_engine": validate_asr_engine, "separate_speakers": validate_separate_speakers}
        unknown = set(settings) - set(validators)
        if unknown:
            raise PodcastValidationError(f"Unknown project setting: {', '.join(sorted(unknown))}.")
        changes = {key: validators[key](value) for key, value in settings.items()}
        doc = self.find_podcast(podcast_name)
        name = str(doc.get("podcast_name") or "").strip()
        client = self._client()
        try:
            client.indices.put_mapping(index=self.podcasts_index, body={"properties": {
                "asr_engine": {"type": "keyword"}, "separate_speakers": {"type": "boolean"}}})
        except Exception as exc:  # dynamic mapping still works
            logger.debug(f" [ADMIN] settings mapping not updated: {exc}")
        if changes:
            try:
                client.update(index=self.podcasts_index, id=name, body={"doc": changes}, refresh=True)
            except Exception as exc:
                if _is_missing(exc):
                    client.index(index=self.podcasts_index, id=name, body={**doc, **changes}, refresh=True)
                else:
                    logger.error(f" [ADMIN] Could not change the settings of {name}: {exc}")
                    raise AdminUnavailableError(str(exc)) from exc
            logger.info(f" [ADMIN] Settings of {name}: {changes}")
        merged = {**doc, **changes}
        try:
            engine = validate_setting(merged.get("asr_engine"))
        except EngineSettingError:  # a stored value edited by hand
            engine = "auto"
        return {"podcast_name": name, "asr_engine": engine, "separate_speakers": merged.get("separate_speakers") is not False}

    def set_podcast_asr_engine(self, podcast_name: str, asr_engine: Any) -> Dict[str, Any]:
        """Change which speech recognition a podcast's next transcriptions use."""
        result = self.update_podcast_settings(podcast_name, {"asr_engine": asr_engine})
        return {"podcast_name": result["podcast_name"], "asr_engine": result["asr_engine"]}

    def find_podcast(self, podcast_name: str) -> Dict[str, Any]:
        """
        The podcast definition named podcast_name; an exact match wins over a
        case-insensitive one.

        Raises:
            PodcastNotFoundError: no such podcast is defined.
        """
        wanted = str(podcast_name or "").strip()
        docs = self._podcast_docs(self._client())
        exact = [doc for doc in docs if str(doc.get("podcast_name") or "").strip() == wanted]
        loose = [doc for doc in docs if str(doc.get("podcast_name") or "").strip().lower() == wanted.lower()]
        match = (exact or loose or [None])[0]
        if match is None:
            raise PodcastNotFoundError(f"No project named {wanted}. Create it first.")
        return match

    def create_podcast(
        self,
        podcast_name: Any,
        language: Any = "de",
        description: Any = "",
        default_speakers: Optional[List[Dict[str, Any]]] = None,
        groups: Optional[List[str]] = None,
        asr_engine: Any = "auto",
        separate_speakers: Any = True,
    ) -> Dict[str, Any]:
        """
        Store a new podcast definition (document id = podcast name).

        Raises:
            PodcastValidationError: invalid name or speakers.
            PodcastConflictError: a podcast with this name exists, ignoring case.
        """
        document = build_podcast_document(
            podcast_name, language, description, default_speakers, groups, asr_engine, separate_speakers
        )
        name = document["podcast_name"]
        client = self._client()
        try:
            if not client.indices.exists(index=self.podcasts_index):
                client.indices.create(index=self.podcasts_index, body=PODCASTS_INDEX_BODY)
                logger.info(f" [ADMIN] Created index {self.podcasts_index}")
        except Exception as exc:
            if "resource_already_exists" not in str(exc):
                logger.error(f" [ADMIN] Could not prepare {self.podcasts_index}: {exc}")
                raise AdminUnavailableError(str(exc)) from exc

        existing = {str(doc.get("podcast_name") or "").strip().lower() for doc in self._podcast_docs(client)}
        if name.lower() in existing:
            raise PodcastConflictError(f"A project named {name} already exists.")

        try:
            client.index(index=self.podcasts_index, id=name, body=document, refresh=True)
        except Exception as exc:
            logger.error(f" [ADMIN] Could not store podcast {name}: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        logger.info(f" [ADMIN] Created podcast {name} with {len(document['default_speakers'])} speakers")
        return podcast_response(document)

    # --- episodes ---

    def _episode_document(self, client: Any, episode_id: str) -> Optional[Dict[str, Any]]:
        """The episode document (whole Result) by id, or None."""
        try:
            response = client.get(index=self.transcripts_index, id=episode_id)
        except Exception as exc:
            if _is_missing(exc):
                return None
            logger.error(f" [ADMIN] Could not read episode {episode_id}: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        if not response.get("found", True):
            return None
        source = response.get("_source") or {}
        return None if source.get("document_type") == "segment" else source

    def _segment_sample(self, client: Any, episode_id: str) -> Optional[Dict[str, Any]]:
        hits = self._search(
            client,
            self.transcripts_index,
            {
                "size": 1,
                "query": {"bool": {"filter": [_SEGMENT_FILTER, {"term": {"episode_id": episode_id}}]}},
                "_source": {"includes": ["episode_id", "podcast_name", "episode"]},
            },
        )
        return hits[0].get("_source", {}) if hits else None

    def episode_podcast(self, episode_id: str) -> str:
        """
        The podcast an episode belongs to (for access checks).

        Raises:
            PodcastNotFoundError: the episode is unknown.
        """
        client = self._client()
        document = self._episode_document(client, episode_id)
        source = document if document is not None else self._segment_sample(client, episode_id)
        if source is None:
            raise PodcastNotFoundError(f"No recording with id {episode_id}.")
        block = source.get("episode") or {}
        podcast = source.get("podcast") or block.get("podcast") or {}
        return str(source.get("podcast_name") or podcast.get("podcast_name") or "").strip()

    def find_episode_source(self, episode_id: str) -> Dict[str, Any]:
        """
        Where an episode's audio is stored.

        Returns:
            {"episode_id", "source_file", "podcast_name", "display_name"}

        Raises:
            PodcastNotFoundError: the episode is unknown, or has no source file.
        """
        client = self._client()
        document = self._episode_document(client, episode_id)
        segment = None if document else self._segment_sample(client, episode_id)
        if document is None and segment is None:
            raise PodcastNotFoundError(f"No recording with id {episode_id}.")

        if document is not None:
            source_file = document.get("source_file")
            podcast = document.get("podcast") or {}
            metadata = document.get("episodeMetadata") or {}
        else:
            block = segment.get("episode") or {}
            source_file = block.get("source_file") or segment.get("source_file")
            podcast = block.get("podcast") or {"podcast_name": segment.get("podcast_name")}
            metadata = block.get("metadata") or {}
        source_file = str(source_file or "").strip()
        if not source_file:
            raise PodcastNotFoundError("This recording has no stored audio file, so it cannot be processed again.")
        return {
            "episode_id": episode_id,
            "source_file": source_file,
            "podcast_name": str(podcast.get("podcast_name") or ""),
            "display_name": str(metadata.get("display_name") or "") or None,
            "published_date": str(metadata.get("date") or "") or None,
        }

    def _refresh(self, client: Any) -> None:
        """Make recent writes searchable (the index refreshes only every 30 s)."""
        try:
            client.indices.refresh(index=self.transcripts_index)
        except Exception as exc:  # noqa: BLE001 - a stale search is still useful
            logger.warning(f" [ADMIN] Could not refresh {self.transcripts_index}: {exc}")

    def find_processed_episode(self, file_path: str, since: Optional[str] = None) -> Optional[str]:
        """
        The id of the episode stored from file_path, or None.

        Looks up episode documents by source_file. With `since` (ISO time),
        only an episode whose segments were written at or after that time
        counts, which tells a successful reprocess from the old copy.
        """
        client = self._client()
        self._refresh(client)
        hits = self._search(
            client,
            self.transcripts_index,
            {
                "size": 20,
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"source_file.keyword": file_path}},
                            {"term": {"source_file": file_path}},
                        ],
                        "minimum_should_match": 1,
                        "must_not": [_SEGMENT_FILTER],
                    }
                },
                "_source": {"includes": ["episode_id", "source_file"]},
            },
        )
        candidates = [
            str(hit.get("_source", {}).get("episode_id") or hit.get("_id") or "")
            for hit in hits
            if hit.get("_source", {}).get("source_file") == file_path
        ]
        candidates = [episode_id for episode_id in dict.fromkeys(candidates) if episode_id]
        if since is None:
            return candidates[0] if candidates else None

        threshold = _parse_time(since)
        for episode_id in candidates:
            segment = self._segment_sample(client, episode_id)
            updated = _parse_time(((segment or {}).get("episode") or {}).get("updated_at"))
            if updated is not None and threshold is not None and updated >= threshold:
                return episode_id
        return None

    def delete_episode(self, episode_id: str, delete_audio: bool = False) -> Dict[str, Any]:
        """
        Delete an episode document and all its segment documents, and
        optionally its audio file.

        Raises:
            PodcastNotFoundError: nothing was stored for this episode.
        """
        client = self._client()
        source_file = None
        if delete_audio:
            try:
                source_file = self.find_episode_source(episode_id)["source_file"]
            except PodcastNotFoundError:
                source_file = None

        try:
            response = client.delete_by_query(
                index=self.transcripts_index,
                body={
                    "query": {
                        "bool": {
                            "should": [
                                {"term": {"episode_id": episode_id}},
                                {"ids": {"values": [episode_id]}},
                            ],
                            "minimum_should_match": 1,
                        }
                    }
                },
                refresh=True,
                conflicts="proceed",
            )
        except Exception as exc:
            if _is_missing(exc):
                response = {"deleted": 0}
            else:
                logger.error(f" [ADMIN] Could not delete episode {episode_id}: {exc}")
                raise AdminUnavailableError(str(exc)) from exc

        deleted = int(response.get("deleted") or 0)
        if deleted == 0:
            raise PodcastNotFoundError(f"No recording with id {episode_id}.")
        logger.info(f" [ADMIN] Deleted episode {episode_id}: {deleted} documents")

        audio_deleted = False
        if delete_audio and source_file:
            storage = self.storage_factory()
            if storage is None:
                logger.warning(f" [ADMIN] No audio storage configured; kept {source_file}")
            else:
                audio_deleted = bool(storage.delete_file(source_file))
                if not audio_deleted:
                    logger.warning(f" [ADMIN] Audio file {source_file} could not be deleted")
        return {"episode_id": episode_id, "deleted_documents": deleted, "audio_deleted": audio_deleted}


    # --- deleting a podcast ---

    @staticmethod
    def _folder_files(storage: Any, name: str) -> List[str]:
        """Files stored under "<podcast folder>/" (uploads go there); not those of a podcast whose name only starts alike."""
        folder = podcast_folder(name)
        try:
            listed = storage.find_files_recursive(folder) or []
        except Exception as exc:  # listing is a best effort; the episodes' own files are deleted regardless
            logger.warning(f" [ADMIN] Could not list the audio folder of {name}: {exc}")
            return []
        return [str(f.get("path") or "") for f in listed if str(f.get("path") or "").startswith(folder + "/")]

    def delete_podcast(self, podcast_name: str, delete_audio: bool = False) -> Dict[str, Any]:
        """
        Delete a podcast: its definition, every episode and segment document
        filed under it, and optionally the episodes' audio files.

        Episodes are matched by the exact stored name (keyword fields), never
        by text search, so "Brandt" cannot match "Brandt & Weber".

        Raises:
            PodcastNotFoundError: neither a definition nor any episode exists.
        """
        client = self._client()
        wanted = str(podcast_name or "").strip()
        definitions = [
            hit for hit in self._search(client, self.podcasts_index, {"size": PODCAST_DEFINITIONS_LIMIT, "query": {"match_all": {}}})
            if str(hit.get("_source", {}).get("podcast_name") or "").strip().lower() == wanted.lower()
        ]
        exact = [h for h in definitions if str(h["_source"].get("podcast_name") or "").strip() == wanted]
        definitions = exact or definitions
        name = str(definitions[0]["_source"]["podcast_name"]).strip() if definitions else wanted

        by_name = {
            "bool": {
                "should": [
                    {"term": {"podcast_name": name}},
                    {"term": {"podcast.podcast_name.keyword": name}},
                ],
                "minimum_should_match": 1,
            }
        }

        source_files: List[str] = []
        if delete_audio:
            episodes = self._search(
                client,
                self.transcripts_index,
                {"size": 10000, "query": {"bool": {"must_not": [_SEGMENT_FILTER], "filter": [by_name]}},
                 "_source": {"includes": ["source_file"]}},
            )
            source_files = sorted({str(h.get("_source", {}).get("source_file") or "").strip() for h in episodes} - {""})

        try:
            response = client.delete_by_query(
                index=self.transcripts_index, body={"query": by_name}, refresh=True, conflicts="proceed"
            )
        except Exception as exc:
            if _is_missing(exc):
                response = {"deleted": 0}
            else:
                logger.error(f" [ADMIN] Could not delete the episodes of {name}: {exc}")
                raise AdminUnavailableError(str(exc)) from exc
        deleted = int(response.get("deleted") or 0)

        for hit in definitions:
            try:
                client.delete(index=self.podcasts_index, id=hit["_id"], refresh=True)
            except Exception as exc:
                if not _is_missing(exc):
                    logger.error(f" [ADMIN] Could not delete the podcast definition {name}: {exc}")
                    raise AdminUnavailableError(str(exc)) from exc

        if not definitions and deleted == 0:
            raise PodcastNotFoundError(f"No project named {wanted}.")

        audio_deleted = 0
        if delete_audio:
            storage = self.storage_factory()
            if storage is None:
                logger.warning(f" [ADMIN] No audio storage configured; kept {len(source_files)} audio files of {name}")
            else:
                # Uploads whose processing failed have no episode, so also everything in the podcast's folder
                source_files = sorted(set(source_files) | set(self._folder_files(storage, name)))
                audio_deleted = sum(1 for path in source_files if storage.delete_file(path))
        logger.info(f" [ADMIN] Deleted podcast {name}: {deleted} documents, {audio_deleted} audio files")
        return {"podcast_name": name, "deleted_documents": deleted, "audio_files_deleted": audio_deleted}


__all__ = [
    "ALLOWED_AUDIO_EXTENSIONS",
    "AUDIO_CONTENT_TYPES",
    "AdminUnavailableError",
    "PodcastAdmin",
    "PodcastAdminError",
    "PodcastConflictError",
    "PodcastNotFoundError",
    "PodcastValidationError",
    "audio_extension",
    "build_podcast_document",
    "podcast_folder",
    "safe_filename",
    "upload_path",
]
