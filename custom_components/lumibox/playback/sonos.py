"""Wiedergabeweg direkt über einen Sonos-Player (nur Spotify)."""

from __future__ import annotations

from ..const import SOURCE_SPOTIFY
from ..library import MediaRef, QueueOptions
from . import PlayerError, PlayerSnapshot
from .ha_media_player import HaMediaPlayerBackend

# Spotify-Typen, die Sonos als Share-Link direkt abspielen kann.
SONOS_TYPES = frozenset({"track", "album", "playlist"})


class SonosBackend(HaMediaPlayerBackend):
    """Spielt Spotify-Figuren direkt auf einem Sonos-Lautsprecher ab."""

    key = "sonos"

    def can_play(self, media: MediaRef) -> bool:
        return media.source == SOURCE_SPOTIFY and media.content_type in SONOS_TYPES

    def snapshot(self) -> PlayerSnapshot:
        base = super().snapshot()
        state = self._hass.states.get(self.entity_id)
        position = None if state is None else state.attributes.get("queue_position")
        token = None if position is None else str(position)
        return PlayerSnapshot(base.state, base.media_content_id, token)

    async def play(self, media: MediaRef, resume_token: str | None = None) -> None:
        """Figur abspielen; mit ``resume_token`` ab dieser Queue-Position."""
        if not self.can_play(media):
            raise PlayerError(f"Sonos kann {media.content_id!r} nicht abspielen")
        data = {"media_content_id": media.content_id, "media_content_type": "music"}
        position = _parse_position(resume_token)
        if position is None:
            await self._call("media_player", "play_media", {**data, "enqueue": "replace"})
            return
        # Queue leeren, neu füllen und an der gemerkten Position starten.
        await self._call("media_player", "clear_playlist")
        await self._call("media_player", "play_media", {**data, "enqueue": "add"})
        # Token ist die 1-basierte Position des Attributs, `sonos.play_queue` zählt ab 0.
        await self._call("sonos", "play_queue", {"queue_position": position - 1})

    async def set_queue_options(self, options: QueueOptions) -> None:
        """Sonos kennt weder Auto-Wiedergabe noch Überblenden von Music Assistant."""


def _parse_position(token: str | None) -> int | None:
    """Resume-Token als 1-basierte Queue-Position; ungültige Werte ergeben ``None``."""
    if token is None:
        return None
    try:
        position = int(token)
    except ValueError:
        return None
    return position if position >= 1 else None
