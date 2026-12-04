# AR27 (Coronerra's Animation Revolution): installation

Turns a video of a person into a Skyrim SE/AE animation mod. This is a **portable** install, like ComfyUI
portable: everything goes into one folder, with nothing installed system-wide and no admin rights needed.

## What you need first
| | |
|---|---|
| Windows 10/11, 64-bit | |
| **NVIDIA GPU** with a recent driver | Tested on an RTX 5090. Other recent NVIDIA cards should work, slower. CUDA comes with AR27 (inside PyTorch): you only need the normal NVIDIA driver |
| **At least 12 GB of GPU memory (VRAM)** | A 6-second two-person clip used 10.1 GB during body tracking. With less, it may run out of memory (the installer warns you) |
| **~25 GB free disk** | Python, PyTorch, the AI models |
| In Skyrim: **XP32 Maximum Skeleton (XPMSSE)**, **Open Animation Replacer**, **Pandora** (or Nemesis); **OStim Standalone** for OStim packs | To play the animations you make |

Nothing else: Python, Git and CUDA are **not** needed on your PC (AR27 brings its own Python).

## Step 1: unpack and install
1. Download **`AR27_<version>.zip`** from the repo's **Releases** (right side of the repo page).
2. Unpack it somewhere **without spaces in the path**, for example straight onto `D:\`. You get one folder,
   **`D:\AR27`**, with `install.bat` in it.
3. Double-click **`install.bat`**. A window opens and shows every step. It downloads and sets up Python, PyTorch,
   FAB and FAH (the body and hand trackers), their model weights, ffmpeg and the Havok converter, all inside
   `D:\AR27`. **Every download is checksum-verified.** The first time takes a while (about 6 GB).
4. It makes an **AR27 shortcut** (with the AR27 icon) in the folder and asks whether you want one on your desktop.

*Latest code instead of a release:* **Code > Download ZIP**, unpack it, then double-click `installer\install.bat`
(same installer).

## Upgrading from an earlier version
1. Close AR27.
2. Unpack the new **`AR27_<version>.zip`** to the **same place** as before (e.g. `D:\`), so its `AR27` folder lands on
   your existing one. Choose **Replace the files in the destination** when Windows asks.
3. Double-click **`install.bat`**. It only adds what the new version needs (finished steps are skipped). It takes
   seconds when nothing new is needed.

Your sign-up files, model weights, venvs, settings (`last_job.json`) and the skeletons AR27 read from your game are
kept: the zip only contains the program files. Your own mods and videos are elsewhere and are never touched.
Starting fresh instead? Unpack into a new folder and follow Step 1.

## Step 2: three free sign-ups (the licences don't allow us to ship these files)
At the end, the installer walks you through three free downloads. It opens each page in your browser for you.

| # | What | You do | The installer does |
|---|---|---|---|
| 1 | **SMPL** (body model) | On https://smpl.is.tue.mpg.de register (free), accept the licence, then under Downloads download **"SMPL for Python", version 1.1.0** | Waits until the browser has saved `SMPL_python_v.1.1.0.zip` in your **Downloads** folder, moves it into `USER_DOWNLOADS` and sets it up |
| 2 | **MANO** (hand model) | On https://mano.is.tue.mpg.de register (free), accept the licence, then download **"Models & Code"** | Same: picks up `mano_v1_2.zip` from Downloads and converts it |
| 3 | **SAM 3D Body** (Meta) | On https://huggingface.co/facebook/sam-3d-body-dinov3 (free Hugging Face account) fill in the access form. **Meta approves requests by hand**, which can take a while; you get an e-mail. Then make an **access token** (type *Read*) at https://huggingface.co/settings/tokens and paste it into the installer window | Downloads the two small files it needs with your token. **The token is used for this download only and is not saved** |

- Press **S** while it waits to skip one for now, or just press Enter at the token question.
- **Run `install.bat` again any time** to finish: finished steps are skipped, and it finds downloads already in
  your Downloads folder by itself.
- AR27 never asks for your SMPL, MANO or Hugging Face password: you log in on those sites yourself, in your browser.
- Already have them? Drop `SMPL_python_v.1.1.0.zip`, `mano_v1_2.zip` and a `sam-3d-body-dinov3` folder (with
  `model_config.yaml` and `assets\mhr_model.pt`) into `USER_DOWNLOADS` and run `install.bat`.

When everything is set up the window says **DONE**. Press any key to close it.

## Step 3: use it
- Double-click the **AR27** shortcut (or drag a video onto `AR27.bat`).
- Pick a tab, choose a video and an output folder, then press the Make button. Install the resulting mod with your
  mod manager, then **run Pandora (or Nemesis)** and start the game.
- If a sign-up download is still missing, AR27 tells you which one when it starts.
- The first run of a video takes a few minutes. Changing sliders and making it again takes seconds.
- Best videos: one person, still camera, whole body visible, good light, 5-60 seconds. The user manual
  (`app\MANUAL.md`) covers everything else.

## Optional: fine-tune in Blender
*Experimental.* AR27 can export your animation for the **blender-hkx** add-on (by jgernandt). The add-on isn't
downloadable from GitHub (its converter is built with Havok's SDK), so you get it yourself from Nexus Mods; the
installer writes the steps to **`Blender_addon\HOW_TO_INSTALL_AND_USE.txt`** in your AR27 folder. Then tick
"Also export for Blender (LE)" in AR27 to get importable files in the mod's `_for_blender` folder.

## Troubleshooting
- **"invalid peer certificate" / download errors:** antivirus HTTPS scanning (Norton, Kaspersky...). The installer
  already trusts the Windows certificate store; re-run it. If it persists, pause web scanning during install.
- **"Access is denied", or the PC freezes, on the first conversion:** antivirus is checking the newly installed
  programs the first time they run. Norton's **CyberCapture** can hold them (and sometimes the whole PC) for a few
  minutes while it uploads and scans them. Wait for it to finish, then press the Make button again: the tracking
  that already finished is reused. To avoid it, add your AR27 folder to your antivirus's exclusions (in Norton:
  Settings > Antivirus > Scans and Risks > Exclusions) before the first conversion.
- **SAM 3D Body download refused:** your access isn't approved yet (check your e-mail), or the token was mistyped.
  Run `install.bat` again later.
- **Something failed:** read `install_log.txt` in your AR27 folder, fix it, and run `install.bat` again.
- **Check without installing:** run `install.bat -CheckOnly` from a command prompt.

## Licences (important)
- AR27's own code: Apache-2.0 (`app\LICENSE`, credit required: `app\NOTICE`). Any public release must also credit That Guy (Coronerra) somewhere people will see it.
- The FAB/FAH model weights are licensed for **research and non-commercial use only**. Don't sell animations made
  with AR27 or put them behind a paywall.
- SMPL, MANO and SAM 3D Body have their own licences, which you accept when you sign up.
- **No adult content.** You need the rights to your video and consent from the people in it.

## Credits
AR27 by That Guy (Coronerra).

**Alpha testers**, thank you!
- [tetherball88](https://github.com/tetherball88)
- [nicklo8382-sys](https://github.com/nicklo8382-sys)
- [JezebelGraves](https://github.com/JezebelGraves)
- [MinLL](https://github.com/MinLL)
- [goncalo22](https://github.com/goncalo22)

Built on: FAB and FAH by Noah Cao et al. (body and hand tracking), XP32 Maximum Skeleton (XPMSSE), serde-hkx
(Havok conversion), PyTorch, ffmpeg and uv. SMPL, MANO and SAM 3D Body belong to their owners and are downloaded by
you.
