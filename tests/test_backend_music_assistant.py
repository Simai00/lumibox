"""Tests für das MusicAssistantBackend."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.lumibox.library import MediaRef
from custom_components.lumibox.playback import PlayerError, PlayerSnapshot
from custom_components.lumibox.playback.music_assistant import MusicAssistantBackend

ENTITY = "media_player.kinderzimmer"
ALBUM = MediaRef.spotify("spotify:album:4aawyAB9vmqN3uQ7FjRGTy")


def _adapter(hass: HomeAssistant) -> MusicAssistantBackend:
    return MusicAssistantBackend(hass, ENTITY, "anna")


async def test_play_calls_music_assistant_with_username(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(ALBUM)
    assert len(calls) == 1
    assert calls[0].data == {
        "entity_id": ENTITY,
        "media_id": "spotify://album/4aawyAB9vmqN3uQ7FjRGTy",
        "media_type": "album",
        "enqueue": "replace",
        "username": "anna",
    }


async def test_play_with_resume_token(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(ALBUM, resume_token="spotify://track/abc")
    assert len(calls) == 1
    assert calls[0].data == {
        "entity_id": ENTITY,
        "media_id": "spotify://album/4aawyAB9vmqN3uQ7FjRGTy",
        "media_type": "album",
        "enqueue": "replace",
        "username": "anna",
        "start_item": "spotify://track/abc",
    }


@pytest.mark.parametrize("method,service", [
    ("resume", "media_play"),
    ("pause", "media_pause"),
    ("next_track", "media_next_track"),
    ("previous_track", "media_previous_track"),
])
async def test_transport_services(hass, method, service):
    calls = async_mock_service(hass, "media_player", service)
    hass.states.async_set(ENTITY, "playing")
    await getattr(_adapter(hass), method)()
    assert len(calls) == 1
    assert calls[0].data == {"entity_id": ENTITY}


@pytest.mark.parametrize("given,expected", [(1.4, 1.0), (-0.1, 0.0), (0.5, 0.5)])
async def test_set_volume_clamps(hass, given, expected):
    calls = async_mock_service(hass, "media_player", "volume_set")
    hass.states.async_set(ENTITY, "playing")
    await _adapter(hass).set_volume(given)
    assert calls[0].data == {"entity_id": ENTITY, "volume_level": expected}


async def test_snapshot_and_volume_read_state(hass):
    hass.states.async_set(
        ENTITY, "paused", {"volume_level": 0.3, "media_content_id": "spotify://track/abc"}
    )
    adapter = _adapter(hass)
    assert adapter.is_available() is True
    assert adapter.snapshot() == PlayerSnapshot("paused", "spotify://track/abc", "spotify://track/abc")
    assert adapter.get_volume() == 0.3


async def test_snapshot_without_attributes(hass):
    hass.states.async_set(ENTITY, "idle")
    adapter = _adapter(hass)
    assert adapter.snapshot() == PlayerSnapshot("idle", None)
    assert adapter.get_volume() is None


async def test_unavailable_player_raises(hass):
    play = async_mock_service(hass, "music_assistant", "play_media")
    pause = async_mock_service(hass, "media_player", "media_pause")
    vol = async_mock_service(hass, "media_player", "volume_set")
    hass.states.async_set(ENTITY, "unavailable")
    adapter = _adapter(hass)
    assert adapter.is_available() is False
    with pytest.raises(PlayerError):
        await adapter.play(ALBUM)
    with pytest.raises(PlayerError):
        await adapter.pause()
    with pytest.raises(PlayerError):
        await adapter.set_volume(0.5)
    assert not play and not pause and not vol


async def test_missing_entity_raises(hass):
    async_mock_service(hass, "music_assistant", "play_media")
    adapter = _adapter(hass)
    assert adapter.is_available() is False
    assert adapter.get_volume() is None
    assert adapter.snapshot() == PlayerSnapshot(None, None)
    with pytest.raises(PlayerError):
        await adapter.play(ALBUM)
    with pytest.raises(PlayerError):
        await adapter.resume()


async def test_service_not_found_becomes_player_error(hass):
    hass.states.async_set(ENTITY, "idle")
    with pytest.raises(PlayerError):
        await _adapter(hass).play(ALBUM)


async def test_service_error_becomes_player_error(hass):
    async def _fail(call):
        raise HomeAssistantError("boom")

    hass.services.async_register("media_player", "media_pause", _fail)
    hass.states.async_set(ENTITY, "playing")
    with pytest.raises(PlayerError):
        await _adapter(hass).pause()


async def test_invalid_uri_becomes_player_error(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    with pytest.raises(PlayerError):
        await _adapter(hass).play(MediaRef("spotify", "kein-spotify-link", "album"))
    assert calls == []


async def test_unsupported_source_becomes_player_error(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    with pytest.raises(PlayerError):
        await _adapter(hass).play(MediaRef("youtube", "x", "video"))
    assert calls == []


LOCAL_ALBUM = MediaRef.local("library://album/12", "album")


async def test_play_local_ma_uri(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(LOCAL_ALBUM)
    assert calls[0].data == {
        "entity_id": ENTITY,
        "media_id": "library://album/12",
        "media_type": "album",
        "enqueue": "replace",
        "username": "anna",
    }


async def test_play_local_ma_uri_unknown_type_omits_media_type(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(MediaRef.local("library://album/12", "music"))
    assert calls[0].data == {
        "entity_id": ENTITY,
        "media_id": "library://album/12",
        "enqueue": "replace",
        "username": "anna",
    }


async def test_play_local_ma_uri_with_resume_token(hass):
    calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(LOCAL_ALBUM, resume_token="library://track/5")
    assert calls[0].data["start_item"] == "library://track/5"
    assert calls[0].data["media_id"] == "library://album/12"


@pytest.mark.parametrize("token", [None, "library://track/5"])
async def test_play_media_source_uses_media_player(hass, token):
    calls = async_mock_service(hass, "media_player", "play_media")
    ma_calls = async_mock_service(hass, "music_assistant", "play_media")
    hass.states.async_set(ENTITY, "idle")
    media = MediaRef.local("media-source://media_source/local/globi.mp3", "audio/mpeg")
    await _adapter(hass).play(media, resume_token=token)
    assert ma_calls == []
    assert calls[0].data == {
        "entity_id": ENTITY,
        "media_content_id": "media-source://media_source/local/globi.mp3",
        "media_content_type": "audio/mpeg",
        "enqueue": "replace",
    }


async def test_snapshot_resume_token_is_content_id(hass):
    hass.states.async_set(ENTITY, "playing", {"media_content_id": "spotify://track/x"})
    assert _adapter(hass).snapshot().resume_token == "spotify://track/x"


async def test_backend_basics(hass):
    adapter = _adapter(hass)
    assert adapter.key == "music_assistant"
    assert adapter.entity_id == ENTITY
    assert adapter.can_play(ALBUM) and adapter.can_play(LOCAL_ALBUM)
