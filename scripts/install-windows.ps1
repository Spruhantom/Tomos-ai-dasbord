[CmdletBinding()]
param([switch]$NoPiper,[switch]$NoLaunch,[switch]$SkipPrerequisiteInstall)
$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/Spruhantom/Tomos-ai-dasbord.git"
$AppDir = Join-Path $env:LOCALAPPDATA "Programs\TomOS-AI-Command-Centre"
$DataDir = Join-Path $env:LOCALAPPDATA "TomOS-AI-Command-Centre"
$ApiUrl = "http://127.0.0.1:8000"
$WebUrl = "http://127.0.0.1:4173"
function Info([string]$m) { Write-Host "[TomOS] $m" -ForegroundColor Cyan }
function Fail([string]$m) { throw "[TomOS] $m" }
function Refresh-Path {
  $env:Path = @([Environment]::GetEnvironmentVariable("Path","Machine"),[Environment]::GetEnvironmentVariable("Path","User"),$env:Path) -join ";"
}
function Has([string]$n) { return [bool](Get-Command $n -ErrorAction SilentlyContinue) }

$missing = @()
if (-not (Has "git")) { $missing += "Git.Git" }
$pythonOk = $false
if (Has "python") { & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null; $pythonOk = ($LASTEXITCODE -eq 0) }
if (-not $pythonOk -and (Has "py")) { & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null; $pythonOk = ($LASTEXITCODE -eq 0) }
if (-not $pythonOk) { $missing += "Python.Python.3.12" }
$nodeOk = $false
if (Has "node") { try { $nodeOk = ([int]((& node --version).TrimStart("v").Split(".")[0]) -ge 18) } catch {} }
if (-not $nodeOk -or -not (Has "npm")) { $missing += "OpenJS.NodeJS.LTS" }
if ($missing.Count -gt 0) {
  if ($SkipPrerequisiteInstall) { Fail "Missing prerequisites: $($missing -join ', '). Install Git, Python 3.11+ and Node.js 18+ with npm." }
  if (-not (Has "winget")) { Fail "Missing prerequisites: $($missing -join ', '). Install winget or install Git, Python 3.11+ and Node.js 18+ manually." }
  foreach ($id in ($missing | Select-Object -Unique)) {
    Info "Installing $id with winget..."
    & winget install --id $id --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Fail "winget could not install $id. Install it manually and rerun." }
  }
  Refresh-Path
}
foreach ($tool in @("git","node","npm")) { if (-not (Has $tool)) { Fail "$tool is unavailable. Reopen PowerShell after installing prerequisites." } }
$pythonExe = $null
if (Has "python") { & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null; if ($LASTEXITCODE -eq 0) { $pythonExe = (Get-Command python).Source } }
if (-not $pythonExe -and (Has "py")) { & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null; if ($LASTEXITCODE -eq 0) { $pythonExe = "py" } }
if (-not $pythonExe) { Fail "Python 3.11 or newer is required." }
if ([int]((& node --version).TrimStart("v").Split(".")[0]) -lt 18) { Fail "Node.js 18 or newer is required." }

New-Item -ItemType Directory -Force -Path (Split-Path $AppDir),$DataDir | Out-Null
if (Test-Path (Join-Path $AppDir ".git")) {
  if (& git -C $AppDir status --porcelain) { Fail "Existing checkout has local changes: $AppDir. Commit or back up changes before updating." }
  Info "Updating existing clean checkout..."
  & git -C $AppDir fetch --depth=1 origin main
  if ($LASTEXITCODE -ne 0) { Fail "Git fetch failed." }
  & git -C $AppDir merge --ff-only FETCH_HEAD
  if ($LASTEXITCODE -ne 0) { Fail "Could not fast-forward existing checkout." }
} elseif (Test-Path $AppDir) { Fail "$AppDir exists but is not a Git checkout." }
else {
  Info "Cloning TomOS AI Command Centre..."
  & git clone --depth 1 --branch main $RepoUrl $AppDir
  if ($LASTEXITCODE -ne 0) { Fail "Git clone failed." }
}

$venv = Join-Path $AppDir "backend\.venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
$venvPip = Join-Path $venv "Scripts\pip.exe"
$venvPiper = Join-Path $venv "Scripts\piper.exe"
Info "Preparing Python environment..."
if (-not (Test-Path $venvPython)) {
  if ($pythonExe -eq "py") { & py -3 -m venv $venv } else { & $pythonExe -m venv $venv }
  if ($LASTEXITCODE -ne 0) { Fail "Could not create Python virtual environment." }
}
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "Could not upgrade pip." }
if ($NoPiper) { & $venvPip install -e (Join-Path $AppDir "backend") }
else { & $venvPip install -e "$(Join-Path $AppDir 'backend')[piper]" }
if ($LASTEXITCODE -ne 0) {
  if ($NoPiper) { Fail "Backend dependency installation failed." }
  Write-Warning "[TomOS] Piper could not be installed on this Windows/Python combination; installing the core backend."
  & $venvPip install -e (Join-Path $AppDir "backend")
  if ($LASTEXITCODE -ne 0) { Fail "Core backend dependency installation failed." }
}

Info "Installing frontend dependencies and building..."
Push-Location (Join-Path $AppDir "frontend")
try {
  & npm install
  if ($LASTEXITCODE -ne 0) { Fail "npm install failed." }
  $env:VITE_API_BASE_URL = $ApiUrl
  & npm run build
  if ($LASTEXITCODE -ne 0) { Fail "Frontend build failed." }
} finally { Pop-Location }

$start = @'
$ErrorActionPreference = "Stop"
$AppDir = __APP__
$DataDir = __DATA__
$Api = "http://127.0.0.1:8000"
$Web = "http://127.0.0.1:4173"
$Log = Join-Path $DataDir "logs"
New-Item -ItemType Directory -Force -Path $Log | Out-Null
function IsUp([string]$u) { try { Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 2 | Out-Null; return $true } catch { return $false } }
function Launch([string]$name,[string]$exe,[string]$args,[string]$cwd) {
  $pidFile = Join-Path $DataDir "$name.pid"
  if (Test-Path $pidFile) {
    $old = 0
    try { $old = [int](Get-Content $pidFile -Raw) } catch {}
    if ($old -gt 0 -and (Get-Process -Id $old -ErrorAction SilentlyContinue)) { return }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
  }
  $p = Start-Process -FilePath $exe -ArgumentList $args -WorkingDirectory $cwd -WindowStyle Hidden -RedirectStandardOutput (Join-Path $Log "$name.out.log") -RedirectStandardError (Join-Path $Log "$name.err.log") -PassThru
  Set-Content -Path $pidFile -Value $p.Id
}
if (-not (IsUp "$Api/health")) {
  $env:TOMOS_DATA_DIR = $DataDir
  $env:TOMOS_PIPER_BIN = Join-Path $AppDir "backend\.venv\Scripts\piper.exe"
  $env:PYTHONUNBUFFERED = "1"
  Launch "backend" (Join-Path $AppDir "backend\.venv\Scripts\python.exe") "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" (Join-Path $AppDir "backend")
}
if (-not (IsUp "$Web/")) {
  $node = (Get-Command node.exe -ErrorAction Stop).Source
  $vite = Join-Path $AppDir "frontend\node_modules\vite\bin\vite.js"
  $arguments = '"' + $vite + '" preview --host 127.0.0.1 --port 4173 --strictPort'
  Launch "frontend" $node $arguments (Join-Path $AppDir "frontend")
}
$ready = $false
for ($i=0; $i -lt 60; $i++) {
  if ((IsUp "$Api/health") -and (IsUp "$Web/")) { $ready = $true; break }
  Start-Sleep -Seconds 1
}
if (-not $ready) { Write-Error "TomOS did not start. Inspect logs in $Log"; exit 1 }
Start-Process $Web
Write-Host "[TomOS] Dashboard running at $Web"
'@
$start = $start.Replace("__APP__",(ConvertTo-Json $AppDir -Compress)).Replace("__DATA__",(ConvertTo-Json $DataDir -Compress))
Set-Content -Path (Join-Path $AppDir "Start-TomOS.ps1") -Value $start -Encoding UTF8

$stop = @'
$DataDir = __DATA__
foreach ($name in @("backend","frontend")) {
  $file = Join-Path $DataDir "$name.pid"
  if (Test-Path $file) {
    $id = 0
    try { $id = [int](Get-Content $file -Raw) } catch {}
    if ($id -gt 0) { Stop-Process -Id $id -ErrorAction SilentlyContinue }
    Remove-Item $file -Force -ErrorAction SilentlyContinue
  }
}
Write-Host "[TomOS] Stop request sent."
'@
$stop = $stop.Replace("__DATA__",(ConvertTo-Json $DataDir -Compress))
Set-Content -Path (Join-Path $AppDir "Stop-TomOS.ps1") -Value $stop -Encoding UTF8

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop "TomOS AI Command Centre.lnk"))
$shortcut.TargetPath = (Join-Path $PSHOME "powershell.exe")
$shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $AppDir "Start-TomOS.ps1") + '"'
$shortcut.WorkingDirectory = $AppDir
$shortcut.Description = "Start TomOS AI Command Centre"
$shortcut.Save()

if (-not $NoLaunch) {
  Info "Starting TomOS..."
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AppDir "Start-TomOS.ps1")
  if ($LASTEXITCODE -ne 0) { Write-Warning "[TomOS] Startup failed. Inspect logs under $DataDir\logs." }
  elseif (-not $NoPiper -and (Test-Path $venvPiper)) {
    try { Invoke-RestMethod -Method Post -Uri "$ApiUrl/api/voice/piper/catalog/install/en/en_GB/alan/medium/en_GB-alan-medium" -TimeoutSec 15 | Out-Null }
    catch { Write-Warning "[TomOS] Piper voice download did not start; retry from Voice Centre." }
  }
}
Info "Installation complete. Dashboard: $WebUrl"
Info "Application: $AppDir"
Info "User data and logs: $DataDir"
Info "Desktop shortcut created. Run Stop-TomOS.ps1 in the application folder to stop services."
