# Transcript Editing

> **Planned, not available yet.** Segments already carry `text_original` and `text_current` (`runner/models.py`), and `runner/transcript_updates.py` and `Pipeline.update_segment` (`runner/pipeline.py`) can change a segment's text while keeping the original. But the API has no route for it (`PATCH /transcripts/{id}` does not exist), does not call that code, and the web app cannot edit transcripts. The rest of this page is the planned design.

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
