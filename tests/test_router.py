"""Tests für den MediaRouter (Wahl des Wiedergabewegs pro Figur)."""

from __future__ import annotations

import logging

import pytest
from pytest_homeassistant.common import async_mock_service

from custom_components.lumibox.box import BoxConfig
from custom_components.lumibox.const import SOURCE_LOCAL, SOURCE_SPOTIFY
from custom_components.lumibox.library import MediaRef, QueueOptions
from custom_components.lumibox.playback import PlayerError
from custom_components.lumibox.playback.router import MediaRouter, build_router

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


async def test_fallback_to_ma_is_logged(caplog):
    router, _ma, _sonos = _router("sonos")
    with caplog.at_level(logging.DEBUG, logger="custom_components.lumibox.playback.router"):
        await router.play(SHOW)
    assert "sonos" in caplog.text
    assert SHOW.content_id in caplog.text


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
    assert router.get_volume() == 0.2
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


def _limited(route: str, limit: float = 0.4) -> tuple[MediaRouter, FakeBackend, FakeBackend]:
    ma = FakeBackend("music_assistant", "media_player.ma")
    sonos = FakeBackend("sonos", "media_player.sonos", can_play_types={"track", "album"})
    ma.volume = sonos.volume = 0.9
    return MediaRouter({"music_assistant": ma, "sonos": sonos}, route, volume_limit=limit), ma, sonos


async def test_volume_capped_on_chosen_backend_only():
    router, ma, sonos = _limited("sonos")
    await router.play(LOCAL)
    # MA war aktiv; Sonos wird gewählt und muss begrenzt werden, nicht MA nochmal
    ma.calls.clear()
    await router.play(TRACK)
    assert ("set_volume", 0.4) in sonos.calls
    assert sonos.calls.index(("set_volume", 0.4)) < sonos.calls.index(("play", TRACK.content_id, None))
    assert not any(c[0] == "set_volume" for c in ma.calls)


async def test_volume_not_changed_below_limit():
    router, ma, sonos = _limited("sonos")
    sonos.volume = 0.2
    await router.play(TRACK)
    assert not any(c[0] == "set_volume" for c in sonos.calls)


async def test_failing_play_keeps_previous_backend_active():
    router, ma, sonos = _router("sonos")
    await router.play(LOCAL)
    sonos.available = False
    with pytest.raises(PlayerError):
        await router.play(TRACK)
    await router.pause()
    assert ma.calls[-1] == ("pause",)
    assert router.active_entity_id() == "media_player.ma"


async def test_sonos_box_local_then_spotify_then_pause():
    router, ma, sonos = _router("sonos")
    await router.play(LOCAL)
    await router.play(TRACK)
    await router.pause()
    assert sonos.calls[-1] == ("pause",)
    assert ("pause",) not in ma.calls


def _config(route: str, sonos_entity_id: str | None = None) -> BoxConfig:
    return BoxConfig(
        "s", "Anna", "d", "media_player.anna", "anna", 40, 3,
        spotify_route=route, sonos_entity_id=sonos_entity_id,
    )


async def test_build_router_with_sonos_entity_routes_spotify_to_sonos(hass):
    play = async_mock_service(hass, "media_player", "play_media")
    hass.states.async_set("media_player.sonos", "idle", {"volume_level": 0.1})
    router = build_router(hass, _config("sonos", "media_player.sonos"))
    await router.play(MediaRef.spotify("spotify:album:4aawyAB9vmqN3uQ7FjRGTy"))
    assert router.active_entity_id() == "media_player.sonos"
    assert play[0].data["entity_id"] == "media_player.sonos"


async def test_build_router_unknown_route_falls_back_to_ma(hass, caplog):
    router = build_router(hass, _config("hifi"))
    assert "hifi" in caplog.text
    hass.states.async_set("media_player.anna", "idle", {"volume_level": 0.1})
    async_mock_service(hass, "music_assistant", "play_media")
    await router.play(MediaRef.spotify("spotify:album:4aawyAB9vmqN3uQ7FjRGTy"))
    assert router.active_entity_id() == "media_player.anna"


async def test_queue_options_with_media_go_to_selected_backend():
    router, ma, sonos = _router("sonos")
    await router.set_queue_options(QueueOptions(True, False), TRACK)
    assert sonos.calls == [("queue", True, False)]
    assert ma.calls == []


async def test_queue_options_without_media_go_to_active_backend():
    router, ma, sonos = _router("music_assistant")
    await router.play(LOCAL)
    await router.set_queue_options(QueueOptions())
    assert ma.calls[-1] == ("queue", False, False)


async def test_queue_reset_without_media_reaches_all_backends():
    router, ma, sonos = _router("sonos")
    await router.play(TRACK)
    await router.set_queue_options(QueueOptions())
    assert ("queue", False, False) in ma.calls
    assert ("queue", False, False) in sonos.calls


async def test_queue_reset_failing_backend_does_not_block_other():
    router, ma, sonos = _router("sonos")
    await router.play(TRACK)
    ma.fail_queue_options = True
    with pytest.raises(PlayerError):
        await router.set_queue_options(QueueOptions())
    assert ("queue", False, False) in sonos.calls
