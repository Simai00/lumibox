#!/usr/bin/env bash
# Gibt die Betreffzeile eines annotierten Tags aus (Hinweis beim Update in Home Assistant,
# z. B. "Sicherheitsupdate (ESPHome 2026.11.3)"). Leichtgewichtiger Tag: keine Ausgabe.
# Aufruf: scripts/tag-summary.sh <tag>
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Aufruf: $0 <tag>" >&2
  exit 2
fi

if [ "$(git cat-file -t "refs/tags/$1")" = "tag" ]; then
  git tag -l --format='%(contents:subject)' "$1"
fi
