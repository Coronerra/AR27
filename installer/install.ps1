# AR27 (Coronerra's Animation Revolution) - portable installer.
# Installs EVERYTHING inside the folder this script is in (like ComfyUI portable): its own Python, two venvs,
# FAB + FAH (pinned), model weights (SHA256-checked), ffmpeg, serde-hkx. Nothing system-wide, no admin rights,
# no Git needed. Safe to re-run: finished steps are skipped.
#   install.bat              normal install / update (asks for the 3 sign-up downloads at the end)
#   install.bat -CheckOnly   only check this PC and report what is missing
#   install.bat -NoPrompt    never wait or ask (sign-up files only from USER_DOWNLOADS / Downloads; no desktop icon)
#   install.bat -Fresh       don't look for an earlier AR27 to update; install into this folder from scratch
# Updating: if this folder has no AR27 set up yet but another folder on this PC has one (an earlier version), the
# installer offers to update that one in place: it copies the new program files over it and runs the installer
# there, so every download (models, SMPL, MANO, SAM 3D Body: no new Hugging Face token) is kept.
param([switch]$CheckOnly, [switch]$NoPrompt, [switch]$Fresh)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'          # much faster Invoke-WebRequest
# Two layouts: the release zip (AR27\install.bat next to app\) or the GitHub repo / Download ZIP
# (installer\install.bat, tools\ at the root). Either way everything installs into ROOT.
if (Test-Path (Join-Path $PSScriptRoot 'app\tools\app\pipeline.py')) {
  $ROOT = $PSScriptRoot; $APP = Join-Path $ROOT 'app'
} elseif (Test-Path (Join-Path $PSScriptRoot '..\tools\app\pipeline.py')) {
  $ROOT = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path; $APP = $ROOT
} else { $ROOT = $PSScriptRoot; $APP = Join-Path $ROOT 'app' }
$DL = Join-Path $ROOT 'USER_DOWNLOADS'           # sign-up files end up here (moved from Downloads automatically)
$CACHE = Join-Path $ROOT 'cache'
$TOOLS = Join-Path $ROOT 'tools'
$VFAB = Join-Path $ROOT 'venv-fab'; $VFAH = Join-Path $ROOT 'venv-fah'
$LOG = Join-Path $ROOT 'install_log.txt'

# ---- pinned versions (keep in sync with docs/SETUP.md) ----
$PY = '3.11'
$TORCH = @('torch==2.11.0', 'torchvision==0.26.0'); $TORCH_INDEX = 'https://download.pytorch.org/whl/cu128'
$FAB_COMMIT = 'ddaa0329a25b5eb01afa16851855b6ad3bea00a0'; $FAB_WREV = '0332cd2f45f4aaf4c1eff4f7b802b6d00c551657'
$FAH_COMMIT = 'da03aabcd99cf61c7ea179c1ddca84f75be14962'; $FAH_WREV = 'c2e67a5779c104f85c33c147e8d4c6a8ebdc28b4'
$HKXC_URL = 'https://github.com/SARDONYX-sard/serde-hkx/releases/download/2.0.0/serde-hkx-cli-x86_64-pc-windows-msvc.zip'
$HKXC_SHA = '6718FF999720DC43B1F0C5ACAF8E2CF9FCEB51B9CB9B80B2E0F8E01E054D62DC'
$FFMPEG_URL = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
$MHR_SHA = '352e271a6c42729c68554ceaea0c955e866970160c31e35506d782dc0f7377bc'
# the sign-ups (each user registers and accepts these licences themselves)
$SMPL_PAGE = 'https://smpl.is.tue.mpg.de/download.php'; $SMPL_ZIP = 'SMPL_python_v.1.1.0*.zip'
$MANO_PAGE = 'https://mano.is.tue.mpg.de/download.php'; $MANO_ZIP = 'mano_v1_2*.zip'
$SAM_PAGE = 'https://huggingface.co/facebook/sam-3d-body-dinov3'; $HF_TOKENS = 'https://huggingface.co/settings/tokens'

function Say($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c; Add-Content -LiteralPath $LOG -Value "[$(Get-Date -f 'HH:mm:ss')] $m" }
function Step($m) { Say "`n=== $m" 'Cyan' }
function Fail($m) { Say "ERROR: $m" 'Red'; Say 'Fix the problem above, then run install.bat again (finished steps are skipped).' 'Yellow'; exit 1 }
# Native tools (uv, hf, pip) print progress on stderr. Under 'Stop', Windows PowerShell 5.1 turns each such line into
# a terminating error, so run them with 'Continue' and judge success by the exit code only.
function Run($exe, [string[]]$a) {
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $exe @a 2>&1 | ForEach-Object { Add-Content -LiteralPath $LOG -Value "$_" } } finally { $ErrorActionPreference = $eap }
  if ($LASTEXITCODE -ne 0) { Fail "$exe $($a -join ' ') failed (exit $LASTEXITCODE). See install_log.txt" }
}
function RunShow($exe, [string[]]$a) {   # like Run, but the tool's own words also go on screen (the download helpers explain what to do)
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $exe @a 2>&1 | ForEach-Object { Write-Host "$_"; Add-Content -LiteralPath $LOG -Value "$_" } } finally { $ErrorActionPreference = $eap }
  if ($LASTEXITCODE -ne 0) { Fail "$(Split-Path $a[0] -Leaf) did not finish (exit $LASTEXITCODE). See install_log.txt" }
}
function Quiet($exe, [string[]]$a) {   # run a native probe, ignore its stderr, return its stdout
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $exe @a 2>$null } finally { $ErrorActionPreference = $eap }
}
function Get-File($url, $out) { Say "  downloading $url"; Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing -Headers @{ 'User-Agent' = 'AR27-installer' } }
function Sha($p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToUpper() }
function Downloads-Folder {   # the user's real Downloads folder (it can be moved, e.g. to another drive)
  try {
    $p = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction Stop).'{374DE290-123F-4565-9164-39C4925E467B}'
    if ($p) { return [Environment]::ExpandEnvironmentVariables($p) }
  } catch {}
  return (Join-Path $env:USERPROFILE 'Downloads')
}
$DOWNLOADS = Downloads-Folder

# A finished sign-up download in USER_DOWNLOADS or the user's Downloads folder (not one still downloading), moved
# into USER_DOWNLOADS. Returns its path or $null.
function Find-Download($pattern) {
  foreach ($d in @($DL, $DOWNLOADS)) {
    if (-not (Test-Path $d)) { continue }
    $f = Get-ChildItem $d -Filter $pattern -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $f) { continue }
    if ((Test-Path "$($f.FullName).crdownload") -or (Test-Path "$($f.FullName).part")) { continue }   # browser still busy
    $s1 = $f.Length; Start-Sleep -Milliseconds 1500; $f.Refresh()
    if ($f.Length -ne $s1 -or $f.Length -eq 0) { continue }
    if ($d -eq $DL) { return $f.FullName }
    $dst = Join-Path $DL $f.Name
    Move-Item -LiteralPath $f.FullName $dst -Force
    Say "  found $($f.Name) in your Downloads folder; moved it to USER_DOWNLOADS" 'Green'
    return $dst
  }
  return $null
}
# Open the sign-up page and wait until the browser has saved the file (S = skip for now).
function Wait-Download($name, $pattern, $page, $howto) {
  $f = Find-Download $pattern
  if ($f -or $NoPrompt) { return $f }
  Say ""
  Say "  $name : $howto" 'Yellow'
  Say "  Opening $page in your browser. Log in there (or register, it's free) and download it." 'Yellow'
  Say "  Leave it in your Downloads folder: AR27 picks it up by itself. Press S to skip for now." 'Yellow'
  Start-Process $page
  while ($true) {
    $f = Find-Download $pattern
    if ($f) { return $f }
    for ($i = 0; $i -lt 6; $i++) {
      if ([Console]::KeyAvailable) {
        $k = [Console]::ReadKey($true)
        if ($k.KeyChar -eq 's' -or $k.KeyChar -eq 'S') { Say "  skipped $name for now (run install.bat again later)" 'Yellow'; return $null }
      }
      Start-Sleep -Milliseconds 500
    }
    Write-Host '.' -NoNewline
  }
}

Write-Host ''
Write-Host '  =============================================================' -ForegroundColor DarkCyan
Write-Host '   AR27 - Coronerra''s Animation Revolution : installer' -ForegroundColor Cyan
Write-Host '   This window shows each step. It takes a while the first time' -ForegroundColor Cyan
Write-Host '   (about 6 GB of downloads). Leave it open until it says DONE.' -ForegroundColor Cyan
Write-Host '  =============================================================' -ForegroundColor DarkCyan
Say "AR27 installer - folder: $ROOT" 'Green'

# ---- earlier AR27 on this PC: update it in place (keeps every download) ----
# Users unzipped new versions into new folders and the installer downloaded everything again (~6 GB, plus a new
# Hugging Face token for SAM 3D Body). A Python environment can't be moved to another folder, so the new program
# files go to the old folder instead, and the installer runs there (request 2026-12-07).
function Is-SetUp($r) { Test-Path (Join-Path $r 'cache\fab\sam-3d-body-dinov3\model_config.yaml') }
function App-Of($r) {
  if (Test-Path (Join-Path $r 'app\tools\app\pipeline.py')) { return (Join-Path $r 'app') }
  if (Test-Path (Join-Path $r 'tools\app\pipeline.py')) { return $r }
  return $null
}
function Find-OldInstall {
  $c = @()
  $mark = Join-Path $env:LOCALAPPDATA 'AR27\install_folder.txt'          # written by every install since 0.1.3
  if (Test-Path $mark) { $c += (Get-Content $mark -TotalCount 1).Trim() }
  try {                                                                  # the desktop shortcut (every version)
    $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'AR27.lnk'
    if (Test-Path $lnk) {
      $t = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath   # <root>\venv-fab\Scripts\pythonw.exe
      if ($t) { $c += (Split-Path (Split-Path (Split-Path $t))) }
    }
  } catch {}
  foreach ($d in (Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue)) {   # X:\AR27*, X:\*\AR27*
    if (-not $d.Root -or -not (Test-Path $d.Root)) { continue }
    $c += @(Get-ChildItem $d.Root -Directory -Filter 'AR27*' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    foreach ($s in @(Get-ChildItem $d.Root -Directory -ErrorAction SilentlyContinue)) {
      $c += @(Get-ChildItem $s.FullName -Directory -Filter 'AR27*' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    }
  }
  $me = [IO.Path]::GetFullPath($ROOT).TrimEnd('\'); $part = $null
  foreach ($r in $c) {
    if (-not $r) { continue }
    try { $r = [IO.Path]::GetFullPath($r).TrimEnd('\') } catch { continue }
    if ($r -eq $me) { continue }
    if (-not (App-Of $r) -or -not (Test-Path (Join-Path $r 'venv-fab\Scripts\python.exe'))) { continue }
    if (Is-SetUp $r) { return $r }                                       # everything there: take it
    if (-not $part -and (Test-Path (Join-Path $r 'cache\fab\weights'))) { $part = $r }   # sign-ups not finished
  }
  return $part
}
if (-not $Fresh -and -not (Is-SetUp $ROOT)) {
  $old = Find-OldInstall
  if ($old) {
    Say ''
    $what = if (Is-SetUp $old) { 'everything already downloaded (models, SMPL, MANO, SAM 3D Body)' } else { 'the models already downloaded' }
    Say "  Found your earlier AR27 in $old, with $what." 'Green'
    Say '  AR27 can update that folder: the new program goes there and nothing is downloaded again (no new' 'Green'
    Say '  Hugging Face token). Your settings, sign-ups and mods are kept.' 'Green'
    $a = 'y'
    if (-not $NoPrompt -and -not $CheckOnly) { $a = Read-Host "  Update $old ? (Y = yes, recommended / N = install fresh into this folder)" }
    if ($CheckOnly) { Say "  Check only: would update $old" 'Green'; exit 0 }
    if ($a -notmatch '^[nN]') {
      $oldApp = App-Of $old
      Say "  copying the new program files into $oldApp ..."
      # robocopy: exit codes below 8 mean success. Never copied: the old folder's own settings and last job.
      $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try { & robocopy $APP $oldApp /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD __pycache__ cache venv-fab venv-fah python FAB FAH USER_DOWNLOADS Blender_addon uv ffmpeg /XF config.json last_job.json install_log.txt | Out-Null } finally { $ErrorActionPreference = $eap }
      if ($LASTEXITCODE -ge 8) { Fail "could not copy the new program files into $oldApp (robocopy exit $LASTEXITCODE). Is AR27 still open there? Close it and run install.bat again." }
      # the installer itself: next to app\ (release zip) or in installer\ (GitHub layout), on both sides
      $srcI = if ($APP -eq $ROOT) { Join-Path $ROOT 'installer' } else { $ROOT }
      $dstI = if ($oldApp -eq $old) { Join-Path $old 'installer' } else { $old }
      foreach ($f in 'install.bat', 'install.ps1', 'README_INSTALL.md') { Copy-Item -LiteralPath (Join-Path $srcI $f) (Join-Path $dstI $f) -Force }
      $oldPs = Join-Path $dstI 'install.ps1'
      if ($env:AR27_UPDATE_NORUN) { Say "  test: program files copied to $old; not running its installer" 'Green'; exit 0 }   # tests only
      Say "  program files updated. Now finishing the install in $old (finished steps are skipped):" 'Green'
      $pass = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $oldPs, '-Fresh')   # -Fresh: no second search
      if ($NoPrompt) { $pass += '-NoPrompt' }
      & powershell @pass
      $code = $LASTEXITCODE
      Say ''
      Say "  AR27 is now in $old. This folder ($ROOT) was only the download: you can delete it." 'Green'
      exit $code
    }
    Say '  OK, installing fresh into this folder.' 'Yellow'
  }
}

if ($ROOT -match ' ') { Say 'WARNING: this folder path contains spaces. Some tools dislike that; a path like D:\AR27 is safest.' 'Yellow' }
New-Item -ItemType Directory -Force $DL, $CACHE, $TOOLS | Out-Null

# ---- 0. prerequisites ----
Step '0. Checking this PC'
$missing = @()
if (-not [Environment]::Is64BitOperatingSystem) { $missing += '64-bit Windows' }
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { $smi = Get-Item 'C:\Windows\System32\nvidia-smi.exe' -ErrorAction SilentlyContinue }
if ($smi) {
  Say ('  GPU: ' + ((& $smi.Source --query-gpu=name,driver_version,memory.total --format=csv,noheader) -join '; '))
  # GPU memory: a 6-second two-person clip peaked at 10.1 GB during body tracking (RTX 5090), so 12 GB is the minimum
  # we recommend. A warning, not a stop: smaller cards may still manage short one-person clips.
  $vram = 0
  try { $vram = [math]::Round([double](((Quiet $smi.Source @('--query-gpu=memory.total', '--format=csv,noheader,nounits')) | Select-Object -First 1).Trim()) / 1024, 1) } catch {}
  if ($vram -gt 0 -and $vram -lt 12) {
    Say "  WARNING: this GPU has $vram GB of memory. AR27 recommends at least 12 GB (a 6-second two-person clip used 10.1 GB). It may run out of memory; use short clips." 'Yellow'
  }
  Say '  CUDA: comes with PyTorch (step 2); only the NVIDIA driver is needed on this PC'
} else { $missing += 'an NVIDIA GPU with a recent driver (CUDA 12.8 support; RTX 50-series needs a 2025+ driver; 12 GB+ GPU memory recommended). Get the driver from nvidia.com' }
$free = [math]::Round((Get-PSDrive ($ROOT.Substring(0, 1))).Free / 1GB)
Say "  free space on $($ROOT.Substring(0,2)) $free GB (need ~25 GB)"
if ($free -lt 25) { $missing += 'about 25 GB free disk space on this drive' }
if (-not (Test-Path (Join-Path $APP 'tools\app\pipeline.py'))) { $missing += "the 'app' folder from the AR27 zip next to install.bat (unpack the whole zip)" }
if ($missing) { $missing | ForEach-Object { Say "  MISSING: $_" 'Red' }; Fail 'this PC is missing something AR27 needs' }
Say '  OK' 'Green'
if ($CheckOnly) { Say 'Check only: done.' 'Green'; exit 0 }

# ---- 1. uv (single exe) + Python ----
Step '1. Python (portable, inside this folder)'
$env:UV_SYSTEM_CERTS = '1'                          # trust the Windows cert store (antivirus HTTPS scanning)
$env:UV_CACHE_DIR = Join-Path $CACHE 'uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $ROOT 'python'
$env:HF_HOME = Join-Path $CACHE 'hf'
$UV = Join-Path $TOOLS 'uv\uv.exe'
if (-not (Test-Path $UV)) {
  $z = Join-Path $TOOLS 'uv.zip'
  Get-File 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' $z
  Expand-Archive -LiteralPath $z -DestinationPath (Join-Path $TOOLS 'uv') -Force; Remove-Item $z
}
Run $UV @('python', 'install', $PY)
Say '  OK' 'Green'

# ---- 2. venvs + torch ----
Step '2. Python environments + PyTorch with CUDA 12.8 (about 2.7 GB each time; be patient)'
# The CUDA build is required: a plain "pip install" of FAB/FAH would otherwise pull PyPI's CPU-only torch.
# The probe result is forced to a string: in Windows PowerShell 5.1, ($null -notmatch 'x') is FALSE, so an empty
# probe (torch not installed yet) used to look like "already installed" and the step was skipped (found 2026-12-01).
function Torch-Ok($v) { [string](Quiet "$v\Scripts\python.exe" @('-c', 'import torch;print(torch.__version__)')) -match '^2\.11\.0\+cu128' }
function Ensure-Torch($v) {
  if (-not (Torch-Ok $v)) {
    Say "  installing PyTorch (CUDA 12.8) into $(Split-Path $v -Leaf) ..."
    Run $UV (@('pip', 'install', '--python', "$v\Scripts\python.exe", '--reinstall-package', 'torch', '--reinstall-package', 'torchvision') + $TORCH + @('--index-url', $TORCH_INDEX))
    if (-not (Torch-Ok $v)) { Fail "PyTorch with CUDA did not install into $(Split-Path $v -Leaf) (see install_log.txt)" }
  }
}
foreach ($v in @($VFAB, $VFAH)) {
  if (-not (Test-Path "$v\Scripts\python.exe")) { Run $UV @('venv', $v, '--python', $PY) }
  Ensure-Torch $v
}
Say '  OK' 'Green'

# ---- 3. FAB + FAH code (pinned commits, plain zip downloads: no Git needed) ----
Step '3. FAB (body tracking) and FAH (hand tracking) at pinned versions'
foreach ($r in @(@('FAB', 'noahcao/FAB', $FAB_COMMIT, $VFAB), @('FAH', 'noahcao/FAH', $FAH_COMMIT, $VFAH))) {
  $d = Join-Path $ROOT $r[0]; $mark = Join-Path $d '.ar27_commit'
  $ok = (Test-Path $mark) -and ((Get-Content $mark -Raw).Trim() -eq $r[2])
  if (-not $ok -and (Test-Path "$d\.git") -and (Get-Command git -ErrorAction SilentlyContinue)) {   # an older install (git clone)
    Run 'git' @('-C', $d, '-c', 'core.autocrlf=false', 'checkout', '--quiet', $r[2]); $ok = $true
  }
  if (-not $ok) {
    $z = Join-Path $TOOLS "$($r[0]).zip"; $tmp = Join-Path $TOOLS "$($r[0])_tmp"
    Get-File "https://codeload.github.com/$($r[1])/zip/$($r[2])" $z
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -LiteralPath $z -DestinationPath $tmp -Force
    if (Test-Path $d) { Remove-Item $d -Recurse -Force }
    Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $d
    Remove-Item $tmp, $z -Recurse -Force
    Set-Content -LiteralPath $mark -Value $r[2] -Encoding ascii
  }
  Run $UV @('pip', 'install', '--python', "$($r[3])\Scripts\python.exe", '-e', $d)
  Ensure-Torch $r[3]                                 # never let FAB's / FAH's own requirements swap in a CPU torch
  Say "  $($r[0]) $($r[2].Substring(0, 7)): OK" 'Green'
}
# Can PyTorch actually use the GPU? CUDA itself ships inside PyTorch, but it needs an NVIDIA driver new enough for
# CUDA 12.8. With an older driver everything installs fine and the first conversion fails with a PyTorch error, so
# say it here, plainly (added 2026-12-02).
$cuda = [string](Quiet "$VFAB\Scripts\python.exe" @('-c', 'import torch;print(torch.cuda.is_available())'))
if ($cuda.Trim() -ne 'True') {
  $drv = ''
  if ($smi) { $drv = [string](Quiet $smi.Source @('--query-gpu=name,driver_version', '--format=csv,noheader')) }
  Fail ("PyTorch can't use your NVIDIA GPU ($($drv.Trim())). Your NVIDIA driver is probably too old for CUDA 12.8. " +
        'Update it from https://www.nvidia.com/Download/index.aspx (any driver from 2025 or newer), restart the PC, ' +
        'then run install.bat again: the finished steps are skipped.')
}
Say "  GPU check: PyTorch can use the GPU (CUDA 12.8)" 'Green'
Run $UV @('pip', 'install', '--python', "$VFAB\Scripts\python.exe", 'tkinterdnd2==0.7.0')
# 3D preview window (Studio): an OpenGL view inside the Tk window
Run $UV @('pip', 'install', '--python', "$VFAB\Scripts\python.exe", 'PyOpenGL==3.1.10', 'pyopengltk==0.0.4')
# truststore: lets AR27's own Python downloads (step 6) trust the Windows certificate store, like a browser does.
# Pinned here on purpose; without it Python only sees the roots already in Windows and a download can fail with
# "CERTIFICATE_VERIFY_FAILED" (found 2026-12-06).
Run $UV @('pip', 'install', '--python', "$VFAB\Scripts\python.exe", 'truststore==0.10.5')

# ---- 4. model weights (Hugging Face, pinned, SHA256-checked) ----
Step '4. Model weights (~4.5 GB, SHA256-checked)'
function Get-Weights($repo, $rev, $incs, $dest) {
  $hf = "$VFAB\Scripts\hf.exe"
  foreach ($i in $incs) { Run $hf @('download', $repo, '--revision', $rev, '--include', $i, '--local-dir', $dest) }
  Run $hf @('download', $repo, 'SHA256SUMS', '--revision', $rev, '--local-dir', $dest)
  $bad = 0; $ok = 0
  foreach ($l in Get-Content "$dest\SHA256SUMS") { if ($l -match '^([0-9a-f]{64})\s+\*?(.+)$') { $f = Join-Path $dest $Matches[2]; if (Test-Path $f) { if ((Sha $f) -eq $Matches[1].ToUpper()) { $ok++ } else { $bad++; Say "  BAD checksum: $($Matches[2])" 'Red' } } } }
  if ($bad) { Fail "$repo weights failed the checksum (delete $dest and re-run)" }
  Say "  $repo : $ok files verified" 'Green'
}
Get-Weights 'noahcao/FAB' $FAB_WREV @('fab-l/*', 'shared/*') (Join-Path $CACHE 'fab\weights')
Get-Weights 'noahcao/FAH' $FAH_WREV @('fah/*', 'shared/*') (Join-Path $CACHE 'fah\weights')

# ---- 5. ffmpeg + serde-hkx ----
Step '5. ffmpeg and serde-hkx (Havok converter)'
$ff = Join-Path $TOOLS 'ffmpeg\bin\ffmpeg.exe'
if (-not (Test-Path $ff)) {
  $z = Join-Path $TOOLS 'ffmpeg.zip'; Get-File $FFMPEG_URL $z
  $raw = (Invoke-WebRequest "$FFMPEG_URL.sha256" -UseBasicParsing).Content
  if ($raw -is [byte[]]) { $raw = [Text.Encoding]::ASCII.GetString($raw) }   # gyan.dev serves it as bytes
  $want = ($raw.Trim() -split '\s+')[0]
  if ((Sha $z) -ne $want.ToUpper()) { Fail 'ffmpeg download checksum mismatch' }
  $tmp = Join-Path $TOOLS 'ffmpeg_tmp'; Expand-Archive -LiteralPath $z -DestinationPath $tmp -Force
  Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName (Join-Path $TOOLS 'ffmpeg'); Remove-Item $tmp, $z -Recurse
}
$hkxc = Join-Path $APP 'tools\serde-hkx\2.0.0\hkxc.exe'
if (-not (Test-Path $hkxc)) {
  $z = Join-Path $TOOLS 'serde-hkx.zip'; Get-File $HKXC_URL $z
  if ((Sha $z) -ne $HKXC_SHA) { Fail 'serde-hkx download checksum mismatch' }
  Expand-Archive -LiteralPath $z -DestinationPath (Split-Path $hkxc) -Force; Remove-Item $z
}
Say '  OK' 'Green'

# ---- 6. robot description + body-model helpers (public files, SHA256-checked; no Git needed) ----
Step '6. Helper files FAB needs (robot description, joint regressor, MHR mappings)'
if (-not (Test-Path (Join-Path $CACHE 'fab\g1\g1_29dof.urdf'))) {
  RunShow "$VFAB\Scripts\python.exe" @((Join-Path $APP 'tools\fetch_g1.py'), '--fab', (Join-Path $ROOT 'FAB'), '--out', (Join-Path $CACHE 'fab\g1'))
}
# --manual-dir: if the download is blocked, a data.tar.gz saved by hand in USER_DOWNLOADS is used instead
RunShow "$VFAB\Scripts\python.exe" @((Join-Path $APP 'tools\fetch_body_models.py'), '--home', (Join-Path $CACHE 'fab'), '--helpers', '--manual-dir', $DL)
Say '  OK' 'Green'

# ---- 7. app config + launcher + shortcuts (before the sign-ups, so AR27 is there even if they're skipped) ----
Step '7. AR27 program, settings and shortcuts'
$cfg = @{ toolchain_root = $ROOT; fab_venv = $VFAB; fah_venv = $VFAH; ffmpeg_bin = (Join-Path $TOOLS 'ffmpeg\bin') }
[IO.File]::WriteAllText((Join-Path $APP 'tools\app\config.json'), ($cfg | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))   # no BOM
$gui = Join-Path $APP 'tools\app\gui.py'
@"
@echo off
rem AR27 Converter. Double-click, or drag a video onto this file.
start "" "%~dp0venv-fab\Scripts\pythonw.exe" "%~dp0$(if ($APP -eq $ROOT) { '' } else { 'app\' })tools\app\gui.py" %1
"@ | Set-Content -LiteralPath (Join-Path $ROOT 'AR27.bat') -Encoding ascii
# "AR27" shortcut with the AR27 icon (a shortcut needs full paths, so it is made here, on this PC)
function Make-Shortcut($lnk) {
  $sh = New-Object -ComObject WScript.Shell
  $s = $sh.CreateShortcut($lnk)
  $s.TargetPath = "$VFAB\Scripts\pythonw.exe"
  $s.Arguments = "`"$gui`""
  $s.WorkingDirectory = $APP
  $s.IconLocation = (Join-Path $APP 'tools\app\assets\ar27.ico') + ',0'
  $s.Description = "AR27 - Coronerra's Animation Revolution (video to Skyrim animations)"
  $s.Save()
}
Make-Shortcut (Join-Path $ROOT 'AR27.lnk')
# where AR27 lives, so the next version's installer can update this folder instead of downloading everything again
try {
  $md = Join-Path $env:LOCALAPPDATA 'AR27'; New-Item -ItemType Directory -Force $md | Out-Null
  Set-Content -LiteralPath (Join-Path $md 'install_folder.txt') -Value $ROOT -Encoding utf8
} catch {}
Say '  AR27 shortcut (with the AR27 icon) created in this folder' 'Green'
$desk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'AR27.lnk'
if (-not (Test-Path $desk) -and -not $NoPrompt) {
  $a = Read-Host '  Also put an AR27 shortcut on your desktop? (Y/n)'
  if ($a -notmatch '^[nN]') { Make-Shortcut $desk; Say '  desktop shortcut created' 'Green' }
}

# ---- 8. the three sign-up downloads (each user accepts these licences themselves; see README_INSTALL.md) ----
Step '8. Your three sign-up downloads (SMPL, MANO, SAM 3D Body)'
Say '  These models may not be shared by AR27: you download them yourself (free registration).'
$pending = @()
# SMPL (body model): the user's own download, then copied under FAB's names
if (-not (Test-Path (Join-Path $CACHE 'fab\body_models\smpl\SMPL_NEUTRAL.pkl'))) {
  $z = Wait-Download 'SMPL' $SMPL_ZIP $SMPL_PAGE 'download "SMPL for Python users" version 1.1.0 (SMPL_python_v.1.1.0.zip)'
  if ($z) {
    $src = Join-Path $CACHE 'smpl_src'; Expand-Archive -LiteralPath $z -DestinationPath $src -Force
    Run "$VFAB\Scripts\python.exe" @((Join-Path $APP 'tools\fetch_body_models.py'), '--home', (Join-Path $CACHE 'fab'), '--smpl', $src)
    Say '  SMPL: OK' 'Green'
  } else { $pending += "SMPL: SMPL_python_v.1.1.0.zip from $SMPL_PAGE" }
} else { Say '  SMPL: already set up' 'Green' }
# MANO (hand model): the user's own download, converted for FAH
if (-not (Test-Path (Join-Path $CACHE 'fah\mano\MANO_RIGHT.pkl'))) {
  $z = Wait-Download 'MANO' $MANO_ZIP $MANO_PAGE 'download "Models & Code" (mano_v1_2.zip)'
  if ($z) {
    Expand-Archive -LiteralPath $z -DestinationPath (Join-Path $CACHE 'mano_src') -Force
    $models = (Get-ChildItem (Join-Path $CACHE 'mano_src') -Recurse -Filter 'MANO_RIGHT.pkl' | Select-Object -First 1).DirectoryName
    if (-not $models) { Fail "$z has no MANO_RIGHT.pkl (is it mano_v1_2.zip, 'Models & Code'?)" }
    Push-Location (Join-Path $ROOT 'FAH'); try { Run "$VFAH\Scripts\python.exe" @('bench\convert_mano.py', $models, (Join-Path $CACHE 'fah\mano')) } finally { Pop-Location }
    Say '  MANO: OK' 'Green'
  } else { $pending += "MANO: mano_v1_2.zip from $MANO_PAGE" }
} else { Say '  MANO: already set up' 'Green' }
# SAM 3D Body (gated on Hugging Face, approved by Meta): a downloaded folder, or the user's own access token
$sam = Join-Path $CACHE 'fab\sam-3d-body-dinov3'
if (-not (Test-Path "$sam\assets\mhr_model.pt") -or -not (Test-Path "$sam\model_config.yaml")) {
  $s = Get-ChildItem $DL -Directory -Filter 'sam-3d-body-dinov3*' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($s -and (Test-Path "$($s.FullName)\model_config.yaml") -and (Test-Path "$($s.FullName)\assets\mhr_model.pt")) {
    if ((Sha "$($s.FullName)\assets\mhr_model.pt") -ne $MHR_SHA.ToUpper()) { Fail 'sam-3d-body-dinov3\assets\mhr_model.pt is not the expected file' }
    New-Item -ItemType Directory -Force "$sam\assets" | Out-Null
    Copy-Item "$($s.FullName)\model_config.yaml" $sam; Copy-Item "$($s.FullName)\assets\mhr_model.pt" "$sam\assets"
    Say '  SAM 3D Body: OK (from USER_DOWNLOADS)' 'Green'
  } elseif (-not $NoPrompt) {
    Say ''
    Say '  SAM 3D Body: Meta approves access by hand on Hugging Face (free account).' 'Yellow'
    Say "    1. On $SAM_PAGE fill in the access form. Approval can take a while (you get an e-mail)." 'Yellow'
    Say "    2. Once approved, make an access token (type: Read) at $HF_TOKENS" 'Yellow'
    Say '    3. Paste the token here. It is used for this download only and is NOT saved.' 'Yellow'
    Start-Process $SAM_PAGE
    $sec = Read-Host '  Paste your Hugging Face token (or just press Enter to skip for now)' -AsSecureString
    $tok = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    if ($tok) {
      $env:HF_TOKEN = $tok.Trim(); $env:FAB_HOME = Join-Path $CACHE 'fab'
      $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try { & "$VFAB\Scripts\python.exe" -c "import fab; fab.download_sam3d(r'$sam')" 2>&1 | ForEach-Object { Add-Content -LiteralPath $LOG -Value "$_" } } finally { $ErrorActionPreference = $eap }
      $code = $LASTEXITCODE
      Remove-Item Env:HF_TOKEN; $tok = $null
      if ($code -eq 0 -and (Test-Path "$sam\model_config.yaml")) { Say '  SAM 3D Body: OK' 'Green' }
      else { Say '  SAM 3D Body: the download was refused. Is your access approved yet, and is the token right? (details in install_log.txt)' 'Yellow'; $pending += "SAM 3D Body: access on $SAM_PAGE, then your token" }
    } else { $pending += "SAM 3D Body: access on $SAM_PAGE, then your token" }
  } else { $pending += "SAM 3D Body: access on $SAM_PAGE, then your token (or the downloaded folder in USER_DOWNLOADS)" }
} else { Say '  SAM 3D Body: already set up' 'Green' }

# ---- 8b. Blender add-on notes (optional tool for fine-tuning) ----
# blender-hkx has no downloadable release on GitHub (its converter needs the Havok SDK, which can't be
# redistributed), so the installer only writes instructions; nothing is downloaded here.
$BL = Join-Path $ROOT 'Blender_addon'
New-Item -ItemType Directory -Force $BL | Out-Null
@"
AR27 - fine-tuning your animations in Blender (optional, EXPERIMENTAL)
======================================================================

Not tested end to end by the AR27 team yet. Please report what works and what doesn't.

THE ADD-ON (get it yourself, once)
  AR27 uses the blender-hkx add-on by jgernandt (MIT licence):
    https://github.com/jgernandt/blender-hkx
  It needs a small converter program that its author is not allowed to publish on GitHub (it is built
  with Havok's SDK), so GitHub has no ready-made download. Ready-to-use packages of the add-on are shared
  on Nexus Mods (Skyrim Special Edition): search there for "blender-hkx" or "HKX animation Blender".
  The original add-on targets Blender 3.2; check the package's page for the Blender version it supports.
  1. Install that Blender version: https://www.blender.org/download/previous-versions/
  2. Blender: Edit > Preferences > Add-ons > Install... > pick the add-on .zip; tick it to enable it.
  3. In the add-on's preferences, set the location of its converter program (see the package's notes).

GET AN ANIMATION INTO BLENDER
  1. In AR27, tick "Also export for Blender (LE)" and process your video.
  2. In the finished mod folder you get a "_for_blender" folder with:
       <name>_LE.hkx      your animation (the 32-bit format the add-on can read)
       skeleton_LE.hkx    the skeleton it was made for
       HOW_TO_USE_IN_BLENDER.txt   step-by-step import/export notes
  3. Blender: File > Import > Havok Animation (.hkx) > pick <name>_LE.hkx, use skeleton_LE.hkx, scale 1.

SEND IT BACK TO SKYRIM
  File > Export > Havok Animation (.hkx), 64-bit (SE), same skeleton, 30 fps. Put the file where the
  original was in your mod (the OpenAnimationReplacer folder), then run Pandora.
"@ | Set-Content -LiteralPath (Join-Path $BL 'HOW_TO_INSTALL_AND_USE.txt') -Encoding utf8

# ---- done ----
if ($pending) {
  Step 'ALMOST DONE. Still needed (free sign-ups, see README_INSTALL.md):'
  $pending | ForEach-Object { Say "  - $_" 'Yellow' }
  Say 'Download them, then run install.bat again: it finds them in your Downloads folder by itself.' 'Yellow'
  Say 'Until then AR27 opens, but it can''t convert videos.' 'Yellow'
  exit 2
}
Step 'DONE! Start AR27 with the AR27 shortcut (in this folder, or on your desktop).'
exit 0
