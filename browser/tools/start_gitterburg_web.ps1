$ErrorActionPreference = "Stop"

$WebPort = 8765
$RequiredApiRevision = 8
$BrowserRoot = Split-Path -Parent $PSScriptRoot
$RepositoryRoot = Split-Path -Parent $BrowserRoot
$PythonExecutable = Join-Path $RepositoryRoot ".venv\Scripts\python.exe"
$ExistingListener = Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1

if ($ExistingListener) {
    $Capabilities = $null
    try {
        $Capabilities = Invoke-RestMethod -Uri "http://127.0.0.1:$WebPort/api/v1/capabilities" -TimeoutSec 3
    } catch {
        $Capabilities = $null
    }
    if ($Capabilities -and [int]$Capabilities.apiRevision -ge $RequiredApiRevision) {
        exit 0
    }
    $ExistingProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($ExistingListener.OwningProcess)"
    if (-not $ExistingProcess.CommandLine.Contains("-m browser.api")) {
        exit 2
    }
    Stop-Process -Id $ExistingListener.OwningProcess -Force
}

if (-not (Test-Path -LiteralPath $PythonExecutable)) {
    exit 1
}

Start-Process `
    -FilePath $PythonExecutable `
    -ArgumentList "-m", "browser.api" `
    -WorkingDirectory $RepositoryRoot `
    -WindowStyle Hidden
