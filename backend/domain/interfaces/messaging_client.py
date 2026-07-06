from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MessagingClient(ABC):
    """FOLDER_STRUCTURE.md — channel-agnostic send/receive. `telegram/client.py`
    and `whatsapp/client.py` both implement this; `services/` code never
    branches on which channel it's talking to (WHATSAPP_INTEGRATION.md §4)."""

    @abstractmethod
    async def send_message(
        self,
        chat_id: str,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None: ...

    @abstractmethod
    async def download_media(self, media_id: str) -> bytes: ...
