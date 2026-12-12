#!/usr/bin/env bash
# Baut die GitHub-Pages-Seite mit stabilem und Beta-Manifest für die Firmware-Updates der Boxen.
#
# Aufruf:
#   stabil: make-pages-site.sh <site> <version> <ota.bin> <release_url> <summary>
#   Beta:   make-pages-site.sh <site> <version> <ota.bin> <release_url> <summary> \
#             <stabile_version> <stabile_ota.bin> <stabile_release_url> <stabile_summary>
#
# firmware/manifest.json      – nur stabile Releases (alle Boxen)
# firmware/beta/manifest.json – immer das neueste Release, Beta oder stabil (Testbox)
# Eine leere summary bedeutet: kein Hinweis im Manifest.
# Pages ersetzt bei jedem Deployment die ganze Seite, deshalb braucht ein Beta-Release
# die aktuelle stabile Firmware mit. Bei einem Fehler wird <site> nicht angelegt.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

fail() {
  echo "$1" >&2
  exit 1
}

if [ $# -ne 5 ] && [ $# -ne 9 ]; then
  fail "Aufruf: $0 <site> <version> <ota.bin> <release_url> <summary> [<stabile_version> <stabile_ota.bin> <stabile_release_url> <stabile_summary>]"
fi

site="$1" version="$2" ota="$3" release_url="$4" summary="$5"

if [[ "$version" == *-beta.* ]]; then
  [ $# -eq 9 ] || fail "Beta-Release $version braucht die aktuelle stabile Firmware, sonst verlieren alle Boxen ihr Update-Manifest."
  stable_version="$6" stable_ota="$7" stable_release_url="$8" stable_summary="$9"
else
  [ $# -eq 5 ] || fail "Stabiles Release $version: keine Angaben zu einer weiteren stabilen Firmware erwartet."
  stable_version="$version" stable_ota="$ota" stable_release_url="$release_url" stable_summary="$summary"
fi

[ -f "$ota" ] || fail "OTA-Datei nicht gefunden: $ota"
[ -f "$stable_ota" ] || fail "Stabile OTA-Datei nicht gefunden: $stable_ota"
[ -e "$site" ] && fail "Zielordner existiert bereits: $site"

manifest() {
  # manifest <ota.bin> <version> <ordner> <release_url> <summary>
  local args=("$1" "$2" "$3" --release-url "$4")
  [ -n "$5" ] && args+=(--summary "$5")
  python3 "$SCRIPT_DIR/make-ota-manifest.py" "${args[@]}"
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
chmod 755 "$tmp"  # mktemp legt 700 an; die Seite wird als Pages-Artefakt hochgeladen.

cp "$ROOT/web/index.html" "$tmp/index.html"
manifest "$stable_ota" "$stable_version" "$tmp/firmware" "$stable_release_url" "$stable_summary"
manifest "$ota" "$version" "$tmp/firmware/beta" "$release_url" "$summary"

mkdir -p "$(dirname "$site")"
mv "$tmp" "$site"
trap - EXIT
