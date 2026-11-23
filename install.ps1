#Requires -Version 5.1
<#
.SYNOPSIS
  T3 Code Quota UI — Windows installer.
  Based on Leobai03/t3code-quota-ui v1.4.3 (HEAD 2eaab54, 2026-11-23),
  whose install.sh is macOS-only. This port patches the Windows
  install of T3 Code in place: resources\app.asar.

  What it installs:
    - Compact 2-column Limits grid + multi-account side-by-side columns
    - CNY/USD + zh/EN live toggles in Usage
    - Topbar quota pills, model-picker quota badges, burn-rate forecast
    - Stardust V18 starship effort slider + Composer V9 styling
    - Preview-pin annotations, custom API endpoint visibility
    - Antigravity dual-account OAuth isolation (Windows Credential
      Manager "gemini:antigravity" + per-profile oauth files)
    - Disk-cache scan/clean routes + toolbar button (Windows
      %LOCALAPPDATA% / %APPDATA% paths)
  What it does NOT install:
    - --build-full (full rebuild from the nanami fork; macOS-only)

.DESCRIPTION
  Run from this project folder, or with -App pointing at your T3 Code
  install dir. No admin rights needed for a per-user install
  (%LOCALAPPDATA%\Programs\T3 Code).

.PARAMETER Lang
  Default UI language: zh (default) or en.
.PARAMETER App
  T3 Code install dir, e.g. "C:\Users\you\AppData\Local\Programs\T3 Code".
  If omitted, the usual install locations are searched.
.PARAMETER Relaunch
  Relaunch T3 Code after patching.
.PARAMETER DryRun
  Show what would be patched without writing anything.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -Lang en -Relaunch
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -App "C:\Program Files\T3 Code"
#>
param(
    [ValidateSet("zh", "en")]
    [string]$Lang = "zh",
    [string]$App = "",
    [switch]$Relaunch,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$BackupRoot = Join-Path $env:USERPROFILE ".t3\quota-ui-backups"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Patcher = Join-Path $ScriptDir "scripts\patch-asar.mjs"

function Test-AsarPatched {
    param([string]$Path)
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $needle = [System.Text.Encoding]::ASCII.GetBytes("T3_QUOTA_UI_START")
    for ($i = 0; $i -le $bytes.Length - $needle.Length; $i++) {
        $hit = $true
        for ($j = 0; $j -lt $needle.Length; $j++) {
            if ($bytes[$i + $j] -ne $needle[$j]) { $hit = $false; break }
        }
        if ($hit) { return $true }
    }
    return $false
}

# --- 1. Find T3 Code -------------------------------------------------------
if ([string]::IsNullOrWhiteSpace($App)) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\T3 Code"),
        (Join-Path $env:LOCALAPPDATA "Programs\T3 Code (Beta)"),
        (Join-Path $env:LOCALAPPDATA "Programs\t3 (Beta)"),
        (Join-Path $env:ProgramFiles "T3 Code"),
        (Join-Path $env:ProgramFiles "T3 Code (Beta)"),
        (Join-Path $env:USERPROFILE "scoop\apps\t3code\current")
    )
    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c "resources\app.asar")) { $App = $c; break }
    }
}
if ([string]::IsNullOrWhiteSpace($App) -or -not (Test-Path $App)) {
    Write-Error "No T3 Code installation found. Install it first (winget install T3Tools.T3Code), then re-run with -App ""<install dir>""."
    exit 1
}
$AsarPath = Join-Path $App "resources\app.asar"
if (-not (Test-Path $AsarPath)) {
    Write-Error "Invalid T3 Code install at ${App}: resources\app.asar not found."
    exit 1
}
if (-not (Test-Path $Patcher)) {
    Write-Error "Patcher not found at ${Patcher}. Run install.ps1 from the leobai-quota-ui-windows project folder."
    exit 1
}

$AppName = Split-Path -Leaf $App
$SafeId = ($AppName -replace '[^A-Za-z0-9_.-]', '_')
$Exe = Get-ChildItem -Path $App -Filter "T3 Code.exe" -ErrorAction SilentlyContinue |
    Select-Object -First 1
if (-not $Exe) { $Exe = Get-ChildItem -Path $App -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 }
$AppVersion = "unknown"
if ($Exe) { $AppVersion = $Exe.VersionInfo.FileVersion }
$BackupDir = Join-Path $BackupRoot $SafeId
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

Write-Host "==> T3 Code found: $App (version $AppVersion)"
Write-Host "==> Backup dir:   $BackupDir"

# --- 2. Stop T3 so app.asar is not locked ----------------------------------
$procs = Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Path -and ($_.Path -like "$App\*")
}
if ($procs) {
    Write-Host "==> Closing running T3 Code so app.asar can be replaced..."
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

# --- 3. Backup / restore clean base ---------------------------------------
$savedVersion = ""
if (Test-Path (Join-Path $BackupDir "version.txt")) {
    $savedVersion = (Get-Content (Join-Path $BackupDir "version.txt") -TotalCount 1).Trim()
}
if ((-not (Test-Path (Join-Path $BackupDir "app.asar.orig"))) -or ($savedVersion -ne $AppVersion)) {
    if (Test-AsarPatched -Path $AsarPath) {
        Write-Host "==> Existing Quota UI patch detected on $AppName ($AppVersion); keeping the existing backup."
    } else {
        Write-Host "==> Backing up original app.asar to $BackupDir ..."
        Copy-Item -Force $AsarPath (Join-Path $BackupDir "app.asar.orig")
        Set-Content -Path (Join-Path $BackupDir "version.txt") -Value $AppVersion -NoNewline
        Set-Content -Path (Join-Path $BackupDir "target-app.txt") -Value $App -NoNewline
    }
} else {
    Write-Host "==> Restoring clean base from backup ($AppVersion) before applying patch..."
    Copy-Item -Force (Join-Path $BackupDir "app.asar.orig") $AsarPath
}

# --- 4. Patch ---------------------------------------------------------------
$patcherArgs = @($Patcher, "--app", $App, "--lang", $Lang, "--platform", "win32")
if ($DryRun) { $patcherArgs += "--dry-run" }

if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host "==> Applying Quota UI patch using Node ($(node -v))..."
    & node @patcherArgs
} elseif ($Exe) {
    Write-Host "==> No system Node found; applying patch using bundled Electron runtime..."
    $env:ELECTRON_RUN_AS_NODE = "1"
    & $Exe.FullName @patcherArgs
    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
} else {
    Write-Error "Node.js not found and no T3 Code executable to fall back on. Install Node.js (https://nodejs.org) and re-run."
    exit 1
}
if ($LASTEXITCODE -ne 0) {
    Write-Error "Patcher failed (exit code $LASTEXITCODE). Your original app.asar is safe in $BackupDir."
    exit $LASTEXITCODE
}

# --- 5. Antigravity install metadata (harness: null) ----------------------
# Mirrors install.sh fix_antigravity_install_metadata: the 1.5 Antigravity
# release metadata check fails without a "harness" key; add null if missing.
$agyRoot = Join-Path $env:USERPROFILE ".t3\tools\antigravity-acp"
if (Test-Path $agyRoot) {
    Get-ChildItem -Path $agyRoot -Recurse -Filter ".install-complete.json" -ErrorAction SilentlyContinue | ForEach-Object {
        $file = $_.FullName
        try {
            $wasReadOnly = $_.IsReadOnly
            if ($wasReadOnly) { $_.IsReadOnly = $false }
            $j = Get-Content -Raw $file | ConvertFrom-Json
            if ($null -eq $j.harness) {
                $j | Add-Member -NotePropertyName "harness" -NotePropertyValue $null -Force
                $j | ConvertTo-Json -Compress | Set-Content -Path $file -NoNewline
                Write-Host "==> Patched install metadata: $file (added harness: null)"
            }
            if ($wasReadOnly) { $_.IsReadOnly = $true }
        } catch {
            Write-Host "==> Skipped install metadata fix for ${file}: $($_.Exception.Message)"
        }
    }
}

# --- 6. Clear stale compile cache ------------------------------------------
$cacheDir = Join-Path $App "resources\server-compile-cache"
if (Test-Path $cacheDir) {
    Get-ChildItem -Path $cacheDir -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "===================================================================="
Write-Host "  T3 Code Quota UI (Windows) installed!"
Write-Host "===================================================================="
Write-Host "  Patched app : $App"
Write-Host "  Default UI  : $Lang (switch live via [zh / EN] in Usage)"
Write-Host "  Currency    : [Y CNY / `$ USD] live toggle in the Usage toolbar"
Write-Host "  Safe backup : $BackupDir"
Write-Host ""
Write-Host "  Also installed: Antigravity dual-account isolation (Credential"
Write-Host "  Manager) and the disk-cache cleaner (toolbar button)."
Write-Host ""
Write-Host "  Next step: start T3 Code again, open Usage / Limits and check"
Write-Host "  the compact grid, topbar pills and burn forecast."
Write-Host ""
Write-Host "  Rollback anytime: powershell -ExecutionPolicy Bypass -File .\uninstall.ps1"
Write-Host "===================================================================="

if ($Relaunch -and $Exe) {
    Write-Host "==> Relaunching $AppName ..."
    Start-Process $Exe.FullName
}
