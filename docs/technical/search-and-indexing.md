# Search And Indexing

## Objectives

YakHack uses OpenSearch for vector similarity search over transcript segments. Chat, the library and the hypothesis checks read segment documents.

## Indexing Rules

- Avoid repeated indexing for unchanged content
- Batch index segment documents
- Preserve a stable document structure for the UI and search layer
- Optimize for vector search on segment-level content

## Document Strategy

Each processed recording is stored twice in `yakhack_index` (`runner/podcast_admin.py`, `runner/segment_index.py`):

- one **episode document**: the whole processing result (`Result`), id = `episode_id`, with `source_file`. It has no embedding. `main.process` and `process_file_force` in `api_server.py` write it with `opensearch.insert_segment`.
- one **segment document** per transcript segment that has text: `document_type` `"segment"`, id `<episode_id>:<n>`, with its own embedding. The `episode` and `summary` objects are copied into every segment, so each segment can be shown in context.

Segment ids are stable, so processing a recording again overwrites its segments in place. Segments the new transcript no longer has are then deleted (`OpenSearchService.delete_stale_segments`).

If the segments cannot be indexed, processing does not fail: the episode document is already stored and the error is logged. `migrations/002_backfill_segment_documents.py` adds the missing segments later.

## Mapping

`OpenSearchService.build_index_mapping` (`runner/opensearch_service.py`) creates the index on first use:

- `knn: true`, one shard, no replicas, `refresh_interval` 30s
- keyword fields: `document_type`, `episode_id`, `segment_id`, `podcast_name`, `episode_title`, `speaker`, `updated_by`
- text fields: `text_current`, `text_original`
- `updated` (boolean), `updated_at` (date), `start` and `end` (float)
- `embedding`: `knn_vector`, HNSW on the faiss engine, `space_type` `innerproduct`
- `episode` and `summary`: objects

Segment documents also carry `min_word_score` and `uncertain_words` from the word alignment (dynamically mapped). Parakeet gives no word scores; `min_word_score` is then empty, which means unknown.

## Query Strategy

Retrieval is a single k-NN query on `embedding` (`OpenSearchService.build_segment_search_body`). There is no lexical (match) query.

The filters go inside the k-NN clause, so OpenSearch filters before it picks the nearest segments:

- always `document_type: segment`, so episode documents never appear
- optionally `podcast_name`, `episode_id` or `episode_title` (the chat's scope)
- `podcast_name` in the projects the person may see

Chat retrieval (`runner/chat_retrieval.py`) returns 5 passages by default. It also searches the free-text answers to questionnaires, which have their own k-NN index (`yakhack-questionnaire-feedback`, `runner/questionnaire_feedback.py`), and merges both lists.

## Vector Rules

- Model: `EMBEDDING_MODEL`, default `sentence-transformers/all-MiniLM-L6-v2`, run locally (`runner/embedding.py`). After a change, recreate the index and process every recording again
- Vectors are L2-normalised, so the inner product equals cosine similarity
- One embedding per segment, from its current text (`text_current`)
- Questions are embedded with the same model
- Embeddings are made when a recording is processed or processed again. Transcripts cannot be edited yet; `runner/transcript_updates.py` only clears a segment's embedding

## Migrations

- `migrations/001_normalize_embeddings_and_add_filter_fields.py` moves `podcast_name` and `episode_title` to top-level keyword fields and normalises stored vectors. It writes a new index and leaves the source untouched.
- `migrations/002_backfill_segment_documents.py` writes segment documents for recordings that have none.

## Performance Guidance

- Reuse loaded embedding models
- Embed in batches (16 texts by default) and write segments with one bulk request
- Reduce duplicate document writes
- Keep mappings aligned with the actual indexed payload
