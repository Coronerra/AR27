# AR27 (Coronerra's Animation Revolution) - portable installer.
# Installs EVERYTHING inside the folder this script is in (like ComfyUI portable): its own Python, two venvs,
# FAB + FAH (pinned), model weights (SHA256-checked), ffmpeg, serde-hkx. Nothing system-wide, no admin rights.
# Safe to re-run: finished steps are skipped. Run it again after dropping the sign-up files into USER_DOWNLOADS.
#   install.bat              normal install / update
#   install.bat -CheckOnly   only check prerequisites and report what is missing
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'          # much faster Invoke-WebRequest
# Two layouts: the package (install.bat next to app\) or the GitHub repo/ZIP (installer\install.bat, tools\ at root).
# Either way everything installs into ROOT.
if (Test-Path (Join-Path $PSScriptRoot 'app\tools\app\pipeline.py')) {
  $ROOT = $PSScriptRoot; $APP = Join-Path $ROOT 'app'
} elseif (Test-Path (Join-Path $PSScriptRoot '..\tools\app\pipeline.py')) {
  $ROOT = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path; $APP = $ROOT
} else { $ROOT = $PSScriptRoot; $APP = Join-Path $ROOT 'app' }
$DL = Join-Path $ROOT 'USER_DOWNLOADS'           # the user drops sign-up files here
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

function Say($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c; Add-Content -LiteralPath $LOG -Value "[$(Get-Date -f 'HH:mm:ss')] $m" }
function Step($m) { Say "`n=== $m" 'Cyan' }
function Fail($m) { Say "ERROR: $m" 'Red'; Say 'Fix the problem above, then run install.bat again (finished steps are skipped).' 'Yellow'; exit 1 }
# Native tools (uv, git, hf, pip) print progress on stderr. Under 'Stop', Windows PowerShell 5.1 turns each such
# line into a terminating error, so run them with 'Continue' and judge success by the exit code only.
function Run($exe, [string[]]$a) {
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $exe @a 2>&1 | ForEach-Object { Add-Content -LiteralPath $LOG -Value "$_" } } finally { $ErrorActionPreference = $eap }
  if ($LASTEXITCODE -ne 0) { Fail "$exe $($a -join ' ') failed (exit $LASTEXITCODE). See install_log.txt" }
}
function Quiet($exe, [string[]]$a) {   # run a native probe, ignore its stderr, return its stdout
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { & $exe @a 2>$null } finally { $ErrorActionPreference = $eap }
}
function Get-File($url, $out) { Say "  downloading $url"; Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing -Headers @{ 'User-Agent' = 'AR27-installer' } }
function Sha($p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToUpper() }

Say "AR27 installer - folder: $ROOT" 'Green'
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
} else { $missing += 'an NVIDIA GPU with CUDA + recent driver (CUDA 12.8 support; RTX 50-series needs a 2025+ driver; 12 GB+ GPU memory recommended)' }
$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) { Say "  git: $((git --version))" } else { $missing += 'Git for Windows (https://git-scm.com/download/win) - needed to fetch FAB/FAH and the robot description' }
$free = [math]::Round((Get-PSDrive ($ROOT.Substring(0, 1))).Free / 1GB)
Say "  free space on $($ROOT.Substring(0,2)) $free GB (need ~25 GB)"
if ($free -lt 25) { $missing += 'about 25 GB free disk space on this drive' }
if (-not (Test-Path (Join-Path $APP 'tools\app\pipeline.py'))) { $missing += "the 'app' folder from the AR27 package next to install.bat" }
if ($missing) { $missing | ForEach-Object { Say "  MISSING: $_" 'Red' }; Fail 'prerequisites missing' }
Say '  OK' 'Green'
if ($CheckOnly) { Say 'Check only: done.' 'Green'; exit 0 }

# ---- 1. uv (single exe) + Python ----
Step '1. Python (portable, via uv)'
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

# ---- 2. venvs + torch ----
Step '2. Python environments + PyTorch (CUDA 12.8) - large download, be patient'
foreach ($v in @($VFAB, $VFAH)) {
  if (-not (Test-Path "$v\Scripts\python.exe")) { Run $UV @('venv', $v, '--python', $PY) }
  $have = Quiet "$v\Scripts\python.exe" @('-c', 'import torch;print(torch.__version__)')
  if ($have -notmatch '^2\.11\.0') { Run $UV (@('pip', 'install', '--python', "$v\Scripts\python.exe") + $TORCH + @('--index-url', $TORCH_INDEX)) }
}

# ---- 3. FAB + FAH code (pinned) ----
Step '3. FAB (body) and FAH (hands) at pinned versions'
foreach ($r in @(@('FAB', 'https://github.com/noahcao/FAB.git', $FAB_COMMIT, $VFAB), @('FAH', 'https://github.com/noahcao/FAH.git', $FAH_COMMIT, $VFAH))) {
  $d = Join-Path $ROOT $r[0]
  if (-not (Test-Path "$d\.git")) { Run 'git' @('-c', 'core.autocrlf=false', 'clone', '--quiet', $r[1], $d) }
  Run 'git' @('-C', $d, '-c', 'core.autocrlf=false', 'checkout', '--quiet', $r[2])
  Run $UV @('pip', 'install', '--python', "$($r[3])\Scripts\python.exe", '-e', $d)
}
Run $UV @('pip', 'install', '--python', "$VFAB\Scripts\python.exe", 'tkinterdnd2==0.7.0')
# 3D preview window (Studio): an OpenGL view inside the Tk window
Run $UV @('pip', 'install', '--python', "$VFAB\Scripts\python.exe", 'PyOpenGL==3.1.10', 'pyopengltk==0.0.4')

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

# ---- 6. robot description (FAB-L needs it) ----
Step '6. Unitree G1 description (needed by FAB-L)'
if (-not (Test-Path (Join-Path $CACHE 'fab\g1\g1_29dof.urdf'))) {
  Run "$VFAB\Scripts\python.exe" @((Join-Path $APP 'tools\fetch_g1.py'), '--fab', (Join-Path $ROOT 'FAB'), '--out', (Join-Path $CACHE 'fab\g1'))
}

# ---- 7. the user's sign-up files (see README_INSTALL.md) ----
Step '7. Your sign-up downloads (USER_DOWNLOADS folder)'
$pending = @()
# SMPL
if (-not (Test-Path (Join-Path $CACHE 'fab\body_models\smpl\SMPL_NEUTRAL.pkl'))) {
  $z = Get-ChildItem $DL -Filter 'SMPL_python_v.1.1.0*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($z) {
    Expand-Archive -LiteralPath $z.FullName -DestinationPath (Join-Path $CACHE 'smpl_src') -Force
    $bash = Join-Path (Split-Path (Split-Path $git.Source)) 'bin\bash.exe'
    $src = (Get-ChildItem (Join-Path $CACHE 'smpl_src') -Directory | Select-Object -First 1).FullName -replace '\\', '/' -replace '^([A-Za-z]):', '/$1'
    $fabu = (Join-Path $ROOT 'FAB') -replace '\\', '/' -replace '^([A-Za-z]):', '/$1'
    $home_ = (Join-Path $CACHE 'fab') -replace '\\', '/'
    Run $bash @('-lc', "cd '$fabu' && FAB_HOME='$home_' bash scripts/download_body_models.sh '$src'")
  } else { $pending += 'SMPL  -> put SMPL_python_v.1.1.0.zip in USER_DOWNLOADS' }
}
# MANO
if (-not (Test-Path (Join-Path $CACHE 'fah\mano\MANO_RIGHT.pkl'))) {
  $z = Get-ChildItem $DL -Filter 'mano_v1_2*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($z) {
    Expand-Archive -LiteralPath $z.FullName -DestinationPath (Join-Path $CACHE 'mano_src') -Force
    $models = (Get-ChildItem (Join-Path $CACHE 'mano_src') -Recurse -Filter 'MANO_RIGHT.pkl' | Select-Object -First 1).DirectoryName
    Push-Location (Join-Path $ROOT 'FAH'); try { Run "$VFAH\Scripts\python.exe" @('bench\convert_mano.py', $models, (Join-Path $CACHE 'fah\mano')) } finally { Pop-Location }
  } else { $pending += 'MANO  -> put mano_v1_2.zip in USER_DOWNLOADS' }
}
# SAM 3D Body (gated): a downloaded folder in USER_DOWNLOADS
$sam = Join-Path $CACHE 'fab\sam-3d-body-dinov3'
if (-not (Test-Path "$sam\assets\mhr_model.pt")) {
  $s = Get-ChildItem $DL -Directory -Filter 'sam-3d-body-dinov3*' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($s -and (Test-Path "$($s.FullName)\model_config.yaml") -and (Test-Path "$($s.FullName)\assets\mhr_model.pt")) {
    if ((Sha "$($s.FullName)\assets\mhr_model.pt") -ne $MHR_SHA.ToUpper()) { Fail 'sam-3d-body-dinov3\assets\mhr_model.pt is not the expected file' }
    New-Item -ItemType Directory -Force "$sam\assets" | Out-Null
    Copy-Item "$($s.FullName)\model_config.yaml" $sam; Copy-Item "$($s.FullName)\assets\mhr_model.pt" "$sam\assets"
  } else { $pending += 'SAM 3D Body -> put the downloaded sam-3d-body-dinov3 folder (model_config.yaml + assets\mhr_model.pt) in USER_DOWNLOADS' }
}

# ---- 7b. Blender add-on notes (optional tool for fine-tuning) ----
# blender-hkx has no downloadable release on GitHub (its converter needs the Havok SDK, which can't be
# redistributed), so the installer only writes instructions; nothing is downloaded here.
Step '7b. Blender fine-tuning notes (optional)'
$BL = Join-Path $ROOT 'Blender_addon'
New-Item -ItemType Directory -Force $BL | Out-Null
Say "  instructions: $BL\HOW_TO_INSTALL_AND_USE.txt"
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

# ---- 8. app config + launcher ----
Step '8. App settings and launcher'
$cfg = @{ toolchain_root = $ROOT; fab_venv = $VFAB; fah_venv = $VFAH; ffmpeg_bin = (Join-Path $TOOLS 'ffmpeg\bin') }
[IO.File]::WriteAllText((Join-Path $APP 'tools\app\config.json'), ($cfg | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))   # no BOM
@"
@echo off
rem AR27 Converter. Double-click, or drag a video onto this file.
start "" "%~dp0venv-fab\Scripts\pythonw.exe" "%~dp0$(if ($APP -eq $ROOT) { '' } else { 'app\' })tools\app\gui.py" %1
"@ | Set-Content -LiteralPath (Join-Path $ROOT 'AR27.bat') -Encoding ascii
Say '  AR27.bat created' 'Green'

# ---- done ----
if ($pending) {
  Step 'ALMOST DONE - these need your sign-up downloads (see README_INSTALL.md):'
  $pending | ForEach-Object { Say "  - $_" 'Yellow' }
  Say 'Drop them into USER_DOWNLOADS and run install.bat again.' 'Yellow'
  exit 2
}
Step 'ALL DONE. Start the program with AR27.bat'
exit 0
