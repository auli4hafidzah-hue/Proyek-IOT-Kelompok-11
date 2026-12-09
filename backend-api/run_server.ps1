$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$PyExe = "C:\Users\azkaf\AppData\Local\Python\bin\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyExe = "python"
}

Write-Host "Menjalankan THERMOSENSE FastAPI Server di http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Write-Host "Swagger UI  : http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "Dashboard   : http://127.0.0.1:8000/" -ForegroundColor Green
Write-Host "Stats C6    : http://127.0.0.1:8000/api/v1/stats" -ForegroundColor Green

& $PyExe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
