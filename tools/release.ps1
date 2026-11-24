#Requires -Version 5.1
<#
.SYNOPSIS
  Release the DCCKIT tool packages (dcckit_*) into the pipeline share's packages\ repo.

.DESCRIPTION
  Run on the file server (or the CI runner on it), from a clean checkout of main:
      powershell -ExecutionPolicy Bypass -File tools\release.ps1 -Share C:\pipeline
      powershell -ExecutionPolicy Bypass -File tools\release.ps1 -Share C:\pipeline -DryRun

  Then take them to a show with tars-ops:  tools\release.ps1 -Adopt <SHOW>

  Released versions are IMMUTABLE: workstations cache each version on C: and never
  re-read it. So, per package:
      new        built, copied in beside the other versions, renamed into place in one step
      unchanged  same content as on the share: left alone
      CHANGED    content differs but the version does not: REFUSED (exit 1).
                 Bump the tool's version in version_manifest.json and regenerate.

  Steps:
    1. rez\ matches version_manifest.json (bin\gen_rez_packages.py leaves no diff)
    2. export the committed tree (git archive) to a folder without spaces
    3. rez build --install every dcckit_* into a scratch repo (dcckit_common_utils first)
    4. compare with <Share>\packages and add the new versions

.PARAMETER Share      Share root on this machine (holds packages\ and tars-ops\).
                      Default: $env:TARS_OPS_SHARE.
.PARAMETER Ref        Git ref to release. Default HEAD.
.PARAMETER DryRun     Build and compare only; change nothing on the share.
.PARAMETER Reinstall  Replace a released version whose content changed (dev share only).
.PARAMETER WorkDir    Scratch folder, no spaces. Default C:\tars\rez\_export-dcckit.
#>
[CmdletBinding()]
param(
    [string]$Share = $env:TARS_OPS_SHARE,
    [string]$Ref = "HEAD",
    [switch]$DryRun,
    [switch]$Reinstall,
    [string]$WorkDir = "C:\tars\rez\_export-dcckit"
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
if (-not $Share) { Write-Host "ERROR: pass -Share (the share root) or set TARS_OPS_SHARE."; exit 1 }
$Share = $Share.TrimEnd("\")
$dest = "$Share\packages"
if (-not (Test-Path $dest)) { Write-Host "ERROR: $dest not found."; exit 1 }
if ($WorkDir -match " ") { Write-Host "ERROR: -WorkDir must not contain spaces (rez build limitation)."; exit 1 }

# rez: the pinned install, configured by the share's tars-ops (same repos as artists).
$ops = "$Share\tars-ops"
$rezVer = (Get-Content "$ops\config\rez-version.txt" -TotalCount 1).Trim()
$rezBin = "C:\tars\rez\$rezVer\Scripts\rez"
$rezPy = "C:\tars\rez\$rezVer\Scripts\python.exe"
if (-not (Test-Path "$rezBin\rez.exe")) { Write-Host "ERROR: rez $rezVer not installed at C:\tars\rez\$rezVer"; exit 1 }
$env:Path = "$rezBin;$env:Path"
$env:REZ_CONFIG_FILE = "$ops\config\rezconfig.py"
$env:TARS_OPS_SHARE = $Share

function Invoke-Native([string]$Exe, [string[]]$NativeArgs) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $out = & $Exe @NativeArgs 2>&1 | ForEach-Object { "$_" }
    $script:rc = $LASTEXITCODE; $ErrorActionPreference = $prev
    return $out
}
function Get-TreeDigest([string]$Dir) {
    # Content of a released version, minus what every build changes by itself
    # (build.rxt, the timestamp rez writes into package.py, byte caches).
    $map = @{}
    $sha = [Security.Cryptography.SHA256]::Create()
    foreach ($f in Get-ChildItem $Dir -Recurse -File | Where-Object {
            $_.Name -ne "build.rxt" -and $_.Extension -ne ".pyc" -and $_.FullName -notmatch "\\__pycache__\\" }) {
        $rel = $f.FullName.Substring($Dir.Length).TrimStart("\")
        if ($f.Name -eq "package.py") {
            $text = (Get-Content $f.FullName | Where-Object { $_ -notmatch "^timestamp\s*=" }) -join "`n"
            $map[$rel] = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text)))
        } else { $map[$rel] = (Get-FileHash $f.FullName -Algorithm SHA256).Hash }
    }
    return (($map.Keys | Sort-Object | ForEach-Object { "$_=$($map[$_])" }) -join "|")
}

# ---- 1. rez\ is current ---------------------------------------------------------------
$null = Invoke-Native $rezPy @("$repo\bin\gen_rez_packages.py")
if ($script:rc -ne 0) { Write-Host "ERROR: bin\gen_rez_packages.py failed"; exit 1 }
$stale = Invoke-Native "git.exe" @("-C", $repo, "status", "--porcelain", "--", "rez")
if ($stale) {
    Write-Host "ERROR: rez\ does not match version_manifest.json. Run bin\gen_rez_packages.py and commit:"
    $stale | ForEach-Object { Write-Host "    $_" }
    exit 1
}

# ---- 2. export ---------------------------------------------------------------------------
if (Test-Path $WorkDir) { Remove-Item $WorkDir -Recurse -Force }
New-Item -ItemType Directory -Path $WorkDir | Out-Null
$src = "$WorkDir\src"; $built = "$WorkDir\_built"
New-Item -ItemType Directory -Path $src | Out-Null
$commit = ((Invoke-Native "git.exe" @("-C", $repo, "rev-parse", "--short", $Ref)) -join "").Trim()
$null = Invoke-Native "git.exe" @("-C", $repo, "archive", "--format=tar", "-o", "$WorkDir\dcckit.tar", $Ref)
if ($script:rc -ne 0) { Write-Host "ERROR: git archive $Ref failed"; exit 1 }
$null = Invoke-Native "tar.exe" @("-xf", "$WorkDir\dcckit.tar", "-C", $src)
Remove-Item "$WorkDir\dcckit.tar"
Write-Host "dcckit from $Ref ($commit) -> $dest$(if ($DryRun) { '  (dry run)' })"

# ---- 3 + 4. build, compare, add --------------------------------------------------------
$pkgs = @(Get-ChildItem "$src\rez" -Directory -Filter "dcckit_*" | Sort-Object { $_.Name -ne "dcckit_common_utils" }, Name)
$counts = @{ new = 0; unchanged = 0; replaced = 0; refused = 0; failed = 0 }
foreach ($p in $pkgs) {
    $version = ([regex]::Match((Get-Content "$($p.FullName)\package.py" -Raw), 'version\s*=\s*"([^"]+)"')).Groups[1].Value
    $label = "$($p.Name)-$version"
    Push-Location $p.FullName
    $out = Invoke-Native "rez" @("build", "--install", "--prefix", $built)
    Pop-Location
    if ($script:rc -ne 0) {
        $counts.failed++; Write-Host "  FAIL       $label (rez build)"
        $out | Select-Object -Last 6 | ForEach-Object { Write-Host "             $_" }
        continue
    }
    $new = "$built\$($p.Name)\$version"
    $live = "$dest\$($p.Name)\$version"
    if (Test-Path $live) {
        if ((Get-TreeDigest $new) -eq (Get-TreeDigest $live)) { $counts.unchanged++; continue }
        if (-not $Reinstall) {
            $counts.refused++
            Write-Host "  REFUSED    $label  (content changed but the version did not: bump it in version_manifest.json)"
            continue
        }
    }
    if ($DryRun) { $counts.new++; Write-Host "  would add  $label"; continue }
    $stage = "$dest\$($p.Name)\.$version.staging"
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path $stage) | Out-Null
    Copy-Item $new $stage -Recurse
    if (Test-Path $live) {
        $old = "$dest\$($p.Name)\.$version.replaced"
        if (Test-Path $old) { Remove-Item $old -Recurse -Force }
        Rename-Item $live (Split-Path $old -Leaf); Rename-Item $stage $version; Remove-Item $old -Recurse -Force
        $counts.replaced++; Write-Host "  REPLACED   $label"
    } else {
        Rename-Item $stage $version
        $counts.new++; Write-Host "  added      $label"
    }
}
Remove-Item $WorkDir -Recurse -Force

Write-Host ("dcckit: {0} new, {1} unchanged, {2} replaced, {3} refused, {4} failed" -f `
    $counts.new, $counts.unchanged, $counts.replaced, $counts.refused, $counts.failed)
if ($counts.refused -gt 0 -or $counts.failed -gt 0) { exit 1 }
if ($counts.new -gt 0 -and -not $DryRun) { Write-Host "Next: tars-ops tools\release.ps1 -Adopt <SHOW> takes them to a show." }
