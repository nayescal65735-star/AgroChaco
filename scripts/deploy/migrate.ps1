param(
    [switch]$Check,
    [switch]$Confirm,
    [switch]$ForceStop,
    [switch]$StartServices,
    [ValidateSet("cluster", "local")]
    [string]$Mode = "cluster",
    [string]$EnvFile = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ([string]::IsNullOrWhiteSpace($EnvFile)) { $EnvFile = $script:DefaultEnvFile }
if (-not (Test-Path -LiteralPath $EnvFile)) {
    Write-Err "No existe '$EnvFile'."
    exit 1
}

Import-DotEnv $EnvFile | Out-Null
$envErrors = Test-AgroChacoEnv $Mode
if ($envErrors -gt 0) { exit 1 }

# 1. Verificar pertenencia del contenedor agrochaco_db
$existing = @(& docker ps -a --format '{{.Names}}' 2>$null)
if ($existing -contains "agrochaco_db") {
    $dbInfo = Get-DockerContainerInfo "agrochaco_db"
    $dbWd = if ($null -ne $dbInfo -and $dbInfo.Labels.ContainsKey("com.docker.compose.project.working_dir")) { $dbInfo.Labels["com.docker.compose.project.working_dir"] } else { $null }
    if (-not [string]::IsNullOrWhiteSpace($dbWd) -and $dbWd -ne $script:ProjectRoot) {
        Write-Err "El contenedor 'agrochaco_db' pertenece a otro directorio ('$dbWd'), no a '$script:ProjectRoot'."
        exit 1
    }
}

if (-not $Check -and -not $Confirm) {
    Write-Err "Esta operación puede detener backend/worker y modificar PostgreSQL. Use -Check o -Confirm."
    exit 1
}

$running = @(& docker ps --format '{{.Names}}' 2>$null)
if ($running -notcontains "agrochaco_db") {
    if ($Check) {
        Write-Err "El contenedor 'agrochaco_db' no está activo para -Check."
        exit 1
    }
    Write-Info "Iniciando servicio 'db' y esperando healthcheck..."
    Invoke-ComposeMain @("up", "-d", "--wait", "db")
}

# 2. Inspeccionar estado Alembic y conteos
Write-Info "Inspeccionando estado actual de PostgreSQL y Alembic..."
$inspectRaw = Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "/opt/agrochaco/deploy/migrate_guard.py", "--inspect")
$inspectRaw | Write-Host
$status = ($inspectRaw -join "`n") | ConvertFrom-Json

if ($status.unknown_revision) {
    Write-Err "La revisión actual '$($status.current_revision)' no pertenece al historial Alembic conocido."
    exit 1
}

if ($Check) {
    Write-Ok "Inspección completada (modo solo lectura)."
    exit 0
}

# 3. Verificar trabajos activos
if ([int]$status.active_jobs -gt 0 -and -not $ForceStop) {
    Write-Err "Existen $($status.active_jobs) trabajo(s) activos ('queued' o 'running'). Use -ForceStop para forzar."
    exit 1
}

# 4. Detención controlada de servicios escritores
foreach ($svc in @("backend", "worker")) {
    $cname = "agrochaco_$svc"
    if ((@(& docker ps --format '{{.Names}}' 2>$null)) -contains $cname) {
        Write-Info "Deteniendo servicio escritor '$svc'..."
        Invoke-ComposeMain @("stop", $svc)
    }
}

# 5 y 6. Respaldo obligatorio pg_dump -Fc + pg_restore -l
& (Join-Path $script:DeployDir "backup.ps1") -ContainerName "agrochaco_db" -EnvFile $EnvFile

# 7. Migración por etapas (nunca downgrade)
if ($status.before_010) {
    Write-Info "Aplicando migración hasta '010_simulaciones_usuario_id'..."
    Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "sh", "-c", "cd /app/backend && alembic upgrade 010_simulaciones_usuario_id")
} else {
    Write-Info "Revisión actual ($($status.current_revision)) ya alcanzó o superó 010_simulaciones_usuario_id."
}

# 8. Usuario semilla
Write-Info "Aprovisionando usuario semilla mediante app.db.seed_auth..."
Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db.seed_auth")

# 9. Asignar simulaciones históricas
Write-Info "Asignando simulaciones históricas mediante app.db.assign_historical_simulations..."
Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db.assign_historical_simulations")

# 10. Verificar 0 NULLs
$postAssign = ((Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "/opt/agrochaco/deploy/migrate_guard.py", "--inspect")) -join "`n") | ConvertFrom-Json
if ([int]$postAssign.null_owner_simulations -gt 0) {
    Write-Err "Aún existen $($postAssign.null_owner_simulations) simulaciones con usuario_id NULL."
    exit 1
}
Write-Ok "Verificado: 0 simulaciones con usuario_id NULL."

# 11. Aplicar 011 si corresponde
if ($status.before_011) {
    Write-Info "Aplicando migración '011_usuario_id_not_null'..."
    Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "sh", "-c", "cd /app/backend && alembic upgrade 011_usuario_id_not_null")
}

# 12. Aplicar head (incluye 012_catalogos_agricolas)
Write-Info "Aplicando migraciones restantes hasta head ($($status.head_revision))..."
Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "sh", "-c", "cd /app/backend && alembic upgrade head")

# 13. Carga inicial idempotente de catálogos agrícolas (post-012)
Write-Info "Ejecutando carga inicial idempotente de catálogos agrícolas mediante app.db.seed_catalogs..."
Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db.seed_catalogs")

# 14. Verificación final
$finalStatus = ((Invoke-ComposeMain @("run", "--rm", "--no-deps", "migrate", "python", "/opt/agrochaco/deploy/migrate_guard.py", "--inspect")) -join "`n") | ConvertFrom-Json
if ($finalStatus.current_revision -ne $status.head_revision -or [int]$finalStatus.null_owner_simulations -ne 0 -or [int]$finalStatus.total_simulations -lt [int]$status.total_simulations) {
    Write-Err "Verificación final de integridad falló."
    exit 1
}

Write-Ok "Migración completada: rev=$($finalStatus.current_revision), simulaciones=$($finalStatus.total_simulations), sin_propietario=$($finalStatus.null_owner_simulations)."
Write-Ok "Catálogos agrícolas verificados/cargados de forma idempotente (app.db.seed_catalogs)."

if ($StartServices) {
    & (Join-Path $script:DeployDir "up.ps1") -Mode $Mode -SkipPreflight
}
