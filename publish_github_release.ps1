param(
    [string]$Owner = "aserdargl",
    [string]$Repo = "Gitterburg-Releases",
    [string]$Version = "",
    [string]$InstallerPath = "",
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

$installer = if ($InstallerPath) {
    Get-Item -LiteralPath $InstallerPath
} else {
    Get-ChildItem -LiteralPath (Join-Path $root "dist_installer") -Filter "V$Version SetUp_Gitterburg.exe" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
}
if (-not $installer) {
    throw "Installer not found for version $Version. Build setup first."
}


$gh = Find-GitHubCli
$repoFullName = "$Owner/$Repo"
$tag = "v$Version"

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
} else {
    Write-Host "Creating release $tag..."
    $args = @(
        "release", "create", $tag, $installer.FullName,
        "--repo", $repoFullName,
        "--title", "Gitterburg $Version",
        "--notes", "Gitterburg $Version setup release."
    )
    if ($Draft) {
        $args += "--draft"
    }
    Run-Gh $args
}

Write-Host "Uploaded $($installer.FullName)"
Write-Host "Release URL: https://github.com/$repoFullName/releases/tag/$tag"
