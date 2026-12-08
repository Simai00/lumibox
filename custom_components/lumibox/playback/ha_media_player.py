"""Gemeinsamer Teil der Backends: Steuerung über `media_player.*`-Services."""

from __future__ import annotations

from typing import Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import PlayerError, PlayerSnapshot


class HaMediaPlayerBackend:
    """Transport, Lautstärke und Zustand einer `media_player`-Entität."""

    def __init__(self, hass: HomeAssistant, entity_id: str) -> None:
        self._hass = hass
        self.entity_id = entity_id

    def is_available(self) -> bool:
        state = self._hass.states.get(self.entity_id)
        return state is not None and state.state != STATE_UNAVAILABLE

    def snapshot(self) -> PlayerSnapshot:
        state = self._hass.states.get(self.entity_id)
        if state is None:
            return PlayerSnapshot(None, None)
        content_id = state.attributes.get("media_content_id")
        return PlayerSnapshot(state.state, content_id, content_id)

    def get_volume(self) -> float | None:
        state = self._hass.states.get(self.entity_id)
        if state is None:
            return None
        volume = state.attributes.get("volume_level")
        return None if volume is None else float(volume)

    async def resume(self) -> None:
        await self._call("media_player", "media_play")

    async def pause(self) -> None:
        await self._call("media_player", "media_pause")

    async def next_track(self) -> None:
        await self._call("media_player", "media_next_track")

    async def previous_track(self) -> None:
        await self._call("media_player", "media_previous_track")

    async def set_volume(self, volume: float) -> None:
        await self._call(
            "media_player", "volume_set", {"volume_level": min(1.0, max(0.0, volume))}
        )

    async def _call(self, domain: str, service: str, data: dict[str, Any] | None = None) -> None:
        if not self.is_available():
            raise PlayerError(f"Player {self.entity_id} nicht verfügbar")
        try:
            await self._hass.services.async_call(
                domain,
                service,
                {"entity_id": self.entity_id, **(data or {})},
                blocking=True,
            )
        except HomeAssistantError as err:
            raise PlayerError(f"{domain}.{service} fehlgeschlagen: {err}") from err
