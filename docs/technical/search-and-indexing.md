# Search And Indexing

## Objectives

YakHack uses OpenSearch for structured search and vector similarity search.

## Indexing Rules

- Avoid repeated indexing for unchanged content
- Batch index segment documents
- Preserve a stable document structure for the UI and search layer
- Optimize for vector search on segment-level content

## Document Strategy

Indexing should be centered around segment documents because transcript search and semantic retrieval operate at segment granularity.

Episode-level metadata should be attached so each segment remains queryable in context.

## Query Strategy

Use a combination of:

- metadata filters
- lexical search on segment text
- vector similarity on segment embeddings

## Vector Rules

- Use the current segment text for embeddings
- Store one embedding per segment
- Recompute embeddings after transcript edits

## Performance Guidance

- Reuse loaded embedding models
- Send embeddings in batches
- Reduce duplicate document writes
- Keep mappings aligned with the actual indexed payload
