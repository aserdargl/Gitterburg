param(
    [string]$Owner = "aserdargl",
    [string]$Repo = "Gitterburg-Releases",
    [string]$Version = "",
    [string]$InstallerPath = "",
    [string]$ReleaseNotesFile = "",
    [int]$UpdateSequence = -1,
    [switch]$Draft,
    [switch]$DeleteOldReleases
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

function Find-GitHubCli {
    $candidates = @(
        (Get-Command gh -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        "C:\Program Files\GitHub CLI\gh.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\GitHub CLI\gh.exe")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }
    throw "GitHub CLI (gh) is not installed. Install it and run: gh auth login"
}

function Run-Gh {
    param([string[]]$GhArgs)
    & $gh @GhArgs
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI command failed: gh $($GhArgs -join ' ')"
    }
}

function Normalize-Version {
    param([string]$Value, [int]$Sequence)
    $python = Join-Path $root ".venv\Scripts\python.exe"
    # Windows PowerShell 5.1 drops embedded double quotes from native arguments, so the
    # label travels through the environment and the inline code avoids double quotes.
    $previousLabel = $env:GITTERBURG_RELEASE_LABEL
    $env:GITTERBURG_RELEASE_LABEL = $Value
    try {
        $identity = & $python -c 'import json,os,sys; from setup_release_version import release_identity; print(json.dumps(release_identity(os.environ[''GITTERBURG_RELEASE_LABEL''], int(sys.argv[1]))))' $Sequence
    } finally {
        $env:GITTERBURG_RELEASE_LABEL = $previousLabel
    }
    if ($LASTEXITCODE -ne 0) { throw "Invalid release name." }
    return ($identity | ConvertFrom-Json)
}

function Read-BuildSequence {
    $sequencePath = Join-Path $root "build_sequence.txt"
    if (-not (Test-Path -LiteralPath $sequencePath)) {
        return 0
    }
    $text = Get-Content -LiteralPath $sequencePath -Raw
    if ($text -match "\d+") {
        return [int]$Matches[0]
    }
    return 0
}

function Release-Notes {
    param([string]$VersionValue, [int]$SequenceValue, [bool]$SilentUpdate, [string]$InstallerHash)
    $label = ConvertTo-Json -InputObject $VersionValue -Compress
    $text = "updateSequence: $SequenceValue`nreleaseLabel: $label"
    if ($InstallerHash) { $text += "`ninstallerSha256: $InstallerHash" }
    if ($SilentUpdate) { $text += "`nsilentUpdate: 1" }
    $text += "`n`nGitterburg $VersionValue setup release."
    if ($ReleaseNotesFile) {
        $userNotes = Get-Content -LiteralPath $ReleaseNotesFile -Raw
        if ($userNotes -match '(?m)^\s*(?:updateSequence|releaseLabel|installerSha256|silentUpdate)\s*:') {
            throw "Release notes contain a reserved updater metadata field."
        }
        $text += "`n`n" + $userNotes
    }
    return $text
}

function Assert-CurrentReleaseSequence {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    & $python -c 'import sys; from build_setup import require_current_release_sequence; require_current_release_sequence(sys.argv[1],sys.argv[2],int(sys.argv[3]))' $gh $repoFullName $UpdateSequence
    if ($LASTEXITCODE -ne 0) { throw "Could not validate the update sequence before publishing." }
}

function Read-ReleaseSourceBranch {
    $configPath = Join-Path $root "update_publish_config.json"
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    return [string]$config.release_source_branch
}

function Assert-ReleaseSourceBranch {
    $requiredBranch = Read-ReleaseSourceBranch
    $currentBranch = (& git branch --show-current).Trim()
    if ($LASTEXITCODE -ne 0 -or $currentBranch -ne $requiredBranch) {
        throw "GitHub releases must be published from branch '$requiredBranch', not '$currentBranch'."
    }
}

function Test-GhSuccess {
    param([string[]]$GhArgs)
    try {
        $previousPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $gh @GhArgs *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

if (-not $Version) {
    $Version = (Get-Content -LiteralPath (Join-Path $root "version.txt") -Raw).Trim()
}
if (-not $Version) {
    throw "Version is empty."
}
if ($UpdateSequence -lt 0) {
    $UpdateSequence = Read-BuildSequence
}
$identity = Normalize-Version $Version $UpdateSequence
$Version = $identity.version

$installer = if ($InstallerPath) {
    Get-Item -LiteralPath $InstallerPath
} else {
    $config = Get-Content -LiteralPath (Join-Path $root "update_publish_config.json") -Raw | ConvertFrom-Json
    $driveInstaller = Join-Path $config.publish_dir $identity.filename
    if (Test-Path -LiteralPath $driveInstaller -PathType Leaf) {
        Get-Item -LiteralPath $driveInstaller
    } else {
        Get-Item -LiteralPath (Join-Path (Join-Path $root "dist_installer") $identity.filename) -ErrorAction SilentlyContinue
    }
}
if (-not $installer) {
    throw "Installer not found for version $Version. Build setup first."
}

Write-Host "Installer ready: $($installer.FullName)"
Assert-ReleaseSourceBranch

$gh = Find-GitHubCli
$repoFullName = "$Owner/$Repo"
$tag = $identity.tag
$manifestPath = [IO.Path]::ChangeExtension($installer.FullName, '.update.json')
$hash = (Get-FileHash -LiteralPath $installer.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$silentUpdate = $false
if (Test-Path -LiteralPath $manifestPath) {
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $silentUpdate = $manifest.silentUpdate -eq 1 -and $manifest.sequence -eq $UpdateSequence -and $manifest.sha256 -eq $hash
}
if ($silentUpdate) {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    & $python -c 'import sys; from pathlib import Path; from build_setup import verify_setup_tk_data; verify_setup_tk_data(Path(sys.argv[1]))' $installer.FullName
    if ($LASTEXITCODE -ne 0) { throw "Setup wizard validation failed. Rebuild setup before publishing." }
}
$notes = Release-Notes $Version $UpdateSequence $silentUpdate $hash

if (-not (Test-GhSuccess @("auth", "status"))) {
    throw "GitHub CLI is not authenticated. Run: gh auth login"
}

if (-not (Test-GhSuccess @("repo", "view", $repoFullName, "--json", "name"))) {
    Write-Host "Creating public release repository $repoFullName..."
    Run-Gh @("repo", "create", $repoFullName, "--public", "--description", "Public setup files for Gitterburg automatic updates.")
}

if (-not $Draft) {
    Assert-CurrentReleaseSequence
}

if (-not (Test-GhSuccess @("api", "repos/$repoFullName/contents/README.md"))) {
    Write-Host "Initializing README.md in $repoFullName..."
    $readmeText = "# Gitterburg Releases`n`nPublic setup files for Gitterburg automatic updates.`n"
    $readmeBase64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($readmeText))
    $payload = @{
        message = "Initialize release repository"
        content = $readmeBase64
    } | ConvertTo-Json -Compress
    $payloadPath = Join-Path $env:TEMP "Gitterburg-Releases-README-payload.json"
    Set-Content -LiteralPath $payloadPath -Value $payload -Encoding UTF8
    Run-Gh @("api", "repos/$repoFullName/contents/README.md", "--method", "PUT", "--input", $payloadPath)
    Remove-Item -LiteralPath $payloadPath -Force -ErrorAction SilentlyContinue
}

$staging = Join-Path ([IO.Path]::GetTempPath()) ("gitterburg-release-" + [Guid]::NewGuid())
$asset = Join-Path $staging $identity.asset
New-Item -ItemType Directory -Path $staging | Out-Null
try {
    try {
        New-Item -ItemType HardLink -Path $asset -Target $installer.FullName | Out-Null
    } catch {
        Copy-Item -LiteralPath $installer.FullName -Destination $asset
    }
    $releaseOptions = @("--repo", $repoFullName, "--title", "Gitterburg $Version", "--notes", $notes)
    if (Test-GhSuccess @("release", "view", $tag, "--repo", $repoFullName)) {
        Write-Host "Updating release $tag..."
        Run-Gh @("release", "upload", $tag, $asset, "--repo", $repoFullName, "--clobber")
    } else {
        Write-Host "Creating release $tag..."
        Run-Gh (@("release", "create", $tag, $asset) + $releaseOptions + "--draft")
    }
    if (-not $Draft) {
        Assert-CurrentReleaseSequence
        $releaseOptions += @("--latest", "--draft=false")
    }
    Run-Gh (@("release", "edit", $tag) + $releaseOptions)
} finally {
    if (Test-Path -LiteralPath $asset) { Remove-Item -LiteralPath $asset -Force }
    Remove-Item -LiteralPath $staging
}

if ($DeleteOldReleases -and -not $Draft) {
    Write-Host "Deleting old GitHub releases except $tag..."
    $releaseJson = & $gh release list --repo $repoFullName --limit 100 --json tagName
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI command failed: gh release list --repo $repoFullName --limit 100 --json tagName"
    }
    $releases = @()
    if ($releaseJson) {
        $releases = $releaseJson | ConvertFrom-Json
    }
    foreach ($release in @($releases)) {
        $oldTag = [string]$release.tagName
        if (-not $oldTag -or $oldTag -eq $tag) {
            continue
        }
        Write-Host "Deleting release $oldTag..."
        Run-Gh @("release", "delete", $oldTag, "--repo", $repoFullName, "--yes", "--cleanup-tag")
    }
}

Write-Host "Uploaded $($installer.FullName)"
Write-Host "Release URL: https://github.com/$repoFullName/releases/tag/$([Uri]::EscapeDataString($tag))"
