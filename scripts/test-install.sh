#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALLER="$ROOT/scripts/install.sh"

bash -n "$INSTALLER"
bash "$INSTALLER" --help >/dev/null
bash "$INSTALLER" --check
if bash "$INSTALLER" --not-a-real-option >/dev/null 2>&1; then
  echo "Installer unexpectedly accepted an unknown option." >&2
  exit 1
fi

echo "Linux installer smoke checks passed."
