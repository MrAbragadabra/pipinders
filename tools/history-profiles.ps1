[CmdletBinding()]
param(
    [ValidateSet('Prepare','Plan','Apply')][string]$Mode = 'Prepare',
    [string]$PlanSha,
    [string]$Private = "$env:LOCALAPPDATA\PIPINDERS\history",
    [string]$ContainerId = 'bbale95dsk88fgl1ar2h'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$sha = git -C $root rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'Cannot read HEAD' }
$changes = git -C $root status --porcelain -- players_api/history_link.py site/assets/history
if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Check the source files before running.' }
$raw = yc serverless container revision list --container-id $ContainerId --format json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read revisions' }
$active = @((ConvertFrom-Json -InputObject ($raw -join "`n")) | Where-Object { $_.status -eq 'ACTIVE' })
if ($active.Count -ne 1) { throw 'Expected one active revision' }
$raw = yc serverless container revision get $active[0].id --format json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read active revision' }
$revision = ConvertFrom-Json -InputObject ($raw -join "`n")
$cfg = $revision.image.environment
$image = $revision.image.image_url
if ($cfg.PROFILE_BACKEND -ne 'ydb' -or $cfg.PROFILE_BUILD_SHA -ne $sha -or
    $image -ne "cr.yandex/crp70lfdb10uquub72f6/pipinders-profiles:$sha") {
    throw 'Check out the deployed commit and deploy the updated API first.'
}
$dir = [IO.Path]::GetFullPath($Private)
if ($dir -eq $root -or $dir.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use a private directory outside the repository'
}
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$opts = @('run','--rm','-i','--env',"YDB_ENDPOINT=$($cfg.YDB_ENDPOINT)",
    '--env',"YDB_DATABASE=$($cfg.YDB_DATABASE)",
    '--mount',"type=bind,source=$root\players_api\history_link.py,target=/app/players_api/history_link.py,readonly",
    '--mount',"type=bind,source=$root\site\assets\history,target=/app/site/assets/history,readonly",
    '--mount',"type=bind,source=$dir,target=/private",
    '--entrypoint','python',$image,'-m','players_api.history_link','--iam-stdin')
if ($Mode -eq 'Prepare') {
    $opts += @('--prepare','/private/history-links.json')
} else {
    $opts += @('--mapping','/private/history-links.json')
}
if ($Mode -eq 'Apply') {
    if ($PlanSha -cnotmatch '^[a-f0-9]{64}$') { throw 'Pass the reviewed PlanSha' }
    $opts += @('--apply','--expect-plan',$PlanSha,'--backup',"/private/before-$(Get-Date -Format yyyyMMdd-HHmmss).db")
}
Write-Host "Mode: $Mode | Target: $($cfg.YDB_DATABASE) | Private files: $dir"
$iam = yc iam create-token
if ($LASTEXITCODE -ne 0 -or !$iam) { throw 'Cannot obtain IAM token' }
try {
    $iam | docker @opts
    if ($LASTEXITCODE -ne 0) { throw 'History operation failed. Check output before retrying.' }
} finally { Remove-Variable iam }
