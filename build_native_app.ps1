param(
    [string]$OutDir = "",
    [switch]$GuiSubsystem,
    [switch]$SelfTest
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot

if (-not $OutDir) {
    $OutDir = "D:\Temp_Test\Gitterburg_test\temp_test\test_x\gitterburg_x\native_build_x"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

# 1. Locate MSVC & CMake from Visual Studio 2022
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "vswhere.exe not found. Visual Studio 2022 C++ Build Tools are required."
}
$vsRoot = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vsRoot) {
    throw "Visual Studio x64 C++ tools not found."
}
$vcvars = Join-Path $vsRoot "VC\Auxiliary\Build\vcvars64.bat"
& $env:ComSpec /d /c "`"$vcvars`" >nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
    }
}

$cmakeExe = (Get-Command cmake.exe -ErrorAction SilentlyContinue).Source
if (-not $cmakeExe) {
    $cmakeExe = (& $vswhere -latest -products * -find "Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe" | Select-Object -First 1)
}
if (-not $cmakeExe) {
    throw "cmake.exe not found."
}

# 2. Build Rust gitterburg_ffi crate in Release mode
$cargoTarget = Join-Path $OutDir "cargo_target_x"
$env:CARGO_TARGET_DIR = $cargoTarget
Write-Host "[1/4] Building Rust gitterburg_core + gitterburg_ffi (Release)..."
& cargo build --release --manifest-path (Join-Path $RepoRoot "rust\Cargo.toml") -p gitterburg_ffi
if ($LASTEXITCODE -ne 0) {
    throw "Cargo build for gitterburg_ffi failed."
}
$ffiDll = Join-Path $cargoTarget "release\gitterburg_ffi.dll"
$ffiLib = Join-Path $cargoTarget "release\gitterburg_ffi.dll.lib"

# 3. Resolve Qt6 x64 MSVC SDK (env var, standard install, or cached aqtinstall SDK)
$qtSdk = $env:GITTERBURG_QT_SDK
if (-not ($qtSdk -and (Test-Path $qtSdk))) {
    $cachedSdk = "D:\Temp_Test\Gitterburg_test\temp_test\test_x\gitterburg_x\qt_sdk_x\6.11.0\msvc2022_64"
    if (-not (Test-Path (Join-Path $cachedSdk "lib\cmake\Qt6\Qt6Config.cmake"))) {
        Write-Host "[2/4] Fetching official Qt 6.11.0 x64 MSVC2022 qtbase SDK into disposable cache..."
        $qtCacheRoot = "D:\Temp_Test\Gitterburg_test\temp_test\test_x\gitterburg_x\qt_sdk_x"
        New-Item -ItemType Directory -Force -Path $qtCacheRoot | Out-Null
        $uvx = (Get-Command uvx.exe -ErrorAction SilentlyContinue).Source
        if (-not $uvx) { $uvx = "$env:USERPROFILE\.local\bin\uvx.exe" }
        & $uvx --from "git+https://github.com/miurahr/aqtinstall" aqt install-qt windows desktop 6.11.0 win64_msvc2022_64 -O $qtCacheRoot --archives qtbase icu
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to provision Qt 6.11.0 MSVC SDK."
        }
    }
    $qtSdk = $cachedSdk
}

Write-Host "[2/4] Using Qt6 C++ SDK at $qtSdk"
$cmakeQtArgs = @("-DCMAKE_PREFIX_PATH=$qtSdk")
$qtRuntimeBin = Join-Path $qtSdk "bin"
$qtPluginsDir = Join-Path $qtSdk "plugins"

# 4. Configure and build C++20 Qt6 executable
$cmakeBuild = Join-Path $OutDir "cmake_build_x"
$binDir = Join-Path $OutDir "bin_x"
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

$guiFlag = if ($GuiSubsystem) { "ON" } else { "OFF" }
Write-Host "[3/4] Configuring & compiling C++20 GitterburgNative..."
& $cmakeExe -S (Join-Path $RepoRoot "cpp\gitterburg_native") -B $cmakeBuild -G "Ninja" `
    -DCMAKE_BUILD_TYPE=Release `
    "-DGITTERBURG_WIN32_GUI=$guiFlag" `
    "-DGITTERBURG_FFI_LIB=$ffiLib" `
    @cmakeQtArgs
if ($LASTEXITCODE -ne 0) {
    throw "CMake configuration failed."
}

& $cmakeExe --build $cmakeBuild --config Release
if ($LASTEXITCODE -ne 0) {
    throw "C++ compilation failed."
}

# 5. Stage standalone runtime folder
Write-Host "[4/4] Staging native runtime bundle in $binDir..."
Copy-Item -Force (Join-Path $cmakeBuild "GitterburgNative.exe") $binDir
Copy-Item -Force $ffiDll $binDir

foreach ($dllPattern in @("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "icu*.dll", "opengl32sw.dll", "d3dcompiler_*.dll")) {
    Get-ChildItem -Path $qtRuntimeBin -Filter $dllPattern -ErrorAction SilentlyContinue | ForEach-Object {
        Copy-Item -Force $_.FullName $binDir
    }
}

foreach ($plugSub in @("platforms", "styles", "imageformats")) {
    $srcPlug = Join-Path $qtPluginsDir $plugSub
    if (Test-Path $srcPlug) {
        $dstPlug = Join-Path $binDir $plugSub
        New-Item -ItemType Directory -Force -Path $dstPlug | Out-Null
        Copy-Item -Force (Join-Path $srcPlug "*.dll") $dstPlug
    }
}

$exePath = Join-Path $binDir "GitterburgNative.exe"
Write-Host "Built standalone native executable: $exePath"

if ($SelfTest) {
    $env:QT_QPA_PLATFORM = "offscreen"
    $selfTestTmp = Join-Path $OutDir "selftest_tmp_x"
    & $exePath --self-test $selfTestTmp
    if ($LASTEXITCODE -ne 0) {
        throw "GitterburgNative self-test failed."
    }
}
