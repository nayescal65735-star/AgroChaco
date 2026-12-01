param(
    [ValidateSet("cluster", "local")]
    [string]$Mode = "cluster",
    [string]$EnvFile = "",
    [switch]$AllowExisting
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ([string]::IsNullOrWhiteSpace($EnvFile)) {
    $EnvFile = $script:DefaultEnvFile
}

$errors = 0
Write-Host "=== AgroChaco Preflight (modo=$Mode, solo lectura) ==="
Write-Host "Proyecto raíz: $script:ProjectRoot"
Write-Host "Proyecto Compose principal: $script:MainProjectName"
if ($Mode -eq "cluster") { Write-Host "Proyecto Compose HPC: $script:HpcProjectName" }

# 1. Docker y Docker Compose
try {
    $dockerVer = & docker --version
    & docker info *> $null
    if ($LASTEXITCODE -ne 0) { throw "docker info falló" }
    Write-Ok "Docker disponible: $dockerVer"
} catch {
    Write-Err "Docker no está disponible o el demonio no responde."
    $errors++
}

try {
    $composeVer = & docker compose version
    if ($LASTEXITCODE -ne 0) { throw "docker compose version falló" }
    Write-Ok "Docker Compose disponible: $composeVer"
} catch {
    Write-Err "Docker Compose v2 no está disponible."
    $errors++
}

# 2. Almacenamiento disponible
try {
    $driveName = (Get-Item -LiteralPath $script:ProjectRoot).PSDrive.Name
    $drive = Get-PSDrive -Name $driveName
    if ($null -ne $drive.Free) {
        $freeGb = [Math]::Round($drive.Free / 1GB, 1)
        if ($drive.Free -lt 2GB) {
            Write-Err "Espacio en disco insuficiente: $freeGb GB disponibles (mínimo 2.0 GB)."
            $errors++
        } elseif ($drive.Free -lt 5GB) {
            Write-Warn "Espacio en disco ajustado: $freeGb GB disponibles."
        } else {
            Write-Ok "Espacio disponible: $freeGb GB."
        }
    }
} catch {
    Write-Warn "No se pudo consultar espacio libre en disco."
}

# 3. Variables de entorno
if (Test-Path -LiteralPath $EnvFile) {
    Write-Ok "Archivo de entorno encontrado: $EnvFile"
    Import-DotEnv $EnvFile | Out-Null
    $errors += Test-AgroChacoEnv $Mode
} else {
    Write-Err "No existe archivo de entorno en '$EnvFile'. Copie .env.example a .env y complete secretos reales."
    $errors++
}

# 4. Validación Docker Compose
if (Test-Path -LiteralPath $EnvFile) {
    & docker compose -p $script:MainProjectName --env-file $EnvFile -f $script:MainComposeFile config --quiet *> $null
    if ($LASTEXITCODE -eq 0) { Write-Ok "docker-compose.yml válido." } else { Write-Err "docker-compose.yml inválido."; $errors++ }

    if ($Mode -eq "cluster") {
        & docker compose -p $script:HpcProjectName -f $script:HpcComposeFile config --quiet *> $null
        if ($LASTEXITCODE -eq 0) { Write-Ok "hpc/docker-compose.hpc.yml válido." } else { Write-Err "hpc/docker-compose.hpc.yml inválido."; $errors++ }

        & docker compose -p $script:MainProjectName --env-file $EnvFile -f $script:MainComposeFile -f $script:BridgeComposeFile config --quiet *> $null
        if ($LASTEXITCODE -eq 0) { Write-Ok "docker-compose.hpc-bridge.yml válido." } else { Write-Err "docker-compose.hpc-bridge.yml inválido."; $errors++ }
    }
}

# 5. Contenedores existentes y conflictos
$containers = @("agrochaco_db", "agrochaco_migrate", "agrochaco_backend", "agrochaco_worker", "agrochaco_frontend")
if ($Mode -eq "cluster") {
    $containers += @("agrochaco-master", "agrochaco-worker1", "agrochaco-worker2")
}

$existingNames = @(& docker ps -a --format '{{.Names}}' 2>$null)
foreach ($cname in $containers) {
    if ($existingNames -contains $cname) {
        $cInfo = Get-DockerContainerInfo $cname
        $cState = if ($null -ne $cInfo) { $cInfo.State } else { $null }
        $cProj = if ($null -ne $cInfo -and $cInfo.Labels.ContainsKey("com.docker.compose.project")) { $cInfo.Labels["com.docker.compose.project"] } else { $null }
        $cWd = if ($null -ne $cInfo -and $cInfo.Labels.ContainsKey("com.docker.compose.project.working_dir")) { $cInfo.Labels["com.docker.compose.project.working_dir"] } else { $null }
        $expectedWd = if ($cname.StartsWith("agrochaco-")) { Join-Path $script:ProjectRoot "hpc" } else { $script:ProjectRoot }
        if (-not [string]::IsNullOrWhiteSpace($cWd) -and $cWd -ne $expectedWd) {
            Write-Err "Conflicto de contenedor '$cname' (estado=$cState): pertenece a proyecto '$cProj' en '$cWd', no a '$expectedWd'."
            $errors++
        } elseif ($AllowExisting) {
            Write-Warn "Contenedor existente '$cname' (estado=$cState, proyecto=$cProj)."
        } else {
            Write-Warn "Contenedor existente '$cname' detectado (estado=$cState, proyecto=$cProj)."
        }
    }
}

# 6. Puertos TCP del host
$pgPort = if ([Environment]::GetEnvironmentVariable("POSTGRES_PORT")) { [int][Environment]::GetEnvironmentVariable("POSTGRES_PORT") } else { 5432 }
$bePort = if ([Environment]::GetEnvironmentVariable("BACKEND_PORT")) { [int][Environment]::GetEnvironmentVariable("BACKEND_PORT") } else { 8001 }
$fePort = if ([Environment]::GetEnvironmentVariable("FRONTEND_PORT")) { [int][Environment]::GetEnvironmentVariable("FRONTEND_PORT") } else { 5174 }

foreach ($check in @(@($pgPort, "agrochaco_db"), @($bePort, "agrochaco_backend"), @($fePort, "agrochaco_frontend"))) {
    $port = $check[0]
    $expected = $check[1]
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -eq 0) {
        Write-Ok "Puerto TCP $port libre."
    } else {
        $owner = (& docker ps --filter "publish=$port" --format '{{.Names}}' 2>$null | Select-Object -First 1)
        if ($owner -eq $expected) {
            $ownerInfo = Get-DockerContainerInfo $owner
            $ownerWd = if ($null -ne $ownerInfo -and $ownerInfo.Labels.ContainsKey("com.docker.compose.project.working_dir")) { $ownerInfo.Labels["com.docker.compose.project.working_dir"] } else { $null }
            if ($ownerWd -eq $script:ProjectRoot) {
                Write-Ok "Puerto TCP $port en uso por contenedor propio ($owner)."
            } else {
                Write-Err "Puerto TCP $port ocupado por '$owner' de otro directorio ($ownerWd)."
                $errors++
            }
        } elseif (-not [string]::IsNullOrWhiteSpace($owner)) {
            Write-Err "Puerto TCP $port ocupado por contenedor '$owner'."
            $errors++
        } else {
            Write-Err "Puerto TCP $port ocupado por otro proceso del host."
            $errors++
        }
    }
}

if ($errors -gt 0) {
    Write-Err "Preflight finalizado con $errors error(es). No se realizaron modificaciones."
    exit 1
}

Write-Ok "Preflight completado sin errores."
