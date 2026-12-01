param(
    [ValidateSet("cluster", "local")]
    [string]$Mode = "cluster",
    [switch]$WithMpiSmoke,
    [int]$Tail = 30,
    [string]$EnvFile = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ([string]::IsNullOrWhiteSpace($EnvFile)) { $EnvFile = $script:DefaultEnvFile }
if (Test-Path -LiteralPath $EnvFile) { Import-DotEnv $EnvFile | Out-Null }

$errors = 0
$bePort = if ([Environment]::GetEnvironmentVariable("BACKEND_PORT")) { [Environment]::GetEnvironmentVariable("BACKEND_PORT") } else { "8001" }
$fePort = if ([Environment]::GetEnvironmentVariable("FRONTEND_PORT")) { [Environment]::GetEnvironmentVariable("FRONTEND_PORT") } else { "5174" }
$dbName = if ([Environment]::GetEnvironmentVariable("POSTGRES_DB")) { [Environment]::GetEnvironmentVariable("POSTGRES_DB") } else { "agrochaco" }
$dbUser = if ([Environment]::GetEnvironmentVariable("POSTGRES_USER")) { [Environment]::GetEnvironmentVariable("POSTGRES_USER") } else { "agrochaco_user" }

Write-Host "=== 1. Estado de contenedores ==="
try { Invoke-ComposeMain @("ps") } catch { Write-Warn $_ }
if ($Mode -eq "cluster") {
    Write-Host "--- Clúster HPC ---"
    try { Invoke-ComposeHpc @("ps") } catch { Write-Warn $_ }
}

Write-Host "=== 2. Salud Backend y Frontend ==="
try {
    $health = Invoke-RestMethod -Uri "http://localhost:$bePort/api/health" -TimeoutSec 5
    Write-Host ($health | ConvertTo-Json -Compress)
    Write-Ok "Backend /api/health responde OK."
} catch {
    Write-Err "Backend /api/health no responde en puerto $bePort."
    $errors++
}

try {
    $feResp = Invoke-WebRequest -Uri "http://localhost:$fePort/" -UseBasicParsing -TimeoutSec 5
    if ($feResp.StatusCode -eq 200) {
        Write-Ok "Frontend responde OK en puerto $fePort."
    } else {
        Write-Err "Frontend devolvió HTTP $($feResp.StatusCode)."
        $errors++
    }
} catch {
    Write-Err "Frontend no responde en puerto $fePort."
    $errors++
}

Write-Host "=== 3. Conectividad PostgreSQL y Alembic ==="
& docker exec agrochaco_db pg_isready -U $dbUser -d $dbName *> $null
if ($LASTEXITCODE -eq 0) { Write-Ok "PostgreSQL pg_isready OK." } else { Write-Err "PostgreSQL pg_isready falló."; $errors++ }

& docker exec agrochaco_backend sh -c "cd /app/backend && alembic current"
if ($LASTEXITCODE -eq 0) { Write-Ok "Alembic current verificado." } else { Write-Err "Falló alembic current en agrochaco_backend."; $errors++ }

Write-Host "=== 4. Ejecutables C++, OpenMP y MPI en worker ==="
foreach ($bin in @("agrochaco_secuencial", "agrochaco_openmp", "agrochaco_mpi", "agrochaco_hibrido")) {
    & docker exec agrochaco_worker test -x "/app/motor/bin/$bin" *> $null
    if ($LASTEXITCODE -eq 0) { Write-Ok "Binario en worker: /app/motor/bin/$bin" } else { Write-Err "Falta binario: $bin"; $errors++ }
}

$mpiVer = & docker exec agrochaco_worker mpirun --version 2>$null | Select-Object -First 1
if ($LASTEXITCODE -eq 0) { Write-Ok "MPI en worker: $mpiVer" } else { Write-Err "mpirun no disponible en worker."; $errors++ }

if ($Mode -eq "cluster") {
    Write-Host "=== 5. Clúster HPC: DNS, SSH, binarios y puente worker ==="
    $nodes = @("agrochaco-master", "agrochaco-worker1", "agrochaco-worker2")
    foreach ($origen in $nodes) {
        foreach ($destino in $nodes) {
            & docker exec $origen getent hosts $destino *> $null
            if ($LASTEXITCODE -ne 0) { Write-Err "DNS HPC: $origen no resuelve $destino."; $errors++ }
            $actual = (& docker exec -u hpcuser -e HOME=/home/hpcuser $origen ssh $destino hostname 2>$null)
            if ($actual -ne $destino) { Write-Err "SSH HPC: $origen -> $destino falló."; $errors++ }
        }
    }
    Write-Ok "DNS y SSH (9 combinaciones) verificados en HPC."

    foreach ($bin in @("/opt/agrochaco/motor/bin/agrochaco_mpi", "/opt/agrochaco/motor/bin/agrochaco_hibrido", "/opt/agrochaco/bin/mpi_probe")) {
        & docker exec agrochaco-master test -x $bin *> $null
        if ($LASTEXITCODE -eq 0) { Write-Ok "Binario en master HPC: $bin" } else { Write-Err "Falta binario en master: $bin"; $errors++ }
    }

    $bridgeHost = & docker exec agrochaco_worker sh -c 'getent hosts agrochaco-master >/dev/null && ssh -i /opt/hpc/private/id_ed25519 -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/opt/hpc/public/known_hosts -o GlobalKnownHostsFile=/dev/null -o IdentitiesOnly=yes hpcuser@agrochaco-master hostname' 2>$null
    if ($bridgeHost -eq "agrochaco-master") {
        Write-Ok "Puente worker -> agrochaco-master por DNS + SSH verificado."
    } else {
        Write-Err "agrochaco_worker no pudo conectar por SSH con agrochaco-master."
        $errors++
    }

    if ($WithMpiSmoke) {
        Write-Info "Ejecutando sonda mpi_probe en 3 nodos virtuales..."
        & docker exec -u hpcuser -e HOME=/home/hpcuser agrochaco-master mpirun -np 3 --hostfile /opt/agrochaco/config/hostfile /opt/agrochaco/bin/mpi_probe
        if ($LASTEXITCODE -eq 0) { Write-Ok "Sonda MPI distribuida completada." } else { Write-Err "Sonda MPI distribuida falló."; $errors++ }
    }
}

Write-Host "=== 6. Logs recientes (secretos redactados, tail=$Tail) ==="
$existing = @(& docker ps -a --format '{{.Names}}' 2>$null)
foreach ($cname in @("agrochaco_backend", "agrochaco_worker")) {
    if ($existing -contains $cname) {
        Write-Host "--- $cname ---"
        $rawLogs = & docker logs --tail $Tail $cname 2>&1
        Remove-SensitiveText $rawLogs
    }
}

if ($errors -gt 0) {
    Write-Err "Diagnóstico finalizado con $errors fallo(s)."
    exit 1
}

Write-Ok "Diagnóstico completado sin fallos."
