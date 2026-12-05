# Windows installation

TomOS AI Command Centre installs natively on Windows 10/11 using PowerShell. WSL is not required.

## Download and install

Open PowerShell as your normal Windows user (not Administrator) and run:

\`\`\`powershell
$script = Join-Path $env:TEMP 'install-tomos-ai.ps1'
Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install-windows.ps1' -OutFile $script
powershell -NoProfile -ExecutionPolicy Bypass -File $script
\`\`\`

The installer checks for Git, Python 3.11+, Node.js 18+ and npm. If prerequisites are missing and Windows Package Manager (\`winget\`) is available, it attempts to install them. Otherwise, install those tools manually and rerun the installer.

## Options

- \`-NoPiper\` skips the optional Piper TTS package and voice download.
- \`-NoLaunch\` installs and builds TomOS without starting the dashboard.
- \`-SkipPrerequisiteInstall\` reports missing tools rather than attempting installation with winget.

Example:

\`\`\`powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:TEMP\install-tomos-ai.ps1" -NoPiper
\`\`\`

## What the installer does

1. Checks for Git, Python 3.11+, Node.js 18+ and npm.
2. Clones TomOS into \`%LOCALAPPDATA%\\Programs\\TomOS-AI-Command-Centre\`, or fast-forwards an existing clean checkout.
3. Creates a private Python virtual environment and installs the backend dependencies.
4. Attempts to install Piper unless \`-NoPiper\` is selected. If the optional package is unavailable for the current Windows/Python combination, it continues with the core backend.
5. Installs frontend dependencies and creates a production build.
6. Creates \`Start-TomOS.ps1\`, \`Stop-TomOS.ps1\` and a desktop shortcut.
7. Starts the dashboard locally unless \`-NoLaunch\` is selected.

Open [http://127.0.0.1:4173](http://127.0.0.1:4173). The API health endpoint is [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health).

## Starting and stopping

Double-click the **TomOS AI Command Centre** desktop shortcut, or run \`Start-TomOS.ps1\` in the application folder. To stop the background processes, run \`Stop-TomOS.ps1\` from that folder.

The installer does not register a Windows service or configure automatic startup. Start TomOS from its desktop shortcut when you want to use it.

## Paths and logs

- Application: \`%LOCALAPPDATA%\\Programs\\TomOS-AI-Command-Centre\`
- User data and logs: \`%LOCALAPPDATA%\\TomOS-AI-Command-Centre\`
- Backend and frontend logs: \`%LOCALAPPDATA%\\TomOS-AI-Command-Centre\\logs\`

Both services bind to loopback addresses only; they are not exposed to the LAN by default. Keep provider API keys and GitHub tokens out of frontend settings and committed files.

## Updating

Download and run the same installer again. It fast-forwards a clean existing checkout and refuses to overwrite local source changes. Back up local work before updating.

## Troubleshooting

- **Prerequisites not found:** install Git, Python 3.11+ and Node.js 18+ (including npm), then reopen PowerShell.
- **Execution policy warning:** the command uses \`-ExecutionPolicy Bypass\` for that process only; it does not change the machine-wide policy.
- **Dashboard does not start:** inspect the \`.out.log\` and \`.err.log\` files in the data directory. Confirm ports 8000 and 4173 are not already in use.
- **Piper is unavailable:** use Voice Centre to retry a voice download, or rerun the installer with \`-NoPiper\`.
