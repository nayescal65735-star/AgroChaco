param(
    [ValidateSet("cluster", "local")]
    [string]$Mode = "cluster",
    [switch]$WithSeed,
    [switch]$SkipPreflight,
    [string]$EnvFile = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ([string]::IsNullOrWhiteSpace($EnvFile)) { $EnvFile = $script:DefaultEnvFile }

if (-not $SkipPreflight) {
    & (Join-Path $script:DeployDir "preflight.ps1") -Mode $Mode -EnvFile $EnvFile -AllowExisting
}

if (Test-Path -LiteralPath $EnvFile) { Import-DotEnv $EnvFile | Out-Null }

if ($Mode -eq "cluster") {
    Write-Info "1/6 Iniciando clúster HPC (agrochaco-master, agrochaco-worker1, agrochaco-worker2)..."
    Invoke-ComposeHpc @("up", "-d", "--wait", "agrochaco-master", "agrochaco-worker1", "agrochaco-worker2")
    Write-Ok "Clúster HPC saludable."
}

Write-Info "2/6 Iniciando PostgreSQL (db)..."
Invoke-ComposeMain @("up", "-d", "--wait", "db")
Write-Ok "PostgreSQL saludable."

Write-Info "3/6 Ejecutando guarda segura de migraciones (migrate)..."
Invoke-ComposeMain @("run", "--rm", "migrate")
Write-Ok "Esquema verificado/migrado."

Write-Info "Verificando carga inicial idempotente de catálogos agrícolas..."
Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db.seed_catalogs")
Write-Ok "Catálogos agrícolas verificados/cargados."

if ($WithSeed) {
    Write-Info "Aprovisionando usuario semilla (idempotente)..."
    Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db.seed_auth")
}

Write-Info "4/6 Iniciando Backend FastAPI..."
Invoke-ComposeMain @("up", "-d", "--wait", "backend")
Write-Ok "Backend saludable."

Write-Info "5/6 Iniciando Worker de simulaciones (modo=$Mode)..."
if ($Mode -eq "cluster") {
    Invoke-ComposeBridge @("up", "-d", "--no-deps", "worker")
} else {
    Invoke-ComposeMain @("up", "-d", "--no-deps", "worker")
}
Write-Ok "Worker iniciado."

Write-Info "6/6 Iniciando Frontend..."
Invoke-ComposeMain @("up", "-d", "--wait", "frontend")
Write-Ok "Frontend saludable."

$bePort = if ([Environment]::GetEnvironmentVariable("BACKEND_PORT")) { [Environment]::GetEnvironmentVariable("BACKEND_PORT") } else { "8001" }
$fePort = if ([Environment]::GetEnvironmentVariable("FRONTEND_PORT")) { [Environment]::GetEnvironmentVariable("FRONTEND_PORT") } else { "5174" }
Write-Host "=== AgroChaco operativo (modo=$Mode) ==="
Write-Host "Frontend: http://localhost:$fePort"
Write-Host "API:      http://localhost:$bePort/api/health"
