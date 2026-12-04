# Transcript Editing

> **Planned, not available yet.** Transcripts cannot be edited in YakHack today: the recording page shows them read-only. The storage already keeps an original and a current text per segment, so edits can follow. This page describes the plan.

## Purpose

Transcript editing allows users to correct or improve generated transcript segments.

## What Happens On Edit

When a transcript segment is changed:

- the original transcription is preserved
- the current text becomes the active version
- the segment is marked as updated
- the user and timestamp are stored
- embeddings are refreshed for the updated content

## Editing Guidance

- Correct factual mistakes directly in the segment
- Preserve intended meaning when cleaning formatting
- Review nearby segments after major edits to keep context consistent
