#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
INSTALLER="$ROOT/scripts/install.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

bash -n "$INSTALLER"
grep -q -- '--enable-sandbox' "$INSTALLER"
grep -q "TOMOS_SECCOMP_REQUIRED=1" "$INSTALLER"
grep -q "elementary|zorin)" "$INSTALLER"
[[ "$(grep -c "elementary|zorin)" "$INSTALLER")" -eq 2 ]]
bash "$INSTALLER" --help | grep -q -- "--enable-sandbox"
bash "$INSTALLER" --help >/dev/null
bash "$INSTALLER" --check
if bash "$INSTALLER" --not-a-real-option >/dev/null 2>&1; then
  echo "Installer unexpectedly accepted an unknown option." >&2
  exit 1
fi

# Exercise the same fast-forward update function used by the real installer.
git init --bare --initial-branch=main "$TMP/origin.git" >/dev/null
git init --initial-branch=main "$TMP/seed" >/dev/null
git -C "$TMP/seed" config user.name "TomOS Installer Test"
git -C "$TMP/seed" config user.email "installer-test@tomos.invalid"
printf 'version one\n' > "$TMP/seed/README.txt"
git -C "$TMP/seed" add README.txt
git -C "$TMP/seed" commit -m "initial version" >/dev/null
git -C "$TMP/seed" remote add origin "$TMP/origin.git"
git -C "$TMP/seed" push -u origin main >/dev/null
git clone "$TMP/origin.git" "$TMP/install" >/dev/null 2>&1

printf 'version two\n' >> "$TMP/seed/README.txt"
git -C "$TMP/seed" add README.txt
git -C "$TMP/seed" commit -m "upgrade version" >/dev/null
git -C "$TMP/seed" push origin main >/dev/null

TOMOS_INSTALL_DIR="$TMP/install" bash "$INSTALLER" --upgrade-only
grep -q "version two" "$TMP/install/README.txt"

# A dirty installation must never be overwritten by an upgrade.
printf 'local user change\n' >> "$TMP/install/README.txt"
if TOMOS_INSTALL_DIR="$TMP/install" bash "$INSTALLER" --upgrade-only >/dev/null 2>&1; then
  echo "Installer unexpectedly accepted a dirty checkout." >&2
  exit 1
fi

echo "Linux installer syntax, Zorin OS package-family detection, prerequisite, CLI, opt-in sandbox configuration and upgrade smoke checks passed."
