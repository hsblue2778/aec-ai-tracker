# Push output/ to gh-pages branch using a temporary git worktree.
# Creates the gh-pages branch as orphan if it doesn't exist on origin yet.
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
Set-Location $repoRoot

$outputDir = Join-Path $repoRoot "output"
if (-not (Test-Path (Join-Path $outputDir "index.html"))) {
    throw "output/index.html not found. Run `tracker render` first."
}

# Make sure we have a remote
$remote = git remote get-url origin 2>$null
if (-not $remote) {
    throw "No 'origin' remote configured. Run: git remote add origin https://github.com/<you>/<repo>.git"
}

# Fetch so we know the current state of origin/gh-pages
git fetch origin --quiet 2>$null

$wt = Join-Path $env:TEMP "tracker-ghpages-worktree"
if (Test-Path $wt) {
    git worktree remove $wt --force 2>$null
    if (Test-Path $wt) { Remove-Item -Recurse -Force $wt }
}

# Check if origin/gh-pages exists
git rev-parse --verify --quiet origin/gh-pages > $null 2>&1
$branchExists = ($LASTEXITCODE -eq 0)

if ($branchExists) {
    Write-Host "gh-pages exists; checking out into worktree."
    git worktree add $wt gh-pages
    git -C $wt pull --rebase origin gh-pages
} else {
    Write-Host "gh-pages does not exist on origin; creating orphan branch."
    git worktree add --detach $wt
    git -C $wt checkout --orphan gh-pages
    git -C $wt rm -rf . 2>$null
}

# Replace worktree contents with output/
Get-ChildItem -Path $wt -Force | Where-Object { $_.Name -ne ".git" } | Remove-Item -Recurse -Force
Copy-Item -Path "$outputDir\*" -Destination $wt -Recurse -Force

# .nojekyll prevents GitHub Pages from running Jekyll (which can mangle filenames starting with _)
"" | Out-File -FilePath (Join-Path $wt ".nojekyll") -Encoding ascii -NoNewline

git -C $wt add -A
$msg = "site update $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
# Allow empty: even if no diff, push to refresh the branch
git -C $wt commit -m $msg --allow-empty | Out-Null
git -C $wt push origin gh-pages

git worktree remove $wt --force
Write-Host "Published. GitHub Pages will refresh in 1-2 minutes."
