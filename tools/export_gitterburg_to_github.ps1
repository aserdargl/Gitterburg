param(
    [switch] $NonInteractive,
    [switch] $SkipTests,
    [string] $CommitMessage = "Back up Gitterburg project to main"
)

$ErrorActionPreference = "Stop"

$RepoName = "Gitterburg"
$RemoteName = "origin"
$RemoteUrl = "https://github.com/aserdargl/Gitterburg.git"
$DefaultBranch = "main"
$PushReference = "HEAD:refs/heads/$DefaultBranch"
$FallbackBranchPrefix = "codex/github-export-"
$LockedBranchError = "Cannot change this locked branch"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepositoryRoot
$PythonPath = ".\.venv\Scripts\python.exe"
$TestCommand = @("-m", "pytest", "tests")
$PytestCheckCommand = @("-m", "pytest", "--version")
$PipInstallPytestCommand = @("-m", "pip", "install", "pytest")
$YesAnswer = "Y"
$SkipAnswer = "S"
$ContinueAnswer = "C"

<#
.SYNOPSIS
Stops the export when a required command is missing.
#>
function Assert-CommandExists {
    param([string] $CommandName)
    if (-not (Get-Command $CommandName -ErrorAction SilentlyContinue)) {
        throw "$CommandName is required before exporting $RepoName."
    }
}

<#
.SYNOPSIS
Runs a native command and stops if it fails.
#>
function Invoke-CheckedCommand {
    param([string] $CommandName, [string[]] $Arguments)
    & $CommandName @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$CommandName failed with exit code $LASTEXITCODE."
    }
}

<#
.SYNOPSIS
Runs a native command and returns true when it succeeds.
#>
function Test-CommandSucceeds {
    param([string] $CommandName, [string[]] $Arguments)
    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $CommandName @Arguments *> $null
        return $LASTEXITCODE -eq 0
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
}

<#
.SYNOPSIS
Returns true when the working tree has files to export.
#>
function Test-HasChanges {
    $status = git status --porcelain
    return -not [string]::IsNullOrWhiteSpace($status)
}

<#
.SYNOPSIS
Ensures the GitHub remote points to the Gitterburg repository.
#>
function Set-GitterburgRemote {
    $remotes = @(git remote)
    if ($RemoteName -notin $remotes) {
        Invoke-CheckedCommand "git" @("remote", "add", $RemoteName, $RemoteUrl)
        return
    }
    $currentUrl = git remote get-url $RemoteName
    if ($currentUrl -ne $RemoteUrl) {
        Invoke-CheckedCommand "git" @("remote", "set-url", $RemoteName, $RemoteUrl)
    }
}

<#
.SYNOPSIS
Runs the repository test suite when the virtual environment exists.
#>
function Invoke-Tests {
    if ($SkipTests) {
        Write-Host "Tests skipped by explicit command-line option."
        return
    }
    if (-not (Test-Path $PythonPath)) {
        Write-Host "Virtual environment not found; skipping tests."
        return
    }
    if (-not (Test-CommandSucceeds $PythonPath $PytestCheckCommand)) {
        if (-not (Resolve-MissingPytest)) {
            return
        }
    }
    & $PythonPath @TestCommand
    if ($LASTEXITCODE -eq 0) {
        return
    }
    Resolve-FailedTests
}

<#
.SYNOPSIS
Installs pytest or returns false when the user explicitly skips tests.
#>
function Resolve-MissingPytest {
    if ($NonInteractive) { throw "pytest is missing; install it before exporting." }
    Write-Host "pytest is not installed in the virtual environment."
    $answer = Read-Host "Install pytest now, or skip tests? [$YesAnswer/$SkipAnswer]"
    if ($answer -eq $SkipAnswer) {
        Write-Host "Tests skipped by user."
        return $false
    }
    if ($answer -ne $YesAnswer) {
        throw "Export cancelled because pytest is missing."
    }
    Invoke-CheckedCommand $PythonPath $PipInstallPytestCommand
    return $true
}

<#
.SYNOPSIS
Continues after failed tests only when the user explicitly confirms it.
#>
function Resolve-FailedTests {
    if ($NonInteractive) { throw "Export cancelled because tests failed." }
    Write-Host "Tests failed. Export should normally stop here."
    $answer = Read-Host "Continue export anyway, or cancel? [$ContinueAnswer/n]"
    if ($answer -eq $ContinueAnswer) {
        Write-Host "Continuing export with failing tests by user confirmation."
        return
    }
    throw "Export cancelled because tests failed."
}

<#
.SYNOPSIS
Stages all current changes and creates a commit.
#>
function New-ExportCommit {
    param([string] $Message)
    Invoke-CheckedCommand "git" @("add", "-A")
    Invoke-CheckedCommand "git" @("commit", "-m", $Message)
}

<#
.SYNOPSIS
Asks for a yes/no confirmation and returns true for yes.
#>
function Confirm-Step {
    param([string] $Prompt)
    if ($NonInteractive) { return $true }
    $answer = Read-Host "$Prompt [$YesAnswer/n]"
    return $answer -eq $YesAnswer
}

<#
.SYNOPSIS
Exports to a backup branch when GitHub has locked main.
#>
function Push-Export {
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { $output = & git push $RemoteName $PushReference 2>&1; $pushExitCode = $LASTEXITCODE }
    finally { $ErrorActionPreference = $previousPreference }
    $output | ForEach-Object { Write-Host $_ }
    if ($pushExitCode -eq 0) { return }
    if (($output | Out-String) -notmatch [regex]::Escape($LockedBranchError)) {
        throw "GitHub export push failed with exit code $pushExitCode."
    }
    $backupBranch = $FallbackBranchPrefix + (git rev-parse --short HEAD)
    Invoke-CheckedCommand "git" @("push", $RemoteName, "HEAD:refs/heads/$backupBranch")
    Write-Host "Main is locked. Project uploaded to $backupBranch for review."
}

Assert-CommandExists "git"
Set-GitterburgRemote

Write-Host ""
Write-Host "Backup target: $RemoteUrl ($DefaultBranch only)"
Write-Host ""
git status --short --branch

if (Test-HasChanges) {
    if (-not (Confirm-Step "Back up all project changes to GitHub main")) {
        Write-Host "Backup cancelled before staging."
        exit 0
    }
    Invoke-Tests
    if (-not $NonInteractive) { $CommitMessage = Read-Host "Commit message" }
    if ([string]::IsNullOrWhiteSpace($CommitMessage)) {
        $CommitMessage = "Back up Gitterburg project to main"
    }
    New-ExportCommit $CommitMessage
}
else {
    Write-Host "No new local changes; the current commit will still be exported to main."
}

if (-not (Confirm-Step "Push the current project to GitHub main")) {
    Write-Host "Backup push cancelled."
    exit 0
}

Push-Export
Write-Host "Backup completed."
