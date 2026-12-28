"""Figurenbibliothek: UID- und Spotify-URI-Normalisierung, Figurensuche."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry

from .const import (
    CONF_AUTOPLAY,
    CONF_COLOR,
    CONF_CROSSFADE,
    CONF_MEDIA_CONTENT_ID,
    CONF_MEDIA_CONTENT_TYPE,
    CONF_MEDIA_URI,
    CONF_MODE,
    CONF_SOURCE,
    CONF_UID,
    SOURCE_LOCAL,
    SOURCE_SPOTIFY,
    SUBENTRY_FIGURE,
)

_SPOTIFY_TYPES = "album|playlist|track|artist|show|episode|audiobook"
_SPOTIFY_RE = re.compile(
    rf"^(?:spotify:(?P<t1>{_SPOTIFY_TYPES}):"
    rf"|https?://open\.spotify\.com/(?:intl-[A-Za-z]+/)?(?P<t2>{_SPOTIFY_TYPES})/)"
    r"(?P<id>[A-Za-z0-9]{22})/?(?:[?#].*)?$",
    re.IGNORECASE,
)
_MA_TYPES = {"show": "podcast", "episode": "podcast_episode"}
# MA-URI der Form `<provider>://<typ>/<id>`, z. B. `library://album/12`.
_MA_URI_RE = re.compile(r"^[A-Za-z0-9_.\-]+://[^/]+/.+$")


class InvalidMediaUri(ValueError):
    """Die Medien-URI ist keine gültige Spotify-URI oder -URL."""


def normalize_uid(raw: str) -> str:
    """UID in Grossbuchstaben, alle Nicht-Hex-Zeichen entfernt."""
    return re.sub(r"[^0-9A-Fa-f]", "", raw).upper()


def normalize_spotify_uri(raw: str) -> str:
    """Spotify-URL oder -URI in die Form `spotify:<typ>:<id>` bringen."""
    match = _SPOTIFY_RE.match(raw.strip())
    if not match:
        raise InvalidMediaUri(raw)
    return f"spotify:{(match['t1'] or match['t2']).lower()}:{match['id']}"


def to_ma_media(uri: str) -> tuple[str, str]:
    """`spotify:<typ>:<id>` in `(media_id, media_type)` für Music Assistant."""
    _, spotify_type, spotify_id = normalize_spotify_uri(uri).split(":")
    ma_type = _MA_TYPES.get(spotify_type, spotify_type)
    return f"spotify://{ma_type}/{spotify_id}", ma_type


def is_local_media_id(content_id: str) -> bool:
    """True für `media-source://…` und MA-URIs `<provider>://<typ>/<id>`."""
    if content_id.startswith("media-source://"):
        return True
    if content_id.lower().startswith(("http://", "https://")):
        return False
    return bool(_MA_URI_RE.match(content_id))


@dataclass(frozen=True)
class MediaRef:
    """Verweis auf ein Medium samt Quelle (Spotify oder lokal)."""

    source: str
    content_id: str
    content_type: str

    @classmethod
    def spotify(cls, raw: str) -> MediaRef:
        """Spotify-Link oder -URI normalisieren; wirft `InvalidMediaUri`."""
        uri = normalize_spotify_uri(raw)
        return cls(SOURCE_SPOTIFY, uri, uri.split(":")[1])

    @classmethod
    def local(cls, content_id: str, content_type: str) -> MediaRef:
        return cls(SOURCE_LOCAL, content_id, content_type)


@dataclass(frozen=True)
class QueueOptions:
    """Warteschlangen-Optionen von Music Assistant (Standard: beide aus).

    Liegt hier statt in `playback`, weil `playback` die Bibliothek importiert;
    aus `playback` ist der Name ebenfalls importierbar.
    """

    autoplay: bool = False
    crossfade: bool = False


@dataclass(frozen=True)
class Figure:
    """Eine Figur mit zugeordnetem Medium."""

    subentry_id: str
    name: str
    uid: str
    media: MediaRef
    mode: str
    color: tuple[int, int, int] | None = None
    queue_options: QueueOptions = QueueOptions()


class FigureLibrary:
    """Sucht Figuren anhand ihrer (normalisierten) UID."""

    def __init__(self, figures: Iterable[Figure] = ()) -> None:
        self._by_uid: dict[str, Figure] = {}
        self.replace(figures)

    def lookup(self, uid: str) -> Figure | None:
        """Figur zur UID finden, unabhängig von der Schreibweise."""
        key = normalize_uid(uid)
        return self._by_uid.get(key) if key else None

    def replace(self, figures: Iterable[Figure]) -> None:
        """Alle Figuren ersetzen."""
        self._by_uid = {normalize_uid(f.uid): f for f in figures}

    @staticmethod
    def figures_from_entry(entry: ConfigEntry) -> list[Figure]:
        """Alle Figuren-Subentries eines Config Entries lesen."""
        return [
            Figure(
                subentry_id=sub.subentry_id,
                name=sub.data.get("name", sub.title),
                uid=sub.data[CONF_UID],
                media=_media_from_data(sub.data),
                mode=sub.data[CONF_MODE],
                color=parse_rgb(sub.data.get(CONF_COLOR)),
                queue_options=QueueOptions(
                    autoplay=bool(sub.data.get(CONF_AUTOPLAY, False)),
                    crossfade=bool(sub.data.get(CONF_CROSSFADE, False)),
                ),
            )
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_FIGURE
        ]


def _media_from_data(data: Mapping[str, Any]) -> MediaRef:
    """Medium aus Subentry-Daten; ohne `source` (Altbestand) gilt Spotify."""
    if data.get(CONF_SOURCE, SOURCE_SPOTIFY) == SOURCE_LOCAL:
        return MediaRef.local(
            data[CONF_MEDIA_CONTENT_ID], data.get(CONF_MEDIA_CONTENT_TYPE, "")
        )
    return MediaRef.spotify(data[CONF_MEDIA_URI])


def parse_rgb(value: object) -> tuple[int, int, int] | None:
    """Gespeicherte Farbe [r, g, b] als Tupel; fehlt sie oder ist ungültig: None."""
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return (int(value[0]), int(value[1]), int(value[2]))
    return None
