param([string[]]$ParentOrigins = @('http://127.0.0.1:5174', 'http://127.0.0.1:5176', 'http://127.0.0.1:5177'))

$ErrorActionPreference = 'Stop'
$labRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runtimeDir = Join-Path $labRoot 'code-lab-runtime'
$runDir = Join-Path $labRoot '.run'
$nodeExe = (Get-Command node.exe -ErrorAction Stop).Source
$runtimeUrl = 'http://127.0.0.1:5175'
$requestedParents = @($ParentOrigins | Sort-Object -Unique)
foreach ($origin in $requestedParents) {
    $uri = [Uri]$origin
    if ($uri.Scheme -ne 'http' -or $uri.Host -notin @('127.0.0.1', 'localhost') -or $uri.GetLeftPart([UriPartial]::Authority) -ne $origin) {
        throw "Expected exact local frontend origin: $origin"
    }
}

try { $existing = Invoke-RestMethod "$runtimeUrl/config.json" -TimeoutSec 2 } catch { $existing = $null }
if ($existing) {
    $missing = @($requestedParents | Where-Object { $_ -notin $existing.parents })
    if (-not $missing.Count) {
        Write-Host "Code Lab runtime: $runtimeUrl (already running)"
        return
    }
    # Port fallback can introduce a new frontend origin. Only restart a process
    # whose executable, timestamp and project match our own saved identity.
    try {
        $record = Get-Content -LiteralPath (Join-Path $runDir 'code-lab-runtime.pid.json') -Raw | ConvertFrom-Json
        $managed = Get-Process -Id ([int]$record.id) -ErrorAction Stop
        if ($record.projectRoot -ine $labRoot -or $managed.Path -ine $nodeExe -or $managed.StartTime.ToUniversalTime().Ticks -ne [long]$record.startedUtcTicks) {
            throw 'Process identity does not match.'
        }
        $managed.Kill()
        if (-not $managed.WaitForExit(3000)) { throw 'Runtime did not stop.' }
    } catch {
        throw "Cannot safely restart the runtime for $($missing -join ', '): $($_.Exception.Message)"
    }
    $existing = $null
}

if (-not (Test-Path -LiteralPath (Join-Path $runtimeDir 'node_modules/vite/bin/vite.js'))) {
    throw 'Code Lab dependencies are missing. Run npm --prefix code-lab-runtime ci --ignore-scripts, then restart.'
}
Push-Location $runtimeDir
try {
    & $nodeExe 'scripts/copy-python.mjs'
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare Python runtime assets.' }
    & $nodeExe 'node_modules/vite/bin/vite.js' build
    if ($LASTEXITCODE -ne 0) { throw 'Could not build Code Lab runtime.' }
} finally { Pop-Location }

New-Item -ItemType Directory -Path $runDir -Force | Out-Null
$oldParents = $env:CODE_LAB_PARENT_ORIGINS
$oldPort = $env:CODE_LAB_PORT
$oldHost = $env:CODE_LAB_HOST
$runtimeProcess = $null
try {
    $env:CODE_LAB_PARENT_ORIGINS = $requestedParents -join ','
    $env:CODE_LAB_PORT = '5175'
    $env:CODE_LAB_HOST = '127.0.0.1'
    $runtimeProcess = Start-Process -FilePath $nodeExe -ArgumentList @((Join-Path $runtimeDir 'server.mjs')) -WorkingDirectory $runtimeDir -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runDir 'code-lab-runtime.stdout.log') -RedirectStandardError (Join-Path $runDir 'code-lab-runtime.stderr.log')
    @{ id = $runtimeProcess.Id; startedUtcTicks = $runtimeProcess.StartTime.ToUniversalTime().Ticks; url = $runtimeUrl; projectRoot = $labRoot } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runDir 'code-lab-runtime.pid.json')
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ($runtimeProcess.HasExited) { throw 'Code Lab runtime exited; see .run/code-lab-runtime.stderr.log.' }
        try {
            $config = Invoke-RestMethod "$runtimeUrl/config.json" -TimeoutSec 1
            if (@($requestedParents | Where-Object { $_ -notin $config.parents }).Count -eq 0) {
                Write-Host "Code Lab runtime: $runtimeUrl"
                return
            }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    throw 'Code Lab runtime did not become ready; see .run/code-lab-runtime.stderr.log.'
} catch {
    if ($runtimeProcess -and -not $runtimeProcess.HasExited) { $runtimeProcess.Kill() }
    throw
} finally {
    $env:CODE_LAB_PARENT_ORIGINS = $oldParents
    $env:CODE_LAB_PORT = $oldPort
    $env:CODE_LAB_HOST = $oldHost
}
