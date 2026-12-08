# How to install AR27 (Coronerra's Animation Revolution)

AR27 turns a video of a person into a Skyrim animation. This guide takes you through installing it, one step at a
time. You don't need to know anything about programming.

**In short:** unzip one folder, double-click `install.bat`, wait, then do three free sign-ups. That's it.

Everything AR27 needs goes into **one folder**. Nothing is installed anywhere else on your PC (just one small note of where AR27 is), and you don't need
to be an administrator. To remove AR27 later, just delete that folder (and, if you like, the small `%LOCALAPPDATA%\AR27` folder that remembers where it is).

---

## Before you start: check your PC

| You need | Why |
|---|---|
| **Windows 10 or 11** (64-bit) | |
| **An NVIDIA graphics card with at least 12 GB of memory (VRAM)** | The AI that reads the video runs on the graphics card. AMD and Intel cards don't work. Not sure how much memory your card has? The installer checks it and tells you |
| **An up-to-date NVIDIA driver** | That's all. You do **not** need to install Python, CUDA or anything else: AR27 brings everything with it |
| **About 25 GB of free disk space** | For the AI models |
| **About 6 GB of internet download** | The installer downloads it for you. It's done once |

**To play the animations in Skyrim** (SE or AE) you also need these mods, installed the normal way with your mod
manager (Mod Organizer 2 or Vortex):
- **XP32 Maximum Skeleton (XPMSSE)**: always.
- **Pandora** (or Nemesis): always. It's the tool that tells the game about new animations.
- **Open Animation Replacer**: for animations that replace a game animation (like the standing idle).
- **OStim Standalone**: only if you want to make OStim scenes.

---

## Installing for the first time

### Step 1: download

Go to the AR27 page on GitHub. On the right side, click **Releases**, then download **`AR27_0.1.3.zip`** (the
number may be newer). Don't download the "Source code" files: those are for programmers.

### Step 2: unzip it to the right place

AR27 must sit in a folder **with no spaces in its name**. The easiest place is straight on a drive, like `D:\`.

1. Right-click the zip and choose **Extract All...**
2. Windows suggests a folder. **Change it** to just the drive, for example `D:\`, then click **Extract**.
3. You should now have a folder called **`D:\AR27`** with `install.bat` inside it.

> **Common mistake:** if you keep Windows' suggestion you get a folder inside a folder
> (`...\AR27_0.1.3\AR27\`), often under `Downloads`. It may still work, but a short path like `D:\AR27` is safest.
> Folders like `C:\Program Files` or `My Stuff\AR27` (with spaces) cause problems.

### Step 3: run the installer

1. Open the `AR27` folder and double-click **`install.bat`**.
   - If Windows asks whether you want to run it, choose **Run** (or **More info**, then **Run anyway**).
2. A black window opens and shows what it's doing. **Leave it open** and let it work. The first time takes a while
   (it downloads about 6 GB). You can use your PC meanwhile.
3. Near the end it asks: *Also put an AR27 shortcut on your desktop?* Press **Y** then **Enter** for yes.

It then moves on to the sign-ups (Step 4). **Don't close the window.**

### Step 4: three free sign-ups

Three of the files AR27 needs can't be shipped with it: their owners want each user to sign up and download them
personally. All three are free. **The installer opens each web page for you, one at a time,** and tells you what
to click. You only do the part in your web browser; the installer does the rest.

**Sign-up 1: SMPL (a body model)**
1. On the page that opens (smpl.is.tue.mpg.de), click **Register**, fill in the form and confirm your e-mail.
2. Log in, accept the licence, go to **Download**, and download **"SMPL for Python"** (version 1.1.0).
3. Let your browser save it to your **Downloads** folder (the normal place). The installer is watching that folder:
   it finds the file by itself and carries on.

**Sign-up 2: MANO (a hand model)**
1. Same as above, on mano.is.tue.mpg.de (you need a separate account there).
2. Download **"Models & Code"**. Again, the installer picks it up from your Downloads folder by itself.

**Sign-up 3: SAM 3D Body (from Meta, on Hugging Face)**
This one has two parts, and the first part needs patience:
1. On the page that opens, make a free **Hugging Face** account if you don't have one, log in, and fill in the
   **access request form** on that page.
2. **Wait for approval.** Meta checks requests by hand. It can take hours or days; you get an e-mail when you're
   approved. You don't have to keep the installer open while you wait (see "Can I stop and finish later?" below).
3. Once approved, make an **access token**: on huggingface.co go to **Settings > Access Tokens > Create new
   token**, choose the type **Read**, create it and copy it.
4. Paste it into the installer window when it asks (**Ctrl+V** or a right-click), then press **Enter**. It shows
   as `*****`: that's normal, it's hidden on purpose.

Your token is used for this one download and is **not saved**. AR27 never asks for your passwords: you only ever
log in on those websites yourself, in your own browser.

### Step 5: done

When everything is in place, the window says **DONE**. Press any key to close it.

Start AR27 with the **AR27** shortcut (in the AR27 folder, or on your desktop if you said yes).

---

## Can I stop and finish later?

Yes. **Running `install.bat` again is always safe.** It skips everything that's already done and continues where
it stopped.

- Waiting for a sign-up (for example Meta's approval)? Press **S** to skip that one for now, or just press
  **Enter** when it asks for the token. Run `install.bat` again later to finish it.
- Closed the window by accident, lost internet, or the PC restarted? Just run `install.bat` again.
- Already downloaded a sign-up file earlier? Leave it in your Downloads folder: the installer finds it.
- If AR27 starts while a sign-up is still missing, it tells you which one.

---

## Upgrading from an older version

**You never need to delete AR27 or download the models again.** Your settings, sign-ups (SMPL, MANO, SAM 3D Body)
and downloaded models are kept, so you don't need a new Hugging Face token either. Only the program files are
replaced.

1. Close AR27.
2. Download the new `AR27_<version>.zip` and extract it **anywhere** (on top of your old `AR27` folder, or a new
   folder, it doesn't matter).
3. Double-click **`install.bat`** in the folder you just extracted.
   - If that is a new folder, the installer finds your earlier AR27 (for example `D:\AR27`) and asks
     **"Update D:\AR27 ?"**. Press **Enter** (yes): the new program goes into your old folder and the installer
     finishes there. Nothing is downloaded again. Afterwards you can delete the folder you just extracted.
   - If you extracted on top of the old folder (choose **Replace the files in the destination** when Windows asks),
     it simply carries on there.
4. It only adds what the new version needs; usually that takes a minute.

Your own mods and videos are somewhere else and are never touched.
Want a completely fresh start instead? Extract into a new, empty folder, run `install.bat` and answer **N** when it
offers to update your earlier AR27 (or run `install.bat -Fresh`).

AR27 remembers where it is installed in one small text file, `%LOCALAPPDATA%\AR27\install_folder.txt`, so the next
version can find it. That is the only thing AR27 puts outside its own folder.

---

## Using it

1. Double-click the **AR27** shortcut. (Or drag a video file onto `AR27.bat`.)
2. Pick a tab at the top (start with **OAR mod**), choose your video and an output folder, then press the big
   **Make** button.
3. Install the zip it makes with your mod manager, then **run Pandora** (or Nemesis), and start the game.
   **Run Pandora every time** you add or change an animation, or the game won't see it.

Good to know:
- The first time you use a video it takes a few minutes. After that, changing settings and making it again takes
  seconds.
- Best videos: **one person, camera standing still, whole body in view, good light, 5 to 60 seconds long.**
- The **user manual** (`app\MANUAL.md` in your AR27 folder) explains everything else, step by step.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| **Step 6 stops with "AR27 could not download ..." or `CERTIFICATE_VERIFY_FAILED` / "unable to get local issuer certificate"** | Python does not trust that web site's security certificate. Either Windows is missing a root certificate (browsers fetch it by themselves, Python doesn't), or your antivirus checks web traffic (HTTPS scanning). The web site itself is fine. **1.** Open the address the installer printed once in Edge or Chrome (cancel the download if it starts), then run `install.bat` again. **2.** Still failing: pause your antivirus's web / HTTPS protection for a few minutes, or add the AR27 folder to its exclusions, and run `install.bat` again. **3.** Last resort for the `data.tar.gz` file only: save it from your browser into the `USER_DOWNLOADS` folder inside your AR27 folder, and run `install.bat` again (the file inside it is checked against a known fingerprint). Finished steps are skipped each time |
| **"invalid peer certificate"** or other download errors | Usually your antivirus checking web traffic (Norton, Kaspersky...). Run `install.bat` again. If it keeps happening, pause the antivirus's web protection while installing |
| **"Access is denied", or the PC freezes, the first time you press Make** | Your antivirus is scanning AR27's new programs the first time they run (Norton's *CyberCapture* does this and can take a few minutes). Wait until it's finished, then press Make again: nothing is lost. To avoid it, add your AR27 folder to your antivirus's exclusions (Norton: Settings > Antivirus > Scans and Risks > Exclusions) |
| **SAM 3D Body download refused** | Meta hasn't approved you yet (check your e-mail), or the token was copied wrong. Run `install.bat` again later |
| **A warning that the folder path has spaces** | Move the AR27 folder somewhere like `D:\AR27` and run `install.bat` again |
| **Not enough GPU memory / disk space warning** | See "Before you start". Less than 12 GB of GPU memory may work for short, one-person clips, but can run out partway |
| **Anything else** | Open `install_log.txt` in your AR27 folder: it shows what failed. Then run `install.bat` again. When you ask for help, include that file |

*For experienced users:* `install.bat -CheckOnly` (from a command prompt in the AR27 folder) checks everything
without installing. *Latest code instead of a release:* **Code > Download ZIP** on GitHub, unzip it, and
double-click `installer\install.bat` (same installer).

---

## Optional: fine-tune in Blender

*Experimental, for people who already use Blender.* AR27 can export your animation for the **blender-hkx** add-on
(by jgernandt). That add-on has to come from Nexus Mods; the installer writes the steps into
**`Blender_addon\HOW_TO_INSTALL_AND_USE.txt`** in your AR27 folder. Then tick "Also export for Blender (LE)" in
AR27, and you get importable files in the mod's `_for_blender` folder.

---

## Licences (please read)

- AR27's own code: Apache-2.0 (`app\LICENSE`; credit is required, see `app\NOTICE`). Any public release must also
  credit That Guy (Coronerra) somewhere people will see it.
- The AI models (FAB/FAH) may be used for **research and non-commercial purposes only**. Don't sell animations made
  with AR27 or put them behind a paywall.
- SMPL, MANO and SAM 3D Body have their own licences, which you accept when you sign up.
- **You own what you create with AR27,** and you are responsible for it, including following the licences of any
  assets you bring in (for example Fab's licence).
- **Nothing involving minors, ever.**
- **Only use video you have the right to use,** and don't make sexual content of a real person without their consent.
- AR27 is provided **as is, with no warranty**. The author is not liable for what people make with it.
- Any third-party assets bundled with AR27 keep their own terms.

## Credits

AR27 by That Guy (Coronerra).

**Testers**, thank you!
- [tetherball88](https://github.com/tetherball88)
- [nicklo8382-sys](https://github.com/nicklo8382-sys)
- [JezebelGraves](https://github.com/JezebelGraves)
- [MinLL](https://github.com/MinLL)
- [goncalo22](https://github.com/goncalo22)

Built on: FAB and FAH by Noah Cao et al. (body and hand tracking), XP32 Maximum Skeleton (XPMSSE), serde-hkx
(Havok conversion), PyTorch, ffmpeg and uv. SMPL, MANO and SAM 3D Body belong to their owners and are downloaded by
you.
