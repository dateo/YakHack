# Storage

## SeaweedFS

SeaweedFS stores uploaded audio and related media artifacts.

### Responsibilities

- Store source audio files
- Expose filer access
- Expose S3-compatible access
- Persist data across container restarts

### Operational Requirements

- Master, volume, and filer metadata must persist on mounted volumes
- Filer metadata must be stored in the filer volume
- Service health and startup order must be explicit in container orchestration

## OpenSearch

OpenSearch stores structured episode content and vector search data.

### Responsibilities

- Episode metadata
- Segment search documents
- Categorization metadata
- Summaries
- Vector embeddings

### Data Shape

The system should index structured documents that separate episode-level and segment-level responsibilities.

Segment documents should carry:

- `episode_id`
- `segment_id`
- `text_current`
- `text_original`
- update metadata
- speaker metadata
- embedding vector

## Persistence Policy

- SeaweedFS is the source of truth for source files
- OpenSearch is the source of truth for indexed search data
- Generated schema files support UI integration and should be regenerated after pipeline runs
