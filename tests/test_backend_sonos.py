"""Tests für das SonosBackend."""

import pytest
from homeassistant.core import HomeAssistant, ServiceCall

from custom_components.lumibox.library import MediaRef, QueueOptions
from custom_components.lumibox.playback import PlayerError
from custom_components.lumibox.playback.sonos import SonosBackend

ENTITY = "media_player.buro_sonos"
ALBUM_URI = "spotify:album:4aawyAB9vmqN3uQ7FjRGTy"
ALBUM = MediaRef.spotify(ALBUM_URI)


def _adapter(hass: HomeAssistant) -> SonosBackend:
    return SonosBackend(hass, ENTITY)


def _record(hass: HomeAssistant, *services: tuple[str, str]) -> list[tuple[str, str, dict]]:
    """Registriert Services, die Aufrufe in gemeinsamer Reihenfolge festhalten."""
    calls: list[tuple[str, str, dict]] = []
    for domain, service in services:

        async def _handler(call: ServiceCall, domain=domain, service=service) -> None:
            calls.append((domain, service, dict(call.data)))

        hass.services.async_register(domain, service, _handler)
    return calls


PLAY_SERVICES = (
    ("media_player", "play_media"),
    ("media_player", "clear_playlist"),
    ("sonos", "play_queue"),
)

REPLACE_CALL = (
    "media_player",
    "play_media",
    {
        "entity_id": ENTITY,
        "media_content_id": ALBUM_URI,
        "media_content_type": "music",
        "enqueue": "replace",
    },
)


async def test_play_spotify_album(hass):
    calls = _record(hass, *PLAY_SERVICES)
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(ALBUM)
    assert calls == [REPLACE_CALL]


async def test_play_with_resume_token(hass):
    calls = _record(hass, *PLAY_SERVICES)
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(ALBUM, resume_token="4")
    assert calls == [
        ("media_player", "clear_playlist", {"entity_id": ENTITY}),
        (
            "media_player",
            "play_media",
            {
                "entity_id": ENTITY,
                "media_content_id": ALBUM_URI,
                "media_content_type": "music",
                "enqueue": "add",
            },
        ),
        ("sonos", "play_queue", {"entity_id": ENTITY, "queue_position": 3}),
    ]


@pytest.mark.parametrize("token", ["abc", "0", "-1"])
async def test_play_with_invalid_token_plays_from_start(hass, token):
    calls = _record(hass, *PLAY_SERVICES)
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).play(ALBUM, resume_token=token)
    assert calls == [REPLACE_CALL]


async def test_snapshot_resume_token_is_queue_position(hass):
    hass.states.async_set(ENTITY, "playing", {"queue_position": 3})
    assert _adapter(hass).snapshot().resume_token == "3"
    hass.states.async_set(ENTITY, "playing")
    assert _adapter(hass).snapshot().resume_token is None


@pytest.mark.parametrize(
    "media,expected",
    [
        (MediaRef.spotify("spotify:album:4aawyAB9vmqN3uQ7FjRGTy"), True),
        (MediaRef.spotify("spotify:playlist:4aawyAB9vmqN3uQ7FjRGTy"), True),
        (MediaRef.spotify("spotify:track:4aawyAB9vmqN3uQ7FjRGTy"), True),
        (MediaRef.spotify("spotify:show:4aawyAB9vmqN3uQ7FjRGTy"), False),
        (MediaRef.spotify("spotify:episode:4aawyAB9vmqN3uQ7FjRGTy"), False),
        (MediaRef.spotify("spotify:artist:4aawyAB9vmqN3uQ7FjRGTy"), False),
        (MediaRef.local("library://album/12", "album"), False),
    ],
)
async def test_can_play(hass, media, expected):
    assert _adapter(hass).can_play(media) is expected


async def test_unavailable_raises(hass):
    calls = _record(hass, *PLAY_SERVICES)
    hass.states.async_set(ENTITY, "unavailable")
    with pytest.raises(PlayerError):
        await _adapter(hass).play(ALBUM)
    with pytest.raises(PlayerError):
        await _adapter(hass).play(ALBUM, resume_token="4")
    assert calls == []


async def test_backend_basics(hass):
    adapter = _adapter(hass)
    assert adapter.key == "sonos"
    assert adapter.entity_id == ENTITY


async def test_set_queue_options_is_noop(hass):
    calls = _record(hass, *PLAY_SERVICES, ("switch", "turn_on"), ("switch", "turn_off"))
    hass.states.async_set(ENTITY, "idle")
    await _adapter(hass).set_queue_options(QueueOptions(True, True))
    assert calls == []
