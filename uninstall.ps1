#Requires -Version 5.1
<#
.SYNOPSIS
  Roll back the Windows UI-only Quota UI patch: restore the original
  app.asar from $env:USERPROFILE\.t3\quota-ui-backups.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -App "C:\Program Files\T3 Code"
#>
param(
    [string]$App = ""
)

$ErrorActionPreference = "Stop"
$BackupRoot = Join-Path $env:USERPROFILE ".t3\quota-ui-backups"

if (-not (Test-Path $BackupRoot)) {
    Write-Host "No backups found in $BackupRoot. Nothing to restore."
    exit 0
}

$restored = 0
foreach ($dir in Get-ChildItem -Path $BackupRoot -Directory) {
    $targetApp = ""
    $targetFile = Join-Path $dir.FullName "target-app.txt"
    if (Test-Path $targetFile) { $targetApp = (Get-Content $targetFile -TotalCount 1).Trim() }
    if ($App -and ($targetApp -ne $App)) { continue }
    if (-not $targetApp -or -not (Test-Path $targetApp)) { continue }

    $orig = Join-Path $dir.FullName "app.asar.orig"
    if (-not (Test-Path $orig)) {
        Write-Host "==> Skipping ${targetApp}: no original backup snapshot recorded."
        continue
    }

    if ($targetApp -like "*.app") {
        $asarPath = Join-Path $targetApp "Contents\Resources\app.asar"
    } else {
        $asarPath = Join-Path $targetApp "resources\app.asar"
    }

    Write-Host "==> Restoring original bundle for $targetApp ..."
    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and ($_.Path -like "$targetApp\*")
    }
    if ($procs) {
        $procs | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
    Copy-Item -Force $orig $asarPath
    $cacheDir = Join-Path $targetApp "resources\server-compile-cache"
    if (Test-Path $cacheDir) {
        Get-ChildItem -Path $cacheDir -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -Recurse -Force $dir.FullName
    $restored++
    Write-Host "==> Successfully restored: $targetApp"
}

if ($restored -eq 0) {
    Write-Host "No matching backup snapshot found to restore."
} else {
    Write-Host ""
    Write-Host "Rollback complete! Start T3 Code again to load the original UI."
}
