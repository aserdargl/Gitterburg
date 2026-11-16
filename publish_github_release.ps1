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
    param([string]$Value)
    $python = Join-Path $root ".venv\Scripts\python.exe"
    $identity = & $python -c 'import json,sys; from setup_release_version import normalize_release_version,selected_version_label,artifact_label,installer_basename; v=normalize_release_version(sys.argv[1]); print(json.dumps(dict(version=selected_version_label(sys.argv[1]),tag=artifact_label(v,tag=True),filename=installer_basename(sys.argv[1])+".exe")))' $Value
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
    param([string]$VersionValue, [int]$SequenceValue, [bool]$SilentUpdate)
    $label = ConvertTo-Json -InputObject $VersionValue -Compress
    $text = "Gitterburg $VersionValue setup release.`n`nupdateSequence: $SequenceValue`nreleaseLabel: $label"
    if ($SilentUpdate) { $text += "`nsilentUpdate: 1" }
    if ($ReleaseNotesFile) { $text = (Get-Content -LiteralPath $ReleaseNotesFile -Raw) + "`n`n" + $text }
    return $text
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
$identity = Normalize-Version $Version
$Version = $identity.version
if ($UpdateSequence -lt 0) {
    $UpdateSequence = Read-BuildSequence
}

$installer = if ($InstallerPath) {
    Get-Item -LiteralPath $InstallerPath
} else {
    Get-Item -LiteralPath (Join-Path (Join-Path $root "dist_installer") $identity.filename) -ErrorAction SilentlyContinue
}
if (-not $installer) {
    throw "Installer not found for version $Version. Build setup first."
}

Assert-ReleaseSourceBranch

$gh = Find-GitHubCli
$repoFullName = "$Owner/$Repo"
$tag = $identity.tag
$manifestPath = [IO.Path]::ChangeExtension($installer.FullName, '.update.json')
$silentUpdate = $false
if (Test-Path -LiteralPath $manifestPath) {
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $stream = [IO.File]::OpenRead($installer.FullName)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { $hash = [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '') }
    finally { $algorithm.Dispose(); $stream.Dispose() }
    $silentUpdate = $manifest.silentUpdate -eq 1 -and $manifest.sequence -eq $UpdateSequence -and $manifest.sha256 -eq $hash
}
$notes = Release-Notes $Version $UpdateSequence $silentUpdate

if (-not (Test-GhSuccess @("auth", "status"))) {
    throw "GitHub CLI is not authenticated. Run: gh auth login"
}

if (-not (Test-GhSuccess @("repo", "view", $repoFullName, "--json", "name"))) {
    Write-Host "Creating public release repository $repoFullName..."
    Run-Gh @("repo", "create", $repoFullName, "--public", "--description", "Public setup files for Gitterburg automatic updates.")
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

if ($DeleteOldReleases) {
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

if (Test-GhSuccess @("release", "view", $tag, "--repo", $repoFullName)) {
    Write-Host "Updating release $tag..."
    Run-Gh @("release", "upload", $tag, $installer.FullName, "--repo", $repoFullName, "--clobber")
    Run-Gh @("release", "edit", $tag, "--repo", $repoFullName, "--title", "Gitterburg $Version", "--notes", $notes)
} else {
    Write-Host "Creating release $tag..."
    $args = @(
        "release", "create", $tag, $installer.FullName,
        "--repo", $repoFullName,
        "--title", "Gitterburg $Version",
        "--notes", $notes
    )
    if ($Draft) {
        $args += "--draft"
    }
    Run-Gh $args
}

Write-Host "Uploaded $($installer.FullName)"
Write-Host "Release URL: https://github.com/$repoFullName/releases/tag/$([Uri]::EscapeDataString($tag))"
