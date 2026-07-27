param(
    [Parameter(Mandatory = $true)]
    [string]$Python,
    [Parameter(Mandatory = $true)]
    [string]$Manifest
)

$ErrorActionPreference = "Stop"
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
$component = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"

if (-not (Test-Path -LiteralPath $vswhere)) {
    throw "Visual Studio locator was not found: $vswhere"
}

$installations = & $vswhere -products * -requires $component -property installationPath
$toolsets = foreach ($installation in $installations) {
    Get-ChildItem -LiteralPath (Join-Path $installation "VC\Tools\MSVC") -Directory |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "lib\x64\libcmt.lib") }
}
$toolset = $toolsets | Sort-Object Name -Descending | Select-Object -First 1

if ($null -eq $toolset) {
    throw "A complete x64 MSVC static runtime was not found."
}

$installation = Split-Path (Split-Path (Split-Path (Split-Path $toolset.FullName)))
$vsDevCmd = Join-Path $installation "Common7\Tools\VsDevCmd.bat"
$toolBin = Join-Path $toolset.FullName "bin\HostX64\x64"
$pythonDir = Split-Path -Parent $Python
$command = @(
    "call `"$vsDevCmd`" -arch=x64 -host_arch=x64 >nul",
    "set `"PATH=$toolBin;$pythonDir;%PATH%`"",
    "set `"PYO3_PYTHON=$Python`"",
    "set `"PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1`"",
    "set `"RUSTFLAGS=-C target-feature=+crt-static`"",
    "`"$Python`" -m maturin develop --release --manifest-path `"$Manifest`""
) -join " && "

& $env:COMSPEC /d /s /c $command
if ($LASTEXITCODE -ne 0) {
    throw "Rust acceleration build failed with exit code $LASTEXITCODE"
}
