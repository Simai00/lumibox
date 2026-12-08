"""Wiedergabeweg über Music Assistant (Spotify und lokale Inhalte)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from ..const import SOURCE_LOCAL, SOURCE_SPOTIFY
from ..library import InvalidMediaUri, MediaRef, to_ma_media
from . import PlayerError
from .ha_media_player import HaMediaPlayerBackend

MEDIA_SOURCE_PREFIX = "media-source://"
# Medientypen, die `music_assistant.play_media` kennt.
MA_MEDIA_TYPES = frozenset(
    {"artist", "album", "audiobook", "folder", "playlist", "podcast", "radio", "track"}
)


class MusicAssistantBackend(HaMediaPlayerBackend):
    """Spielt Figuren über einen Music-Assistant-Player ab."""

    key = "music_assistant"

    def __init__(self, hass: HomeAssistant, entity_id: str, ma_username: str) -> None:
        super().__init__(hass, entity_id)
        self._ma_username = ma_username

    def can_play(self, media: MediaRef) -> bool:
        return True

    async def play(self, media: MediaRef, resume_token: str | None = None) -> None:
        """Figur abspielen; mit ``resume_token`` ab diesem Titel (URI/ID laut MA)."""
        if media.source == SOURCE_SPOTIFY:
            try:
                media_id, media_type = to_ma_media(media.content_id)
            except InvalidMediaUri as err:
                raise PlayerError(f"Ungültige Medien-URI: {media.content_id!r}") from err
        elif media.source == SOURCE_LOCAL:
            if media.content_id.startswith(MEDIA_SOURCE_PREFIX):
                await self._play_media_source(media)
                return
            media_id = media.content_id
            media_type = media.content_type if media.content_type in MA_MEDIA_TYPES else None
        else:
            raise PlayerError(f"Nicht unterstützte Quelle: {media.source!r}")
        data: dict[str, Any] = {"media_id": media_id}
        if media_type is not None:
            data["media_type"] = media_type
        data["enqueue"] = "replace"
        data["username"] = self._ma_username
        if resume_token is not None:
            data["start_item"] = resume_token
        await self._call("music_assistant", "play_media", data)

    async def _play_media_source(self, media: MediaRef) -> None:
        """`media-source://` über den Standarddienst; ein Resume-Token entfällt."""
        await self._call(
            "media_player",
            "play_media",
            {
                "media_content_id": media.content_id,
                "media_content_type": media.content_type,
                "enqueue": "replace",
            },
        )
