param(
    [switch]$WithHpc,
    [switch]$NoCache,
    [int]$Parallel = 2
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if ($Parallel -lt 1) {
    Write-Err "-Parallel debe ser >= 1."
    exit 2
}

if (Test-Path -LiteralPath $script:DefaultEnvFile) { Import-DotEnv $script:DefaultEnvFile | Out-Null }

$driveName = (Get-Item -LiteralPath $script:ProjectRoot).PSDrive.Name
$drive = Get-PSDrive -Name $driveName
if ($null -ne $drive.Free -and $drive.Free -lt 2GB) {
    Write-Err "Espacio insuficiente para construir imágenes (< 2.0 GB disponibles)."
    exit 1
}

$flags = @()
if ($NoCache) { $flags += "--no-cache" }

[Environment]::SetEnvironmentVariable("BACKEND_BUILD_PARALLEL", "$Parallel", "Process")
Write-Info "Construyendo imagen compartida backend/worker/migrate (BUILD_PARALLEL=$Parallel)..."
Invoke-ComposeMain (@("build") + $flags + @("--build-arg", "BUILD_PARALLEL=$Parallel", "backend"))
Write-Ok "Imagen agrochaco-backend:local lista."

Write-Info "Construyendo imagen frontend..."
Invoke-ComposeMain (@("build") + $flags + @("frontend"))
Write-Ok "Imagen agrochaco-frontend:local lista."

if ($WithHpc) {
    [Environment]::SetEnvironmentVariable("HPC_BUILD_PARALLEL", "$Parallel", "Process")
    Write-Info "Construyendo imagen del clúster HPC (HPC_BUILD_PARALLEL=$Parallel)..."
    Invoke-ComposeHpc (@("build") + $flags + @("--build-arg", "BUILD_PARALLEL=$Parallel", "agrochaco-master"))
    Write-Ok "Imagen agrochaco-hpc:local lista."
}
