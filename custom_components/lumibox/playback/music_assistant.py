"""Wiedergabeweg über Music Assistant (Spotify und lokale Inhalte)."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from ..const import SOURCE_LOCAL, SOURCE_SPOTIFY
from ..library import InvalidMediaUri, MediaRef, QueueOptions, to_ma_media
from . import PlayerError
from .ha_media_player import HaMediaPlayerBackend

_LOGGER = logging.getLogger(__name__)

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

    async def set_queue_options(self, options: QueueOptions) -> None:
        """Schalter für Auto-Wiedergabe und Überblenden des Players setzen.

        Fehlen die Schalter (MA < 2.11, Player ohne Registry-Eintrag), passiert nichts.
        Scheitert ein Schalter, wird der andere trotzdem versucht; danach wird der erste
        Fehler geworfen.
        """
        first_error: PlayerError | None = None
        for suffix, enabled in (
            ("_queue_autoplay", options.autoplay),
            ("_queue_crossfade", options.crossfade),
        ):
            switch = self._queue_switch(suffix)
            if switch is None:
                _LOGGER.debug("Kein Schalter %s für %s", suffix, self.entity_id)
                continue
            service = "turn_on" if enabled else "turn_off"
            try:
                await self._hass.services.async_call(
                    "switch", service, {"entity_id": switch}, blocking=True
                )
            except HomeAssistantError as err:
                error = PlayerError(f"switch.{service} für {switch} fehlgeschlagen: {err}")
                error.__cause__ = err
                first_error = first_error or error
        if first_error is not None:
            raise first_error

    def _queue_switch(self, suffix: str) -> str | None:
        """Entität des Schalters des Players mit dem Unique-ID-Suffix, sonst ``None``."""
        registry = er.async_get(self._hass)
        player = registry.async_get(self.entity_id)
        if player is None:
            return None
        return registry.async_get_entity_id(
            "switch", "music_assistant", f"{player.unique_id}{suffix}"
        )
