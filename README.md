<p align="center">
  <img src="tools/app/assets/ar27_banner.jpg" alt="Coronerra's Animation Revolution 2027 (AR27)" width="100%">
</p>

# Coronerra's Animation Revolution (AR27)

**Turn a video of a person into a Skyrim SE/AE animation.** Drop in a clip, press *Process video*, and get a
ready-to-install Open Animation Replacer mod for male and female characters (XP32 Maximum Skeleton).

- **Body tracking** from ordinary video (FAB) and **finger tracking** (FAH)
- **Retargeting** to the XPMSSE skeleton, with male/female body presets, natural shoulders, hand-to-head
  contact, planted-foot locking and jumps
- **Native 64-bit Skyrim SE .hkx** output, packaged as an OAR mod (priority and conditions configurable)
- A **Converter** program (dark-themed GUI + command line) with manual adjustment sliders, and fast re-runs
  after tweaks
- Optional export for **Blender** fine-tuning
- A **portable installer** (ComfyUI-portable style): everything installs into one folder you choose

> Status: **early (v0.0.1).** Tested on an RTX 5090 with Skyrim SE 1.5.97 (Nolvus). Rough animations that you can
> refine; an Animation Studio for in-depth tweaking is planned.

## See it in action
<p align="center">
  <a href="https://youtu.be/xmKTRfk76eY" title="Watch on YouTube">
    <img src="https://img.youtube.com/vi/xmKTRfk76eY/maxresdefault.jpg" alt="AR27 dance comparison: in game (male), original video, in game (female)" width="85%">
  </a>
  <br>
  <sub><b>▶ Watch on YouTube:</b> a dance clip converted by AR27, side by side. In game (male) · original video · in game (female).</sub>
</p>

## Install
See **[installer/README_INSTALL.md](installer/README_INSTALL.md)**: you need an NVIDIA GPU, ~25 GB of disk,
Git for Windows, and three free sign-ups (SMPL, MANO, SAM 3D Body) whose files the licences don't let us
redistribute.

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
