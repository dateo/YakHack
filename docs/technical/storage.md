# Storage

## Audio Storage

Audio is stored through the S3 API (`seaweed_storage.py`). `STORAGE_BACKEND` (`config.py`) chooses the server:

- `seaweedfs` (default): the SeaweedFS containers of the compose files. YakHack uses S3 and falls back to the filer API when S3 is not reachable. S3 is tried again at most every 30 seconds, so the storage does not stay on the filer for good.
- `s3`: any S3-compatible server, for example MinIO, Garage or a NAS's S3 service. There is no filer; every operation goes through S3. See `docker/storage.env.example`.

Settings: `S3_ENDPOINT`, `S3_BUCKET` (default: `SEAWEED_BUCKET`), `S3_ACCESS_KEY`, `S3_SECRET_KEY`, and optionally `S3_REGION`, `S3_ADDRESSING_STYLE` (`path` or `virtual`), `S3_CA_BUNDLE` and `S3_VERIFY_TLS`. With `seaweedfs`, `SEAWEED_FILER_URL` is required.

### Responsibilities

- Store source audio files: uploads go to `<project folder>/<safe file name>`; a short random suffix is added if the name is taken, so no file is overwritten (`runner/podcast_admin.py`)
- Store voice samples of regular speakers (`output/<name>/<file>`, read by `main.process`)
- Persist data across container restarts

Deleting a project or a recording also deletes its audio when the request asks for it (`?delete_audio=true`). If the storage is unavailable, an upload is refused with 503.

### SeaweedFS Layout

The S3 gateway keeps bucket contents under `SEAWEED_BUCKETS_FOLDER` (default `/buckets`) on the filer, so the filer fallback reads and writes `/buckets/<bucket>/<path>`. Files that older versions wrote through the filer to `/<bucket>/<path>` stay readable.

### Operational Requirements

- Master, volume, and filer metadata must persist on mounted volumes
- Filer metadata must be stored in the filer volume
- Service health and startup order must be explicit in container orchestration

## OpenSearch

OpenSearch stores transcripts, their vector search data, and everything people and models add to them. Each index is created on first use.

| Index | Contents | Code |
|---|---|---|
| `yakhack_index` | one episode document per recording and one segment document per segment, with embeddings | `runner/opensearch_service.py`, `runner/segment_index.py` |
| `yakhack-podcasts` | project definitions: language, speech recognition, speaker separation, teams (`groups`), regular speakers | `runner/podcast_admin.py` |
| `yakhack-statement-reviews` | reviews of summary statements, one per recording and statement | `runner/statement_review.py` |
| `yakhack-chat-answers` | saved chat answers with their checked statements (unless `CHAT_SAVE=off`) | `runner/chat_answers.py` |
| `yakhack-analysis` | analyses with their codebook versions, one document each | `runner/analysis.py` |
| `yakhack-codings` | coding runs, coded units, samples, human codings, reviews, suggestions and hypothesis checks (`doc_type`) | `runner/coding.py` |
| `yakhack-questionnaires` | questionnaires, one document each | `runner/questionnaires.py` |
| `yakhack-questionnaire-answers` | answers to questionnaires | `runner/questionnaire_answers.py` |
| `yakhack-questionnaire-feedback` | free-text answers with embeddings, for chat; no respondent | `runner/questionnaire_feedback.py` |
| `yakhack-audit` | the access log | `runner/audit.py` |

### Data Shape

`yakhack_index` holds two kinds of document (see [search-and-indexing.md](search-and-indexing.md)):

- the episode document: the whole processing result, id = `episode_id`, without an embedding
- segment documents, id `<episode_id>:<n>`

Segment documents carry:

- `document_type` (`"segment"`)
- `episode_id`, `segment_id`, `podcast_name`, `episode_title`
- `text_current`, `text_original`
- update metadata: `updated`, `updated_by`, `updated_at`
- `start`, `end`, `speaker`
- `min_word_score` and `uncertain_words`
- the `episode` and `summary` objects of their recording
- the embedding vector

## Persistence Policy

- The audio storage is the source of truth for source files
- OpenSearch is the source of truth for indexed search data
- The generated schema file (`shared/contracts/runner_schema.json`) is only written by `runner/pipeline.py`, which the API and `main.py` do not use. It is not regenerated after processing; see [runner-schema.md](runner-schema.md)
