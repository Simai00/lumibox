"""Konstanten der Lumibox-Integration."""

DOMAIN = "lumibox"
EVENT_TYPE = "esphome.lumibox"

SUBENTRY_BOX = "box"
SUBENTRY_FIGURE = "figure"

CONF_ESPHOME_DEVICE_ID = "esphome_device_id"
CONF_PLAYER_ENTITY_ID = "player_entity_id"
CONF_MA_USERNAME = "ma_username"
CONF_MAX_VOLUME = "max_volume"
CONF_VOLUME_STEP = "volume_step"
CONF_UID = "uid"
CONF_MEDIA_URI = "media_uri"
CONF_SOURCE = "source"
CONF_MEDIA_CONTENT_ID = "media_content_id"
CONF_MEDIA_CONTENT_TYPE = "media_content_type"
CONF_LOCAL_MEDIA = "local_media"
CONF_MODE = "mode"
CONF_COLOR = "color"
CONF_DEFAULT_COLOR = "default_color"
CONF_AUTOPLAY = "autoplay"
CONF_CROSSFADE = "crossfade"
CONF_DEFAULT_AUTOPLAY = "default_autoplay"
CONF_DEFAULT_CROSSFADE = "default_crossfade"

# Option des Haupteintrags: Figur-Flows ohne Quellen-Menü (nur MA-Bibliothek)
CONF_LIBRARY_ONLY = "library_only"

CONF_SPOTIFY_ROUTE = "spotify_route"
CONF_SONOS_ENTITY_ID = "sonos_entity_id"

# Wiedergabewege für Spotify-Figuren
ROUTE_MUSIC_ASSISTANT = "music_assistant"
ROUTE_SONOS = "sonos"
SPOTIFY_ROUTES = (ROUTE_MUSIC_ASSISTANT, ROUTE_SONOS)

DEFAULT_MAX_VOLUME = 40
DEFAULT_VOLUME_STEP = 3
DEFAULT_BOX_COLOR = (128, 0, 255)  # Lila
MODE_RESTART = "restart"
SOURCE_SPOTIFY = "spotify"
SOURCE_LOCAL = "local"
REMOVAL_DEBOUNCE_S = 1.0
# Nur so lange nach der Pause wird beim gemerkten Titel fortgesetzt.
RESUME_MAX_AGE_S = 1800
# So lange darf der Player während PLAYING nicht `playing` melden, bevor die
# Wiedergabe als beendet gilt (überbrückt Titelwechsel und Puffern).
ENDED_GRACE_S = 15
# Höchstens so lange wartet die Box auf einen Startversuch, danach ein Neuversuch.
START_TIMEOUT_S = 15
# Höchstens so lange darf das Setzen von Auto-Wiedergabe/Überblenden dauern (hält den Box-Lock).
QUEUE_OPTIONS_TIMEOUT_S = 5

LED_OFF = "off"
LED_LOADING = "loading"
LED_PLAYING = "playing"
LED_HOLD = "hold"
LED_PAUSED = "paused"
LED_UNKNOWN = "unknown"
LED_ERROR = "error"
LED_VOLUME = "volume"

# Mindestversion der Box-Firmware (ESPHome `project.version`). Wird erhöht, wenn die
# Integration etwas von der Firmware braucht, das ältere Versionen nicht haben.
MIN_FIRMWARE_VERSION = "0.2.0"
