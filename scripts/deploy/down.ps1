param(
    [switch]$Confirm,
    [switch]$NoHpc,
    [switch]$Down
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "common.ps1")

if (-not $Confirm) {
    Write-Err "Esta operación detiene los servicios activos. Agregue -Confirm para autorizarla."
    exit 1
}

if (Test-Path -LiteralPath $script:DefaultEnvFile) { Import-DotEnv $script:DefaultEnvFile | Out-Null }

if ($Down) {
    Write-Info "Deteniendo y removiendo contenedores principales (conservando volúmenes)..."
    Invoke-ComposeMain @("down")
    if (-not $NoHpc) {
        Write-Info "Deteniendo clúster HPC (conservando volúmenes y claves)..."
        Invoke-ComposeHpc @("down")
    }
} else {
    Write-Info "Deteniendo servicios principales (stop)..."
    Invoke-ComposeMain @("stop")
    if (-not $NoHpc) {
        Write-Info "Deteniendo clúster HPC (stop)..."
        Invoke-ComposeHpc @("stop")
    }
}

Write-Ok "Servicios detenidos de forma segura. Volúmenes y respaldos intactos."
