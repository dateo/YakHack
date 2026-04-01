# Transcript Editing

## Data Model

Each transcript segment must preserve both original and edited content.

Required fields:

- `text_original`
- `text_current`
- `updated`
- `updated_by`
- `updated_at`

## Rules

- Never overwrite the original transcription
- Mark edited segments clearly
- Persist update metadata
- Recompute segment embeddings after transcript changes

## Update Behavior

Transcript edits change the active text used for:

- UI display
- search content
- vector embedding generation

Original text remains available for:

- auditing
- comparison
- correction history

## Endpoint Contract

The transcript update flow is expected to be exposed through:

```plaintext
PATCH /transcripts/{id}
```

## Operational Impact

An updated segment affects:

- segment search relevance
- vector similarity results
- downstream summaries if they are regenerated
