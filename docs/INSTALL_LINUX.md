# Linux installation

## One command

Run this in a terminal as your normal desktop user:

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash

The installer supports Ubuntu/Debian-family (including Zorin OS), Fedora/RHEL-family and Arch-family distributions. It requires Python 3.11+, Node.js 18+, npm, Git and a systemd user session. If system prerequisites are missing, it uses the distribution package manager through sudo. The application, Python environment, Node dependencies, services and data remain owned by your user. The sandbox remains disabled by default.

## What it does

1. Installs missing system prerequisites.
2. Clones TomOS into ~/.local/opt/tomos-ai-command-centre, or fast-forwards an existing clean checkout.
3. Creates a private backend virtual environment and installs FastAPI plus Piper TTS.
4. Installs frontend dependencies and creates a production build.
5. Creates and enables user services for the API (127.0.0.1:8000) and web UI (127.0.0.1:4173).
6. Starts the services, checks their health, and asks the backend to download the curated British English Piper voice. The voice files are checked against pinned catalogue digests.
7. Adds a desktop application entry and a launcher at ~/.local/bin/tomos-ai-command-centre.

Open http://127.0.0.1:4173 in a browser. Services start automatically on the next desktop login.

## Options

Opt in to the Linux coding-check sandbox (installs bubblewrap and libseccomp, then enables the backend sandbox service):

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --enable-sandbox

This option is supported on Ubuntu/Debian (including Zorin OS), Fedora/RHEL and Arch-family distributions. It sets `TOMOS_SANDBOX_ENABLED=1`, `TOMOS_SECCOMP_ENABLED=1` and `TOMOS_SECCOMP_REQUIRED=1` in the user backend service. It does not enable cgroup enforcement or bypass the backend namespace probe. If user namespaces are unavailable or the sandbox cannot start, approved checks fail closed; there is no host-execution fallback. Review [Sandbox Security](SECURITY_SANDBOX.md) before enabling it. Use `--check --enable-sandbox` to verify that bubblewrap and libseccomp are installed without making changes.

Install without Piper:

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --no-piper

Install without automatically starting/opening the dashboard:

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --no-launch

Check prerequisites without installing or changing the checkout:

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --check

Update an existing clean checkout and exit after the fast-forward:

    curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --upgrade-only

The upgrade-only mode uses the same fast-forward function as a normal install. It refuses to overwrite a checkout with local modifications. CI exercises a clean upgrade and verifies that a dirty checkout is rejected. `--upgrade-only` only updates source; use a normal installer run with `--enable-sandbox` to provision or change sandbox service configuration.

## Service management

    systemctl --user status tomos-ai-backend tomos-ai-frontend
    systemctl --user stop tomos-ai-backend tomos-ai-frontend
    systemctl --user start tomos-ai-backend tomos-ai-frontend
    journalctl --user -u tomos-ai-backend -n 100

## Paths and network exposure

- Application checkout: ~/.local/opt/tomos-ai-command-centre
- User data and downloaded voices: ~/.local/share/tomos-ai-command-centre
- User services: ~/.config/systemd/user/
- Desktop entry: ~/.local/share/applications/tomos-ai-command-centre.desktop

Both services bind to loopback only. The installer does not expose the dashboard or API to the LAN. Provider credentials and GitHub tokens should remain in the backend environment; do not put secrets into shell command lines or committed files.

A normal install does not install bubblewrap or enable sandbox execution. The optional `--enable-sandbox` path installs bubblewrap and libseccomp and enables the Linux coding-check sandbox; actual namespace availability is verified by the backend at runtime.

The installer does not install a local LLM runtime or download a large GGUF chat model. Configure a provider in the dashboard or install a trusted llama.cpp runtime separately. The Piper voice download is about 60 MB and can be retried from Voice Centre if the network is unavailable during setup.

To update later, run the same one-line command again. The installer only fast-forwards a clean existing checkout and refuses to overwrite local source changes.