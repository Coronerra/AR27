<p align="center">
  <img src="tools/app/assets/ar27_banner.jpg" alt="Coronerra's Animation Revolution 2027 (AR27)" width="100%">
</p>

# Coronerra's Animation Revolution (AR27)

# WELCOME ALPHA TESTERS!!
This section will disappear with official release on Nexus.

Just for Alpha testing your name will go down in the credits for doing so, unless you tell me not to. I'm old-school like Min so any contributions you do to get this running will go in the credits, just like how Min does with Skyrimnet releases.

**Turn a video of a person into a Skyrim SE/AE animation.** Drop in a clip, press *Process video*, and get a
ready-to-install Open Animation Replacer mod for male and female characters (XP32 Maximum Skeleton).

- **Body tracking** from ordinary video (FAB) and **finger tracking** (FAH)
- **Retargeting** to the XPMSSE skeleton, with male/female body presets, natural shoulders, hand-to-head
  contact, planted-foot locking and jumps
- **Native 64-bit Skyrim SE .hkx** output, packaged as an OAR mod (priority and conditions configurable)
- A **Converter** program (dark-themed GUI + command line) with manual adjustment sliders, and fast re-runs
  after tweaks
- **Several people in the video?** Click the one to convert in the preview panel
- **OStim couple scenes** from two-person videos, and **OStim test packs** from animations you already have
  (experimental; non-adult test packs under an AR27 menu icon). Couples are kept from overlapping and hands
  that nearly meet are joined; fine-tune body spacing with OStim's Align menu
- **Second angle** *(experimental)*: merge two videos of the same scene from two camera angles, so what one camera
  can't see (an arm behind a back, the distance between partners) comes from the other
- **Partner position sliders** to move OStim partners closer, apart, sideways or up after a first run
- **Tick boxes** to leave people out of a crowded video, and a **This PC** monitor (GPU memory, GPU load, RAM)
- Optional export for **Blender** fine-tuning
- A **portable installer** (ComfyUI-portable style): everything installs into one folder you choose

> Status: **early (v0.0.3).** Tested on an RTX 5090 with Skyrim SE 1.5.97 (Nolvus). Rough animations that you can
> refine; an Animation Studio for in-depth tweaking is planned.

> **System requirements:** an **NVIDIA GPU with CUDA** and **at least 12 GB of GPU memory (VRAM)**. A 6-second
> two-person clip used **10.1 GB** of GPU memory during body tracking on our test PC; longer clips and more
> people need more. Cards with less memory may run out partway through.

## See it in action
<p align="center">
  <a href="https://youtu.be/xmKTRfk76eY" title="Watch on YouTube">
    <img src="https://img.youtube.com/vi/xmKTRfk76eY/maxresdefault.jpg" alt="AR27 dance comparison: in game (male), original video, in game (female)" width="85%">
  </a>
  <br>
  <sub><b>▶ Watch on YouTube:</b> a dance clip converted by AR27, side by side. In game (male) · original video · in game (female).</sub>
</p>

## Install
See **[installer/README_INSTALL.md](installer/README_INSTALL.md)**: you need an NVIDIA GPU with CUDA and at least 12 GB of
GPU memory, ~25 GB of disk,
Git for Windows, and three free sign-ups (SMPL, MANO, SAM 3D Body) whose files the licences don't let us
redistribute.

## How to use it
The **[user manual](MANUAL.md)** covers recording a good video, making idle replacers, picking a person in
multi-person videos, OStim couple scenes, OStim test packs from your own `.hkx` files, getting it into the game,
tuning, and troubleshooting.

## In game
Requires **XP32 Maximum Skeleton (XPMSSE)**, **Open Animation Replacer** and **Pandora** (or Nemesis). After
installing a generated mod, **run Pandora** before playing.

## Blender (optional)
*Experimental.* AR27 can export animations for the **blender-hkx** add-on (by jgernandt), which you get yourself
from Nexus Mods. The installer writes `Blender_addon\HOW_TO_INSTALL_AND_USE.txt` in your AR27 folder with the
steps for getting it and importing/exporting your animations.

## Licence
**Apache License 2.0**: see [LICENSE](LICENSE) and [NOTICE](NOTICE). You may use, modify and share this project,
but you **must give credit** (keep the NOTICE crediting Coronerra / AR27) and state your changes.

Generated animations depend on third-party models (FAB/FAH weights: **research and non-commercial use only**;
SMPL, MANO and SAM 3D Body have their own licences). **Don't sell or paywall** animations made with AR27. **No
adult content.** You need the rights to your source video and consent from the people in it.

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

**Alpha testers**, thank you!
- [tetherball88](https://github.com/tetherball88)
- [nicklo8382-sys](https://github.com/nicklo8382-sys)
- [JezebelGraves](https://github.com/JezebelGraves)

</details>
