$ErrorActionPreference = "Stop"

$RepoName = "Gitterburg"
$RemoteName = "origin"
$RemoteUrl = "https://github.com/aserdargl/Gitterburg.git"
$DefaultBranch = "main"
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
    $currentUrl = git remote get-url $RemoteName 2>$null
    if ($LASTEXITCODE -ne 0) {
        Invoke-CheckedCommand "git" @("remote", "add", $RemoteName, $RemoteUrl)
        return
    }
    if ($currentUrl -ne $RemoteUrl) {
        Invoke-CheckedCommand "git" @("remote", "set-url", $RemoteName, $RemoteUrl)
    }
}

<#
.SYNOPSIS
Checks out the default branch without losing local changes.
#>
function Set-DefaultBranch {
    $branch = git branch --show-current
    if ($branch -eq $DefaultBranch) {
        return
    }
    $exists = git branch --list $DefaultBranch
    if ([string]::IsNullOrWhiteSpace($exists)) {
        Invoke-CheckedCommand "git" @("switch", "-c", $DefaultBranch)
        return
    }
    Invoke-CheckedCommand "git" @("switch", $DefaultBranch)
}

<#
.SYNOPSIS
Runs the repository test suite when the virtual environment exists.
#>
function Invoke-Tests {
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
    $answer = Read-Host "$Prompt [$YesAnswer/n]"
    return $answer -eq $YesAnswer
}

Assert-CommandExists "git"
Set-GitterburgRemote

Write-Host ""
Write-Host "Export target: $RemoteUrl"
Write-Host ""
git status --short --branch

if (-not (Test-HasChanges)) {
    Write-Host "No changes to export."
    exit 0
}

if (-not (Confirm-Step "Export these changes to GitHub")) {
    Write-Host "Export cancelled before staging."
    exit 0
}

Set-DefaultBranch
Invoke-Tests

$commitMessage = Read-Host "Commit message"
if ([string]::IsNullOrWhiteSpace($commitMessage)) {
    $commitMessage = "Export Gitterburg project"
}

New-ExportCommit $commitMessage

if (-not (Confirm-Step "Push branch $DefaultBranch to GitHub")) {
    Write-Host "Commit created, push cancelled."
    exit 0
}

Invoke-CheckedCommand "git" @("push", "-u", $RemoteName, $DefaultBranch)
Write-Host "Export completed for $RepoName."
