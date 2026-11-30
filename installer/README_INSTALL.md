# AR27 (Coronerra's Animation Revolution): installation

Turns a video of a person into a Skyrim SE/AE animation mod. This is a **portable** install, like ComfyUI
portable: everything goes into one folder you choose, with nothing installed system-wide and no admin rights
needed.

## What you need first
| | |
|---|---|
| Windows 10/11, 64-bit | |
| **NVIDIA GPU with CUDA** and a recent driver | Tested on an RTX 5090. Other recent NVIDIA cards should work, slower |
| **At least 12 GB of GPU memory (VRAM)** | A 6-second two-person clip used 10.1 GB during body tracking. With less, it may run out of memory (the installer warns you) |
| **~25 GB free disk** | Python, PyTorch, the AI models |
| **Git for Windows** | https://git-scm.com/download/win (default options are fine) |
| In Skyrim: **XP32 Maximum Skeleton (XPMSSE)**, **Open Animation Replacer**, **Pandora** (or Nemesis) | To play the animations you make |

## Step 1: run the installer
1. Make an **empty folder with no spaces in its path**, e.g. `D:\AR27`.
2. Get AR27 into it, either way:
   - **From a release (recommended):** on the repo page, under **Releases** (right side), download
     **`AR27_<version>.zip`** and extract it into `D:\AR27` (so you have `D:\AR27\installer\`, `D:\AR27\tools\`, ...).
   - **Latest code:** click **Code → Download ZIP**, then extract the *contents* of its top folder into `D:\AR27`.

   Then double-click **`installer\install.bat`**.
3. The installer downloads and sets up Python, PyTorch, FAB and FAH (the body and hand
   trackers), their model weights, ffmpeg and the Havok converter. **Every download is checksum-verified.**
   The first time takes a while (about 8 GB download).
4. At the end it lists the **3 sign-up downloads** it can't get by itself (step 2). That's expected.

## Step 2: three free sign-ups (the licences don't allow us to ship these files)
Make free accounts and download these files. **Don't unzip anything:** drop the files as they are into the
**`USER_DOWNLOADS`** folder inside your AR27 folder.

| # | What | Where to sign up | What to download | Drop into `USER_DOWNLOADS` as |
|---|---|---|---|---|
| 1 | **SMPL** (body model) | https://smpl.is.tue.mpg.de (Register, accept the licence) | Downloads → **"SMPL for Python, version 1.1.0"** | `SMPL_python_v.1.1.0.zip` (as downloaded) |
| 2 | **MANO** (hand model) | https://mano.is.tue.mpg.de (Register, accept the licence) | Downloads → **"Models & Code"** | `mano_v1_2.zip` (as downloaded) |
| 3 | **SAM 3D Body** (Meta) | https://huggingface.co/facebook/sam-3d-body-dinov3 (needs a free Hugging Face account; click **"Agree and access repository"**. **Meta approves requests by hand**, which can take a while) | Once approved: the files **`model_config.yaml`** and **`assets/mhr_model.pt`** (the big `model.ckpt` is NOT needed) | a folder named **`sam-3d-body-dinov3`** containing `model_config.yaml` and `assets\mhr_model.pt` |

Then **run `install.bat` again**. It finds the files, sets them up (and checks `mhr_model.pt`'s checksum) and
finishes. You can run it again any time; finished steps are skipped.

Example of a correct `USER_DOWNLOADS` folder:
```
D:\AR27\USER_DOWNLOADS\
    SMPL_python_v.1.1.0.zip
    mano_v1_2.zip
    sam-3d-body-dinov3\
        model_config.yaml
        assets\
            mhr_model.pt
```

## Step 3: use it
- Double-click **`AR27.bat`** (or drag a video onto it).
- Choose an output folder, then press **Process video**. Install the resulting mod folder with your mod manager,
  then **run Pandora (or Nemesis)** and start the game.
- The first run of a video takes a few minutes. Changing sliders and processing again takes seconds.
- Best videos: one person, still camera, whole body visible, good light, 5-60 seconds.

## Optional: fine-tune in Blender
*Experimental.* AR27 can export your animation for the **blender-hkx** add-on (by jgernandt). The add-on isn't
downloadable from GitHub (its converter is built with Havok's SDK), so you get it yourself from Nexus Mods; the
installer writes the steps to **`Blender_addon\HOW_TO_INSTALL_AND_USE.txt`** in your AR27 folder. Then tick
"Also export for Blender (LE)" in AR27 to get importable files in the mod's `_for_blender` folder.

## Troubleshooting
- **"invalid peer certificate" / download errors:** antivirus HTTPS scanning (Norton, Kaspersky...). The installer
  already trusts the Windows certificate store; re-run it. If it persists, pause web scanning during install.
- **"Access is denied" on the first conversion:** antivirus (seen with Norton) is scanning the newly installed
  programs. Wait for it to finish (or allow the AR27 folder), then press "Process video" again.
- **Something failed:** read `install_log.txt` in your AR27 folder, fix it, and run `install.bat` again.
- **Check without installing:** `install.bat -CheckOnly`.

## Licences (important)
- The FAB/FAH model weights are licensed for **research and non-commercial use only**. Don't sell animations made
  with AR27 or put them behind a paywall.
- SMPL, MANO and SAM 3D Body have their own licences, which you accept when you sign up.
- **No adult content.** You need the rights to your video and consent from the people in it.
