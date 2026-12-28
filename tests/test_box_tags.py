"""Tests für den BoxController: Figur auflegen und abnehmen."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import timedelta

from homeassistant.components.persistent_notification import (
    _async_get_or_create_notifications,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed_exact

from custom_components.lumibox import box as box_module
from custom_components.lumibox.box import BoxState
from custom_components.lumibox.playback import PlayerError

from .conftest import BOBO, BOBO_AUTO, FEUERWEHR, FEUERWEHR_FADE, _queue_calls

BOBO_URI = "spotify:album:4aawyAB9vmqN3uQ7FjRGTy"
FEUERWEHR_URI = "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M"


def _plain_calls(player) -> list[tuple]:
    """Aufrufe ohne die `queue`-Einträge (Auto-Wiedergabe/Überblenden)."""
    return [c for c in player.calls if c[0] != "queue"]


async def _advance(hass, seconds: float) -> None:
    # _exact: async_fire_time_changed schlägt pauschal 0,5 s auf, was die
    # Prüfungen innerhalb der 1-s-Entprellung verfälschen würde.
    async_fire_time_changed_exact(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_known_figure_plays_and_caps_volume(hass, box):
    await box.ctrl.tag_on("04-A1-B2-C3")
    assert ("set_volume", 0.4) in box.player.calls
    assert ("play", BOBO_URI) in box.player.calls
    assert box.player.calls.index(("set_volume", 0.4)) < box.player.calls.index(("play", BOBO_URI))
    assert box.led.shows == [("loading", 0), ("playing", 0, (128, 0, 255))]
    assert box.ctrl.state is BoxState.PLAYING and box.ctrl.current_figure.name == "Bobo"


async def test_volume_below_max_is_not_changed(hass, box):
    box.player.volume = 0.2
    await box.ctrl.tag_on("04A1B2C3")
    assert not [c for c in box.player.calls if c[0] == "set_volume"]
    assert _plain_calls(box.player) == [("play", BOBO_URI)]


async def test_removal_pauses_after_debounce(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    box.led.shows.clear()
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 0.5)
    assert ("pause",) not in box.player.calls
    assert box.ctrl.state is BoxState.PLAYING
    await _advance(hass, 1.1)
    assert _plain_calls(box.player)[-1] == ("pause",)
    assert box.led.shows == [("paused", 0)]
    assert box.ctrl.state is BoxState.REMOVED
    assert box.ctrl.current_figure is None


async def test_flicker_within_debounce_is_ignored(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    calls_before = list(box.player.calls)
    shows_before = list(box.led.shows)
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 0.5)
    await box.ctrl.tag_on("04A1B2C3")
    await _advance(hass, 1.1)
    assert box.player.calls == calls_before
    assert box.led.shows == shows_before
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Bobo"


TRACK = "spotify://track/3n3Ppam7vgaVa1iaRUc9Lp"


async def _removed_while_on_track(hass, box, track: str = TRACK) -> None:
    """Bobo spielt Titel ``track`` und wird abgenommen (Pause nach der Entprellung)."""
    await box.ctrl.tag_on("04A1B2C3")
    box.player.media_content_id = track
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    assert box.player.state == "paused"
    box.player.calls.clear()
    box.led.shows.clear()


async def test_same_figure_resumes_at_remembered_track(hass, box):
    await _removed_while_on_track(hass, box)
    box.player.volume = 0.6  # Eltern haben aufgedreht
    await box.ctrl.tag_on("04A1B2C3")
    assert _plain_calls(box.player) == [("set_volume", 0.4), ("play", BOBO_URI, TRACK)]
    assert box.led.shows == [("loading", 0), ("playing", 0, (128, 0, 255))]
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Bobo"


async def test_same_figure_resumes_when_player_went_idle(hass, box):
    """MA setzt einen pausierten Player nach kurzer Zeit auf idle: trotzdem fortsetzen."""
    await _removed_while_on_track(hass, box)
    box.player.state = "idle"
    box.player.media_content_id = None
    await box.ctrl.tag_on("04A1B2C3")
    assert _plain_calls(box.player) == [("play", BOBO_URI, TRACK)]
    assert box.ctrl.state is BoxState.PLAYING


async def test_same_figure_resumes_within_30_minutes(hass, box, freezer):
    await _removed_while_on_track(hass, box)
    freezer.tick(timedelta(minutes=29))
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls[-1] == ("play", BOBO_URI, TRACK)


async def test_same_figure_restarts_after_30_minutes(hass, box, freezer):
    await _removed_while_on_track(hass, box)
    freezer.tick(timedelta(minutes=31))
    await box.ctrl.tag_on("04A1B2C3")
    assert _plain_calls(box.player) == [("play", BOBO_URI)]
    assert box.ctrl.state is BoxState.PLAYING


async def test_resume_falls_back_to_restart_if_start_item_fails(hass, box):
    await _removed_while_on_track(hass, box)
    box.player.fail_resume = True
    await box.ctrl.tag_on("04A1B2C3")
    assert _plain_calls(box.player) == [("play", BOBO_URI)]
    assert box.led.shows == [("loading", 0), ("playing", 0, (128, 0, 255))]
    assert box.ctrl.state is BoxState.PLAYING


async def test_resume_and_fallback_fail_sets_error(hass, box):
    await _removed_while_on_track(hass, box)
    box.player.available = False
    await box.ctrl.tag_on("04A1B2C3")
    assert box.led.shows[-1] == ("error", 0)
    assert box.ctrl.state is BoxState.IDLE


async def test_other_figure_starts_fresh(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    box.player.calls.clear()
    await box.ctrl.tag_on("04B7C8D9")
    assert box.player.calls[-1] == ("play", FEUERWEHR_URI)
    assert box.ctrl.current_figure.name == "Feuerwehr"
    assert box.ctrl.state is BoxState.PLAYING


async def test_quick_swap_does_not_pause_new_figure(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 0.3)
    await box.ctrl.tag_on("04B7C8D9")
    await _advance(hass, 1.1)
    play_b = box.player.calls.index(("play", FEUERWEHR_URI))
    assert ("pause",) not in box.player.calls[play_b:]
    assert ("pause",) not in box.player.calls
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Feuerwehr"


async def test_quick_swap_then_back_restarts(hass, box):
    """Nach einem schnellen Wechsel A→B→A wird A neu gestartet (kein Snapshot)."""
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 0.3)
    await box.ctrl.tag_on("04B7C8D9")
    await box.ctrl.tag_off("04B7C8D9")
    await _advance(hass, 1.1)
    box.player.calls.clear()
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls[-1] == ("play", BOBO_URI)


async def test_quick_swap_to_unknown_pauses_old_figure(hass, box):
    """Wechsel auf ein unbekanntes Tag während der Entprellung: alte Figur wird angehalten."""
    await box.ctrl.tag_on("04A1B2C3")
    box.led.shows.clear()
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 0.3)
    await box.ctrl.tag_on("FFEE")
    assert _plain_calls(box.player)[-1] == ("pause",)
    assert box.led.shows == [("paused", 0), ("unknown", 0)]
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None


async def test_unknown_figure_notifies(hass, box):
    await box.ctrl.tag_on("ff:ee")
    assert box.ctrl.last_unknown_uid == "FFEE"
    notifications = _async_get_or_create_notifications(hass)
    note = notifications["lumibox_unknown_box_anna"]
    assert note["message"] == (
        "Neue Figur auf Box Anna erkannt (UID FFEE). Unter Einstellungen → Lumibox → "
        "Figur hinzufügen anlegen, die UID ist vorausgefüllt."
    )
    assert box.led.shows == [("unknown", 0)]
    assert not [c for c in box.player.calls if c[0] == "play"]
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    assert box.unknown_uids == ["FFEE"]


async def test_unknown_tag_off_only_turns_led_off(hass, box):
    await box.ctrl.tag_on("FFEE")
    box.led.shows.clear()
    await box.ctrl.tag_off("FFEE")
    assert box.led.shows == []
    await _advance(hass, 1.1)
    assert box.led.shows == [("off", 0)]
    assert ("pause",) not in box.player.calls
    assert box.ctrl.state is BoxState.IDLE


async def test_player_error_on_play_sets_error(hass, box, caplog):
    box.player.available = False
    await box.ctrl.tag_on("04A1B2C3")
    assert box.led.shows[-1] == ("error", 0)
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    assert not box.player.calls
    assert "Bobo" in caplog.text


async def test_player_error_on_removal_does_not_raise(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    box.player.available = False
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    assert box.led.shows[-1] == ("error", 0)
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    # Player wieder da: nächstes Auflegen spielt normal.
    box.player.available = True
    box.player.calls.clear()
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls[-1] == ("play", BOBO_URI)
    assert box.led.shows[-1] == ("playing", 0, (128, 0, 255))
    assert box.ctrl.state is BoxState.PLAYING


async def test_handle_event_dispatches_tags(hass, box):
    await box.ctrl.handle_event({"action": "tag_on", "uid": "04A1B2C3", "device_id": "dev_anna"})
    assert box.ctrl.state is BoxState.PLAYING
    await box.ctrl.handle_event({"action": "tag_off", "uid": "04A1B2C3"})
    await _advance(hass, 1.1)
    assert box.ctrl.state is BoxState.REMOVED
    await box.ctrl.handle_event({"action": "tag_on"})  # ohne UID: ignoriert
    await box.ctrl.handle_event({"action": "bogus"})
    assert box.ctrl.state is BoxState.REMOVED


async def test_listeners_notified(hass, box):
    count = 0

    def listener() -> None:
        nonlocal count
        count += 1

    def broken() -> None:
        raise RuntimeError("kaputt")

    box.ctrl.add_listener(broken)
    unsub = box.ctrl.add_listener(listener)
    await box.ctrl.tag_on("04A1B2C3")
    after_on = count
    assert after_on > 0
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    after_off = count
    assert after_off > after_on
    await box.ctrl.tag_on("FFEE")
    assert count > after_off
    unsub()
    before = count
    await box.ctrl.tag_on("04B7C8D9")
    assert count == before


async def test_shutdown_cancels_debounce(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    box.ctrl.async_shutdown()
    await _advance(hass, 1.1)
    assert ("pause",) not in box.player.calls


async def _fire_removal_with_slow_pause(hass, box) -> asyncio.Event:
    """A spielt, wird abgenommen; die Entprellung läuft ab, pause() hängt am Gate."""
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    gate = asyncio.Event()
    box.player.pause_gate = gate
    # Kein async_block_till_done: Die Abnahme-Task hängt bewusst in pause().
    async_fire_time_changed_exact(hass, dt_util.utcnow() + timedelta(seconds=1.1))
    for _ in range(5):
        await asyncio.sleep(0)
    return gate


async def test_same_figure_back_during_slow_pause_resumes(hass, box):
    """Race (a): A kommt zurück, während pause() nach der Entprellung noch läuft."""
    gate = await _fire_removal_with_slow_pause(hass, box)
    tag_on = asyncio.create_task(box.ctrl.tag_on("04A1B2C3"))
    for _ in range(5):
        await asyncio.sleep(0)
    gate.set()
    await tag_on
    await hass.async_block_till_done()
    assert _plain_calls(box.player)[-2:] == [("pause",), ("play", BOBO_URI, BOBO_URI)]
    assert box.led.shows[-1] == ("playing", 0, (128, 0, 255))
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Bobo"


async def test_other_figure_during_slow_pause_keeps_playing(hass, box):
    """Race (b): B wird aufgelegt, während pause(A) noch läuft."""
    gate = await _fire_removal_with_slow_pause(hass, box)
    tag_on = asyncio.create_task(box.ctrl.tag_on("04B7C8D9"))
    for _ in range(5):
        await asyncio.sleep(0)
    gate.set()
    await tag_on
    await hass.async_block_till_done()
    assert box.player.calls[-1] == ("play", FEUERWEHR_URI)
    assert box.player.calls.index(("pause",)) < box.player.calls.index(("play", FEUERWEHR_URI))
    assert box.led.shows[-1] == ("playing", 0, (128, 0, 255))
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Feuerwehr"


async def test_tag_on_queued_before_removal_task_wins(hass, box):
    """tag_on(A) steht vor der Abnahme-Task am Lock: Abnahme ist überholt, A spielt weiter."""
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.tag_off("04A1B2C3")
    calls_before = list(box.player.calls)
    async with box.ctrl._lock:  # Lock halten, damit beide warten müssen
        tag_on = asyncio.create_task(box.ctrl.tag_on("04A1B2C3"))
        await asyncio.sleep(0)  # tag_on wartet zuerst am Lock
        async_fire_time_changed_exact(hass, dt_util.utcnow() + timedelta(seconds=1.1))
        for _ in range(5):
            await asyncio.sleep(0)
    await tag_on
    await hass.async_block_till_done()
    assert box.player.calls == calls_before  # kein pause, kein zweites play
    assert box.ctrl.state is BoxState.PLAYING
    assert box.ctrl.current_figure.name == "Bobo"


async def test_shutdown_cancels_running_removal(hass, box):
    gate = await _fire_removal_with_slow_pause(hass, box)
    box.ctrl.async_shutdown()
    await asyncio.sleep(0)
    gate.set()
    await hass.async_block_till_done()
    assert box.ctrl.state is BoxState.PLAYING  # Abnahme wurde abgebrochen


async def test_removal_after_restart_pauses_known_figure(hass, box):
    """Nach HA-Neustart: Controller IDLE, MA spielt noch; Abnehmen einer bekannten Figur pausiert."""
    box.player.state = "playing"
    box.player.media_content_id = BOBO_URI
    assert box.ctrl.state is BoxState.IDLE
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    assert _plain_calls(box.player) == [("pause",)]
    assert box.led.shows == [("paused", 0)]
    assert box.ctrl.state is BoxState.REMOVED
    # Wieder auflegen setzt fort statt neu zu starten.
    box.player.calls.clear()
    box.player.volume = 0.3
    await box.ctrl.tag_on("04A1B2C3")
    assert _plain_calls(box.player) == [("play", BOBO_URI, BOBO_URI)]
    assert box.ctrl.state is BoxState.PLAYING


async def test_removal_after_restart_player_not_playing_only_led_off(hass, box):
    box.player.state = "paused"
    await box.ctrl.tag_off("04A1B2C3")
    await _advance(hass, 1.1)
    assert ("pause",) not in box.player.calls
    assert box.led.shows == [("off", 0)]
    assert box.ctrl.state is BoxState.IDLE


async def test_duplicate_tag_on_resends_playing_led(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    calls = list(box.player.calls)
    box.led.shows.clear()
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls == calls
    assert box.led.shows == [("playing", 0, (128, 0, 255))]
    assert box.ctrl.state is BoxState.PLAYING


async def test_duplicate_tag_on_resends_hold_led(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    await box.ctrl.play_pause()
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX
    calls = list(box.player.calls)
    box.led.shows.clear()
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls == calls
    assert box.led.shows == [("hold", 0)]
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX


async def test_unknown_tag_then_same_figure_resumes(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    box.player.media_content_id = TRACK
    await box.ctrl.tag_on("FFEE")
    box.player.calls.clear()
    await box.ctrl.tag_on("04A1B2C3")
    assert box.player.calls[-1] == ("play", BOBO_URI, TRACK)


async def test_unknown_tag_while_figure_playing_pauses_it(hass, box):
    """Lock-Fenster: Die bekannte Figur spielt noch, als ein unbekanntes Tag kommt."""
    await box.ctrl.tag_on("04A1B2C3")
    box.led.shows.clear()
    await box.ctrl.tag_on("FFEE")
    assert _plain_calls(box.player)[-1] == ("pause",)
    assert box.led.shows == [("unknown", 0)]
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    assert box.unknown_uids == ["FFEE"]


async def test_unknown_tag_pause_error_does_not_raise(hass, box):
    await box.ctrl.tag_on("04A1B2C3")
    box.player.available = False
    await box.ctrl.tag_on("FFEE")
    assert box.led.shows[-1] == ("unknown", 0)
    assert box.ctrl.state is BoxState.IDLE
    assert box.unknown_uids == ["FFEE"]


async def test_unexpected_error_on_play_does_not_stick_in_loading(hass, box, caplog):
    async def broken_play(media, resume_token: str | None = None) -> None:
        raise ValueError("Schema geändert")

    box.player.play = broken_play
    await box.ctrl.tag_on("04A1B2C3")
    assert box.led.shows[-1] == ("error", 0)
    assert box.ctrl.state is BoxState.IDLE
    assert box.ctrl.current_figure is None
    assert "Schema geändert" in caplog.text


async def test_unexpected_error_on_resume_does_not_raise(hass, box):
    await _removed_while_on_track(hass, box)

    async def broken_play(media, resume_token: str | None = None) -> None:
        raise ValueError("Schema geändert")

    box.player.play = broken_play
    await box.ctrl.tag_on("04A1B2C3")
    assert box.led.shows[-1] == ("error", 0)
    assert box.ctrl.state is BoxState.IDLE


async def test_playing_uses_figure_color(hass, box):
    rot = dataclasses.replace(BOBO, color=(255, 0, 0))
    box.ctrl._library.replace([rot, FEUERWEHR])
    await box.ctrl.tag_on(BOBO.uid)
    assert box.led.shows[-1] == ("playing", 0, (255, 0, 0))


async def test_playing_falls_back_to_box_color(hass, box):
    await box.ctrl.tag_on(BOBO.uid)
    assert box.led.shows[-1] == ("playing", 0, (128, 0, 255))


async def test_resume_and_button_resume_send_color(hass, box):
    rot = dataclasses.replace(BOBO, color=(255, 0, 0))
    box.ctrl._library.replace([rot, FEUERWEHR])
    await box.ctrl.tag_on(BOBO.uid)
    await box.ctrl.tag_off(BOBO.uid)
    async_fire_time_changed_exact(hass, dt_util.utcnow() + timedelta(seconds=1.1))
    await hass.async_block_till_done()
    await box.ctrl.tag_on(BOBO.uid)  # Fortsetzen ab gemerktem Titel
    assert box.led.shows[-1] == ("playing", 0, (255, 0, 0))
    await box.ctrl.play_pause()  # Pause
    await box.ctrl.play_pause()  # Taster-Resume
    assert box.led.shows[-1] == ("playing", 0, (255, 0, 0))


async def test_start_sets_figure_queue_options_before_play(hass, box):
    await box.ctrl.tag_on(BOBO.uid)
    calls = box.player.calls
    assert calls.index(("queue", False, False)) < calls.index(("play", BOBO_URI))


async def test_removal_restores_box_defaults(hass, box_queue):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await box_queue.ctrl.tag_off(BOBO_AUTO.uid)
    await _advance(hass, 1.1)
    assert _queue_calls(box_queue.player) == [("queue", True, True), ("queue", False, False)]
    assert box_queue.ctrl.state is BoxState.REMOVED


async def test_queue_option_error_does_not_break_start(hass, box, caplog):
    box.player.fail_queue_options = True
    await box.ctrl.tag_on(BOBO.uid)
    assert box.ctrl.state is BoxState.PLAYING
    assert box.led.shows[-1][0] == "playing"
    assert ("play", BOBO_URI) in box.player.calls
    assert "Auto-Wiedergabe/Überblenden fehlgeschlagen" in caplog.text


async def test_queue_option_error_does_not_break_removal(hass, box):
    await box.ctrl.tag_on(BOBO.uid)
    box.player.fail_queue_options = True
    await box.ctrl.tag_off(BOBO.uid)
    await _advance(hass, 1.1)
    assert box.ctrl.state is BoxState.REMOVED
    assert box.led.shows[-1][0] == "paused"


async def test_resume_reapplies_figure_options(hass, box_queue, freezer):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await box_queue.ctrl.tag_off(BOBO_AUTO.uid)
    await _advance(hass, 1.1)
    freezer.tick(timedelta(minutes=5))
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    assert _queue_calls(box_queue.player) == [
        ("queue", True, True),
        ("queue", False, False),
        ("queue", True, True),
    ]


async def test_fast_switch_applies_new_figure_options(hass, box_queue):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await box_queue.ctrl.tag_off(BOBO_AUTO.uid)
    await _advance(hass, 0.5)
    await box_queue.ctrl.tag_on(FEUERWEHR_FADE.uid)
    await _advance(hass, 1.1)
    assert _queue_calls(box_queue.player)[-1] == ("queue", False, True)
    assert box_queue.ctrl.state is BoxState.PLAYING


async def test_unknown_tag_without_removal_restores_box_defaults(hass, box_queue):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await box_queue.ctrl.tag_on("04DEADBEEF")  # kein tag_off: Abnahme lag im Lock-Fenster
    assert box_queue.ctrl.state is BoxState.IDLE
    assert _queue_calls(box_queue.player)[-1] == ("queue", False, False)


async def test_queue_option_timeout_does_not_block_start(hass, box, monkeypatch, caplog):
    monkeypatch.setattr(box_module, "QUEUE_OPTIONS_TIMEOUT_S", 0)
    box.player.hang_queue_options = True
    await box.ctrl.tag_on(BOBO.uid)
    assert box.ctrl.state is BoxState.PLAYING
    assert ("play", BOBO_URI) in box.player.calls
    assert "Auto-Wiedergabe/Überblenden fehlgeschlagen" in caplog.text


async def test_pause_by_button_does_not_reset_queue_options(hass, box_queue):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    await box_queue.ctrl.play_pause()
    assert _queue_calls(box_queue.player) == [("queue", True, True)]


async def test_failed_pause_on_removal_restores_box_defaults(hass, box_queue):
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)

    async def boom():
        raise PlayerError("Pause kaputt")

    box_queue.player.pause = boom
    await box_queue.ctrl.tag_off(BOBO_AUTO.uid)
    await _advance(hass, 1.1)
    assert box_queue.ctrl.state is BoxState.IDLE
    assert _queue_calls(box_queue.player)[-1] == ("queue", False, False)


async def test_failed_start_restores_box_defaults(hass, box_queue):
    box_queue.player.fail_plays = 2
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    assert box_queue.ctrl.state is BoxState.IDLE
    assert _queue_calls(box_queue.player)[-1] == ("queue", False, False)


async def test_unexpected_start_error_restores_box_defaults(hass, box_queue):
    async def boom(media, resume_token=None):
        raise ValueError("unerwartet")

    box_queue.player.play = boom
    await box_queue.ctrl.tag_on(BOBO_AUTO.uid)
    assert box_queue.ctrl.state is BoxState.IDLE
    assert box_queue.led.shows[-1][0] == "error"
    assert _queue_calls(box_queue.player) == [("queue", True, True), ("queue", False, False)]
