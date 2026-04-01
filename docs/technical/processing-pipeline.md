# Processing Pipeline

## Pipeline Stages

YakHack processes audio through a fixed sequence:

1. Preprocessing
2. Transcription
3. Segmentation
4. Embedding
5. Indexing

## Flow

```mermaid
flowchart LR
    Upload --> SeaweedFS
    SeaweedFS --> Queue
    Queue --> Runner
    Runner --> Preprocessing
    Preprocessing --> Transcription
    Transcription --> Segmentation
    Segmentation --> Embedding
    Embedding --> OpenSearch
```

## Pipeline Rules

- `text_current` is the source for embeddings
- Embeddings are stored per segment
- Embeddings must be recomputed after transcript edits
- Embeddings should be generated in batches
- Model loading should happen once per process where possible

## Processing States

- uploaded
- queued
- processing
- transcribing
- embedding
- indexing
- completed
- failed

## Implementation Notes

The pipeline should be modular and reusable.

Transcription, segmentation, embedding, and indexing should remain separate concerns to reduce duplicate logic and allow isolated testing.
