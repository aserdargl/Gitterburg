$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Python virtual environment not found at $venvPython"
}

$buildDir = Join-Path $root "build_setup_builder"
$distDir = Join-Path $root "dist_setup_builder"
foreach ($path in @($buildDir, $distDir)) {
    if (Test-Path $path) {
        attrib -R "$path\*" /S /D 2>$null
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction SilentlyContinue
    }
}

& $venvPython -m PyInstaller --noconfirm --clean --distpath "dist_setup_builder" --workpath "build_setup_builder" "SetupBuilder.spec"
if ($LASTEXITCODE -ne 0) {
    throw "Setup builder build failed with exit code $LASTEXITCODE"
}

Write-Host "Done. Setup builder output is in dist_setup_builder."
