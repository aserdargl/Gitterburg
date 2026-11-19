param([switch]$ValidateOnly)

$ErrorActionPreference = 'Stop'
$installDir = $PSScriptRoot
$application = Join-Path $installDir 'Gitterburg.exe'
$statePath = Join-Path $installDir 'update_state.json'
$cache = Join-Path $installDir '.updates'
$feed = 'https://api.github.com/repos/aserdargl/Gitterburg-Releases/releases/latest'
$assetPrefix = 'https://github.com/aserdargl/Gitterburg-Releases/releases/download/'
$headers = @{ 'User-Agent' = 'Gitterburg-Updater'; Accept = 'application/vnd.github+json' }

function Test-ApplicationRunning {
    # Also wait for workers and other installations; never stop user processes.
    return $null -ne (Get-Process -Name Gitterburg -ErrorAction SilentlyContinue | Select-Object -First 1)
}

function Get-InstallerHash {
    param([string]$Path)
    $stream = [IO.File]::OpenRead($Path)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '')
    } finally {
        $algorithm.Dispose()
        $stream.Dispose()
    }
}

function Restore-InstallationInheritance {
    # Moved update files retain staging ACLs until reset under the protected root.
    foreach ($child in Get-ChildItem -LiteralPath $installDir -Force) {
        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Installed paths must not be junctions or symbolic links.'
        }
        & icacls.exe $child.FullName /reset /T /Q | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Could not restore installed file access: $($child.Name)" }
    }
}

function Invoke-AutomaticUpdate {
    if (-not (Test-Path -LiteralPath $application) -or -not (Test-Path -LiteralPath $statePath)) { return }
    foreach ($protectedPath in @($installDir, $statePath, $cache)) {
        if ((Test-Path -LiteralPath $protectedPath) -and
            ((Get-Item -LiteralPath $protectedPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Update paths must not be junctions or symbolic links.'
        }
    }
    $current = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    $release = Invoke-RestMethod -Uri $feed -Headers $headers -TimeoutSec 30
    if ($release.draft -or $release.prerelease) { return }
    if ($release.body -notmatch '(?m)^silentUpdate:\s*1\s*$') { return }
    if ($release.body -notmatch 'updateSequence\s*:\s*(\d+)') { return }
    $sequence = [int]$Matches[1]
    if ($sequence -le [int]$current.sequence) { return }
    $candidates = @($release.assets | Where-Object {
        (!$_.state -or $_.state -eq 'uploaded') -and $_.name -match '\.exe\z'
    })
    $declarations = [regex]::Matches($release.body, '(?im)^installerSha256:[ \t]*([^\r\n]*)')
    $asset = $null
    if ($declarations.Count) {
        $digest = $declarations[$declarations.Count - 1].Groups[1].Value.Trim()
        if ($digest -match '\A[a-f0-9]{64}\z') {
            $asset = $candidates | Where-Object { $_.digest -eq "sha256:$digest" } | Select-Object -First 1
        }
    } elseif ($candidates.Count -eq 1) {
        $asset = $candidates[0]
    }
    if (-not $asset -or $asset.digest -notmatch '\Asha256:[a-f0-9]{64}\z' -or
        -not ([string]$asset.browser_download_url).StartsWith($assetPrefix, [StringComparison]::Ordinal)) {
        throw 'No verified silent-update installer is available.'
    }
    New-Item -ItemType Directory -Path $cache -Force | Out-Null
    $installer = Join-Path $cache 'setup.exe'
    foreach ($downloadPath in @($installer, "$installer.part")) {
        if ((Test-Path -LiteralPath $downloadPath) -and
            ((Get-Item -LiteralPath $downloadPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Download paths must not be junctions or symbolic links.'
        }
    }
    $expectedHash = $asset.digest.Substring(7)
    if (-not (Test-Path -LiteralPath $installer) -or (Get-InstallerHash $installer) -ne $expectedHash) {
        $partial = "$installer.part"
        Invoke-WebRequest -Uri $asset.browser_download_url -Headers $headers -OutFile $partial -UseBasicParsing -TimeoutSec 1800
        if ((Get-InstallerHash $partial) -ne $expectedHash) {
            Remove-Item -LiteralPath $partial -Force
            throw 'Installer SHA-256 verification failed.'
        }
        Move-Item -LiteralPath $partial -Destination $installer -Force
    }
    # A bounded wait leaves the verified download for the next scheduled run.
    $deadline = (Get-Date).AddHours(24)
    while (Test-ApplicationRunning) {
        if ((Get-Date) -ge $deadline) { return }
        Start-Sleep -Seconds 5
    }
    $arguments = '--silent-update "{0}"' -f $installDir
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Silent setup failed: $($process.ExitCode)" }
    Restore-InstallationInheritance
    # The installer writes its own embedded sequence only after replacement succeeds.
    Remove-Item -LiteralPath $installer -Force
}

if ($ValidateOnly) { return }
$mutex = New-Object System.Threading.Mutex($false, 'Global\GitterburgAutomaticUpdate')
$locked = $false
try {
    $locked = $mutex.WaitOne(0)
    if ($locked) { Invoke-AutomaticUpdate }
} catch {
    $_ | Out-String | Set-Content -LiteralPath (Join-Path $installDir 'update_error.log') -Encoding UTF8
    exit 1
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
