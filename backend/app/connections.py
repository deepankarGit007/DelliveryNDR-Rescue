"""Which TMS key belongs to which conversation."""
from __future__ import annotations

from typing import Callable, Optional

from .store import Conversation
from .tms import TMSClient


class Connections:
    def __init__(self, make_tms: Callable[[str], TMSClient], own_key: str = ""):
        self._make_tms = make_tms
        self._clients: dict[str, TMSClient] = {}
        # Other people's keys, sent to the eval hooks, stay in memory only, so those
        # conversations cannot continue after a restart.
        self._key_of: dict[str, str] = {}
        self.own = self.client(own_key) if own_key else None

    def client(self, key: str) -> TMSClient:
        if key not in self._clients:
            self._clients[key] = self._make_tms(key)
        return self._clients[key]

    def bind(self, c: Conversation, key: str) -> None:
        self._key_of[c.id] = key

    def of(self, c: Conversation) -> Optional[TMSClient]:
        if c.source == "eval" and c.account:  # without an account it is a chat with our own key
            key = self._key_of.get(c.id)
            return self._clients[key] if key else None
        return self.own

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
