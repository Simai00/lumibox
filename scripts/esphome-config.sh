#!/usr/bin/env bash
# Validiert eine ESPHome-Konfiguration im Container: scripts/esphome-config.sh <datei im esphome/-Ordner>
# Beispiel: bash scripts/esphome-config.sh lumibox.yaml
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Aufruf: $0 <datei.yaml>" >&2
  exit 2
fi

cd "$(dirname "$0")/../esphome"

# Image-Version aus requirements.txt (eine Stelle für die ESPHome-Version); per ESPHOME_IMAGE überschreibbar.
ESPHOME_VERSION="$(sed -n 's/^esphome==//p' requirements.txt | tr -d '[:space:]')"
if [ -z "$ESPHOME_VERSION" ]; then
  echo "ESPHome-Version in esphome/requirements.txt nicht gefunden." >&2
  exit 1
fi
ESPHOME_IMAGE="${ESPHOME_IMAGE:-ghcr.io/esphome/esphome:$ESPHOME_VERSION}"

# Git Bash: keine Pfadumschreibung, Windows-Pfad für den Mount verwenden.
export MSYS_NO_PATHCONV=1
ESPHOME_DIR="$(pwd -W 2>/dev/null || pwd)"

exec docker run --rm -v "$ESPHOME_DIR:/config" "$ESPHOME_IMAGE" config "/config/$1"
