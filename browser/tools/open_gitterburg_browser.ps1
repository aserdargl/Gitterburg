$ErrorActionPreference = "Stop"

$BrowserAddress = "http://127.0.0.1:8765"
$CapabilitiesAddress = "$BrowserAddress/api/v1/capabilities"
$MaximumReadinessAttempts = 30
$ReadinessDelayMilliseconds = 500
$BrowserRoot = Split-Path -Parent $PSScriptRoot
$ClientRoot = Join-Path $BrowserRoot "client"
$ServerLauncher = Join-Path $PSScriptRoot "start_gitterburg_web.ps1"

& npm.cmd --prefix $ClientRoot run build
if ($LASTEXITCODE -ne 0) {
    throw "The Gitterburg Browser client build failed."
}

& $ServerLauncher
if ($LASTEXITCODE -ne 0) {
    throw "The Gitterburg Browser server could not be started."
}

for ($Attempt = 1; $Attempt -le $MaximumReadinessAttempts; $Attempt++) {
    try {
        Invoke-RestMethod -Uri $CapabilitiesAddress -TimeoutSec 2 | Out-Null
        Start-Process $BrowserAddress
        exit 0
    } catch {
        Start-Sleep -Milliseconds $ReadinessDelayMilliseconds
    }
}

throw "The Gitterburg Browser server did not become ready."
