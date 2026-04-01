# Runner Schema

## Purpose

The Runner produces a schema file for the UI so the frontend can consume backend output without additional transformation.

## Output File

```plaintext
/shared/contracts/runner_schema.json
```

## Required Top-Level Keys

- `episode`
- `segment`
- `summary`

## Design Rules

- The schema must reflect the actual backend payload
- The schema must be regenerated automatically after pipeline runs
- The schema should remain stable for the UI contract

## Episode Section

The `episode` section should include:

- episode identifier
- processing status
- update timestamp
- podcast information
- metadata
- categorization
- speaker summaries

## Segment Section

The `segment` section should include per-segment entries with:

- timing
- active text
- original text
- update metadata
- speaker metadata
- embedding metadata

## Summary Section

The `summary` section should contain the episode summary payload returned by the backend.
