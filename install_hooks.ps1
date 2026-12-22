# Install the SMARTCI pre-push hook into this repository.
# The hook runs scripts/pre_push before every git push.
# A push continues only when flake8, pytest, and cfn-lint all pass.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$GitDir = Join-Path $Root ".git"
$Source = Join-Path $Root "scripts\pre_push"

if (-not (Test-Path -LiteralPath $GitDir)) {
    Write-Error "No .git directory at $Root. Open the project repository first."
    exit 1
}
if (-not (Test-Path -LiteralPath $Source)) {
    Write-Error "Missing hook source: $Source"
    exit 1
}

$Hooks = Join-Path $GitDir "hooks"
New-Item -ItemType Directory -Force -Path $Hooks | Out-Null
$Destination = Join-Path $Hooks "pre-push"

$content = [System.IO.File]::ReadAllText($Source)
$content = $content -replace "`r`n", "`n" -replace "`r", "`n"
if (-not $content.EndsWith("`n")) {
    $content += "`n"
}
$utf8 = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($Destination, $content, $utf8)

Write-Host "Installed SMARTCI pre-push hook:"
Write-Host "  $Destination"
Write-Host "Git runs this hook before every push."
Write-Host "The push continues only when flake8, pytest, and cfn-lint pass."
Write-Host "The hook does not skip validation."
