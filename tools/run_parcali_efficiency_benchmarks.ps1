param([string]$Python = 'D:\MySoftware\Gitterburg\.venv\Scripts\python.exe')

$ErrorActionPreference = 'Stop'
$env:GITTERBURG_WORK_DIR = 'D:\GitterburgTemp\tests'
$env:TEMP = $env:GITTERBURG_WORK_DIR
$env:TMP = $env:GITTERBURG_WORK_DIR
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:GITTERBURG_APP_DATA_DIR = 'D:\GitterburgTemp\tests\benchmark-appdata'
$env:GITTERBURG_TEST_ASSET_ROOT = 'D:\MySoftware\Gitterburg'
$env:QT_QPA_PLATFORM = 'offscreen'
$outputDirectory = Join-Path $PSScriptRoot '..\artifacts\parcali-efficiency'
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
