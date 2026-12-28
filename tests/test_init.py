"""Tests für Haupteintrag, Setup und Unload."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lumibox import _box_config
from custom_components.lumibox.box import BoxConfig
from custom_components.lumibox.const import DOMAIN, EVENT_TYPE
from custom_components.lumibox.library import MediaRef, QueueOptions
from custom_components.lumibox.playback.router import build_router


async def test_user_flow_creates_single_entry(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Lumibox"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_box_without_route_uses_music_assistant(hass, two_boxes_entry):
    """Gespeicherte Box ohne `spotify_route` spielt über Music Assistant."""
    boxes = two_boxes_entry
    assert "spotify_route" not in boxes.box_subentry("Anna").data
    hass.bus.async_fire(
        EVENT_TYPE, {"device_id": boxes.dev_anna, "action": "tag_on", "uid": "04A1B2C3"}
    )
    await hass.async_block_till_done()
    assert len(boxes.play) == 1
    assert boxes.play[0].data["entity_id"] == "media_player.anna"


async def test_box_with_sonos_route_without_entity_falls_back_to_ma(hass, two_boxes_entry):
    """Route `sonos` ohne Entität wird beim Aufbau zu Music Assistant."""
    config = BoxConfig("s", "Anna", "d", "media_player.anna", "anna", 40, 3, spotify_route="sonos")
    router = build_router(hass, config)
    assert router.active_entity_id() is None
    await router.play(MediaRef.spotify("spotify:album:4aawyAB9vmqN3uQ7FjRGTy"))
    assert two_boxes_entry.play[-1].data["entity_id"] == "media_player.anna"


def test_box_config_default_queue_options():
    base = {
        "esphome_device_id": "d",
        "player_entity_id": "media_player.anna",
        "ma_username": "anna",
    }
    assert _box_config("s", "Anna", base).default_queue_options == QueueOptions()
    config = _box_config("s", "Anna", {**base, "default_autoplay": True})
    assert config.default_queue_options == QueueOptions(True, False)


async def test_setup_and_unload(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
