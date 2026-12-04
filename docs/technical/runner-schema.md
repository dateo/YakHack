# Runner Schema

## Purpose

The Runner schema file describes the processing output for the UI, so the frontend can consume backend output without additional transformation.

## Output File

```plaintext
shared/contracts/runner_schema.json
```

The path is relative to the repository root (`runner/schema_generator.py`).

## Required Top-Level Keys

- `episode`
- `segment`
- `summary`

## Design Rules

- The schema must reflect the actual backend payload
- The schema is not regenerated automatically. `SchemaGenerator.write_schema(episode)` writes it, but only `runner/pipeline.py` calls it, and neither the API nor `main.py` uses that pipeline. There is no command to regenerate it; update it by calling `write_schema` with an episode, or by hand
- The schema should remain stable for the UI contract
- The JSON schema is out of date: it allows any extra properties, and its example lacks the newer fields marked below. The lists below describe what the code produces

## Episode Section

The `episode` section (`segment_index.episode_block`; `Episode.to_ui_document` builds the same without `provenance`) includes:

- episode identifier
- processing status
- update timestamp
- podcast information: name, description, language, `asr_engine`, `separate_speakers`, teams (`groups`), regular speakers (`asr_engine`, `separate_speakers` and `groups` are not in the schema yet)
- metadata
- categorization: genre, topics, public persons
- speakers: `id`, `name` and `summary`, plus `role` (`regular` or `guest`) and `identification` (not in the schema yet)
- `provenance`: how each result came about (not in the schema yet)

`identification` says how a name came about (`main.speaker_identities`):

- `method`: `voice samples`, `single speaker` or `labels only`
- `similarity` (voice similarity, 0–1) and `closest_match`
- `uncertain`: true for a regular speaker whose similarity is below the review threshold
- `identify_threshold` and `review_threshold`: the thresholds in effect (`runner/config.yaml`, `SPEAKER_*_THRESHOLD`)

## Segment Section

The `segment` section includes per-segment entries with:

- timing
- active text
- original text
- update metadata
- speaker metadata
- embedding metadata
- `min_word_score` and `uncertain_words`: the word alignment's lowest score and the words below `TRANSCRIPT_UNCERTAIN_SCORE` (default 0.5); empty for Parakeet (not in the schema yet)

## Summary Section

The `summary` section contains the summary text (`episode`) and its `statements`, each with its cited passages and the result of the automatic check (`statements` is not in the schema yet).

## Episode Detail

`GET /episodes/{id}` does not return the schema shape. It builds its answer from the segment documents (`runner/library.py`, `build_episode_detail`) and adds `transcript_quality`, which is computed on request and not stored:

- `engine` and `language` of the transcript
- `wer`: YakHack's measured word error rates for that engine and language (`runner/quality.py`; empty when not measured)
- `word_scores`, `words`, `uncertain_words`, `uncertain_share` and `uncertain_below`
- `edited_segments`
