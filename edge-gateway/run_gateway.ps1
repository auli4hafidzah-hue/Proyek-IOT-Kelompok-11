param(
    [switch]$FloodDemo
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$PyExe = "C:\Users\azkaf\AppData\Local\Python\bin\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyExe = "python"
}

if ($FloodDemo) {
    Write-Host "Menjalankan Edge Gateway (Mode Uji C6 Auto-Flood Guard)..." -ForegroundColor Yellow
    & $PyExe gateway_sim.py --flood-demo
} else {
    Write-Host "Menjalankan Edge Gateway Simulator (HTTP POST + WebSocket 101 + ACK)..." -ForegroundColor Cyan
    & $PyExe gateway_sim.py
}
