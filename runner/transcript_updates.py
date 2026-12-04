from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from runner.models import TranscriptSegment


def update_segment_text(
    segment: TranscriptSegment,
    new_text: str,
    *,
    updated_by: str,
    updated_at: Optional[str] = None,
) -> TranscriptSegment:
    if not segment.text_original:
        segment.text_original = segment.text_current or segment.text

    segment.text_current = new_text
    segment.text = new_text
    segment.updated = True
    segment.updated_by = updated_by
    segment.updated_at = updated_at or datetime.now(timezone.utc).isoformat()
    segment.embedding = None
    segment.embedding_updated_at = ""
    return segment
