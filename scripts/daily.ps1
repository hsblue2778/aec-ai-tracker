# Daily run wrapper for Windows Task Scheduler.
# Runs `tracker daily` then publishes the rendered output/ to gh-pages.
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
Set-Location $repoRoot

$logDir = Join-Path $repoRoot "logs"
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}
$logFile = Join-Path $logDir "$(Get-Date -Format 'yyyy-MM-dd').log"

function Log($msg) {
    $line = "[$(Get-Date -Format 'HH:mm:ss')] $msg"
    Write-Host $line
    Add-Content -Path $logFile -Value $line
}

try {
    Log "=== daily run start ==="

    Log "Step 1/2: tracker daily"
    & python -m tracker.cli daily 2>&1 | Tee-Object -FilePath $logFile -Append
    if ($LASTEXITCODE -ne 0) {
        throw "tracker daily failed (exit $LASTEXITCODE)"
    }
    Log "tracker daily OK"

    Log "Step 2/2: publish to gh-pages"
    & "$repoRoot\scripts\publish.ps1" 2>&1 | Tee-Object -FilePath $logFile -Append
    if ($LASTEXITCODE -ne 0) {
        throw "publish failed (exit $LASTEXITCODE)"
    }
    Log "publish OK"

    Log "=== daily run complete ==="
    exit 0
} catch {
    Log "ERROR: $_"
    exit 1
}
