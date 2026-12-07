param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$')]
    [string]$Repository
)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw 'Install GitHub CLI and run gh auth login, then run this script again.'
}
gh auth status
if ($LASTEXITCODE -ne 0) { throw 'GitHub CLI authentication is required.' }
python scripts/package.py --check-only
if ($LASTEXITCODE -ne 0) { throw 'Publication checks failed.' }
$TrackedFiles = @(git ls-files)
if ($LASTEXITCODE -ne 0) { throw 'Run from the prepared Git repository.' }
if ($TrackedFiles | Where-Object { $_ -match '(^|/)\.env$|^runs/|^\.venv/|^tmp/' }) {
    throw 'A private runtime path is tracked. Review it before publication.'
}
$DirtyFiles = @(git status --porcelain)
if ($DirtyFiles.Count -gt 0) { throw 'Review and commit the prepared files before publication.' }
$RemoteUrl = "https://github.com/$Repository.git"
$Remotes = @(git remote)
$CurrentRemote = $null
if ($Remotes -contains 'origin') { $CurrentRemote = git remote get-url origin }
if ($CurrentRemote -and $CurrentRemote -ne $RemoteUrl) {
    throw "Existing origin differs from requested repository. No remote was changed."
}
$SavedErrorPreference = $ErrorActionPreference
try {
    # A missing repository is an expected native-command result on first publication.
    $ErrorActionPreference = 'Continue'
    gh repo view $Repository --json nameWithOwner,visibility 2>$null
    $RepositoryExists = $LASTEXITCODE -eq 0
} finally { $ErrorActionPreference = $SavedErrorPreference }
if (-not $RepositoryExists) {
    gh repo create $Repository --public --description "GreenButWrong: investigate, approve and verify recovery of silent Airflow data failures."
    if ($LASTEXITCODE -ne 0) { throw 'Repository creation failed.' }
}
$Visibility = gh repo view $Repository --json visibility --jq .visibility
if ($Visibility -ne 'PUBLIC') { throw 'The target exists but is not public. No visibility change was made.' }
if (-not $CurrentRemote) { git remote add origin $RemoteUrl }
git push -u origin HEAD:main
if ($LASTEXITCODE -ne 0) { throw 'Push failed. No force push was attempted; inspect the remote history.' }
Write-Output "Published: https://github.com/$Repository"
