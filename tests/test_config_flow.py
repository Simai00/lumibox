"""Tests für die Subentry-Flows (Box und Figur)."""

from types import SimpleNamespace

from homeassistant.components import persistent_notification
from homeassistant.components.persistent_notification import (
    _async_get_or_create_notifications,
)
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lumibox.const import (
    CONF_AUTOPLAY,
    CONF_COLOR,
    CONF_CROSSFADE,
    CONF_DEFAULT_AUTOPLAY,
    CONF_DEFAULT_COLOR,
    CONF_DEFAULT_CROSSFADE,
    CONF_LIBRARY_ONLY,
    CONF_ESPHOME_DEVICE_ID,
    CONF_MA_USERNAME,
    CONF_MAX_VOLUME,
    CONF_LOCAL_MEDIA,
    CONF_MEDIA_CONTENT_ID,
    CONF_MEDIA_CONTENT_TYPE,
    CONF_MEDIA_URI,
    CONF_MODE,
    CONF_PLAYER_ENTITY_ID,
    CONF_SONOS_ENTITY_ID,
    CONF_SOURCE,
    CONF_SPOTIFY_ROUTE,
    CONF_UID,
    CONF_VOLUME_STEP,
    DOMAIN,
    SUBENTRY_BOX,
    SUBENTRY_FIGURE,
)

LINK = "https://open.spotify.com/intl-de/album/4aawyAB9vmqN3uQ7FjRGTy?si=abc"
URI = "spotify:album:4aawyAB9vmqN3uQ7FjRGTy"


async def _start(hass, entry, subentry_type, source=SOURCE_USER, subentry_id=None):
    context = {"source": source}
    if subentry_id is not None:
        context["subentry_id"] = subentry_id
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, subentry_type), context=context
    )


async def _configure(hass, result, user_input):
    return await hass.config_entries.subentries.async_configure(result["flow_id"], user_input)


async def _open_figure(hass, entry, reconfigure_id=None, choice="spotify"):
    """Figur-Flow starten und im Menü die Quelle wählen."""
    if reconfigure_id is None:
        result = await _start(hass, entry, SUBENTRY_FIGURE)
    else:
        result = await _start(hass, entry, SUBENTRY_FIGURE, SOURCE_RECONFIGURE, reconfigure_id)
    assert result["type"] is FlowResultType.MENU
    return await _configure(hass, result, {"next_step_id": choice})


def _subentries(entry, subentry_type):
    return [s for s in entry.subentries.values() if s.subentry_type == subentry_type]


def _suggested(result, key):
    for marker in result["data_schema"].schema:
        if marker == key:
            return (marker.description or {}).get("suggested_value")
    raise KeyError(key)


# --- Box ---------------------------------------------------------------------


async def test_add_box(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: " anna ",
            CONF_MAX_VOLUME: 40.0,
            CONF_VOLUME_STEP: 3.0,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Lumibox Anna"
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.title == "Lumibox Anna"
    assert dict(box.data) == {
        "name": "Lumibox Anna",
        CONF_ESPHOME_DEVICE_ID: esphome_device.id,
        CONF_PLAYER_ENTITY_ID: "media_player.kinderzimmer",
        CONF_MA_USERNAME: "anna",
        CONF_MAX_VOLUME: 40,
        CONF_VOLUME_STEP: 3,
        CONF_DEFAULT_COLOR: [128, 0, 255],
        CONF_SPOTIFY_ROUTE: "music_assistant",
        CONF_DEFAULT_AUTOPLAY: False,
        CONF_DEFAULT_CROSSFADE: False,
    }
    assert type(box.data[CONF_MAX_VOLUME]) is int
    assert type(box.data[CONF_VOLUME_STEP]) is int


async def test_add_box_uses_given_name(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            "name": "Anna",
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 55,
            CONF_VOLUME_STEP: 5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.title == "Anna"
    assert box.data["name"] == "Anna"
    assert box.data[CONF_MAX_VOLUME] == 55
    assert box.data[CONF_VOLUME_STEP] == 5


async def test_add_box_aborts_without_ma_players(hass, loaded_entry):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_ma_players"


async def test_box_device_in_use(hass, loaded_entry_with_box, esphome_device, ma_player):
    result = await _start(hass, loaded_entry_with_box, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            "name": "Zweite",
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "ben",
            CONF_MAX_VOLUME: 40,
            CONF_VOLUME_STEP: 3,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"esphome_device_id": "device_in_use"}
    assert len(_subentries(loaded_entry_with_box, SUBENTRY_BOX)) == 1


async def test_box_shared_username_requires_confirmation(
    hass, loaded_entry_with_box, other_device, ma_player
):
    result = await _start(hass, loaded_entry_with_box, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            "name": "Ben",
            CONF_ESPHOME_DEVICE_ID: other_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 40,
            CONF_VOLUME_STEP: 3,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_shared_user"
    assert result["description_placeholders"]["boxes"] == "Anna"
    assert len(_subentries(loaded_entry_with_box, SUBENTRY_BOX)) == 1

    result = await _configure(hass, result, {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    boxes = {b.title: b for b in _subentries(loaded_entry_with_box, SUBENTRY_BOX)}
    assert set(boxes) == {"Anna", "Ben"}
    assert boxes["Ben"].data[CONF_ESPHOME_DEVICE_ID] == other_device.id
    assert boxes["Ben"].data[CONF_MA_USERNAME] == "anna"


async def test_reconfigure_box_keeps_own_device(hass, loaded_entry_with_box, esphome_device, ma_player):
    (box,) = _subentries(loaded_entry_with_box, SUBENTRY_BOX)
    result = await _start(
        hass, loaded_entry_with_box, SUBENTRY_BOX, SOURCE_RECONFIGURE, box.subentry_id
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert _suggested(result, CONF_MA_USERNAME) == "anna"

    result = await _configure(
        hass,
        result,
        {
            "name": "Anna",
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 60.0,
            CONF_VOLUME_STEP: 2.0,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    box = loaded_entry_with_box.subentries[box.subentry_id]
    assert box.data[CONF_MAX_VOLUME] == 60
    assert type(box.data[CONF_MAX_VOLUME]) is int
    assert box.data[CONF_VOLUME_STEP] == 2


def _box_input(esphome_device, ma_player, **extra):
    return {
        CONF_ESPHOME_DEVICE_ID: esphome_device.id,
        CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
        CONF_MA_USERNAME: "anna",
        CONF_MAX_VOLUME: 40,
        CONF_VOLUME_STEP: 3,
        **extra,
    }


async def test_box_default_route_is_music_assistant(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(hass, result, _box_input(esphome_device, ma_player))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_SPOTIFY_ROUTE] == "music_assistant"
    assert CONF_SONOS_ENTITY_ID not in box.data


async def test_box_sonos_route_requires_entity(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass, result, _box_input(esphome_device, ma_player, **{CONF_SPOTIFY_ROUTE: "sonos"})
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SONOS_ENTITY_ID: "sonos_entity_required"}
    assert not _subentries(loaded_entry, SUBENTRY_BOX)


async def test_box_sonos_route_saved(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        _box_input(
            esphome_device,
            ma_player,
            **{CONF_SPOTIFY_ROUTE: "sonos", CONF_SONOS_ENTITY_ID: "media_player.buro_sonos"},
        ),
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_SPOTIFY_ROUTE] == "sonos"
    assert box.data[CONF_SONOS_ENTITY_ID] == "media_player.buro_sonos"


async def test_box_reconfigure_keeps_route(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    await _configure(
        hass,
        result,
        _box_input(
            esphome_device,
            ma_player,
            **{CONF_SPOTIFY_ROUTE: "sonos", CONF_SONOS_ENTITY_ID: "media_player.buro_sonos"},
        ),
    )
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    result = await _start(hass, loaded_entry, SUBENTRY_BOX, SOURCE_RECONFIGURE, box.subentry_id)
    assert result["step_id"] == "reconfigure"
    assert _suggested(result, CONF_SPOTIFY_ROUTE) == "sonos"
    assert _suggested(result, CONF_SONOS_ENTITY_ID) == "media_player.buro_sonos"


# --- Figur -------------------------------------------------------------------


async def test_add_figure_normalizes(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "spotify"

    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "04-a1-b2-c3", CONF_MEDIA_URI: LINK, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Bobo"
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert fig.title == "Bobo"
    assert dict(fig.data) == {
        "name": "Bobo",
        CONF_UID: "04A1B2C3",
        CONF_SOURCE: "spotify",
        CONF_MEDIA_URI: URI,
        CONF_MODE: "restart",
        CONF_AUTOPLAY: False,
        CONF_CROSSFADE: False,
    }


async def test_figure_invalid_link(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {
            "name": "Bobo",
            CONF_UID: "04A1B2C3",
            CONF_MEDIA_URI: "https://spotify.link/abc123",
            CONF_MODE: "restart",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"media_uri": "invalid_media_uri"}
    assert _subentries(loaded_entry, SUBENTRY_FIGURE) == []


async def test_figure_invalid_uid(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "--::", CONF_MEDIA_URI: URI, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"uid": "invalid_uid"}


async def test_figure_duplicate_uid(hass, loaded_entry_with_figure):
    result = await _open_figure(hass, loaded_entry_with_figure)
    result = await _configure(
        hass,
        result,
        {"name": "Kopie", CONF_UID: "04:A1:B2:C3", CONF_MEDIA_URI: URI, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"uid": "uid_exists"}
    assert len(_subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)) == 1


async def test_reconfigure_figure_keeps_own_uid(hass, loaded_entry_with_figure):
    (fig,) = _subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)
    result = await _open_figure(hass, loaded_entry_with_figure, fig.subentry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "spotify"
    assert _suggested(result, CONF_UID) == "04A1B2C3"

    result = await _configure(
        hass,
        result,
        {
            "name": "Bobo Siebenschläfer",
            CONF_UID: "04a1b2c3",
            CONF_MEDIA_URI: "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M",
            CONF_MODE: "restart",
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    fig = loaded_entry_with_figure.subentries[fig.subentry_id]
    assert fig.title == "Bobo Siebenschläfer"
    assert dict(fig.data) == {
        "name": "Bobo Siebenschläfer",
        CONF_UID: "04A1B2C3",
        CONF_SOURCE: "spotify",
        CONF_MEDIA_URI: "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M",
        CONF_MODE: "restart",
        CONF_AUTOPLAY: False,
        CONF_CROSSFADE: False,
    }


async def test_figure_uid_prefilled(hass, loaded_entry):
    loaded_entry.runtime_data = SimpleNamespace(last_unknown_uid="FFEE")
    result = await _open_figure(hass, loaded_entry)
    assert result["type"] is FlowResultType.FORM
    assert _suggested(result, CONF_UID) == "FFEE"


async def test_figure_without_runtime_data_has_no_prefill(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    assert _suggested(result, CONF_UID) is None


# --- Nachträge aus dem Abschluss-Review --------------------------------------


async def test_box_empty_username(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "   ",
            CONF_MAX_VOLUME: 40,
            CONF_VOLUME_STEP: 3,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_MA_USERNAME: "invalid_username"}
    assert not _subentries(loaded_entry, SUBENTRY_BOX)


async def test_reconfigure_box_empty_username(
    hass, loaded_entry_with_box, esphome_device, ma_player
):
    (box,) = _subentries(loaded_entry_with_box, SUBENTRY_BOX)
    result = await _start(
        hass, loaded_entry_with_box, SUBENTRY_BOX, SOURCE_RECONFIGURE, box.subentry_id
    )
    result = await _configure(
        hass,
        result,
        {
            "name": "Anna",
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: " ",
            CONF_MAX_VOLUME: 40,
            CONF_VOLUME_STEP: 3,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_MA_USERNAME: "invalid_username"}
    assert loaded_entry_with_box.subentries[box.subentry_id].data[CONF_MA_USERNAME] == "anna"


async def test_figure_known_uid_not_prefilled(hass, loaded_entry_with_figure):
    loaded_entry_with_figure.runtime_data.last_unknown_uid = "04A1B2C3"
    result = await _open_figure(hass, loaded_entry_with_figure)
    assert _suggested(result, CONF_UID) is None


async def test_figure_created_clears_unknown_uid_and_notifications(
    hass, loaded_entry_with_box
):
    (box,) = _subentries(loaded_entry_with_box, SUBENTRY_BOX)
    notification_id = f"lumibox_unknown_{box.subentry_id}"
    persistent_notification.async_create(hass, "Neue Figur", notification_id=notification_id)
    loaded_entry_with_box.runtime_data.last_unknown_uid = "FFEE"

    result = await _open_figure(hass, loaded_entry_with_box)
    assert _suggested(result, CONF_UID) == "FFEE"
    result = await _configure(
        hass,
        result,
        {"name": "Neu", CONF_UID: "ff:ee", CONF_MEDIA_URI: URI, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry_with_box.runtime_data.last_unknown_uid is None
    assert notification_id not in _async_get_or_create_notifications(hass)


async def test_figure_with_other_uid_keeps_unknown_uid(hass, loaded_entry_with_box):
    (box,) = _subentries(loaded_entry_with_box, SUBENTRY_BOX)
    notification_id = f"lumibox_unknown_{box.subentry_id}"
    persistent_notification.async_create(hass, "Neue Figur", notification_id=notification_id)
    loaded_entry_with_box.runtime_data.last_unknown_uid = "FFEE"

    result = await _open_figure(hass, loaded_entry_with_box)
    result = await _configure(
        hass,
        result,
        {"name": "Neu", CONF_UID: "AABB", CONF_MEDIA_URI: URI, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry_with_box.runtime_data.last_unknown_uid == "FFEE"
    assert notification_id in _async_get_or_create_notifications(hass)


async def test_figure_created_without_runtime_data(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Lumibox", data={})
    entry.add_to_hass(hass)
    result = await _open_figure(hass, entry)
    assert _suggested(result, CONF_UID) is None
    result = await _configure(
        hass,
        result,
        {"name": "Neu", CONF_UID: "FFEE", CONF_MEDIA_URI: URI, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(_subentries(entry, SUBENTRY_FIGURE)) == 1


async def test_add_figure_with_color(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {
            "name": "Bobo",
            CONF_UID: "04A1B2C3",
            CONF_MEDIA_URI: LINK,
            CONF_MODE: "restart",
            CONF_COLOR: [0, 128, 255],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert fig.data[CONF_COLOR] == [0, 128, 255]


async def test_add_figure_saves_queue_options(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {
            "name": "Bobo",
            CONF_UID: "04A1B2C3",
            CONF_MEDIA_URI: LINK,
            CONF_MODE: "restart",
            CONF_AUTOPLAY: True,
            CONF_CROSSFADE: False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert fig.data[CONF_AUTOPLAY] is True and fig.data[CONF_CROSSFADE] is False


async def test_add_figure_queue_options_default_false(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "04A1B2C3", CONF_MEDIA_URI: LINK, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert fig.data[CONF_AUTOPLAY] is False and fig.data[CONF_CROSSFADE] is False


async def test_reconfigure_figure_changes_autoplay(hass, loaded_entry_with_figure):
    (fig,) = _subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)
    hass.config_entries.async_update_subentry(
        loaded_entry_with_figure, fig, data={**fig.data, CONF_AUTOPLAY: True}
    )
    await hass.async_block_till_done()
    result = await _open_figure(hass, loaded_entry_with_figure, fig.subentry_id)
    result = await _configure(
        hass,
        result,
        {
            "name": "Bobo",
            CONF_UID: "04A1B2C3",
            CONF_MEDIA_URI: URI,
            CONF_MODE: "restart",
            CONF_AUTOPLAY: False,
        },
    )
    assert result["reason"] == "reconfigure_successful"
    fig = loaded_entry_with_figure.subentries[fig.subentry_id]
    assert fig.data[CONF_AUTOPLAY] is False


async def test_add_box_saves_only_default_crossfade(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 40.0,
            CONF_VOLUME_STEP: 3.0,
            CONF_DEFAULT_CROSSFADE: True,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_DEFAULT_CROSSFADE] is True
    assert box.data[CONF_DEFAULT_AUTOPLAY] is False


async def test_add_box_saves_default_queue_options(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 40.0,
            CONF_VOLUME_STEP: 3.0,
            CONF_DEFAULT_AUTOPLAY: True,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_DEFAULT_AUTOPLAY] is True
    assert box.data[CONF_DEFAULT_CROSSFADE] is False


async def test_add_figure_without_color(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "04A1B2C3", CONF_MEDIA_URI: LINK, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert CONF_COLOR not in fig.data


async def test_reconfigure_figure_clear_color(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry)
    await _configure(
        hass,
        result,
        {
            "name": "Bobo",
            CONF_UID: "04A1B2C3",
            CONF_MEDIA_URI: LINK,
            CONF_MODE: "restart",
            CONF_COLOR: [255, 0, 0],
        },
    )
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    result = await _open_figure(hass, loaded_entry, fig.subentry_id)
    assert _suggested(result, CONF_COLOR) == [255, 0, 0]
    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "04A1B2C3", CONF_MEDIA_URI: LINK, CONF_MODE: "restart"},
    )
    assert result["reason"] == "reconfigure_successful"
    assert CONF_COLOR not in loaded_entry.subentries[fig.subentry_id].data


async def test_add_box_default_color(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 40.0,
            CONF_VOLUME_STEP: 3.0,
        },
    )
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_DEFAULT_COLOR] == [128, 0, 255]


async def test_add_box_custom_color(hass, loaded_entry, esphome_device, ma_player):
    result = await _start(hass, loaded_entry, SUBENTRY_BOX)
    result = await _configure(
        hass,
        result,
        {
            CONF_ESPHOME_DEVICE_ID: esphome_device.id,
            CONF_PLAYER_ENTITY_ID: ma_player.entity_id,
            CONF_MA_USERNAME: "anna",
            CONF_MAX_VOLUME: 40.0,
            CONF_VOLUME_STEP: 3.0,
            CONF_DEFAULT_COLOR: [0, 255, 0],
        },
    )
    (box,) = _subentries(loaded_entry, SUBENTRY_BOX)
    assert box.data[CONF_DEFAULT_COLOR] == [0, 255, 0]


# --- Figur: Quelle (Menü, Spotify, lokal) -------------------------------------

LOCAL = {
    "entity_id": "media_player.kinderzimmer",
    "media_content_id": "library://album/12",
    "media_content_type": "album",
}


async def test_add_figure_shows_menu(hass, loaded_entry):
    result = await _start(hass, loaded_entry, SUBENTRY_FIGURE)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["spotify", "local"]


async def test_add_local_figure(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry, choice="local")
    assert result["step_id"] == "local"
    result = await _configure(
        hass,
        result,
        {"name": "Hoerspiel", CONF_UID: "aa:bb", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert dict(fig.data) == {
        "name": "Hoerspiel",
        CONF_UID: "AABB",
        CONF_SOURCE: "local",
        CONF_MEDIA_CONTENT_ID: "library://album/12",
        CONF_MEDIA_CONTENT_TYPE: "album",
        CONF_MODE: "restart",
        CONF_AUTOPLAY: False,
        CONF_CROSSFADE: False,
    }


async def test_local_figure_rejects_non_local_media(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry, choice="local")
    result = await _configure(
        hass,
        result,
        {
            "name": "X",
            CONF_UID: "AABB",
            CONF_LOCAL_MEDIA: {**LOCAL, "media_content_id": "https://example.com/a.mp3"},
            CONF_MODE: "restart",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"local_media": "invalid_local_media"}
    assert _subentries(loaded_entry, SUBENTRY_FIGURE) == []


async def test_local_figure_duplicate_uid(hass, loaded_entry_with_figure):
    result = await _open_figure(hass, loaded_entry_with_figure, choice="local")
    result = await _configure(
        hass,
        result,
        {"name": "K", CONF_UID: "04:A1:B2:C3", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    assert result["errors"] == {"uid": "uid_exists"}


async def test_local_figure_uid_prefilled(hass, loaded_entry):
    loaded_entry.runtime_data = SimpleNamespace(last_unknown_uid="FFEE")
    result = await _open_figure(hass, loaded_entry, choice="local")
    assert _suggested(result, CONF_UID) == "FFEE"


async def test_reconfigure_spotify_to_local_drops_media_uri(hass, loaded_entry_with_figure):
    (fig,) = _subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)
    result = await _open_figure(hass, loaded_entry_with_figure, fig.subentry_id, "local")
    result = await _configure(
        hass,
        result,
        {"name": "Bobo", CONF_UID: "04A1B2C3", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    assert result["reason"] == "reconfigure_successful"
    data = loaded_entry_with_figure.subentries[fig.subentry_id].data
    assert CONF_MEDIA_URI not in data
    assert data[CONF_SOURCE] == "local"
    assert data[CONF_MEDIA_CONTENT_ID] == "library://album/12"


async def test_reconfigure_local_to_spotify_drops_content(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry, choice="local")
    await _configure(
        hass,
        result,
        {"name": "H", CONF_UID: "AABB", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    result = await _open_figure(hass, loaded_entry, fig.subentry_id, "spotify")
    result = await _configure(
        hass, result, {"name": "H", CONF_UID: "AABB", CONF_MEDIA_URI: URI, CONF_MODE: "restart"}
    )
    assert result["reason"] == "reconfigure_successful"
    data = loaded_entry.subentries[fig.subentry_id].data
    assert CONF_MEDIA_CONTENT_ID not in data
    assert CONF_MEDIA_CONTENT_TYPE not in data
    assert data[CONF_SOURCE] == "spotify"
    assert data[CONF_MEDIA_URI] == URI


async def test_reconfigure_local_prefills_media(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry, choice="local")
    await _configure(
        hass,
        result,
        {"name": "H", CONF_UID: "AABB", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    result = await _open_figure(hass, loaded_entry, fig.subentry_id, "local")
    assert result["step_id"] == "local"
    suggested = _suggested(result, CONF_LOCAL_MEDIA)
    assert suggested["media_content_id"] == "library://album/12"
    assert suggested["media_content_type"] == "album"


async def test_local_figure_preselects_ma_player(hass, loaded_entry, ma_player):
    """Der MA-Player ist nur zum Durchsuchen vorbelegt."""
    result = await _open_figure(hass, loaded_entry, choice="local")
    assert _suggested(result, CONF_LOCAL_MEDIA) == {"entity_id": "media_player.kinderzimmer"}


def _ma_group_player(hass):
    """MA-Player `media_player.alle_lautsprecher`, alphabetisch vor den Boxen."""
    return er.async_get(hass).async_get_or_create(
        "media_player", "music_assistant", "group1", suggested_object_id="alle_lautsprecher"
    )


async def test_local_figure_prefers_box_player(hass, loaded_entry_with_box, ma_player):
    _ma_group_player(hass)
    result = await _open_figure(hass, loaded_entry_with_box, choice="local")
    assert _suggested(result, CONF_LOCAL_MEDIA) == {"entity_id": "media_player.kinderzimmer"}


async def test_local_figure_box_player_missing_falls_back(hass, loaded_entry_with_box):
    # Player der Box gibt es nicht (mehr) in der Registry: erster MA-Player
    _ma_group_player(hass)
    result = await _open_figure(hass, loaded_entry_with_box, choice="local")
    assert _suggested(result, CONF_LOCAL_MEDIA) == {"entity_id": "media_player.alle_lautsprecher"}


async def test_local_figure_without_ma_player_has_no_preselection(hass, loaded_entry):
    result = await _open_figure(hass, loaded_entry, choice="local")
    assert _suggested(result, CONF_LOCAL_MEDIA) is None


async def test_reconfigure_local_prefills_media_with_ma_player(hass, loaded_entry, ma_player):
    result = await _open_figure(hass, loaded_entry, choice="local")
    await _configure(
        hass,
        result,
        {"name": "H", CONF_UID: "AABB", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert "entity_id" not in fig.data
    result = await _open_figure(hass, loaded_entry, fig.subentry_id, "local")
    assert _suggested(result, CONF_LOCAL_MEDIA) == {
        "entity_id": "media_player.kinderzimmer",
        "media_content_id": "library://album/12",
        "media_content_type": "album",
    }


# --- Figur: Option „Nur Music-Assistant-Bibliothek“ ---------------------------


def _set_library_only(hass, entry, value):
    hass.config_entries.async_update_entry(entry, options={CONF_LIBRARY_ONLY: value})


async def test_library_only_add_figure_skips_menu(hass, loaded_entry):
    _set_library_only(hass, loaded_entry, True)
    result = await _start(hass, loaded_entry, SUBENTRY_FIGURE)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "local"
    result = await _configure(
        hass,
        result,
        {"name": "Globi", CONF_UID: "aa:bb", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    assert fig.data[CONF_SOURCE] == "local"


async def test_library_only_error_stays_on_local_form(hass, loaded_entry):
    # Review Focus 5
    _set_library_only(hass, loaded_entry, True)
    result = await _start(hass, loaded_entry, SUBENTRY_FIGURE)
    result = await _configure(
        hass,
        result,
        {"name": "X", CONF_UID: "--::", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "local"
    assert result["errors"] == {CONF_UID: "invalid_uid"}


async def test_library_only_reconfigure_local_figure(hass, loaded_entry):
    # Bibliotheksfigur anlegen (Option aus, über Menü), dann Option an
    result = await _open_figure(hass, loaded_entry, choice="local")
    await _configure(
        hass,
        result,
        {"name": "H", CONF_UID: "AABB", CONF_LOCAL_MEDIA: LOCAL, CONF_MODE: "restart"},
    )
    _set_library_only(hass, loaded_entry, True)
    (fig,) = _subentries(loaded_entry, SUBENTRY_FIGURE)
    result = await _start(hass, loaded_entry, SUBENTRY_FIGURE, SOURCE_RECONFIGURE, fig.subentry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "local"


async def test_library_only_reconfigure_legacy_spotify_figure(hass, loaded_entry_with_figure):
    # Review Focus 1: Bobo hat kein `source`, gilt als Spotify
    _set_library_only(hass, loaded_entry_with_figure, True)
    (fig,) = _subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)
    assert CONF_SOURCE not in fig.data
    result = await _start(
        hass, loaded_entry_with_figure, SUBENTRY_FIGURE, SOURCE_RECONFIGURE, fig.subentry_id
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "spotify"


async def test_library_only_off_shows_menu(hass, loaded_entry):
    # Review Focus 2
    _set_library_only(hass, loaded_entry, False)
    result = await _start(hass, loaded_entry, SUBENTRY_FIGURE)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["spotify", "local"]


# --- Optionen ----------------------------------------------------------------


async def test_options_default_off(hass, loaded_entry):
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    assert _suggested(result, CONF_LIBRARY_ONLY) is False


async def test_options_saves_library_only(hass, loaded_entry_with_figure):
    result = await hass.config_entries.options.async_init(loaded_entry_with_figure.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_LIBRARY_ONLY: True}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry_with_figure.options == {CONF_LIBRARY_ONLY: True}
    # Review Focus 4: bleibt geladen, Figur erhalten
    assert loaded_entry_with_figure.state is ConfigEntryState.LOADED
    assert len(_subentries(loaded_entry_with_figure, SUBENTRY_FIGURE)) == 1


async def test_options_prefilled_with_saved_value(hass, loaded_entry):
    hass.config_entries.async_update_entry(loaded_entry, options={CONF_LIBRARY_ONLY: True})
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert _suggested(result, CONF_LIBRARY_ONLY) is True
