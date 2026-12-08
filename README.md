<p align="center">
  <img src="tools/app/assets/ar27_banner.jpg" alt="Coronerra's Animation Revolution 2027 (AR27)" width="100%">
</p>

# Coronerra's Animation Revolution (AR27)

**Turn a video of a person into a Skyrim SE/AE animation.** Drop in a clip, press *Make*, and get a
ready-to-install Open Animation Replacer mod for male and female characters (XP32 Maximum Skeleton).

- **Edit animations you already have** (no video needed): open any Skyrim animation (from your game, a mod, the
  web, or AR27), turn the whole body or any bone by dragging **red / green / blue rings** in the 3D view, move the
  body or a knee, foot, elbow, hand, shoulder or head with the **arrows** (to fit your own, thicker or thinner
  bodies, or bigger heads), and save it as .hkx files or an OAR mod
- **Select several** people or bones with **Ctrl+click** and change them with one drag; turn several people each
  about their own hips or together round their **group centre**; hold the **middle mouse button** to slide the
  view up, down or sideways, like NifSkope
- **Cut and hold:** shorten the result without tracking again (or from the 3D view's timeline), and hold the first
  or last pose for as long as you like, breathing gently (a cuddle held while the camera pans out)
- **New from scratch** and **pose keys**: no video needed. Start standing, from the T-pose or a file's pose; pose
  the bones at a moment, say when the move starts, and AR27 fills in natural motion (the body leads, the hands
  follow, a small settle)
- **All bones**: pose the bones the video can't (skirt chains, weapons and props, the eye, wings, belly) on top of
  the tracked motion, a whole chain at once
- **Undo / Redo** (Ctrl+Z / Ctrl+Y) for every Studio and 3D-view edit: a wrong drag is one keypress away
- **Hover help on every button**: point at any button, tick box or list and it says what it does
- **Chain animations**: start exactly where another animation (or OStim scene) ends, or end where one starts;
  live bone coordinates in the 3D view and a pose report with every bone's exact position
- **Sway** rings: one drag makes a bone swing gently back and forth (a head turning while nuzzling, a nod, a
  foot tap); the mouse wheel nudges any ring or arrow 1 step at a time
- **Which way is up?** asked at every Make: from the feet, as the camera filmed it (lying down, getting up), or
  sitting up straight
- **Body tracking** from ordinary video (FAB) and **finger tracking** (FAH)
- **Retargeting** to the XPMSSE skeleton, with male/female body presets, natural shoulders, hand-to-head
  contact, planted-foot locking and jumps
- **Native 64-bit Skyrim SE .hkx** output, packaged as an OAR mod (priority and conditions configurable)
- A **Converter** program (dark-themed GUI + command line) with manual adjustment sliders, and fast re-runs
  after tweaks
- **Several people in the video?** Click the one to convert in the preview panel
- **OStim couple scenes** from two-person videos, and **OStim test packs** from animations you already have
  (experimental; non-adult test packs under an AR27 menu icon). Couples are kept from overlapping and hands
  that nearly meet are joined; fine-tune body spacing with OStim's Align menu. People sitting on the ground keep
  their seat (*Seated stay put*), even when they lean on each other
- **Pack builder:** turn your finished scenes into a real OStim pack with its own name, hub and icons, scenes in
  series you step through with Next / Back
- **Camera angles** *(experimental)*: merge two to five videos of the same scene from different camera angles, so
  what one camera can't see (an arm behind a back, the distance between partners) comes from the others
- **Partner position sliders** to move OStim partners closer, apart, sideways or up after a first run
- **Fix only part of a clip:** in the 3D view, *Edits apply to* the whole clip or a time range you make right
  there (+ New range from here): fix a drift late in a scene without touching the start
- **New project** button: every setting back to the default and the remembered last job wiped, between projects
  or before you record your screen; **Factory reset...** puts AR27 back to how it was freshly installed
- The **Studio**: bone-by-bone X / Y / Z sliders for up to two actors (a different shoulder angle, knees together
  for a thinner horse), mirrored left / right, for the whole clip or **time ranges** that ease in and out
- A live **3D preview** of the Studio and partner settings on **your own bodies and textures**, read from your game
  like BodySlide does (Skeleton / Meshes / Textures)
- **New runs, walks and attacks:** *Match the game's animation* fits your clip to the game's own version: its
  length, the attack's hit frame and the footstep sounds, in place and facing forward
- **Beasts:** animations for **werewolves, werebears and vampire lords**, or a **custom race** from its own skeleton;
  works from AI videos of the creature itself (*Video shows the creature*)
- **Tick boxes** to leave people out of a crowded video, and a **This PC** monitor (GPU memory, GPU load, RAM)
- A **WARNING** button with a disclaimer and a sourced guide to avoiding malware hidden in mod DLLs
- Optional export for **Blender** fine-tuning
- A **portable installer** (ComfyUI-portable style): unpack one AR27 folder, double-click install; everything
  installs inside it (no Python, Git or CUDA needed), it walks you through the three sign-ups, and you get an AR27
  shortcut

> Status: **v0.1.3.** Tested on an RTX 5090 with Skyrim SE 1.5.97 (Nolvus). Rough animations that you can
> refine in the Studio, or edit animations you already have.

> **Needs an NVIDIA GPU with CUDA and at least 12 GB of GPU memory (VRAM).** See [System requirements](#system-requirements).

## See it in action
<p align="center">
  <a href="https://youtu.be/xmKTRfk76eY" title="Watch on YouTube">
    <img src="https://img.youtube.com/vi/xmKTRfk76eY/maxresdefault.jpg" alt="AR27 dance comparison: in game (male), original video, in game (female)" width="85%">
  </a>
  <br>
  <sub><b>▶ Watch on YouTube:</b> a dance clip converted by AR27, side by side. In game (male) · original video · in game (female).</sub>
</p>

<p align="center">
  <a href="https://youtu.be/U0d6D9mnw1g" title="Watch on YouTube">
    <img src="https://img.youtube.com/vi/U0d6D9mnw1g/maxresdefault.jpg" alt="AR27 OStim couple scene: original video and in game, side by side" width="85%">
  </a>
  <br>
  <sub><b>▶ Watch on YouTube:</b> a two-person ballroom dance as an OStim scene. Original video · in game, with the close hold tuned by the partner position slider.</sub>
</p>

## Why OStim is here

OStim is only here because I remember VersuchDrei once saying that he had dreams of his framework being used for more than NSFW. Unfortunately the community never really took him up on this for animations. Even Tetherball88 tried by integrating a platonic intent in OStimNet. Well, as you can see from the ballroom dance test, this should hopefully help enable that dream.

## System requirements
| | |
|---|---|
| **GPU** | **NVIDIA with CUDA** and a recent driver (CUDA 12.8 support; RTX 50-series needs a 2025 or newer driver). AMD and Intel graphics are not supported |
| **GPU memory (VRAM)** | **At least 12 GB.** A 6-second two-person clip used **10.1 GB** during body tracking on our test PC (RTX 5090); longer clips and more people need more. With less, it may run out of memory partway through. The installer checks and warns you |
| **System** | Windows 10/11, 64-bit; about **25 GB** of free disk (Python, PyTorch and CUDA come with AR27) |
| **In game** | Skyrim SE/AE with XP32 Maximum Skeleton (XPMSSE), Pandora (or Nemesis), plus Open Animation Replacer for idle replacers or OStim Standalone for OStim scenes |

Tested on an RTX 5090 (32 GB) with 64 GB of RAM. The window's **This PC** bars and every job's log show how much GPU
memory and RAM your PC used, so you can see how close it comes to its limits.

## Install
Download **`AR27_<version>.zip`** from **Releases**, unpack it (for example to `D:\`, giving `D:\AR27`) and
double-click **`install.bat`**: it sets up everything inside that folder and walks you through three free sign-ups
(SMPL, MANO, SAM 3D Body) whose files the licences don't let us redistribute. Then start AR27 with its shortcut.
You need an NVIDIA GPU (at least 12 GB of GPU memory) and ~25 GB of disk; no Python, Git or CUDA install.
Step by step: **[installer/README_INSTALL.md](installer/README_INSTALL.md)**.

**Upgrading?** Close AR27, unpack the new zip over your AR27 folder (replace the files) and run `install.bat` again:
your sign-ups, models and settings stay. Details in the install guide.

## Also play Cyberpunk 2077?

[Cyberpunk AR27](https://github.com/Coronerra/Cyberpunk-AR27) is the Cyberpunk 2077 version. If you play both, drop the files into the same AR27 folder. They share the tracking models and Python, so the big downloads happen once and a second copy doesn't bloat your hard drive. Forks and new game versions are welcome to use the same technique: one folder, shared resources, to save end users' drives.

## Why Skyrim and Cyberpunk?

I started with Skyrim and had to fight with Grok and Claude, who thought it might not be possible. Then I had to hold Claude's hand building it. I've been working in SkyrimNet's Discord and saw we work with the Cyberpunk version as well. So I tested my theory on Cyberpunk and I was right. This can be applied to any skeleton-driven game.

## What does the future hold?

Whatever you can imagine. We're modders. We find a way. Create plugins for these to give them more or new options. Create AR27s for other games and share resources between versions so they don't bloat drives. Use it to develop your own game. Make movies... no more blue tracking dots needed. The future is now only limited to your own creativity and ingenuity.

Join the revolution in the [SkyrimNet Discord](https://discord.gg/gHHS7HpJS9).

## How to use it
The **[user manual](MANUAL.md)** covers editing animations you already have, recording a good video, making idle replacers, new runs, walks and attacks,
picking a person in multi-person videos, OStim couple scenes, camera angles (two to five cameras), the pack builder, OStim test packs from your own
`.hkx` files, the Studio and its 3D preview, getting it into the game, tuning, and troubleshooting.

## In game
Requires **XP32 Maximum Skeleton (XPMSSE)**, **Open Animation Replacer** and **Pandora** (or Nemesis). After
installing a generated mod, **run Pandora** before playing.

## Blender (optional)
*Experimental.* AR27 can export animations for the **blender-hkx** add-on (by jgernandt), which you get yourself
from Nexus Mods. The installer writes `Blender_addon\HOW_TO_INSTALL_AND_USE.txt` in your AR27 folder with the
steps for getting it and importing/exporting your animations.

## Licence
**Apache License 2.0**: see [LICENSE](LICENSE) and [NOTICE](NOTICE). You may use, modify and share this project,
but you **must give credit**. Keep the NOTICE crediting Coronerra / AR27, state your changes, and in any public
release credit That Guy (Coronerra) somewhere people will see it (the README, the mod page, or the in-app credits).

Generated animations depend on third-party models (FAB/FAH weights: **research and non-commercial use only**;
SMPL, MANO and SAM 3D Body have their own licences). **Don't sell or paywall** animations made with AR27.

**Rules for what you make with AR27**
- **You own what you create with AR27,** and you are responsible for it, including following the licences of any
  assets you bring in (for example Fab's licence).
- **Nothing involving minors, ever.**
- **Only use video you have the right to use,** and don't make sexual content of a real person without their consent.
- AR27 is provided **as is, with no warranty**. The author is not liable for what people make with it.
- Any third-party assets bundled with AR27 keep their own terms.

---

<details>
<summary><b>📜 Sit around, kids, as I tell you a story...</b></summary>

Back when I was young, 2009, the community was so greedy they wanted everyone to use their mods and no one else's, with custom skeletons that overwrote each other's and forced modders to choose. Well, I was greedy and wanted them ALL! But I also wanted unity, for everyone to work together. So when I introduced the western world to the first [BBB](https://www.nexusmods.com/oblivion/mods/28235) system and breast bones, I made the [MAXIMUM COMPATIBILITY SKELETON](https://www.nexusmods.com/oblivion/mods/27945).

Ever wonder why the XP32 folder is named "XP32 **Maximum** Skeleton Special Extended"? Yeah, he did that. My fingerprints are in all your systems. Love you, XP32! Thank you for taking that on in my absence.

I then taught myself how to use Blender and animate, and HATED it. I didn't have time with little ones in my life, so I decided it was better to teach others and made the [tutorial on how to animate](https://www.nexusmods.com/oblivion/mods/28326). Then I made the [tutorial on how to transfer bone weights](https://www.nexusmods.com/oblivion/mods/28372).

Those who learned from my tutorials perfected it and taught others, and so forth. This led to an animation revolution in 2010 where there were too many animations.

I mostly stayed hidden in the shadows after that, helping other modders beta test and giving them tweaks. But now... now it is time to start another revolution.

**SO LET THE 2027 REVOLUTION BEGIN!!!**

</details>

<details>
<summary><b>🏆 Credits</b></summary>

**Testers**, thank you!
- [tetherball88](https://github.com/tetherball88)
- [nicklo8382-sys](https://github.com/nicklo8382-sys)
- [JezebelGraves](https://github.com/JezebelGraves)
- [MinLL](https://github.com/MinLL)
- [goncalo22](https://github.com/goncalo22)

</details>
