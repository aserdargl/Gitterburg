$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Python virtual environment not found at $venvPython"
}

& $venvPython -c "from build_setup import ensure_build_dependencies; ensure_build_dependencies()"
if ($LASTEXITCODE -ne 0) {
    throw "Build dependency installation failed with exit code $LASTEXITCODE"
}

$buildDir = Join-Path $root "build_setup_builder"
$distDir = Join-Path $root "dist_setup_builder"
foreach ($path in @($buildDir, $distDir)) {
    if (Test-Path $path) {
        Get-ChildItem -LiteralPath $path -Force -Recurse -ErrorAction SilentlyContinue |
            ForEach-Object { $_.Attributes = $_.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly) }
        $item = Get-Item -LiteralPath $path -Force
        $item.Attributes = $item.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly)
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction SilentlyContinue
    }
}

& $venvPython -m PyInstaller --noconfirm --clean --distpath "dist_setup_builder" --workpath "build_setup_builder" "SetupBuilder.spec"
if ($LASTEXITCODE -ne 0) {
    throw "Setup builder build failed with exit code $LASTEXITCODE"
}

Write-Host "Done. Setup builder output is in dist_setup_builder."
