"""Wiedergabewege: gemeinsame Typen und Schnittstelle der Backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..library import MediaRef, QueueOptions

__all__ = ["MediaRef", "PlayerError", "PlayerSnapshot", "PlaybackBackend", "QueueOptions"]


class PlayerError(Exception):
    """Player nicht verfügbar oder Service-Aufruf fehlgeschlagen."""


@dataclass(frozen=True)
class PlayerSnapshot:
    """Momentaufnahme des Player-Zustands.

    ``resume_token`` ist für den Controller undurchsichtig und wird beim
    Fortsetzen unverändert an ``PlaybackBackend.play`` zurückgegeben.
    """

    state: str | None
    media_content_id: str | None
    resume_token: str | None = None


class PlaybackBackend(Protocol):
    """Ein Wiedergabeweg für eine Box."""

    key: str
    entity_id: str

    def can_play(self, media: MediaRef) -> bool: ...
    def is_available(self) -> bool: ...
    def snapshot(self) -> PlayerSnapshot: ...
    def get_volume(self) -> float | None: ...
    async def play(self, media: MediaRef, resume_token: str | None = None) -> None: ...
    async def resume(self) -> None: ...
    async def pause(self) -> None: ...
    async def next_track(self) -> None: ...
    async def previous_track(self) -> None: ...
    async def set_volume(self, volume: float) -> None: ...
    async def set_queue_options(self, options: QueueOptions) -> None: ...
