$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Python virtual environment not found at $venvPython"
}

& $venvPython -c "from build_setup import ensure_build_dependencies, read_version, synchronize_version_mirrors, version_file_value; synchronize_version_mirrors(version_file_value(read_version())); ensure_build_dependencies()"
if ($LASTEXITCODE -ne 0) {
    throw "Build preparation failed with exit code $LASTEXITCODE"
}

$buildDir = Join-Path $root "build_setup_builder"
$distDir = Join-Path $root "dist_setup_builder"
foreach ($path in @($buildDir)) {
    $resolvedTarget = [IO.Path]::GetFullPath($path)
    $workspacePrefix = [IO.Path]::GetFullPath($root).TrimEnd('\') + '\'
    if (-not $resolvedTarget.StartsWith($workspacePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Build target is outside the project: $resolvedTarget"
    }
    if (Test-Path -LiteralPath $resolvedTarget) {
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

Write-Host "Done. Open dist_setup_builder\Gitterburg Setup Builder.exe (named release support included)."
