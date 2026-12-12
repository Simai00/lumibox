"""Tests für den BoxController: Zeitlimit und Neuversuch beim Start einer Figur."""

from __future__ import annotations

import pytest

from custom_components.lumibox import box as box_module
from custom_components.lumibox.box import BoxState

from .conftest import BOBO

TRACK = "spotify://track/3n3Ppam7vgaVa1iaRUc9Lp"


@pytest.fixture(autouse=True)
def short_start_timeout(monkeypatch):
    """Statt 15 s ein kurzes Zeitlimit, damit die Tests schnell bleiben."""
    monkeypatch.setattr(box_module, "START_TIMEOUT_S", 0.05)


def _leds(box) -> list[str]:
    return [show[0] for show in box.led.shows]


def test_start_timeout_is_15_seconds():
    from custom_components.lumibox.const import START_TIMEOUT_S

    assert START_TIMEOUT_S == 15


async def test_start_retries_once_after_error(hass, box):
    box.player.fail_plays = 1
    await box.ctrl.tag_on(BOBO.uid)
    assert box.player.calls[-2:] == [
        ("play_fail", BOBO.media.content_id, None),
        ("play", BOBO.media.content_id),
    ]
    assert box.ctrl.state is BoxState.PLAYING
    assert "error" not in _leds(box)


async def test_start_retries_once_after_timeout(hass, box):
    box.player.hang_plays = 1
    await box.ctrl.tag_on(BOBO.uid)
    assert box.player.calls[-2:] == [
        ("play_hang", BOBO.media.content_id, None),
        ("play", BOBO.media.content_id),
    ]
    assert box.ctrl.state is BoxState.PLAYING
    assert _leds(box)[-1] == "playing"


async def test_start_gives_up_after_two_errors(hass, box):
    box.player.fail_plays = 2
    await box.ctrl.tag_on(BOBO.uid)
    plays = [c for c in box.player.calls if c[0].startswith("play")]
    assert len(plays) == 2
    assert box.ctrl.state is BoxState.IDLE
    assert _leds(box)[-1] == "error"


async def test_start_gives_up_after_two_timeouts(hass, box):
    box.player.hang_plays = 2
    await box.ctrl.tag_on(BOBO.uid)
    plays = [c for c in box.player.calls if c[0].startswith("play")]
    assert len(plays) == 2
    assert box.ctrl.state is BoxState.IDLE
    assert _leds(box)[-1] == "error"


async def test_led_stays_loading_during_retry(hass, box):
    box.player.fail_plays = 1
    await box.ctrl.tag_on(BOBO.uid)
    leds = _leds(box)
    assert "error" not in leds
    assert leds.index("loading") < leds.index("playing")


async def test_resume_timeout_retries_from_beginning(hass, box):
    """Hängt das Fortsetzen, startet der zweite Versuch ohne Fortsetzpunkt."""
    await box.ctrl.tag_on(BOBO.uid)
    box.player.media_content_id = TRACK
    await box.ctrl.play_pause()  # Pause per Taster merkt den Titel
    assert box.ctrl.state is BoxState.PAUSED_BY_BOX
    box.player.calls.clear()
    box.player.hang_plays = 1
    await box.ctrl.play_pause()
    assert box.player.calls == [
        ("play_hang", BOBO.media.content_id, TRACK),
        ("play", BOBO.media.content_id),
    ]
    assert box.ctrl.state is BoxState.PLAYING
