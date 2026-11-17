param([string]$InstallDir = 'C:\Program Files\Gitterburg', [string]$LogPath = '')

$ErrorActionPreference = 'Stop'
$target = [IO.Path]::GetFullPath($InstallDir).TrimEnd('\')
$allowedRoots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
if (-not ($allowedRoots | Where-Object {
    $target.Equals((Join-Path $_ 'Gitterburg'), [StringComparison]::OrdinalIgnoreCase)
})) { throw 'Only the Gitterburg installation under Program Files can be repaired.' }
if (-not (Test-Path -LiteralPath (Join-Path $target 'Gitterburg.exe'))) {
    throw 'Gitterburg.exe was not found.'
}
if ((Get-Item -LiteralPath $target -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'The installation must not be a redirected path.'
}
if (Get-ChildItem -LiteralPath $target -Recurse -Force | Where-Object {
    $_.Attributes -band [IO.FileAttributes]::ReparsePoint
}) { throw 'The installation contains a redirected path.' }
if ($LogPath) { Start-Transcript -LiteralPath $LogPath -Force | Out-Null }
try {
    Get-Acl -LiteralPath (Join-Path $target 'Gitterburg.exe') | Format-List
    # Define inheritable access on the directory, then let every child inherit it.
    & icacls.exe $target /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' /Q
    if ($LASTEXITCODE -ne 0) { throw 'Could not protect the installation directory.' }
    foreach ($child in Get-ChildItem -LiteralPath $target -Force) {
        & icacls.exe $child.FullName /reset /T /Q
        if ($LASTEXITCODE -ne 0) { throw "Could not restore permissions: $($child.FullName)" }
    }
    Get-Acl -LiteralPath (Join-Path $target 'Gitterburg.exe') | Format-List
    Write-Output 'REPAIR_SUCCEEDED'
} finally {
    if ($LogPath) { Stop-Transcript | Out-Null }
}
