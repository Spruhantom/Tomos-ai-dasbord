#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${TOMOS_INSTALL_DIR:-$HOME/.local/opt/tomos-ai-command-centre}"
DATA_DIR="${TOMOS_DATA_DIR:-$HOME/.local/share/tomos-ai-command-centre}"
API="http://127.0.0.1:8000"
WEB="http://127.0.0.1:4173"
WITH_PIPER=1
OPEN_APP=1
CHECK_ONLY=0
UPGRADE_ONLY=0
ENABLE_SANDBOX=0
SANDBOX_ENV=""

log(){ printf '[TomOS] %s\n' "$*"; }
warn(){ printf '[TomOS] WARNING: %s\n' "$*" >&2; }
fail(){ printf '[TomOS] ERROR: %s\n' "$*" >&2; exit 1; }


fast_forward_checkout(){
  [[ -d "$APP_DIR/.git" ]] || fail "No existing Git checkout found at $APP_DIR"
  [[ -z "$(git -C "$APP_DIR" status --porcelain)" ]] || fail "Existing checkout has local changes: $APP_DIR"
  git -C "$APP_DIR" fetch origin main
  git -C "$APP_DIR" merge --ff-only FETCH_HEAD
}

for arg in "$@"; do
  case "$arg" in
    --no-piper) WITH_PIPER=0 ;;
    --no-launch) OPEN_APP=0 ;;
    --check) CHECK_ONLY=1 ;;
    --upgrade-only) UPGRADE_ONLY=1 ;;
    --enable-sandbox) ENABLE_SANDBOX=1 ;;
    -h|--help) echo "Usage: install.sh [--no-piper] [--no-launch] [--check] [--upgrade-only] [--enable-sandbox]"; exit 0 ;;
    *) fail "Unknown option: $arg" ;;
  esac
done

[[ "$(uname -s)" == Linux ]] || fail "Linux is required."
[[ "$EUID" -ne 0 ]] || fail "Run as your normal desktop user, not root."
command -v curl >/dev/null 2>&1 || fail "curl is required."
[[ -r /etc/os-release ]] || fail "Cannot identify Linux distribution."
. /etc/os-release

if [[ "$UPGRADE_ONLY" -eq 1 ]]; then
  [[ "$CHECK_ONLY" -eq 0 ]] || fail "Use either --check or --upgrade-only, not both."
  command -v git >/dev/null 2>&1 || fail "git is required to test an upgrade."
  [[ "$ENABLE_SANDBOX" -eq 0 ]] || fail "--enable-sandbox requires a normal install run; rerun without --upgrade-only."
  fast_forward_checkout
  log "Fast-forward upgrade completed."
  exit 0
fi

if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 || ! python3 -m venv --help >/dev/null 2>&1 || ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)' || ! command -v npm >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1 || [[ "$(node --version 2>/dev/null | sed 's/^v//' | cut -d. -f1)" -lt 18 ]]; then
  [[ "$CHECK_ONLY" -eq 0 ]] || fail "Prerequisites are missing. Install git, Python 3.11+, venv, Node.js 18+ and npm."
  command -v sudo >/dev/null 2>&1 || fail "Install git, Python 3.11+, venv, Node.js and npm first (sudo required for system packages)."
  case "$ID" in
    ubuntu|debian|linuxmint|pop|neon|elementary|zorin)
      sudo apt-get update
      sudo apt-get install -y git python3 python3-venv python3-dev build-essential curl ca-certificates nodejs npm espeak-ng
      ;;
    fedora|rhel|centos|rocky|almalinux)
      sudo dnf install -y git python3 python3-devel gcc gcc-c++ make curl ca-certificates nodejs npm espeak-ng
      ;;
    arch|manjaro|endeavouros|garuda)
      sudo pacman -S --needed --noconfirm git python python-pip base-devel curl ca-certificates nodejs npm espeak-ng
      ;;
    *) fail "Unsupported distro: $ID. Supported: Ubuntu/Debian (including Zorin OS), Fedora/RHEL and Arch." ;;
  esac
fi

command -v git >/dev/null 2>&1 || fail "git is missing."
command -v python3 >/dev/null 2>&1 || fail "python3 is missing."
command -v npm >/dev/null 2>&1 || fail "npm is missing."
command -v node >/dev/null 2>&1 || fail "node is missing."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)' || fail "Python 3.11 or newer is required."
NODE_MAJOR="$(node --version | sed 's/^v//' | cut -d. -f1)"
[[ "$NODE_MAJOR" -ge 18 ]] || fail "Node.js 18 or newer is required."

seccomp_available(){
  if command -v ldconfig >/dev/null 2>&1; then
    ldconfig -p 2>/dev/null | grep -q 'libseccomp\.so'
  else
    [[ -e /usr/lib/libseccomp.so.2 || -e /usr/lib64/libseccomp.so.2 || -e /lib/x86_64-linux-gnu/libseccomp.so.2 ]]
  fi
}
sandbox_runtime_ready(){
  command -v bwrap >/dev/null 2>&1 && seccomp_available
}

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  log "Linux prerequisite check passed: $ID · Python $(python3 --version 2>&1) · Node.js $(node --version) · npm $(npm --version)"
  if [[ "$ENABLE_SANDBOX" -eq 1 ]]; then
    sandbox_runtime_ready || fail "Sandbox preflight failed: install bubblewrap and libseccomp, or rerun a normal install with --enable-sandbox."
    log "Sandbox prerequisites found (bubblewrap + libseccomp). Namespace availability is checked by the backend."
  fi
  exit 0
fi

if [[ "$ENABLE_SANDBOX" -eq 1 ]] && ! sandbox_runtime_ready; then
  command -v sudo >/dev/null 2>&1 || fail "sudo is required to install bubblewrap and libseccomp."
  log "Installing optional Linux sandbox prerequisites."
  case "$ID" in
    ubuntu|debian|linuxmint|pop|neon|elementary|zorin)
      sudo apt-get update
      sudo apt-get install -y bubblewrap libseccomp2
      ;;
    fedora|rhel|centos|rocky|almalinux)
      sudo dnf install -y bubblewrap libseccomp
      ;;
    arch|manjaro|endeavouros|garuda)
      sudo pacman -S --needed --noconfirm bubblewrap libseccomp
      ;;
    *) fail "Unsupported distro for sandbox prerequisites: $ID. Supported: Ubuntu/Debian (including Zorin OS), Fedora/RHEL and Arch." ;;
  esac
fi
if [[ "$ENABLE_SANDBOX" -eq 1 ]]; then
  sandbox_runtime_ready || fail "bubblewrap or libseccomp is still unavailable; sandbox setup cannot continue."
  SANDBOX_ENV="Environment=TOMOS_SANDBOX_ENABLED=1
Environment=TOMOS_SECCOMP_ENABLED=1
Environment=TOMOS_SECCOMP_REQUIRED=1"
  log "Sandbox enabled for the TomOS backend (bubblewrap + required libseccomp)."
  log "The backend still probes user-namespace support; checks fail closed if the host cannot provide it."
fi

mkdir -p "$HOME/.local/opt" "$DATA_DIR"
if [[ -d "$APP_DIR/.git" ]]; then
  [[ -z "$(git -C "$APP_DIR" status --porcelain)" ]] || fail "Existing checkout has local changes: $APP_DIR"
  log "Updating existing checkout."
  fast_forward_checkout
elif [[ -e "$APP_DIR" ]]; then
  fail "$APP_DIR exists but is not a Git checkout."
else
  log "Downloading TomOS AI Command Centre."
  git clone --depth 1 --branch main https://github.com/Spruhantom/Tomos-ai-dasbord.git "$APP_DIR"
fi

log "Preparing Python environment."
python3 -m venv "$APP_DIR/backend/.venv"
"$APP_DIR/backend/.venv/bin/python" -m pip install --upgrade pip
if [[ "$WITH_PIPER" -eq 1 ]]; then
  log "Installing backend and Piper offline speech runtime."
  "$APP_DIR/backend/.venv/bin/pip" install -e "$APP_DIR/backend[piper]"
else
  "$APP_DIR/backend/.venv/bin/pip" install -e "$APP_DIR/backend"
fi

log "Building frontend."
export VITE_API_BASE_URL="$API"
(
  cd "$APP_DIR/frontend"
  npm install
  npm run build
)

mkdir -p "$HOME/.config/systemd/user" "$HOME/.local/bin" "$HOME/.local/share/applications"
cat > "$HOME/.config/systemd/user/tomos-ai-backend.service" <<UNIT
[Unit]
Description=TomOS AI Command Centre backend
After=network.target
[Service]
Type=simple
WorkingDirectory=$APP_DIR/backend
Environment=TOMOS_DATA_DIR=$DATA_DIR
$SANDBOX_ENV
Environment=TOMOS_PIPER_BIN=$APP_DIR/backend/.venv/bin/piper
Environment=PATH=$APP_DIR/backend/.venv/bin:/usr/local/bin:/usr/bin:/bin
Environment=PYTHONUNBUFFERED=1
ExecStart=$APP_DIR/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=3
[Install]
WantedBy=default.target
UNIT

cat > "$HOME/.config/systemd/user/tomos-ai-frontend.service" <<UNIT
[Unit]
Description=TomOS AI Command Centre frontend
After=network.target tomos-ai-backend.service
[Service]
Type=simple
WorkingDirectory=$APP_DIR/frontend
ExecStart=/usr/bin/env npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
Restart=on-failure
RestartSec=3
[Install]
WantedBy=default.target
UNIT

cat > "$HOME/.local/bin/tomos-ai-command-centre" <<'LAUNCH'
#!/usr/bin/env bash
set -e
systemctl --user start tomos-ai-backend.service tomos-ai-frontend.service
for n in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:4173/ >/dev/null 2>&1; then
    command -v xdg-open >/dev/null 2>&1 && xdg-open http://127.0.0.1:4173/ >/dev/null 2>&1 || true
    exit 0
  fi
  sleep 1
done
echo "TomOS did not respond at http://127.0.0.1:4173/" >&2
exit 1
LAUNCH
chmod +x "$HOME/.local/bin/tomos-ai-command-centre"

cat > "$HOME/.local/share/applications/tomos-ai-command-centre.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TomOS AI Command Centre
Comment=Local-first AI dashboard
Exec=$HOME/.local/bin/tomos-ai-command-centre
Icon=applications-science
Terminal=false
Categories=Development;Utility;
DESKTOP

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user daemon-reload >/dev/null 2>&1; then
  warn "No systemd user session detected. App files are installed; start backend and frontend manually."
  if [[ "$ENABLE_SANDBOX" -eq 1 ]]; then
    warn "Backend: cd $APP_DIR/backend && TOMOS_DATA_DIR=$DATA_DIR TOMOS_SANDBOX_ENABLED=1 TOMOS_SECCOMP_ENABLED=1 TOMOS_SECCOMP_REQUIRED=1 .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000"
  else
    warn "Backend: cd $APP_DIR/backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000"
  fi
  warn "Frontend: cd $APP_DIR/frontend && npm run preview -- --host 127.0.0.1 --port 4173"
  exit 0
fi

systemctl --user enable tomos-ai-backend.service tomos-ai-frontend.service
if [[ "$OPEN_APP" -eq 1 ]]; then
  log "Starting local services."
  systemctl --user start tomos-ai-backend.service tomos-ai-frontend.service
  for n in $(seq 1 60); do
    curl -fsS "$API/health" >/dev/null 2>&1 && curl -fsS "$WEB/" >/dev/null 2>&1 && break
    sleep 1
  done
  curl -fsS "$API/health" >/dev/null 2>&1 || fail "Backend failed. Check: journalctl --user -u tomos-ai-backend.service -n 100"
  curl -fsS "$WEB/" >/dev/null 2>&1 || fail "Frontend failed. Check: journalctl --user -u tomos-ai-frontend.service -n 100"

  if [[ "$WITH_PIPER" -eq 1 ]]; then
    VOICE="en/en_GB/alan/medium/en_GB-alan-medium"
    log "Starting verified British English Piper voice download (~60 MB)."
    curl -fsS -X POST "$API/api/voice/piper/catalog/install/$VOICE" >/dev/null || warn "Could not start Piper voice download; use Voice Centre to retry."
    READY=0
    for n in $(seq 1 240); do
      JSON="$(curl -fsS "$API/api/voice/piper/catalog" 2>/dev/null || true)"
      STATE="$(printf '%s' "$JSON" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("downloads",{}).get(sys.argv[1],{}).get("status",""))' "$VOICE" 2>/dev/null || true)"
      case "$STATE" in
        complete) READY=1; break ;;
        failed) warn "Piper voice download failed; retry it from Voice Centre."; break ;;
      esac
      sleep 2
    done
    [[ "$READY" -eq 1 ]] || warn "Piper voice is not ready yet. The dashboard is installed and can retry later."
  fi

  command -v xdg-open >/dev/null 2>&1 && xdg-open "$WEB/" >/dev/null 2>&1 || true
fi

log "Installation complete."
log "Dashboard: $WEB/"
log "Backend health: $API/health"
log "Launcher: $HOME/.local/bin/tomos-ai-command-centre"
log "Data directory: $DATA_DIR"
log "Stop: systemctl --user stop tomos-ai-backend.service tomos-ai-frontend.service"
