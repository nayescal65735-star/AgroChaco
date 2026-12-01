Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:DeployDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = (Resolve-Path (Join-Path $script:DeployDir "..\..")).Path
$script:MainComposeFile = Join-Path $script:ProjectRoot "docker-compose.yml"
$script:BridgeComposeFile = Join-Path $script:ProjectRoot "docker-compose.hpc-bridge.yml"
$script:HpcComposeFile = Join-Path $script:ProjectRoot "hpc\docker-compose.hpc.yml"
$script:DefaultEnvFile = Join-Path $script:ProjectRoot ".env"
$script:HpcEnvFile = Join-Path $script:ProjectRoot "hpc\.env"

$script:MainProjectName = if ($env:COMPOSE_PROJECT_NAME) { $env:COMPOSE_PROJECT_NAME } else { "agrochaco" }
$script:HpcProjectName = if ($env:HPC_PROJECT_NAME) { $env:HPC_PROJECT_NAME } else { "agrochaco-hpc" }

function Write-Info([string]$Msg) { Write-Host "[INFO] $Msg" }
function Write-Ok([string]$Msg)   { Write-Host "[OK]   $Msg" -ForegroundColor Green }
function Write-Warn([string]$Msg) { Write-Warning "[WARN] $Msg" }
function Write-Err([string]$Msg)  { [Console]::Error.WriteLine("[ERR]  $Msg") }

function Import-DotEnv([string]$EnvPath = $script:DefaultEnvFile) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $EnvPath)) {
        return $map
    }
    foreach ($rawLine in Get-Content -LiteralPath $EnvPath -Encoding UTF8) {
        $line = $rawLine.Trim()
        if ([string]::IsNullOrWhiteSpace($line) -or $line.StartsWith("#")) { continue }
        $idx = $line.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $line.Substring(0, $idx).Trim()
        $val = $line.Substring($idx + 1).Trim()
        if ($key -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { continue }
        if ($val.Length -ge 2) {
            if (($val.StartsWith('"') -and $val.EndsWith('"')) -or ($val.StartsWith("'") -and $val.EndsWith("'"))) {
                $val = $val.Substring(1, $val.Length - 2)
            }
        }
        $map[$key] = $val
        [Environment]::SetEnvironmentVariable($key, $val, "Process")
    }
    return $map
}

function Get-DockerContainerInfo([string]$Name) {
    $raw = & docker inspect $Name 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    $json = ($raw -join "`n")
    if ([string]::IsNullOrWhiteSpace($json)) { return $null }
    try {
        $obj = $json | ConvertFrom-Json
    } catch {
        return $null
    }
    if ($null -eq $obj) { return $null }
    if ($obj -is [array]) {
        if ($obj.Count -eq 0) { return $null }
        $obj = $obj[0]
    }
    $state = $null
    if ($null -ne $obj.State -and $null -ne $obj.State.Status) { $state = $obj.State.Status }
    $labels = @{}
    if ($null -ne $obj.Config -and $null -ne $obj.Config.Labels) {
        foreach ($prop in $obj.Config.Labels.PSObject.Properties) {
            $labels[$prop.Name] = $prop.Value
        }
    }
    return [pscustomobject]@{
        State  = $state
        Labels = $labels
    }
}

function Invoke-ComposeMain([string[]]$ComposeArgs) {
    $baseArgs = @("compose", "-p", $script:MainProjectName)
    if (Test-Path -LiteralPath $script:DefaultEnvFile) {
        $baseArgs += @("--env-file", $script:DefaultEnvFile)
    }
    $baseArgs += @("-f", $script:MainComposeFile) + $ComposeArgs
    & docker @baseArgs
    if ($LASTEXITCODE -ne 0) { throw "docker compose (main) falló con código $LASTEXITCODE" }
}

function Invoke-ComposeBridge([string[]]$ComposeArgs) {
    $baseArgs = @("compose", "-p", $script:MainProjectName)
    if (Test-Path -LiteralPath $script:DefaultEnvFile) {
        $baseArgs += @("--env-file", $script:DefaultEnvFile)
    }
    $baseArgs += @("-f", $script:MainComposeFile, "-f", $script:BridgeComposeFile) + $ComposeArgs
    & docker @baseArgs
    if ($LASTEXITCODE -ne 0) { throw "docker compose (bridge) falló con código $LASTEXITCODE" }
}

function Invoke-ComposeHpc([string[]]$ComposeArgs) {
    $baseArgs = @("compose", "-p", $script:HpcProjectName)
    if (Test-Path -LiteralPath $script:HpcEnvFile) {
        $baseArgs += @("--env-file", $script:HpcEnvFile)
    }
    $baseArgs += @("-f", $script:HpcComposeFile) + $ComposeArgs
    & docker @baseArgs
    if ($LASTEXITCODE -ne 0) { throw "docker compose (hpc) falló con código $LASTEXITCODE" }
}

function Test-PlaceholderValue([string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return $true }
    $lower = $Value.ToLowerInvariant()
    foreach ($token in @("cambiar", "changeme", "example", "ejemplo", "placeholder", "agrochaco_dev", "secret", "password", "123456")) {
        if ($lower.Contains($token)) { return $true }
    }
    return $false
}

function Test-AgroChacoEnv([string]$Mode = "cluster") {
    $errors = 0
    $pgDb = [Environment]::GetEnvironmentVariable("POSTGRES_DB")
    $pgUser = [Environment]::GetEnvironmentVariable("POSTGRES_USER")
    $pgPass = [Environment]::GetEnvironmentVariable("POSTGRES_PASSWORD")
    $pgPort = if ([Environment]::GetEnvironmentVariable("POSTGRES_PORT")) { [Environment]::GetEnvironmentVariable("POSTGRES_PORT") } else { "5432" }
    $bePort = if ([Environment]::GetEnvironmentVariable("BACKEND_PORT")) { [Environment]::GetEnvironmentVariable("BACKEND_PORT") } else { "8001" }
    $fePort = if ([Environment]::GetEnvironmentVariable("FRONTEND_PORT")) { [Environment]::GetEnvironmentVariable("FRONTEND_PORT") } else { "5174" }
    $jwtSecret = [Environment]::GetEnvironmentVariable("JWT_SECRET_KEY")
    $jwtAlg = if ([Environment]::GetEnvironmentVariable("JWT_ALGORITHM")) { [Environment]::GetEnvironmentVariable("JWT_ALGORITHM") } else { "HS256" }
    $jwtExp = if ([Environment]::GetEnvironmentVariable("JWT_EXPIRE_MINUTES")) { [Environment]::GetEnvironmentVariable("JWT_EXPIRE_MINUTES") } else { "480" }
    $seedEmail = [Environment]::GetEnvironmentVariable("AUTH_SEED_EMAIL")
    $seedPass = [Environment]::GetEnvironmentVariable("AUTH_SEED_PASSWORD")
    $seedName = [Environment]::GetEnvironmentVariable("AUTH_SEED_NAME")
    $mpiExec = [Environment]::GetEnvironmentVariable("AGROCHACO_MPI_EXECUTION")
    $cors = if ([Environment]::GetEnvironmentVariable("CORS_ALLOW_ORIGINS")) { [Environment]::GetEnvironmentVariable("CORS_ALLOW_ORIGINS") } else { "http://localhost:5174" }

    if ([string]::IsNullOrWhiteSpace($pgDb) -or [string]::IsNullOrWhiteSpace($pgUser)) {
        Write-Err "Faltan POSTGRES_DB o POSTGRES_USER."
        $errors++
    }
    if ([string]::IsNullOrWhiteSpace($pgPass)) {
        Write-Err "Falta POSTGRES_PASSWORD."
        $errors++
    } elseif ((Test-PlaceholderValue $pgPass) -or $pgPass.Length -lt 8) {
        Write-Err "POSTGRES_PASSWORD es débil (< 8 caracteres) o conserva un valor de ejemplo."
        $errors++
    } elseif ($pgPass -match '[@:/\?#%\s]') {
        Write-Err "POSTGRES_PASSWORD contiene caracteres reservados de URL (@, :, /, ?, #, %, espacio)."
        $errors++
    } else {
        Write-Ok "POSTGRES_PASSWORD configurado (longitud $($pgPass.Length), sin valor de ejemplo)."
    }

    foreach ($pair in @(@("POSTGRES_PORT", $pgPort), @("BACKEND_PORT", $bePort), @("FRONTEND_PORT", $fePort))) {
        $pNum = 0
        if (-not [int]::TryParse($pair[1], [ref]$pNum) -or $pNum -lt 1 -or $pNum -gt 65535) {
            Write-Err "$($pair[0]) inválido: $($pair[1])"
            $errors++
        }
    }

    if ([string]::IsNullOrWhiteSpace($jwtSecret)) {
        Write-Err "Falta JWT_SECRET_KEY."
        $errors++
    } elseif (Test-PlaceholderValue $jwtSecret) {
        Write-Err "JWT_SECRET_KEY conserva un valor de ejemplo/inseguro."
        $errors++
    } elseif ($jwtSecret.Length -lt 32) {
        Write-Err "JWT_SECRET_KEY tiene longitud $($jwtSecret.Length); se requieren al menos 32 caracteres."
        $errors++
    } else {
        Write-Ok "JWT_SECRET_KEY válido (longitud $($jwtSecret.Length) >= 32)."
    }

    $algUpper = $jwtAlg.Trim().ToUpperInvariant()
    if ($algUpper -notin @("HS256", "HS384", "HS512")) {
        Write-Err "JWT_ALGORITHM no permitido: '$jwtAlg' (permitidos: HS256, HS384, HS512)."
        $errors++
    } else {
        Write-Ok "JWT_ALGORITHM=$algUpper"
    }

    $expNum = 0
    if (-not [int]::TryParse($jwtExp, [ref]$expNum) -or $expNum -le 0) {
        Write-Err "JWT_EXPIRE_MINUTES debe ser un entero positivo (actual: '$jwtExp')."
        $errors++
    } else {
        Write-Ok "JWT_EXPIRE_MINUTES=$expNum"
    }

    if ([string]::IsNullOrWhiteSpace($seedEmail) -or $seedEmail -notmatch '^[^\s@]+@[^\s@]+\.[^\s@]+$') {
        Write-Err "AUTH_SEED_EMAIL ausente o inválido."
        $errors++
    } else {
        Write-Ok "AUTH_SEED_EMAIL configurado ($seedEmail)."
    }

    if ([string]::IsNullOrWhiteSpace($seedPass)) {
        Write-Err "Falta AUTH_SEED_PASSWORD."
        $errors++
    } elseif ((Test-PlaceholderValue $seedPass) -or $seedPass.Length -lt 8) {
        Write-Err "AUTH_SEED_PASSWORD es débil (< 8 caracteres) o conserva un valor de ejemplo."
        $errors++
    } else {
        Write-Ok "AUTH_SEED_PASSWORD configurado (longitud $($seedPass.Length) >= 8)."
    }

    if ([string]::IsNullOrWhiteSpace($seedName)) {
        Write-Err "Falta AUTH_SEED_NAME."
        $errors++
    } else {
        Write-Ok "AUTH_SEED_NAME configurado."
    }

    if ($Mode -eq "cluster" -and $mpiExec -eq "local") {
        Write-Err "Conflicto: AGROCHACO_MPI_EXECUTION=local en .env anula el modo cluster."
        $errors++
    } elseif ($Mode -eq "local" -and $mpiExec -eq "cluster") {
        Write-Err "Conflicto: AGROCHACO_MPI_EXECUTION=cluster requiere docker-compose.hpc-bridge.yml."
        $errors++
    }

    if (-not $cors.Contains("localhost:$fePort") -and -not $cors.Contains("127.0.0.1:$fePort")) {
        Write-Warn "CORS_ALLOW_ORIGINS no incluye http://localhost:$fePort."
    }

    return $errors
}

function Remove-SensitiveText([string[]]$Lines) {
    foreach ($l in $Lines) {
        $redacted = $l -replace '(?i)(Authorization:\s*Bearer\s+)\S+', '${1}[REDACTED]'
        $redacted = $redacted -replace '(?i)(postgresql(?:\+psycopg)?://[^:]+:)[^@]+(@)', '${1}[REDACTED]${2}'
        $redacted = $redacted -replace '(?i)((?:JWT_SECRET_KEY|POSTGRES_PASSWORD|AUTH_SEED_PASSWORD|PASSWORD|SECRET|TOKEN)\s*[:=]\s*)[^\s,;]+', '${1}[REDACTED]'
        $redacted
    }
}
