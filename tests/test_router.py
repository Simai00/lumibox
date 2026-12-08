"""Tests für den MediaRouter (Wahl des Wiedergabewegs pro Figur)."""

from __future__ import annotations

import pytest

from custom_components.lumibox.const import SOURCE_LOCAL, SOURCE_SPOTIFY
from custom_components.lumibox.library import MediaRef
from custom_components.lumibox.playback import PlayerError
from custom_components.lumibox.playback.router import MediaRouter

from .fakes import FakeBackend

TRACK = MediaRef(SOURCE_SPOTIFY, "spotify://track/abc", "track")
SHOW = MediaRef(SOURCE_SPOTIFY, "spotify://show/abc", "show")
LOCAL = MediaRef(SOURCE_LOCAL, "library://album/1", "album")


def _router(route: str = "music_assistant") -> tuple[MediaRouter, FakeBackend, FakeBackend]:
    ma = FakeBackend("music_assistant", "media_player.ma")
    sonos = FakeBackend("sonos", "media_player.sonos", can_play_types={"track", "album"})
    return MediaRouter({"music_assistant": ma, "sonos": sonos}, route), ma, sonos


async def test_spotify_on_ma_route_uses_ma():
    router, ma, sonos = _router("music_assistant")
    await router.play(TRACK)
    assert ma.calls == [("play", TRACK.content_id, None)]
    assert sonos.calls == []


async def test_spotify_on_sonos_route_uses_sonos():
    router, ma, sonos = _router("sonos")
    await router.play(TRACK)
    assert sonos.calls == [("play", TRACK.content_id, None)]
    assert ma.calls == []


async def test_local_on_sonos_route_uses_ma():
    router, ma, sonos = _router("sonos")
    await router.play(LOCAL)
    assert ma.calls == [("play", LOCAL.content_id, None)]
    assert sonos.calls == []


async def test_sonos_cannot_play_falls_back_to_ma():
    router, ma, sonos = _router("sonos")
    await router.play(SHOW)
    assert ma.calls == [("play", SHOW.content_id, None)]
    assert sonos.calls == []


async def test_unavailable_sonos_raises_without_ma_call():
    router, ma, sonos = _router("sonos")
    sonos.available = False
    with pytest.raises(PlayerError):
        await router.play(TRACK)
    assert ma.calls == []


async def test_controls_go_to_active_backend():
    router, ma, sonos = _router("sonos")
    await router.play(TRACK)
    sonos.calls.clear()
    sonos.volume = 0.5
    await router.pause()
    await router.resume()
    await router.next_track()
    await router.previous_track()
    await router.set_volume(0.2)
    assert router.get_volume() == 0.5
    assert sonos.calls == [
        ("pause",),
        ("resume",),
        ("next_track",),
        ("previous_track",),
        ("set_volume", 0.2),
    ]
    assert ma.calls == []


async def test_without_active_prefers_playing_backend():
    router, ma, sonos = _router("sonos")
    ma.state = "playing"
    await router.pause()
    assert ma.calls == [("pause",)]
    assert sonos.calls == []

    router, ma, sonos = _router("sonos")
    ma.state = sonos.state = "playing"
    await router.pause()
    assert sonos.calls == [("pause",)]
    assert ma.calls == []

    router, ma, sonos = _router("sonos")
    await router.pause()
    assert ma.calls == [("pause",)]
    assert sonos.calls == []


async def test_resume_token_roundtrip():
    router, ma, sonos = _router("sonos")
    sonos.token = "3"
    await router.play(TRACK)
    assert router.snapshot().resume_token == "sonos|3"
    await router.play(TRACK, "sonos|3")
    assert sonos.calls[-1] == ("play", TRACK.content_id, "3")


async def test_resume_token_of_other_backend_is_dropped():
    router, ma, sonos = _router("sonos")
    await router.play(LOCAL, "sonos|3")
    assert ma.calls == [("play", LOCAL.content_id, None)]


async def test_active_entity_id():
    router, ma, sonos = _router("sonos")
    assert router.active_entity_id() is None
    await router.play(TRACK)
    assert router.active_entity_id() == "media_player.sonos"
    await router.play(LOCAL)
    assert router.active_entity_id() == "media_player.ma"
