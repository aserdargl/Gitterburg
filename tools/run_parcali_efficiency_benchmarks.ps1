param([string]$Python = (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'))

$ErrorActionPreference = 'Stop'
$sourceRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$runId = [guid]::NewGuid().ToString('N')
$outputRoot = & $Python -B -c 'from tools.project_test_storage import WINDOWS_TEST_OUTPUT; print(WINDOWS_TEST_OUTPUT)'
if ($LASTEXITCODE -ne 0) { throw 'Could not resolve the test output directory.' }
$outputDirectory = Join-Path (Join-Path $outputRoot 'parcali-efficiency_x') "run-${runId}_x"
$env:GITTERBURG_WORK_DIR = Join-Path $outputDirectory 'work_x'
$env:TEMP = $env:GITTERBURG_WORK_DIR
$env:TMP = $env:GITTERBURG_WORK_DIR
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:GITTERBURG_APP_DATA_DIR = Join-Path $env:GITTERBURG_WORK_DIR 'appdata_x'
$env:GITTERBURG_TEST_ASSET_ROOT = $sourceRoot
$env:QT_QPA_PLATFORM = 'offscreen'
New-Item -ItemType Directory -Force $env:GITTERBURG_WORK_DIR | Out-Null
New-Item -ItemType Directory -Force $outputDirectory | Out-Null

function Invoke-Measurement([string]$Name, [string[]]$Arguments) {
    $rows = & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Benchmark $Name failed ($LASTEXITCODE)" }
    $path = Join-Path $outputDirectory "$Name.json"
    [System.IO.File]::WriteAllText($path, ($rows -join "`n"), [System.Text.UTF8Encoding]::new($false))
    Write-Output "Completed $Name"
}

foreach ($variant in @('before', 'after')) {
    foreach ($length in @(16, 32)) {
        foreach ($run in @(1, 2)) {
            $benchmarkArguments = @('tools/benchmark_bounded_parallel.py', '--length', "$length", '--workers', '6')
            if ($variant -eq 'before') { $benchmarkArguments += '--baseline' }
            Invoke-Measurement "generation-$length-$variant-$run" $benchmarkArguments
        }
    }
    foreach ($operation in @('display', 'export')) {
        foreach ($run in @(1, 2)) {
            $benchmarkArguments = @('tools/benchmark_parcali_efficiency.py', $operation)
            if ($variant -eq 'before') { $benchmarkArguments += '--baseline' }
            Invoke-Measurement "$operation-$variant-$run" $benchmarkArguments
        }
    }
}
foreach ($operation in @('actors', 'seams')) {
    foreach ($run in @(1, 2)) {
        Invoke-Measurement "$operation-$run" @('tools/benchmark_parcali_efficiency.py', $operation)
    }
}
Write-Output "Reports: $outputDirectory"
