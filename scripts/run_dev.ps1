param(
    [int]$Port = 8000,
    [switch]$Reload = $true
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    Write-Warning "Port $Port sedang digunakan oleh PID: $($existing.OwningProcess -join ', ')."
    Write-Host "Gunakan port alternatif (misal: .\scripts\run_dev.ps1 -Port 8010) atau hentikan proses lama terlebih dahulu." -ForegroundColor Yellow
    exit 1
}

$uvicornArgs = @("backend.app.main:app", "--host", "127.0.0.1", "--port", "$Port")
if ($Reload) {
    $uvicornArgs += "--reload"
}

Write-Host "Menjalankan AEROGUARD-GALODO Offline Web-GIS di http://127.0.0.1:$Port ..." -ForegroundColor Cyan
& "$RepoRoot\.venv\Scripts\uvicorn.exe" @uvicornArgs
