"""Wählt pro Figur den Wiedergabeweg und leitet die Steuerung an ihn weiter."""

from __future__ import annotations

from collections.abc import Callable, Mapping
import logging
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant

from ..const import ROUTE_MUSIC_ASSISTANT, ROUTE_SONOS
from ..library import MediaRef, QueueOptions
from . import PlaybackBackend, PlayerError, PlayerSnapshot
from .music_assistant import MusicAssistantBackend
from .sonos import SonosBackend

if TYPE_CHECKING:
    from ..box import BoxConfig

_LOGGER = logging.getLogger(__name__)

# Trenner zwischen Weg-Schlüssel und Resume-Token nach aussen.
_TOKEN_SEP = "|"


class MediaRouter:
    """Erfüllt das Box-Protocol `Player` und verteilt auf mehrere Wiedergabewege.

    Fällt ein gewählter Weg aus, gibt es keinen Rückfall auf Music Assistant:
    `play` wirft dann `PlayerError` (die Box zeigt Fehler).
    """

    def __init__(
        self,
        backends: Mapping[str, PlaybackBackend],
        spotify_route: str,
        volume_limit: float | None = None,
    ) -> None:
        # Schlüssel der Tabelle = Route = `backend.key` (das Token-Präfix verlässt sich darauf).
        self._backends = backends
        self._route = spotify_route
        # Höchste Lautstärke (0..1), die vor dem Start auf dem gewählten Weg gilt
        self._volume_limit = volume_limit
        # Weg, über den zuletzt erfolgreich gestartet wurde
        self._active: PlaybackBackend | None = None

    def active_entity_id(self) -> str | None:
        """Entität des Wegs der letzten Wiedergabe; vor dem ersten `play` ``None``."""
        return None if self._active is None else self._active.entity_id

    def _select(self, media: MediaRef) -> PlaybackBackend:
        """Bevorzugter Weg der Route, wenn er die Figur spielen kann, sonst Music Assistant."""
        preferred = self._backends.get(self._route)
        if preferred is not None and preferred.can_play(media):
            return preferred
        if preferred is not None and self._route != ROUTE_MUSIC_ASSISTANT:
            _LOGGER.debug(
                "Weg %s kann %s (%s) nicht spielen, Rückfall auf Music Assistant",
                self._route,
                media.content_id,
                media.content_type,
            )
        return self._backends[ROUTE_MUSIC_ASSISTANT]

    def _current(self) -> PlaybackBackend:
        """Weg für Steuerbefehle: aktiver Weg, sonst der, der gerade spielt, sonst Music Assistant."""
        if self._active is not None:
            return self._active
        playing = [b for b in self._backends.values() if b.snapshot().state == "playing"]
        route = self._backends.get(self._route)
        if route is not None and route in playing:
            return route
        if playing:
            return playing[0]
        return self._backends[ROUTE_MUSIC_ASSISTANT]

    def is_available(self) -> bool:
        return self._current().is_available()

    def snapshot(self) -> PlayerSnapshot:
        backend = self._current()
        snap = backend.snapshot()
        token = None if snap.resume_token is None else f"{backend.key}{_TOKEN_SEP}{snap.resume_token}"
        return PlayerSnapshot(snap.state, snap.media_content_id, token)

    def get_volume(self) -> float | None:
        return self._current().get_volume()

    async def play(self, media: MediaRef, resume_token: str | None = None) -> None:
        backend = self._select(media)
        if not backend.is_available():
            raise PlayerError(f"Player {backend.entity_id} nicht verfügbar")
        await self._cap_volume(backend)
        key, sep, token = (resume_token or "").partition(_TOKEN_SEP)
        # Token eines anderen Wegs ist hier wertlos.
        inner = token if sep and key == backend.key else None
        await backend.play(media, inner)
        self._active = backend

    async def set_queue_options(
        self, options: QueueOptions, media: MediaRef | None = None
    ) -> None:
        """Optionen auf dem Weg der Figur ``media`` setzen.

        Ohne ``media`` (Zurücksetzen auf den Box-Standard) gilt es für alle Wege, damit
        auch ein Weg, der nicht der aktuelle ist, keine Figur-Optionen behält. Alle Wege
        werden versucht; ist einer gescheitert, wird danach der erste Fehler geworfen.
        """
        if media is not None:
            await self._select(media).set_queue_options(options)
            return
        first_error: PlayerError | None = None
        for backend in self._backends.values():
            try:
                await backend.set_queue_options(options)
            except PlayerError as err:
                first_error = first_error or err
        if first_error is not None:
            raise first_error

    async def _cap_volume(self, backend: PlaybackBackend) -> None:
        """Lautstärke des gewählten Wegs vor dem Start auf das Limit begrenzen."""
        if self._volume_limit is None:
            return
        volume = backend.get_volume()
        if volume is not None and volume > self._volume_limit:
            await backend.set_volume(self._volume_limit)

    async def resume(self) -> None:
        await self._current().resume()

    async def pause(self) -> None:
        await self._current().pause()

    async def next_track(self) -> None:
        await self._current().next_track()

    async def previous_track(self) -> None:
        await self._current().previous_track()

    async def set_volume(self, volume: float) -> None:
        await self._current().set_volume(volume)


def _music_assistant(hass: HomeAssistant, config: BoxConfig) -> PlaybackBackend:
    return MusicAssistantBackend(hass, config.player_entity_id, config.ma_username)


def _sonos(hass: HomeAssistant, config: BoxConfig) -> PlaybackBackend | None:
    if not config.sonos_entity_id:
        return None
    return SonosBackend(hass, config.sonos_entity_id)


# Zusätzliche Wege (neben Music Assistant, der immer da ist): Route → Fabrik.
# Eine Fabrik liefert ``None``, wenn die Konfiguration für den Weg nicht reicht.
_EXTRA_ROUTES: dict[str, Callable[[HomeAssistant, BoxConfig], PlaybackBackend | None]] = {
    ROUTE_SONOS: _sonos,
}


def build_router(hass: HomeAssistant, config: BoxConfig) -> MediaRouter:
    """Router einer Box aus ihrer Konfiguration aufbauen."""
    backends: dict[str, PlaybackBackend] = {
        ROUTE_MUSIC_ASSISTANT: _music_assistant(hass, config)
    }
    route = config.spotify_route
    factory = _EXTRA_ROUTES.get(route)
    if factory is not None:
        backend = factory(hass, config)
        if backend is None:
            _LOGGER.warning(
                "Box %s: Wiedergabeweg %s ohne Entität konfiguriert, nutze Music Assistant",
                config.name,
                route,
            )
            route = ROUTE_MUSIC_ASSISTANT
        else:
            backends[route] = backend
    elif route != ROUTE_MUSIC_ASSISTANT:
        _LOGGER.warning("Box %s: unbekannter Wiedergabeweg %s", config.name, route)
        route = ROUTE_MUSIC_ASSISTANT
    return MediaRouter(backends, route, config.max_volume / 100)
