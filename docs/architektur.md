# Lumibox – Architektur

Wie die Teile von Lumibox zusammenspielen. Für Bedienung, Installation und Updates siehe [README](../README.md).

## Überblick

```
┌──────────── Box (ESPHome, ESP32) ─────────────────────────────┐
│ PN532    ─► Event esphome.lumibox {action: tag_on/off, uid}   │
│ Encoder  ─► Event esphome.lumibox {action: rotate_cw/ccw}     │
│ Taster   ─► Event esphome.lumibox {action: play_pause/prev/next}
│ LED-Ring ◄─ API-Action set_led(mode, level, r, g, b)          │
│ Update   ◄─ Manifest auf GitHub Pages (update: http_request)  │
└──────────────────────────────┬────────────────────────────────┘
                               │ ESPHome Native API (verschlüsselt)
┌──────────────────────────────▼─────────── Home Assistant ─────┐
│ Integration "lumibox"                                         │
│   Haupteintrag                                                │
│   ├── Subentry "box"    (ESPHome-Gerät, Player, MA-Benutzer)  │
│   └── Subentry "figure" (Name, UID, Spotify-Link/lokal, Farbe)│
│   MediaRouter: wählt pro Box und Figur den Wiedergabeweg      │
└───────────────┬───────────────────────────────┬───────────────┘
                │ music_assistant.play_media    │ media_player.* (Sonos)
        Music Assistant                         │ Sonos direkt (Spotify)
   (Spotify pro Kind, lokale Dateien)           │
                └──────────────┬────────────────┘
                       Sonos / AirPlay-Lautsprecher
```

**Grundprinzip:** Die Box ist „dumm“. Sie meldet Ereignisse und zeigt LED-Zustände an. Logik und Figurendaten liegen in der Integration. Neue Figuren oder geändertes Verhalten brauchen kein Neu-Flashen.

**Figuren sind eine gemeinsame Bibliothek:** Jede Figur spielt auf jeder Box, immer auf dem Lautsprecher der Box, auf der sie liegt. Spotify-Figuren laufen auf dem Weg Music Assistant über den Spotify-Account des Kindes dieser Box, auf dem Weg Sonos direkt über den Standard-Spotify-Account der Sonos-Anlage. Lokale Inhalte brauchen kein Spotify.

## Firmware (`esphome/lumibox.yaml`)

Eine allgemeine Firmware für alle Boxen, ohne Secrets:
- **Gerätename:** `lumibox` plus MAC-Suffix (`name_add_mac_suffix`), dadurch automatisch eindeutig.
- **WLAN:** Ohne gespeichertes WLAN öffnet die Box das Setup-WLAN „Lumibox Setup“ mit Captive Portal.
- **API-Verschlüsselung:** `api: encryption:` ohne Schlüssel. Eine aktuelle HA-Version setzt beim ersten Verbinden selbst einen Schlüssel.
- **Updates:** `update: platform: http_request` fragt alle 6 h `https://simai00.github.io/lumibox/firmware/manifest.json` ab und installiert über `ota: platform: http_request`. Der Schalter "Beta-Firmware" (standardmässig ausgeblendet) stellt die Quelle per `set_source_url` auf `.../firmware/beta/manifest.json` um (Testbox). `ota: platform: esphome` bleibt als Rettungsweg.
- **Version:** `substitutions.version` → `esphome: project: version`. HA zeigt sie als `<version> (ESPHome <x>)` in den Geräteinfos.

### Events an Home Assistant

Ein Event-Typ `esphome.lumibox` mit dem Feld `action`. HA ergänzt `device_id` selbst, darüber ordnet die Integration das Event einer Box zu. Die Firmware darf deshalb kein eigenes Feld `device_id` senden.

| Auslöser | `action` | weitere Daten |
| :--- | :--- | :--- |
| Figur aufgelegt | `tag_on` | `uid` |
| Figur abgenommen | `tag_off` | `uid` |
| Encoder rechts / links | `rotate_cw` / `rotate_ccw` | – |
| Encoder-Taster | `play_pause` | – |
| Taster GPIO21 / GPIO22 | `prev` / `next` | – |

### LED-Steuerung: `set_led`

API-Action `set_led(mode: string, level: int, r: int, g: int, b: int)`. In HA heisst sie `esphome.<gerätename>_set_led` (Bindestriche werden zu Unterstrichen). Effekte und Zeitabläufe stecken in der Firmware.

| `mode` | Darstellung | Dauer |
| :--- | :--- | :--- |
| `off` | aus | dauerhaft |
| `loading` | weisser Lade-Spinner | bis zum nächsten Modus |
| `playing` | Farb-Spinner in der Figurfarbe (`r/g/b`): Ring ~40 %, heller Kopf mit Schweif, eine Runde in ~3 s | dauerhaft |
| `hold` | statisch warmweiss, 10 % (Figur liegt, per Taster pausiert) | dauerhaft |
| `paused` | ausblenden, dann `off` | ~1,5 s |
| `unknown` | 3× rot blinken, dann `off` | ~2 s |
| `error` | rot, dann `off` | ~3 s |
| `volume` | `level` (0–100) als Füllstand, danach zurück zum vorherigen Modus | ~1,5 s |

Die Helligkeit ist mit `color_correct: [70%, 70%, 70%]` hart begrenzt (Strom, Blendung).

### Lokale Status-Anzeige

Die Box zeigt ihre Zustände selbst an, auch ohne Home Assistant. Diese Muster kommen aus der Firmware, nicht aus `set_led`.

| Zustand | Muster | Wann / wie lange |
| :--- | :--- | :--- |
| Startet / verbindet | weiss, langsam atmend | ab Boot bis HA verbunden, höchstens ~60 s |
| Bereit | grün einmal rundherum füllen, danach wieder der letzte Modus von HA | ~1,5 s, sobald HA verbunden ist (nach Boot und nach Wiederverbindung) |
| Setup-WLAN aktiv | blau, langsam atmend | dauerhaft, solange der AP „Lumibox Setup“ offen ist und noch keine WLAN-Daten gespeichert sind |
| Firmware-Update | cyan Füllstand = Fortschritt | dauerhaft während des Updates |
| Kein WLAN | rot, 2× langsam pulsieren | ~4 s |
| WLAN ja, HA nein | orange, 2× langsam pulsieren | ~4 s |
| NFC-Leser defekt | magenta, 2× langsam pulsieren | ~4 s |

- **Fehler zeigen:** Nach dem Start (wenn die Startphase ohne HA-Verbindung endet) und bei jeder Bedienung (Figur, Taster, Encoder), solange die Box nicht mit HA verbunden ist (kein WLAN bzw. WLAN ohne HA). Danach stellt die Box den letzten Modus von HA wieder her (z. B. den Spinner); „aus“ nur, wenn der letzte Modus `off` war. Ein Verbindungsverlust im Betrieb wird nicht von selbst angezeigt (kein dauerhaftes Fehlerleuchten): Die LED bleibt, wie sie war, erst bei der nächsten Bedienung erscheint der Fehler.
- **Setup-WLAN vs. Kein WLAN:** Blau atmend gibt es nur, wenn die Box noch keine WLAN-Daten gespeichert hat. Ist das bekannte WLAN weg (der Fallback-AP ist offen), gilt das als Fehler „Kein WLAN“.
- **NFC-Leser defekt** (magenta) zeigt die Box nach jedem „Bereit“ (nach dem Start und nach jeder Wiederverbindung), nach dem Start-Timeout und bei einer Bedienung, solange HA nicht verbunden ist (nach Rot bzw. Orange). Bei einer Bedienung mit bestehender HA-Verbindung nicht.
- **Fehler-Priorität:** Kein WLAN vor „WLAN ja, HA nein“.
- **Vorrang:** Lokale Anzeigen (Start, Setup, Update, Fehler) haben Vorrang vor `set_led`. Währenddessen werden nur die Dauer-Modi (`off`, `loading`, `playing`, `hold`) gemerkt und danach wiederhergestellt; kurze Anzeigen (`volume`, `unknown`, `error`, `paused`) werden verworfen (`paused`, `unknown` und `error` setzen den Dauer-Modus auf `off`).

## Integration (`custom_components/lumibox`)

### Datenmodell

**Haupteintrag:** Optionen `library_only` (bool, Standard aus); ist sie an, überspringen die Figur-Flows das Quellen-Menü (Anlegen → `local`, Bearbeiten → bisherige Quelle).

**Subentry `box`:** `name`, `esphome_device_id`, `player_entity_id` (Music-Assistant-Player), `ma_username` (MA-Benutzer des Kindes; dessen Anbieterfilter erlaubt nur den Spotify-Account dieses Kindes), `max_volume` (Default 40 %), `volume_step` (Default 3 %), `default_color` (Default Lila `[128, 0, 255]`), `spotify_route` (`music_assistant` oder `sonos`, Default `music_assistant`), optional `sonos_entity_id` (Sonos-Lautsprecher, Pflicht bei Route `sonos`; derselbe physische Lautsprecher wie `player_entity_id`), `default_autoplay` und `default_crossfade` (Standard der Box für Auto-Wiedergabe bzw. Überblenden, Default aus, fehlende Felder gelten als aus).

**Subentry `figure`:** `name`, `uid` (normalisiert: Grossbuchstaben ohne Trennzeichen), `source` (`spotify` oder `local`, fehlt bei älteren Figuren und gilt dann als `spotify`), optional `color`. Bei `spotify`: `media_uri` (normalisiert als `spotify:{typ}:{id}`). Bei `local`: `media_content_id` und `media_content_type` aus dem Medienbrowser (Music-Assistant-URI wie `library://album/12` oder `media-source://…`). Beim Bearbeiten ersetzt die neue Quelle die Medienfelder vollständig. Optional `autoplay` und `crossfade` (Auto-Wiedergabe bzw. Überblenden während dieser Figur, Default aus, fehlende Felder gelten als aus).

### Module

| Modul | Aufgabe |
| :--- | :--- |
| `__init__.py` | Setup/Unload, hört auf `esphome.lumibox` und verteilt per `device_id` an den `BoxController` |
| `config_flow.py` | Haupteintrag sowie Box- und Figur-Subentries (mit Bearbeiten) |
| `library.py` | Figurenbibliothek, Normalisierung von UID und Spotify-Link |
| `box.py` | `BoxController` pro Box: Zustandsautomat (siehe unten) |
| `playback/` | Wiedergabewege hinter dem Protokoll `PlaybackBackend`: `music_assistant.py`, `sonos.py` (Sonos direkt), gemeinsame Basis `ha_media_player.py`, und `router.py` (`MediaRouter`) |
| `led.py` | Ruft `esphome.<gerät>_set_led` auf |
| `sensor.py` | Pro Box: aktuelle Figur, letzter unbekannter Tag |
| `binary_sensor.py` | Pro Box: Sensor „Verbunden“ (Klasse Konnektivität) |
| `connection.py` | `BoxConnection`: leitet aus den ESPHome-Entitäten der Box ab, ob das Gerät verbunden ist (die Dashboard-Update-Entität zählt nicht, Hilfsfunktion `is_device_entity`) |
| `firmware.py` | Prüft die Firmware-Version jeder Box gegen `MIN_FIRMWARE_VERSION` und erstellt bzw. entfernt den Reparatur-Hinweis |
| `repairs.py` | Knopf „Jetzt aktualisieren“: startet `update.install` auf der Update-Entität der Box |

### Wiedergabewege

Der `BoxController` kennt nur den `MediaRouter`. Dieser wählt beim Auflegen pro Box (Route `spotify_route`) und Figur (`source`) den Weg:

- **Spotify, Route `music_assistant`:** Music Assistant mit dem MA-Benutzer der Box.
- **Spotify, Route `sonos`:** Sonos direkt über `sonos_entity_id`. Sonos nutzt den Standard-Spotify-Account des Sonos-Systems, daher passt dieser Weg nur zu einer Kinder-Box pro Sonos-System.
- **Music-Assistant-Bibliothek** (Quelle `local`, z. B. Anbieter „Dateisystem“ oder Apple Music): immer Music Assistant mit dem MA-Benutzer der Box.

Der gewählte Weg bleibt der aktive Weg: Pause, Weiter, Zurück und Lautstärke gehen an ihn. Die Lautstärkebegrenzung wird auf dem gewählten Weg angewendet. Der Fortsetzen-Merker ist ein undurchsichtiges Token `<Weg>|<Token>`. Er wird nur an den Weg zurückgegeben, der ihn erzeugt hat, und ist titelgenau (Titelposition, nicht Sekunde).

`set_queue_options(options, media=None)` setzt Auto-Wiedergabe und Überblenden: Der `MediaRouter` wählt den Weg wie `play` (mit `media`) bzw. alle Wege (ohne `media`, also beim Zurücksetzen auf den Box-Standard; ein scheiternder Weg verhindert den Aufruf bei den anderen, danach wird der erste Fehler geworfen). Music Assistant schaltet die Schalter-Entitäten `…_queue_autoplay` und `…_queue_crossfade` des Players (gefunden über die Entity-Registry; fehlen sie, z. B. vor Music Assistant 2.11, passiert nichts). Sonos direkt tut nichts. Schlägt ein Schalter fehl, wird der andere trotzdem gesetzt und danach `PlayerError` geworfen.

### Sensor „Verbunden“

Pro Box gibt es einen Binary-Sensor „Verbunden“. Er ist an, solange das ESPHome-Gerät der Box erreichbar ist. Ist die Box nicht verbunden, sind ihre Lumibox-Sensoren „nicht verfügbar“. Ohne aufgelegte Figur zeigt „Aktuelle Figur“ den Zustand `none` (angezeigt als „Keine“).

### Verhalten pro Box

- **Figur auflegen:**
  - Bekannte Figur: LED `loading`, Lautstärke auf höchstens `max_volume`, Wiedergabe über den gewählten Weg (Music Assistant mit `username` der Box oder Sonos direkt), danach LED `playing` in der Figurfarbe. Vor dem Start setzt die Box über `set_queue_options` die Optionen der Figur (einmal pro Start, nicht pro Neuversuch).
  - Unbekannte Figur: Sensor „letzter unbekannter Tag“, Benachrichtigung mit UID, LED `unknown`.
- **Figur abnehmen:** 1 s Entprellung, dann Pause. Die Box merkt sich den laufenden Titel und den Zeitpunkt.
- **Dieselbe Figur innerhalb von 30 Minuten wieder auflegen:** weiter ab dem gemerkten Titel (`start_item`). Scheitert das, einmal von vorn.
- **Auto-Wiedergabe und Überblenden:** Beim Start gelten die Optionen der Figur, bei `ENDED`, bei der Abnahme (auch wenn die Pause scheitert), beim Wechsel auf ein unbekanntes Tag und nach einem gescheiterten Start wieder die der Box (`default_autoplay`, `default_crossfade`). Bei eingeschalteter Auto-Wiedergabe kommt kein `ENDED`, deshalb wird der Standard auch bei der Abnahme gesetzt. Beim erneuten Auflegen und wenn der Player nach `ENDED` wieder spielt gelten wieder die Figurwerte. Jeder Aufruf hat höchstens 5 s (`QUEUE_OPTIONS_TIMEOUT_S`). Ein Fehler beim Setzen wird nur protokolliert und ändert weder Zustand noch LED.
- **Zeitlimit und Neuversuch beim Start:** Jeder Startversuch hat höchstens 15 s (`START_TIMEOUT_S`); Music Assistant selbst wartet pro Titel 30 s auf Audio. Scheitert der erste Versuch (Fehler oder Zeitlimit), startet die Figur einmal neu, immer von vorn. Die LED bleibt dabei auf `loading`; erst wenn auch der zweite Versuch scheitert, zeigt sie `error`. Gilt für alle Wiedergabewege und für das Fortsetzen per Taster. `media_player.media_play` wird bewusst nicht verwendet, weil es mit Music Assistant nach einer Pause nicht zuverlässig weiterspielt.
- **Ende der Wiedergabe (Zustand `ENDED`):** In `PLAYING` und `ENDED` beobachtet die Box die Entität des aktiven Wegs.
  - Meldet die Entität länger als 15 s (`ENDED_GRACE_S`) nicht `playing` (Album zu Ende, Abbruch), gilt die Wiedergabe als beendet. Die Frist läuft ab dem Anmelden, falls die Entität dann nicht `playing` meldet, sonst ab dem nächsten Zustandswechsel. Sie überbrückt Titelwechsel, Puffern und einen langsamen Start.
  - Bei Ende: LED `paused`, der gemerkte Titel wird verworfen, die Figur bleibt aktuelle Figur.
  - In `ENDED` tun Play/Pause, Weiter und Zurück nichts, die Lautstärke geht weiter.
  - Meldet die Entität in `ENDED` wieder `playing` (Fortsetzen per App, Music Assistant nach einem Abbruch), kehrt die Box nach `PLAYING` zurück: LED `playing` in der Figurfarbe, Taster wieder aktiv.
  - Neu starten nur durch Abheben und wieder Auflegen. Abheben schickt keine Pause, LED `off`, Zustand `IDLE`; beim Auflegen startet die Figur von vorn. Spielt der Player beim Abheben laut Snapshot doch, wird er wie bei einer normalen Abnahme angehalten (bei einem Fehler LED `off`, `IDLE`).
  - Bei Pause per Taster (`PAUSED_BY_BOX`) wird nicht beobachtet.
- **Encoder:** Lautstärke in Schritten von `volume_step`, nie über `max_volume`. Die LED zeigt den Pegel relativ zum Maximum.
- **Taster:** Play/Pause (LED `hold`), vorheriger/nächster Titel. Ohne Figur werden Taster und Encoder ignoriert.
- **Fehler** (Player nicht verfügbar, Service-Fehler): LED `error`, Warnung im Log.

## Versionen und Updates

- **Eine Versionsnummer** für Integration (`manifest.json`) und Firmware (`substitutions.version`). Format `X.Y.Z` oder `X.Y.Z-beta.N`. Setzen mit `scripts/bump-version.sh`, prüfen mit `scripts/check-version.sh [vX.Y.Z]`.
- **ESPHome-Version** nur in `esphome/requirements.txt`; Dependabot hebt sie per PR an, die CI kompiliert die Firmware.
- **Release:** Ein Tag `vX.Y.Z` oder `vX.Y.Z-beta.N` (Pre-Release) startet `.github/workflows/release.yml`:
  1. Tests laufen lassen und Versionen prüfen; bei einem Fehler Abbruch, bevor etwas veröffentlicht wird.
  2. Firmware bauen.
  3. GitHub-Release mit den `.bin`-Dateien erstellen (davon installiert der Marketplace die Integration).
  4. Erst danach die Manifeste und OTA-Dateien auf GitHub Pages veröffentlichen (`scripts/make-pages-site.sh`). `firmware/manifest.json` enthält nur stabile Releases, `firmware/beta/manifest.json` immer das neueste Release. Ein Beta-Release holt dafür die aktuelle stabile Firmware aus deren GitHub-Release. Die Betreffzeile eines annotierten Tags wird zum Hinweis beim Update (`scripts/tag-summary.sh`).
- **Kompatibilität:**
  - Die Integration bleibt mit jeder Firmware derselben Major-Version kompatibel.
  - `MIN_FIRMWARE_VERSION` wird nur angehoben, wenn es nötig ist.
  - Ist eine Box zu alt, erscheint ein Reparatur-Hinweis. Er verschwindet, sobald HA die neue Version in den Geräteinfos sieht.
- **Welche Update-Entität:** Der Reparatur-Knopf nimmt nur die eigene Update-Entität der Box, erkennbar an einer unique_id mit `-` oder `/`. Die Entität des ESPHome-Dashboards (unique_id = reine MAC) wird übersprungen.
