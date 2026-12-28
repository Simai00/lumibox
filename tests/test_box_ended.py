"""Tests für den BoxController: Ende der Wiedergabe (Spec 6.5)."""

from __future__ import annotations

from datetime import timedelta

from pytest_homeassistant.common import async_fire_time_changed_exact

from custom_components.lumibox.box import BoxConfig, BoxController, BoxState
from custom_components.lumibox.library import FigureLibrary, QueueOptions

from .fakes import FakeLed, FakePlayer

from .conftest import BOBO, BOBO_AUTO, FEUERWEHR_FADE, _queue_calls

ENTITY = "media_player.kinderzimmer"


def _plain_calls(player) -> list[tuple]:
    """Aufrufe ohne die `queue`-Einträge (Auto-Wiedergabe/Überblenden)."""
    return [c for c in player.calls if c[0] != "queue"]


async def _advance(hass, freezer, seconds: float) -> None:
    """Uhr vorstellen und fällige Timer auslösen; die Schritte summieren sich auf."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed_exact(hass)
    await hass.async_block_till_done()


async def _set_player(hass, state: str) -> None:
    hass.states.async_set(ENTITY, state)
    await hass.async_block_till_done()


async def _ended(hass, box, freezer) -> None:
    """Bobo spielt, der Player meldet länger als die Schonfrist ``idle``."""
    await box.ctrl.tag_on(BOBO.uid)
    box.player.state = "idle"
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 16)
    assert box.ctrl.state is BoxState.ENDED


async def test_player_idle_15s_ends_playback(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    assert box.ctrl.state is BoxState.PLAYING
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 14)
    assert box.ctrl.state is BoxState.PLAYING
    await _advance(hass, freezer, 2)
    assert box.ctrl.state is BoxState.ENDED
    assert box.led.shows[-1] == ("paused", 0)
    assert box.ctrl.current_figure == BOBO


async def test_short_idle_during_track_change_keeps_playing(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    shows = list(box.led.shows)
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 10)
    await _set_player(hass, "playing")
    await _advance(hass, freezer, 10)
    assert box.ctrl.state is BoxState.PLAYING
    assert box.led.shows == shows


async def test_subscribing_while_playing_does_not_start_timer(hass, box, freezer):
    hass.states.async_set(ENTITY, "playing")
    await box.ctrl.tag_on(BOBO.uid)
    await _advance(hass, freezer, 60)
    assert box.ctrl.state is BoxState.PLAYING


async def test_subscribing_while_idle_ends_without_further_events(hass, box, freezer):
    hass.states.async_set(ENTITY, "idle")
    await box.ctrl.tag_on(BOBO.uid)
    await _advance(hass, freezer, 14)
    assert box.ctrl.state is BoxState.PLAYING
    await _advance(hass, freezer, 2)
    assert box.ctrl.state is BoxState.ENDED


async def test_slow_start_within_grace_keeps_playing(hass, box, freezer):
    hass.states.async_set(ENTITY, "idle")
    await box.ctrl.tag_on(BOBO.uid)
    await _advance(hass, freezer, 5)
    await _set_player(hass, "playing")
    await _advance(hass, freezer, 30)
    assert box.ctrl.state is BoxState.PLAYING


async def test_controls_ignored_when_ended(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.calls.clear()
    await box.ctrl.play_pause()
    await box.ctrl.next_track()
    await box.ctrl.previous_track()
    assert box.player.calls == []
    assert box.ctrl.state is BoxState.ENDED
    await box.ctrl.rotate(1)
    assert [c[0] for c in box.player.calls] == ["set_volume"]


async def test_lift_and_place_after_end_restarts_from_beginning(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.calls.clear()
    box.led.shows.clear()
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert ("pause",) not in box.player.calls
    assert box.led.shows == [("off", 0)]
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    box.player.calls.clear()
    await box.ctrl.tag_on(BOBO.uid)
    assert ("play", BOBO.media.content_id) in box.player.calls
    assert box.ctrl.state is BoxState.PLAYING


async def test_duplicate_tag_on_when_ended_does_nothing(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.calls.clear()
    await box.ctrl.tag_on(BOBO.uid)
    assert box.player.calls == []
    assert box.ctrl.state is BoxState.ENDED


async def test_paused_by_box_is_not_watched(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    await box.ctrl.play_pause()
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX
    await _set_player(hass, "paused")
    await _advance(hass, freezer, 60)
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX


async def test_resumed_playback_is_watched_again(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    await box.ctrl.play_pause()
    await box.ctrl.play_pause()
    assert box.ctrl.state is BoxState.PLAYING
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 16)
    assert box.ctrl.state is BoxState.ENDED


async def test_removal_before_grace_expiry_pauses_normally(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 5)
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert box.ctrl.state is BoxState.REMOVED
    shows = list(box.led.shows)
    await _advance(hass, freezer, 20)
    assert box.ctrl.state is BoxState.REMOVED
    assert box.led.shows == shows


async def test_grace_expiry_during_removal_debounce(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    box.player.state = "idle"
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 14.5)
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 0.6)
    assert box.ctrl.state is BoxState.ENDED
    await _advance(hass, freezer, 1)
    assert ("pause",) not in box.player.calls
    assert box.led.shows[-1] == ("off", 0)
    assert box.ctrl.state is BoxState.IDLE


async def test_shutdown_stops_watching(hass, box, freezer):
    await box.ctrl.tag_on(BOBO.uid)
    await _set_player(hass, "idle")
    box.ctrl.async_shutdown()
    await _advance(hass, freezer, 20)
    assert box.ctrl.state is BoxState.PLAYING
    await _set_player(hass, "paused")
    await _advance(hass, freezer, 20)
    assert box.ctrl.state is BoxState.PLAYING


async def test_playing_again_after_end_returns_to_playing(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.state = "playing"
    await _set_player(hass, "playing")
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure == BOBO
    assert box.led.shows[-1] == ("playing", 0, (128, 0, 255))
    box.player.calls.clear()
    await box.ctrl.play_pause()
    assert box.player.calls == [("pause",)]
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX


async def test_playing_again_after_end_is_watched_again(hass, box, freezer):
    await _ended(hass, box, freezer)
    await _set_player(hass, "playing")
    assert box.ctrl.state is BoxState.PLAYING
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 16)
    assert box.ctrl.state is BoxState.ENDED


async def test_playing_again_after_end_then_lift_pauses(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.state = "playing"
    await _set_player(hass, "playing")
    box.player.calls.clear()
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert _plain_calls(box.player) == [("pause",)]
    assert box.ctrl.state is BoxState.REMOVED


async def test_lift_when_ended_pauses_if_player_plays(hass, box, freezer):
    # Ohne Zustandsereignis: Der Player spielt laut Snapshot doch wieder.
    await _ended(hass, box, freezer)
    box.player.state = "playing"
    box.player.calls.clear()
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert box.player.calls == [("pause",)]
    assert box.ctrl.state is not BoxState.ENDED


async def test_lift_when_ended_pause_fails_goes_idle_with_led_off(hass, box, freezer):
    await _ended(hass, box, freezer)
    box.player.state = "playing"
    box.player.available = True
    box.led.shows.clear()

    async def failing_pause() -> None:
        from custom_components.lumibox.playback import PlayerError

        raise PlayerError("weg")

    box.player.pause = failing_pause
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert box.led.shows == [("off", 0)]
    assert box.ctrl.state is BoxState.IDLE


async def test_ended_restores_box_defaults(hass, box_queue, freezer):
    await box_queue.ctrl.tag_on(FEUERWEHR_FADE.uid)
    box_queue.player.state = "idle"
    await _set_player(hass, "idle")
    await _advance(hass, freezer, 16)
    assert box_queue.ctrl.state is BoxState.ENDED
    assert _queue_calls(box_queue.player)[-2:] == [("queue", False, True), ("queue", False, False)]


async def test_autoplay_figure_removal_sets_defaults_without_ended(hass, box_queue, freezer):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await _set_player(hass, "playing")
    await _advance(hass, freezer, 60)
    assert box_queue.ctrl.state is BoxState.PLAYING
    await box_queue.ctrl.tag_off(BOBO_AUTO.uid)
    await _advance(hass, freezer, 1.1)
    assert _queue_calls(box_queue.player)[-1] == ("queue", False, False)


async def test_removal_after_ended_does_not_fail(hass, box, freezer):
    await _ended(hass, box, freezer)
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, freezer, 1.1)
    assert box.ctrl.state is BoxState.IDLE


async def test_resume_after_end_reapplies_figure_options(hass, freezer):
    config = BoxConfig(
        subentry_id="box_anna",
        name="Anna",
        esphome_device_id="dev_anna",
        player_entity_id=ENTITY,
        ma_username="anna",
        max_volume=40,
        volume_step=3,
        default_queue_options=QueueOptions(True, False),
    )
    player = FakePlayer(volume=0.8)
    ctrl = BoxController(hass, config, FigureLibrary([BOBO]), player, FakeLed())
    try:
        await ctrl.tag_on(BOBO.uid)
        player.state = "idle"
        await _set_player(hass, "idle")
        await _advance(hass, freezer, 16)
        assert ctrl.state is BoxState.ENDED
        assert _queue_calls(player)[-1] == ("queue", True, False)
        player.state = "playing"
        await _set_player(hass, "playing")
        assert ctrl.state is BoxState.PLAYING
        assert _queue_calls(player)[-1] == ("queue", False, False)
    finally:
        ctrl.async_shutdown()
