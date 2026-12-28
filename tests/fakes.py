"""Test-Doubles für PlaybackBackend und LedAdapter."""

from __future__ import annotations

import asyncio

from custom_components.lumibox.library import MediaRef, QueueOptions
from custom_components.lumibox.playback import PlayerError, PlayerSnapshot


class FakePlayer:
    """Spiegelt die Schnittstelle von PlaybackBackend und zeichnet Aufrufe auf."""

    def __init__(
        self,
        state: str | None = "idle",
        media_content_id: str | None = None,
        volume: float | None = 0.8,
        available: bool = True,
    ) -> None:
        self.state = state
        self.media_content_id = media_content_id
        self.volume = volume
        self.available = available
        self.calls: list[tuple] = []
        # Ist ein Event gesetzt, wartet pause() darauf (simuliert einen langsamen Service-Aufruf).
        self.pause_gate: asyncio.Event | None = None
        # Ist das Flag gesetzt, schlägt play() mit resume_token fehl (Rückfall testen).
        self.fail_resume = False
        # Die nächsten N Starts schlagen fehl bzw. hängen (Neuversuch testen).
        self.fail_plays = 0
        self.hang_plays = 0
        # Entität des aktiven Wegs; erst nach play() bekannt (wie MediaRouter).
        self.entity_id = "media_player.kinderzimmer"
        self._played = False
        # Ist das Flag gesetzt, schlägt set_queue_options() fehl.
        self.fail_queue_options = False
        # Ist das Flag gesetzt, hängt set_queue_options() (z. B. blockierender Switch-Aufruf).
        self.hang_queue_options = False

    def is_available(self) -> bool:
        return self.available

    async def set_queue_options(self, options: QueueOptions, media: MediaRef | None = None) -> None:
        self._check()
        if self.hang_queue_options:
            await asyncio.Event().wait()
        if self.fail_queue_options:
            raise PlayerError("Warteschlangen-Optionen nicht setzbar")
        self.calls.append(("queue", options.autoplay, options.crossfade))

    def active_entity_id(self) -> str | None:
        return self.entity_id if self._played else None

    def snapshot(self) -> PlayerSnapshot:
        if not self.available:
            return PlayerSnapshot("unavailable", self.media_content_id, self.media_content_id)
        return PlayerSnapshot(self.state, self.media_content_id, self.media_content_id)

    def get_volume(self) -> float | None:
        return self.volume if self.available else None

    def _check(self) -> None:
        if not self.available:
            raise PlayerError("FakePlayer nicht verfügbar")

    async def play(self, media: MediaRef, resume_token: str | None = None) -> None:
        self._check()
        if self.hang_plays > 0:
            # Simuliert einen Start, der nie fertig wird (z. B. MA wartet auf Audio).
            self.hang_plays -= 1
            self.calls.append(("play_hang", media.content_id, resume_token))
            await asyncio.Event().wait()
        if self.fail_plays > 0:
            self.fail_plays -= 1
            self.calls.append(("play_fail", media.content_id, resume_token))
            raise PlayerError("Start fehlgeschlagen")
        if resume_token is None:
            self.calls.append(("play", media.content_id))
        else:
            if self.fail_resume:
                raise PlayerError("resume_token nicht gefunden")
            self.calls.append(("play", media.content_id, resume_token))
        self._played = True
        self.state = "playing"
        self.media_content_id = media.content_id

    async def resume(self) -> None:
        self._check()
        self.calls.append(("resume",))
        self.state = "playing"

    async def pause(self) -> None:
        self._check()
        if self.pause_gate is not None:
            await self.pause_gate.wait()
        self.calls.append(("pause",))
        self.state = "paused"

    async def next_track(self) -> None:
        self._check()
        self.calls.append(("next_track",))

    async def previous_track(self) -> None:
        self._check()
        self.calls.append(("previous_track",))

    async def set_volume(self, volume: float) -> None:
        self._check()
        self.calls.append(("set_volume", volume))
        self.volume = volume


class FakeBackend:
    """Fake-Wiedergabeweg für Router-Tests; zeichnet Aufrufe auf."""

    def __init__(
        self,
        key: str,
        entity_id: str,
        can_play_types: set[str] | None = None,
    ) -> None:
        self.key = key
        self.entity_id = entity_id
        # None = spielt alles
        self.can_play_types = can_play_types
        self.state: str | None = "idle"
        self.volume: float | None = 0.8
        self.token: str | None = None
        self.available = True
        # Ist das Flag gesetzt, schlägt set_queue_options() fehl.
        self.fail_queue_options = False
        self.calls: list[tuple] = []

    def can_play(self, media: MediaRef) -> bool:
        if self.can_play_types is None:
            return True
        return media.source == "spotify" and media.content_type in self.can_play_types

    def is_available(self) -> bool:
        return self.available

    def snapshot(self) -> PlayerSnapshot:
        return PlayerSnapshot(self.state, None, self.token)

    def get_volume(self) -> float | None:
        return self.volume

    def _check(self) -> None:
        if not self.available:
            raise PlayerError(f"{self.key} nicht verfügbar")

    async def play(self, media: MediaRef, resume_token: str | None = None) -> None:
        self._check()
        self.calls.append(("play", media.content_id, resume_token))
        self.state = "playing"

    async def resume(self) -> None:
        self._check()
        self.calls.append(("resume",))

    async def pause(self) -> None:
        self._check()
        self.calls.append(("pause",))

    async def next_track(self) -> None:
        self._check()
        self.calls.append(("next_track",))

    async def previous_track(self) -> None:
        self._check()
        self.calls.append(("previous_track",))

    async def set_volume(self, volume: float) -> None:
        self._check()
        self.calls.append(("set_volume", volume))
        self.volume = volume

    async def set_queue_options(self, options: QueueOptions) -> None:
        self._check()
        if self.fail_queue_options:
            raise PlayerError(f"{self.key}: Warteschlangen-Optionen nicht setzbar")
        self.calls.append(("queue", options.autoplay, options.crossfade))


class FakeLed:
    """Spiegelt LedAdapter und zeichnet angezeigte Modi auf."""

    def __init__(self) -> None:
        self.shows: list[tuple] = []

    async def show(
        self, mode: str, level: int = 0, color: tuple[int, int, int] | None = None
    ) -> None:
        self.shows.append((mode, level) if color is None else (mode, level, color))
