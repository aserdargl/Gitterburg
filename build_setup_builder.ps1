param([switch]$UseInstalledDependencies, [switch]$CacheOrcaSlicer, [switch]$CacheSlaSlicers)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Python virtual environment not found at $venvPython"
}

if (-not $UseInstalledDependencies) {
    & $venvPython -c "from build_setup import ensure_build_dependencies; ensure_build_dependencies()"
    if ($LASTEXITCODE -ne 0) {
        throw "Build preparation failed with exit code $LASTEXITCODE"
    }
}

if ($CacheOrcaSlicer) {
    Write-Host "Caching the verified OrcaSlicer runtime for offline installer builds..."
    & $venvPython -c "from setup_orca_runtime import cache_orca_runtime; print(cache_orca_runtime())"
    if ($LASTEXITCODE -ne 0) {
        throw "OrcaSlicer cache preparation failed with exit code $LASTEXITCODE"
    }
}

if ($CacheSlaSlicers) {
    Write-Host "Caching the verified PrusaSlicer and UVtools runtimes for offline installer builds..."
    & $venvPython -c "from setup_sla_runtime import cache_sla_runtimes; print(*cache_sla_runtimes(), sep=chr(10))"
    if ($LASTEXITCODE -ne 0) {
        throw "SLA slicer cache preparation failed with exit code $LASTEXITCODE"
    }
}

$scratchRoot = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd('\')
$buildDir = Join-Path $scratchRoot ("gitterburg-setupmaker-" + [guid]::NewGuid().ToString("N"))
try {
    & $venvPython -m services.qt_widgets_bundle $buildDir --noconfirm --clean --distpath "dist_setup_builder" --workpath $buildDir "SetupBuilder.spec"
    if ($LASTEXITCODE -ne 0) {
        throw "Setup builder build failed with exit code $LASTEXITCODE"
    }
}
finally {
    if (Test-Path -LiteralPath $buildDir) {
        $path = (Resolve-Path -LiteralPath $buildDir).Path
        if ($path.StartsWith(($scratchRoot + '\'), [StringComparison]::OrdinalIgnoreCase)) {
            Get-ChildItem -LiteralPath $path -Force -Recurse |
                ForEach-Object { $_.Attributes = $_.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly) }
            Remove-Item -LiteralPath $path -Recurse -Force
        }
    }
}

Write-Host "Done. Open dist_setup_builder\Gitterburg Setup Builder.exe (named release support included)."
