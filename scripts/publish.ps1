# Run from the user's authenticated PowerShell. Safe to rerun after a failed step.
$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectDirectory
$env:PYTHONUTF8 = '1'
$env:UV_CACHE_DIR = Join-Path $projectDirectory '.local-data\uv-cache'
$repo = 'Siriii1202/desktop-widgets'
$repoUrl = "https://github.com/$repo"
$tag = 'v0.1.0'

function Assert-Exit([string]$Action) {
    if ($LASTEXITCODE -ne 0) { throw "$Action failed (exit $LASTEXITCODE)." }
}

$login = gh api user --jq .login
Assert-Exit 'GitHub authentication'
if ($login.Trim() -ne 'Siriii1202') { throw 'Please log in as Siriii1202.' }
$changes = git status --porcelain
Assert-Exit 'Git status'
if ($changes) { throw 'Commit or review pending changes before publishing.' }

python -m uv sync --locked --dev
Assert-Exit 'Locked dependency install'
python -m uv run --locked ruff check .
Assert-Exit 'Ruff lint'
python -m uv run --locked ruff format --check .
Assert-Exit 'Ruff format'
python -m uv run --locked pre-commit run --all-files
Assert-Exit 'Pre-commit'
python -m uv run --locked pytest
Assert-Exit 'Tests'
python -m uv build --no-sources
Assert-Exit 'Build'
python scripts/check_release.py --history --dist-dir dist
Assert-Exit 'Release privacy check'

try { gh repo view $repo --json name --jq .name 2>$null } catch { }
if ($LASTEXITCODE -ne 0) {
    gh repo create $repo --public --description 'Windows desktop task lists, notes, photos and read-only Outlook ICS agenda'
    Assert-Exit 'Create repository'
}
$remotes = @(git remote)
Assert-Exit 'Read remotes'
if ('origin' -notin $remotes) {
    git remote add origin "$repoUrl.git"
    Assert-Exit 'Set remote'
} else {
    $origin = git remote get-url origin
    Assert-Exit 'Read origin'
    if ($origin.Trim() -notin @("$repoUrl.git", $repoUrl, "git@github.com:$repo.git")) {
        throw 'Existing origin points elsewhere; review it before publishing.'
    }
}
gh auth setup-git
Assert-Exit 'Configure Git authentication'
$branch = git branch --show-current
Assert-Exit 'Read branch'
if ($branch.Trim() -ne 'master') { throw 'Merge the release PR into master first.' }
git fetch origin master
Assert-Exit 'Fetch merged release commit'
$remoteCommit = git rev-parse origin/master
$localCommit = git rev-parse HEAD
if ($remoteCommit.Trim() -ne $localCommit.Trim()) {
    throw 'Local master differs from origin/master. Merge changes through a PR before releasing.'
}
$commit = git rev-parse HEAD
Assert-Exit 'Read commit'

# Wait for this commit's CI; never release a failing or untested commit.
$runId = $null
for ($attempt = 0; $attempt -lt 24; $attempt++) {
    $runId = gh run list --repo $repo --workflow ci.yml --commit $commit --limit 1 --json databaseId --jq '.[0].databaseId'
    Assert-Exit 'Find CI run'
    if ($runId -and $runId.Trim() -ne 'null') { break }
    Start-Sleep -Seconds 5
}
if (-not $runId -or $runId.Trim() -eq 'null') {
    throw "CI has not started. Check $repoUrl/actions then rerun this script."
}
gh run watch $runId --repo $repo --exit-status --interval 10
Assert-Exit 'GitHub Actions'

$existingTag = git rev-parse --quiet --verify "refs/tags/$tag^{commit}"
if ($LASTEXITCODE -ne 0) {
    git tag -a $tag -m 'Desktop Widgets 0.1.0'
    Assert-Exit 'Create version tag'
} elseif ($existingTag.Trim() -ne $commit.Trim()) {
    throw 'Version tag already points to another commit; it will not be overwritten.'
}
git push origin "refs/tags/$tag"
Assert-Exit 'Push version tag'

$artifacts = @(
    (Join-Path $projectDirectory 'dist\desktop_widgets-0.1.0-py3-none-any.whl'),
    (Join-Path $projectDirectory 'dist\desktop_widgets-0.1.0.tar.gz')
)
$hashes = foreach ($artifact in $artifacts) {
    $hash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path -Leaf $artifact)"
}
$checksumFile = Join-Path $projectDirectory 'dist\SHA256SUMS.txt'
$hashes | Set-Content -LiteralPath $checksumFile -Encoding ascii
$assets = $artifacts + @($checksumFile)
try { gh release view $tag --repo $repo --json tagName --jq .tagName 2>$null } catch { }
if ($LASTEXITCODE -ne 0) {
    gh release create $tag @assets --repo $repo --verify-tag --title 'Desktop Widgets v0.1.0' --notes-file 'docs/releases/v0.1.0.md'
    Assert-Exit 'Create GitHub Release'
} else {
    $assetJson = gh release view $tag --repo $repo --json assets
    Assert-Exit 'Read release assets'
    $existingNames = @((ConvertFrom-Json $assetJson).assets | ForEach-Object { $_.name })
    foreach ($asset in $assets) {
        if ((Split-Path -Leaf $asset) -notin $existingNames) {
            gh release upload $tag $asset --repo $repo
            Assert-Exit 'Upload missing release asset'
        }
    }
}
gh release view $tag --repo $repo --json url,assets
Assert-Exit 'Verify release'
Write-Host "Published: $repoUrl/releases/tag/$tag"
