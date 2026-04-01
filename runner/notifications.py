from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, List, Optional

from runner.models import NotificationChannel, NotificationConfig, NotificationEvent

Sender = Callable[[NotificationChannel, NotificationEvent], Awaitable[None]]


class NotificationService:
    def __init__(
        self,
        config: Optional[NotificationConfig] = None,
        senders: Optional[Dict[str, Sender]] = None,
    ) -> None:
        self.config = config or NotificationConfig()
        self.senders = senders or {}

    async def _dispatch_channel(self, channel: NotificationChannel, event: NotificationEvent) -> None:
        sender = self.senders.get(channel.kind)
        if sender is None or not channel.enabled:
            return

        last_error: Optional[Exception] = None
        for _ in range(max(1, channel.retries)):
            try:
                await sender(channel, event)
                return
            except Exception as exc:  # pragma: no cover - exercised through retries in tests
                last_error = exc
                await asyncio.sleep(0)

        if last_error is not None:
            raise last_error

    async def notify(self, event_name: str, payload: Dict[str, Any]) -> None:
        event = NotificationEvent(event=event_name, payload=payload)
        channels = self.config.mapping.get(event_name, [])
        if not channels:
            return
        await asyncio.gather(
            *(self._dispatch_channel(channel, event) for channel in channels),
            return_exceptions=True,
        )
