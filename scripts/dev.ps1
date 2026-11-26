# Local dev bootstrap for Windows (PowerShell). Run from the repo root:  .\scripts\dev.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Push-Location "$root\backend"
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -e ".[dev]"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
& .\.venv\Scripts\python.exe -m pytest -q
Pop-Location

Start-Process powershell -ArgumentList "-NoExit", "-Command",
  "cd '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

Push-Location "$root\frontend"
if (-not (Test-Path "node_modules")) { npm install }
Pop-Location
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host "API:     http://localhost:8000/docs"
Write-Host "Student: http://localhost:3000/student"
Write-Host "Parent:  http://localhost:3000/parent"
