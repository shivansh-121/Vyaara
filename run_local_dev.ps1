<#
.SYNOPSIS
Launch the Vyaara Freight Forwarding ERP backend API and staff web console locally for full-stack testing.

.DESCRIPTION
Runs the FastAPI backend on port 8000 (SQLite local dev store in .local_dev/) and Vite React ERP on port 5173.
Does NOT load synthetic commercial rates or company data unless -SeedDevData is explicitly passed.
#>
param(
    [switch]$SeedDevData,
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RepoRoot "backend"
$WebDir = Join-Path $RepoRoot "web"
$LocalDevDir = Join-Path $RepoRoot ".local_dev"
$StorageDir = Join-Path $LocalDevDir "storage"
$DbPath = Join-Path $LocalDevDir "vyaara_dev.db"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Backend virtual environment not found at $PythonExe. Run 'uv sync --extra dev' inside backend/ first."
}
if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
    throw "Web dependencies not installed. Run 'npm install' inside web/ first."
}

New-Item -ItemType Directory -Force -Path $LocalDevDir | Out-Null
New-Item -ItemType Directory -Force -Path $StorageDir | Out-Null

$DbPosix = $DbPath -replace "\\", "/"
$env:ENVIRONMENT = "development"
$env:DATABASE_URL = "sqlite+pysqlite:///$DbPosix"
$env:STORAGE_BACKEND = "local"
$env:LOCAL_STORAGE_DIR = $StorageDir
if (-not $env:JWT_SECRET_KEY) {
    $env:JWT_SECRET_KEY = "DEV_ONLY_LOCAL_JWT_SECRET_DO_NOT_USE_IN_PRODUCTION_32BYTES"
}
$env:CORS_ORIGINS = '["http://localhost:5173","http://127.0.0.1:5173","http://localhost:3000","http://127.0.0.1:3000"]'

if ($SeedDevData) {
    $env:ALLOW_DEV_SEED = "true"
} elseif (-not $env:ALLOW_DEV_SEED) {
    $env:ALLOW_DEV_SEED = "false"
}

Write-Host "Initializing local SQLite database at $DbPath ..." -ForegroundColor Cyan
Push-Location $BackendDir
try {
    if ($SeedDevData) {
        & $PythonExe -c "import app.models; from app.core.database import Base, build_engine, SessionLocal; from app.core.config import get_settings; from app.seed.dev_seed import run_dev_seed; engine = build_engine(get_settings().database_url); Base.metadata.create_all(bind=engine); db = SessionLocal(); run_dev_seed(db); db.close(); print('Dev test database initialized and seeded.')"
    } else {
        & $PythonExe -c "import app.models; from app.core.database import Base, build_engine, SessionLocal; from app.core.config import get_settings; from app.core.bootstrap import bootstrap_system_data; engine = build_engine(get_settings().database_url); Base.metadata.create_all(bind=engine); db = SessionLocal(); bootstrap_system_data(db); db.close(); print('Clean database initialized without fake rates.')"
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Database initialization failed."
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Starting Backend API -> http://localhost:$ApiPort (Docs: http://localhost:$ApiPort/docs)" -ForegroundColor Green
Write-Host "Starting Staff Web ERP -> http://localhost:$WebPort" -ForegroundColor Green
Write-Host "Flutter Customer Mobile App -> run inside mobile/ with:" -ForegroundColor Yellow
Write-Host "  flutter run --dart-define=API_BASE_URL=http://10.0.2.2:$ApiPort/api/v1   (Android Emulator)"
Write-Host "  flutter run --dart-define=API_BASE_URL=http://localhost:$ApiPort/api/v1  (Windows/Chrome)"
if ($SeedDevData) {
    Write-Host ""
    Write-Host "[DEV TEST DATA ONLY] Seeded test logins (Password: DevTestPass#2026!):" -ForegroundColor Magenta
    Write-Host "  Admin ERP:     admin@vyaara-dev.example.com"
    Write-Host "  Operations:    ops@vyaara-dev.example.com"
    Write-Host "  Sales:         sales@vyaara-dev.example.com"
    Write-Host "  Documentation: docs@vyaara-dev.example.com"
    Write-Host "  Customs:       customs@vyaara-dev.example.com"
    Write-Host "  Accounts:      accounts@vyaara-dev.example.com"
    Write-Host "  Customer App:  customer.test@vyaara-dev.example.com"
} else {
    Write-Host ""
    Write-Host "No seed admin created. Re-run with -SeedDevData or set BOOTSTRAP_ADMIN_EMAIL & BOOTSTRAP_ADMIN_PASSWORD before launch." -ForegroundColor Yellow
}

$apiProc = Start-Process -FilePath $UvicornExe -ArgumentList @("app.main:app", "--host", "0.0.0.0", "--port", "$ApiPort") -WorkingDirectory $BackendDir -NoNewWindow -PassThru
$env:VITE_API_PROXY = "http://127.0.0.1:$ApiPort"
$webProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev", "--", "--port", "$WebPort") -WorkingDirectory $WebDir -NoNewWindow -PassThru

Write-Host ""
Write-Host "Press Ctrl+C to stop both servers." -ForegroundColor Cyan
try {
    while (-not $apiProc.HasExited -and -not $webProc.HasExited) {
        Start-Sleep -Seconds 1
    }
} finally {
    if ($apiProc -and -not $apiProc.HasExited) { Stop-Process -Id $apiProc.Id -Force -ErrorAction SilentlyContinue }
    if ($webProc -and -not $webProc.HasExited) { Stop-Process -Id $webProc.Id -Force -ErrorAction SilentlyContinue }
    Write-Host "Local Vyaara ERP servers stopped."
}
