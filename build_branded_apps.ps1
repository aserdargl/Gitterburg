$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Project Python was not found: $python"
}

& $python (Join-Path $root "build_branded_apps.py")
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

