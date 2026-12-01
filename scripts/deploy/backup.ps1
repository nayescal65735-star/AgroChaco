param(
    [string]$ContainerName = "agrochaco_db",
    [string]$OutputDir = "",
    [string]$EnvFile = "",
    [switch]$WithResults
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ([string]::IsNullOrWhiteSpace($EnvFile)) { $EnvFile = $script:DefaultEnvFile }
if ([string]::IsNullOrWhiteSpace($OutputDir)) { $OutputDir = Join-Path $script:ProjectRoot "backups" }

if (Test-Path -LiteralPath $EnvFile) { Import-DotEnv $EnvFile | Out-Null }

$dbName = if ([Environment]::GetEnvironmentVariable("POSTGRES_DB")) { [Environment]::GetEnvironmentVariable("POSTGRES_DB") } else { "agrochaco" }
$dbUser = if ([Environment]::GetEnvironmentVariable("POSTGRES_USER")) { [Environment]::GetEnvironmentVariable("POSTGRES_USER") } else { "agrochaco_user" }

$running = @(& docker ps --format '{{.Names}}' 2>$null)
if ($running -notcontains $ContainerName) {
    Write-Err "El contenedor PostgreSQL '$ContainerName' no está activo."
    exit 1
}

if (-not (Test-Path -LiteralPath $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
}

$ts = Get-Date -Format "yyyyMMdd_HHmmss"
$dumpFile = Join-Path $OutputDir "agrochaco_${dbName}_${ts}.dump"
$containerTmp = "/tmp/agrochaco_backup_${ts}.dump"

Write-Info "Respaldando base '$dbName' desde contenedor '$ContainerName' (formato custom)..."

try {
    & docker exec $ContainerName pg_dump -U $dbUser -d $dbName -Fc -f $containerTmp
    if ($LASTEXITCODE -ne 0) { throw "pg_dump falló con código $LASTEXITCODE" }

    & docker exec $ContainerName pg_restore -l $containerTmp *> $null
    if ($LASTEXITCODE -ne 0) { throw "pg_restore -l falló al verificar el respaldo" }

    $entries = @(& docker exec $ContainerName pg_restore -l $containerTmp | Where-Object { $_ -notmatch '^\s*(;|$)' }).Count

    & docker cp "${ContainerName}:${containerTmp}" $dumpFile
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el respaldo al host" }
} finally {
    & docker exec $ContainerName rm -f $containerTmp *> $null
}

$item = Get-Item -LiteralPath $dumpFile
if ($item.Length -le 0) {
    Remove-Item -LiteralPath $dumpFile -Force -ErrorAction SilentlyContinue
    Write-Err "El respaldo generado está vacío."
    exit 1
}

$sizeMb = [Math]::Round($item.Length / 1MB, 2)
Write-Ok "Respaldo PostgreSQL verificado: $dumpFile ($sizeMb MB, $entries objetos)."

if ($WithResults) {
    $volumes = @(
        @("$($script:MainProjectName)_results_data", "results_simulations"),
        @("agrochaco_hpc_results_data", "results_hpc")
    )
    foreach ($pair in $volumes) {
        $vol = $pair[0]
        $label = $pair[1]
        & docker volume inspect $vol *> $null
        if ($LASTEXITCODE -eq 0) {
            $archiveName = "${label}_${ts}.tar.gz"
            Write-Info "Respaldando volumen '$vol' en '$OutputDir\$archiveName'..."
            & docker run --rm -v "${vol}:/source:ro" -v "${OutputDir}:/backup" alpine:3.20 tar -czf "/backup/$archiveName" -C /source .
            if ($LASTEXITCODE -ne 0) { throw "Falló respaldo de volumen $vol" }
            Write-Ok "Archivo de resultados generado: $OutputDir\$archiveName"
        } else {
            Write-Info "Volumen '$vol' no existe; se omite."
        }
    }
}
