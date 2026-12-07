# AR27 user manual

Coronerra's Animation Revolution (AR27) turns a video of people into Skyrim SE/AE animations.

**Haven't installed AR27 yet?** Follow the install guide first: **`README_INSTALL.md`**, in your AR27 folder
(on GitHub: [installer/README_INSTALL.md](installer/README_INSTALL.md)). It walks you through every click.

### Start here

You don't need to read this whole manual. For your first animation, read just these three parts:
1. **[Section 2](#2-recording-or-choosing-a-good-video): pick a good video.** This matters more than any setting.
2. **[Section 3](#3-your-first-animation-an-idle-replacer): make your first animation**, step by step.
3. **[Section 7](#7-putting-it-in-the-game): put it in the game.**

**Already have an animation you want to change** (from your game, a mod, the web)? You don't need a video: see
**[Edit an animation you already have](#edit-an-animation-you-already-have)** (the first tab, *Edit animation*).

Everything else is for later: more people, OStim scenes, beasts, fine-tuning. Stuck? See
[section 10, Troubleshooting](#10-troubleshooting).

**I want to...**

| I want to... | Open this tab | Read |
|---|---|---|
| Turn a video of one person into a new standing idle (the easiest first try) | **OAR mod** | [Section 3](#3-your-first-animation-an-idle-replacer) |
| Get just the animation file from a video | **Animation** | [Section 3](#3-your-first-animation-an-idle-replacer) (step 1) |
| Change an animation I already have (no video) | **Edit animation** | [Edit an animation](#edit-an-animation-you-already-have) |
| Make an animation with no video and no file (pose it by hand) | **Edit animation**, *New from scratch...* | [From scratch](#make-a-new-animation-from-scratch-pose-keys) |
| Make a scene for two (or up to four) people from a video | **OStim pack** | [Section 5](#5-ostim-scenes-1-to-4-people) |
| Make two scenes that follow each other smoothly | Any tab, *Chain* | [Chain animations](#chain-animations-start-exactly-where-another-one-ends) |
| Fix one bone, a lean, or someone sliding | **Studio** + *3D preview...* | [The Studio](#the-studio-bone-by-bone) |
| Put my scenes into my own OStim pack with a menu | **Pack builder** | [Pack builder](#building-a-real-ostim-pack-the-pack-builder) |
| Start over with a clean window | *New project* (or *Factory reset...*) | [Section 8](#8-making-it-look-better) |

### The window at a glance

Top to bottom, left to right:
- **The tabs** (top left): one tab per kind of job. Pick one, then fill it in from top to bottom.
- **1. Video and output:** your video and where AR27 saves what it makes.
- **2. (the tab's own settings)** and **3. Options:** what to make, and how. The defaults are good to start with.
- **The button bar:** the big **Make ...** button runs the job (its name changes with the tab), *Cancel* stops it.
  Next to it: *Use the Studio*, *Save job...* / *Load job...*, *New project*, *Factory reset...*, and after a run
  *Open preview* / *Open output folder*.
- **The line under the buttons** says what AR27 is doing right now.
- **4. Manual adjustment** (bottom left): body sliders (shoulders, fingers) and the OStim partners' positions.
- **Log** (bottom middle): every step and every warning, in words.
- **Who to convert** (right): the video, with a box around each person AR27 found. Pick people here.
- **This PC** (bottom right): how hard your graphics card and memory are working.

**Hover the mouse over any button, tick box or list** (in the main window and the 3D view) and a small help box
says what it does. When *4. Manual adjustment* doesn't fit on your screen, it gets a scroll bar (or use the mouse
wheel over it).

**New in 0.1.3:** the Edit animation tab has **Import .glb...** and **Export .glb...** buttons for a round trip with Blender. Import takes several files at once and asks who is in each (male, female, werewolf, vampire lord, or your own skeleton and meshes) and whether it is the same character (joined into one longer animation) or another one, e.g. both actors of an OStim scene. The 3D view shows every character with its own body, on its own skeleton (a person and a werewolf together); the Studio poses up to 6 people (group scenes); *Save as* can now also make **an OStim scene**. See [Fine-tune in Blender](#fine-tune-in-blender) and [Several files](#several-files-scenes-and-longer-animations).

**New in 0.1.2:** AR27 gives the same result for any video frame rate (its clean-up works in seconds, not frames; videos over 60 fps are tracked at 60, under 20 fps get a note, repeated frames are filled in). *Also export for Blender* now saves a `.glb` that Blender opens by itself (no add-on), and the Edit animation tab opens the `.glb` you export back from Blender.

**New in 0.1.1:** the installer's downloads now trust the Windows certificate store, so step 6 no longer stops with a "certificate verify failed" error. If a download is still blocked, the installer now says why and what to do (see *If something goes wrong* in `README_INSTALL.md`). Nothing else changed.

**New in 0.1.0** (details in [section 8](#8-making-it-look-better) and the [reference](#9-reference-every-control-in-the-window)):
- **Edit animation** tab: change an animation you already have, no video needed.
- **New from scratch** and **pose keys**: no video, no file. Start standing, from the game's T-pose or from a pose in
  a file; pose the bones at a moment, say when the move starts, and AR27 fills in a natural motion.
- In the **3D view**: drag **rings** to turn and **arrows** to move the body or a joint (knees, hands, the head for
  bigger heads); **Ctrl+click** to select several; turn people about their own hips or their **group centre**;
  hold the **middle mouse button** to slide the view.
- **Edits apply to** the whole clip or a time range made right in the 3D view.
- **Cut and hold**, live in the 3D view: forgot to trim? Cut it there. Hold the last pose for a camera pan.
  **Back to start** eases the end back into the opening pose when you want a smooth loop.
- **All bones**: pose the bones the video doesn't move (skirt, weapons, eye, wings, belly ...) on top of the
  video's motion; **Select Chain** picks a whole chain.
- **Sway** rings: make a bone swing gently back and forth (a head turning a little while nuzzling, a nod, a foot
  tap) with one drag. The **mouse wheel** over a ring or arrow nudges it 1 at a time, and rings seen at a slant drag
  in a straight line.
- **Which way is up?** is asked at every Make (feet, camera, or sitting up straight).
- **Seated stay put** (OStim): people sitting on the ground no longer slide when they lean on each other.
- **New project** button: start clean between projects. **Factory reset...** goes further: AR27 as freshly
  installed (keeps your settings, game folders, downloads and mods).
- **Chain animations**: *Continue from...* / *Lead into...* make an animation start exactly where another ends
  (or end where one starts), for OStim scenes that follow each other. The 3D view shows where the clicked bone is
  (cm from the scene centre on the floor), and every Make writes a pose report with the exact numbers.
- **Undo / Redo** (**Ctrl+Z** / **Ctrl+Y**, or the buttons in the Studio and the 3D view): dragged the wrong bone?
  Take it back. Every drag, slider, range, pose key and cut is one step.
- **Hover help on every button**, in the main window and the 3D view: point at it and it says what it does.

### Words used in this manual

| Word | What it means |
|---|---|
| **Animation** / **.hkx file** | A file with the movement in it. Skyrim's animation files end in `.hkx` |
| **Mod** | A folder (or zip) of files you add to Skyrim. AR27 makes one for you every time |
| **Mod manager** | The program you install mods with: **Mod Organizer 2 (MO2)** or **Vortex** |
| **Pandora** (or **Nemesis**) | A tool you run after adding animations, so the game knows they exist. **Run it every time** |
| **XPMSSE** | XP32 Maximum Skeleton, the skeleton mod almost every Skyrim setup uses. AR27's animations are made for it |
| **OAR** | Open Animation Replacer, a mod that lets new animations replace the game's own (like the standing idle) |
| **Idle** | The animation a character plays while standing still. The easiest one to test |
| **OStim** | A mod for scenes with two or more characters together |
| **Output folder** | The folder where AR27 saves what it makes |
| **Tracking** | AR27 watching the video and working out how the body moves. The slow part, done once per video |
| **Make** | The big button that runs the job. A second Make of the same video takes seconds (the tracking is kept) |
| **Bone** | One moving part of the skeleton (a thigh, a forearm, a finger). An animation says how every bone moves |
| **Actor** | One person in an OStim scene. Actor 1, actor 2 ... (men first) |
| **Studio** | The tab for fixing an animation bone by bone, with sliders |
| **3D view** (3D preview) | A window that plays your animation on a 3D skeleton or body. Changes show at once. Open it with *3D preview...* on the Studio tab |
| **Rings / arrows** | Coloured handles in the 3D view. Drag a **ring** to turn a bone or a body, an **arrow** to move it |
| **Timeline** / **scrub** | The bar under the 3D view showing time. To scrub is to drag along it to a moment |
| **Frame** | One still picture of an animation; there are many per second, like in a video |
| **Loop** | An animation that starts again when it ends (an idle). *Loop blend* smooths the jump from end to start |
| **Pose key** | A pose you set at a moment in time. AR27 fills in the motion between keys |
| **Chain** | Two animations joined so the second starts exactly where the first ends |
| **Work folder** | `_vid2hkx_work`, next to your mods: AR27's notes and previews for each job. Never part of the mod |

> Results are a good starting point, not a finished animation. Please report what works and
> what doesn't.

> **System requirements:** an **NVIDIA GPU with CUDA** and **at least 12 GB of GPU memory (VRAM)**. A 6-second
> two-person clip used **10.1 GB** of GPU memory during body tracking on our test PC; longer clips and more
> people need more. Cards with less memory may run out partway through.

**Contents**
1. [What you can make](#1-what-you-can-make)
2. [Recording or choosing a good video](#2-recording-or-choosing-a-good-video)
3. [Your first animation: an idle replacer](#3-your-first-animation-an-idle-replacer)
4. [Videos with several people](#4-videos-with-several-people)
5. [OStim scenes (1 to 4 people)](#5-ostim-scenes-1-to-4-people)
6. [OStim test packs from animations you already have](#6-ostim-test-packs-from-animations-you-already-have)
7. [Putting it in the game](#7-putting-it-in-the-game)
8. [Making it look better](#8-making-it-look-better)
9. [Reference: every control in the window](#9-reference-every-control-in-the-window)
10. [Troubleshooting](#10-troubleshooting)
11. [Command line](#11-command-line)
12. [Rules and licences](#12-rules-and-licences)

---

## 1. What you can make

The window has **six tabs at the top**, one per kind of job, plus the **Studio** for bone-by-bone fine-tuning. Each tab
shows everything that job needs, so pick the tab and fill it in from top to bottom.

| Tab | From | What you get | Needs in game |
|---|---|---|---|
| **Edit animation** | An animation you already have (`.hkx` from your game, a mod, the web, or AR27), **no video** | The same animation with your changes, made in the Studio and the 3D view (drag the rings to turn, the arrows to move): `.hkx` files or an OAR mod ([Edit an animation](#edit-an-animation-you-already-have)) | Same as Animation or OAR mod |
| **Animation** | A video of one person (or one person picked from several) | Plain `.hkx` animation files, male and/or female: for a vanilla replacer, Blender, or your own mods. Optionally also placed as a vanilla replacement, and fitted to the game's own version (runs, walks, attacks: see [Match the game's animation](#new-runs-walks-and-fighting-animations-match-the-games-animation)) | XPMSSE; Pandora or Nemesis for the vanilla replacement |
| **OAR mod** | A video of one person (or one picked from several) | A mod that replaces a game animation (the standing idle, a run, an attack...), with separate male and female files, optionally fitted to the game's own version | XPMSSE, Open Animation Replacer, Pandora or Nemesis |
| **OStim pack** *(experimental)* | A video of 1 to 4 people (2 recommended), **or** `.hkx` animations you already have | An AR27 OStim test pack: one animation per actor, placed together | XPMSSE, OStim Standalone, Pandora or Nemesis |
| **Camera angles** *(experimental)* | Two to five videos of the same scene from different camera angles | The same OStim test pack, with what one camera can't see filled in from the others ([Camera angle](#second-angle-two-camera-angles)) | As OStim pack |
| **Pack builder** | Finished AR27 scene packs (from the OStim pack or Camera angles tab) | **A real OStim pack**: your own name, hub and icons, scenes in series with Next / Back buttons ([Pack builder](#building-a-real-ostim-pack-the-pack-builder)) | XPMSSE, OStim Standalone, Pandora or Nemesis |
| **Studio** | The animation or pack you just made (any tab) | The same output with your own bone-by-bone fixes: a shoulder angle, knees together for a thinner horse ([The Studio](#the-studio)) | Same as that tab |

*Also export for Blender* is in every tab, for fine-tuning in Blender (a `.glb` Blender opens by itself; see
[Fine-tune in Blender](#fine-tune-in-blender)).

**OStim packs from AR27 are test packs.** They are not meant to be finished mods:
- They appear under the **AR27 icon** in OStim's menu, so you can find them without hunting through other packs.
- **Clothes stay on.**
- They're tagged **platonic** by default, so OStimNet keeps them out of adult scenes. You can change this
  (see [OStimNet intent and description](#ostimnet-intent-and-description)).

Once an animation works, move it into your own pack: the **Pack builder** tab does that for you (section 6).

## 2. Recording or choosing a good video

The trackers work from ordinary video, but they are guessing 3D from a flat picture. Better video means a better
animation.

**Do:**
- Use a **still camera** (a tripod or a phone propped up). Panning and zooming confuse the position tracking.
- Keep the **whole body in frame**, head to feet, the whole time.
- Use **good, even light** and clothes that stand out from the background.
- Keep it short. **5 to 30 seconds** per animation works best. Cut long performances into pieces (see below).
- For several people, film from where you can see **all of them fully** for most of the clip. Two people work
  best; with three or four, bodies overlap more and the result deforms more.
- Film couples from a **three-quarter angle**, not exactly side-on. From the side, front and back look alike, so
  the tracker sometimes turns a person round for a moment. AR27 spots those moments and fills them in, but too
  many leave the motion rough.
- **Any frame rate works** (16, 24, 30, 60, 120 fps, from a camera or a video generator): the speed comes out right
  and the game file is always 30 fps. For **fast moves** (swings, punches, spins) use **24 fps or more**: at 16 fps
  a swing can happen between two frames and comes out softened (AR27 says so). Videos over 60 fps are tracked at
  60 (the same result, much faster). Some video generators make a clip at a low frame rate and save it at a
  higher one by **repeating frames**, which makes motion step: AR27 spots the repeated frames and fills them in
  from the real ones, so it flows (the log says so).
- **Don't interpolate a video to a higher frame rate first** (e.g. 24 -> 120 fps with frame interpolation): give
  AR27 the video as it was made. Interpolated frames are guesses, worst exactly mid-swing where limbs smear, and the
  tracker follows them. Tested on a 24 fps swing interpolated to 120: twice the processing time and a rougher
  result (worst jump 20.7 deg/frame instead of 14.3). AR27 already fills in between frames itself, on the skeleton.

  What was tested (2026-12-07, the same 6 s swing): 16, 24, 48 and 120 fps copies all give the same animation as
  the 24 fps original, within about 1 degree (median); the 16 fps one misses some detail of the fast hand (up to
  5 cm). Video saved with repeated frames: smooth again after the fill-in (worst jump 13.5-19.3 deg/frame instead of
  28.7-43.8).
- Sitting, kneeling or lying on the ground works too. AR27 keeps the hips on the ground at the game's own sitting
  height. When you press Make, it asks **Which way is up?** (see section 3, step 5): for lying down or getting up
  from the floor, pick *Camera (as filmed)*.

**Avoid:**
- Camera cuts, slow motion, mirrored footage and heavy filters.
- People walking out of frame, or one person hiding the other for long stretches. AR27 needs to see each person
  in at least **75%** of the clip (see "When someone is hidden" in section 4).
- Very baggy clothing (robes, big dresses), which hides the joints.

**How long can an animation be?** Your hardware mostly decides how long processing takes, not how long the
animation can be. The real limits are:
- **File size:** about 150 KB per second, so a minute is about 9 MB.
- **Drift:** a single camera can't see depth exactly, so small position errors build up over a long clip.
- **The video itself:** one cut or blocked view breaks the tracking.

Keep pieces short. For OStim, chain several short scenes with *Next* buttons instead of making one long scene.

**Use videos you have the right to use,** with the consent of the people in them (see section 12).

## 3. Your first animation: an idle replacer

1. Start AR27: double-click the **AR27** shortcut (in your AR27 folder or on your desktop), or drag a video onto
   **`AR27.bat`**. Open the **OAR mod** tab.
   (Want just the animation file? Use the **Animation** tab instead: same steps, and you get plain `.hkx` files,
   optionally also placed as a vanilla replacement with *Also place it as a vanilla replacement for*.)
2. **1. Video and output:**
   - **Video:** choose your clip with *Browse*, or drag it onto the drop zone.
   - **Output folder:** choose where the mod is written. A folder inside your mod manager's mods folder, or any
     folder you will install from, works.
   - **Mod name:** optional. Leave it blank for a neutral name like `AR27 - anim_4c6741d1` (never the video's
     name: see *Privacy* in section 7).
3. **2. OAR mod:**
   - **Bodies:** tick *Male*, *Female* or both. Each body gets its own file, tuned for its shoulders.
   - **Replaces:** *Standing idle (mt_idle.hkx)* is the easiest to test, because you see it as soon as you stand
     still.
   - **Trim (s):** cut off anything you don't want, such as walking into frame. 0 keeps the whole clip.
4. **3. Options:** the defaults are good. Keep *Make a preview video* on.
5. Press **Make OAR mod**. A small window asks **Which way is up?** AR27 stands the bodies up before it makes the
   animation, and this is how it finds the floor. Your last choice is already picked; press **Make it**.
   - **Automatic (recommended):** feet flat on the floor show where the ground is. When no feet are flat (sitting,
     kneeling, lying), the bodies stay as the camera filmed them.
   - **Camera (as filmed):** always as filmed. Best for lying down, getting up from the floor, getting out of bed,
     or when a result comes out tipped.
   - **Sit up straight:** when no feet are flat, each person's chest is stood upright. For people sitting or
     kneeling up straight, filmed from above. It can lift the knees of people who lean forward.
   Anything still tipped afterwards: turn it with the rings in the 3D preview or the Studio row *Whole body (turn)*.
   Progress shows under the button and details appear in the Log.
   - **The first run** of a video takes a few minutes: about 1.5 to 2 minutes of body tracking per 18 seconds of
     video on an RTX 5090, plus about 30 seconds for the fingers. Slower GPUs take longer.
   - **Later runs** of the same video and trim reuse the tracking, so they take only a few seconds.
6. Press **Open preview**. You'll see your video next to the Skyrim skeleton, from the front and the side. If it
   looks wrong here, it will look wrong in game. Section 8 explains how to fix it.
7. Install `<mod name>.zip` (in your output folder) with your mod manager and run Pandora (section 7).

### Edit an animation you already have

The **Edit animation** tab (the first one) opens any Skyrim animation file and lets you change it with the Studio
and the 3D view. No video, no tracking: it opens in a second.

1. **Pick the file:** *Browse...*, or drop it on the box. Any Skyrim animation works: one from your game or a mod
   (the game's compressed format), one you downloaded, or one AR27 made; SE or LE `.hkx`, or its `.xml`. The line
   under it shows its length, frames and events (footstep sounds, hits), which are kept.
2. **Skeleton:** the skeleton the animation is for. AR27 picks it for you when it can tell from the file (a werewolf
   animation switches it to *Werewolf / werebear*). For people, tick the **Bodies** to save it for (male, female or
   both: the same animation in each).
3. Press **Edit it in the Studio + 3D view.** The Studio opens with *Use the Studio* ticked, and the 3D view shows the
   animation playing.
4. **Change it** (see [The Studio](#the-studio-bone-by-bone)):
   - **Drag the rings** in the 3D view. Around the body they turn the **whole body** (lean it forward, tilt it,
     turn it); click a bone (a white dot) and the rings move to that bone to turn just it. Red turns about X, green
     about Y, blue about Z. Click empty space to put the rings back around the body. **Ctrl+click** more bones to
     change them all with one drag (see *Selecting* in section 8).
   - **Drag the arrows** to move instead of turn: tick **Arrows** in the 3D view. Around the body they move the
     **whole body**; click a knee, foot, elbow, hand, shoulder or head to move just that joint, in cm (red
     sideways, green forward / back, blue up / down). See *The arrows* in section 8.
   - Or use the Studio's sliders and number boxes; the rings, the arrows and the sliders are the same settings.
   - For only part of the animation: in the 3D view's **Edits apply to** row, scrub to the moment and press
     **+ New range from here**; the rings and arrows then change only that range (see *Edits apply to* in section 8).
5. **Save as:** *.hkx files* (`<name>_male.hkx`, `<name>_female.hkx`, or `<name>_beast.hkx`, in the mod folder), or
   *an OAR mod, replacing:* a game animation (a ready-to-install zip, like the OAR mod tab makes).
6. Press **Save edited animation** (or *Make again* in the Studio). Install it and run Pandora as usual
   ([section 7](#7-putting-it-in-the-game)).

Good to know:
- **Nothing else changes.** Saved without any changes, the file comes out the same as it went in (same frames,
  length and events). *Loop blend* is 0 here; raise it only to ease the end into the start.
- Fast moves the original already has (a spin, a toe flicking up in a run) are kept; the log may mention them.
- **Shorter or longer:** *Cut* and *Hold* (under Loop blend) work here too; events (footsteps, hits) move with the
  cut. See *Cut and hold* in section 8.
- **Someone else's animation stays theirs.** Editing a mod's or a downloaded animation is fine for your own game;
  to share or upload the edited version you need its author's permission. The README AR27 writes says so.

### Make a new animation from scratch: pose keys

No video and no file needed. On the **Edit animation** tab press **New from scratch...** and pick how it starts:
- **Standing** (relaxed, arms at the sides),
- **The game's T-pose** (the skeleton's own pose; with XPMSSE the arms are about halfway down),
- **A pose from a file**: the first or last frame of any animation (start where another animation ends).

Give it a length (4 s is a good start; *Hold last* adds more later) and press **Create**. The pose opens in the
Studio and the 3D view, held still. Then make it move with **pose keys**, in the 3D view's **Pose keys** row:
1. Scrub the timeline to the moment the move should **end** (say 3 s).
2. Press **+ Pose key here**. A key is made there (a white diamond on the timeline) and selected in *Edits apply to*.
3. Pose the bones with the **rings** and **arrows** (or the Studio's sliders): an arm straight out, the head turned.
   On a key the rings turn a bone up to 180 degrees.
4. Press **Ease in from...** and type when the move **starts** (say 1). AR27 fills in the motion between, and the
   pose is held after the key.
5. Press **Play**. For the next move go further along the timeline and repeat: each key starts from where the one
   before ended (arm out, then wave, then arm down).
6. Name it and press **Save edited animation**, as for any edit.

You can also pose first and say when afterwards: pose on *Whole clip*, scrub to the moment, *Ease in from...*: the
pose becomes a key moving from the start you type to that moment.

**Natural** (0-100 %, on each key; 50 to start): at 0 the move is smooth but mechanical. Higher, it moves like a
person: the body leads and the far end follows (shoulder, then elbow, then wrist and fingers, each a moment later,
all arriving on time), and it goes a touch past the pose and settles back. The move always starts and ends gently.

Good to know:
- Keys suit gestures, reaching, turning, poses and holds. A walk, a jump or a fight from two poses won't look real:
  for those, use a video, or put keys every few frames.
- *Sway* works on a key's held pose too (a head nodding while the arm stays out). *Hold last* makes the animation
  longer; *Cut* shortens it.
- New animations are written to the program's `new_animations` folder (only the starting pose; your keys are kept
  in the job, like every Studio change).

### Chain animations: start exactly where another one ends

Two animations that play one after the other (an OStim scene and the next one, or a wave and then the pull into a
cuddle) must meet exactly, or the people pop or slide when the game switches. AR27 lines them up for you:

- **Continue from...** (the 3D view's *Chain* row, or *From...* under Cut / Hold): pick the animation that plays
  **before** this one. For an OStim scene pick one file per actor (all of them at once; they are taken in name order:
  `..._1M.hkx`, `..._2F.hkx`). This animation then **starts exactly where that one ends**: every bone, where it is and
  how it is turned.
- **Lead into...** (*Into...*): pick the animation that plays **after** this one: this one **ends exactly where that
  one starts**. You can use both.
- How: the people are moved and turned on the floor (never up or down) so they stand where the other animation has
  them, then the first half second (*ease*, in seconds) blends from its pose into this animation's own motion. The
  3D view shows it at once; *Make* / *Save* writes it. Chaining turns the Loop blend off.
- If the two animations put someone in quite different places, the log warns that the person travels at the seam:
  give it a longer *ease*, or move them closer with the Partners sliders or the arrows.
- *Clear* unchains it. Ctrl+Z undoes a chain choice like any other change.

**Exact coordinates.** Every animation's numbers are the scene's: **0, 0, 0 is the scene centre on the floor**, X
to the right, Y forward (the way the game's characters face), Z up, in cm. In the 3D view the **gold numbers** in
the Chain row show where the bone you clicked is at the frame you are on (with nothing clicked: the person's hips
and which way they face, 0 = forward, + = turned to the left). Each Make / Save also writes a **pose report**
(`<name>_poses.txt`, in the `_vid2hkx_work` folder next to the job, never in the mod): every bone's position and turn
at the first and last frame, so you can check a chain or line things up by hand.

### New runs, walks and fighting animations: Match the game's animation

Skyrim's runs, walks and attacks have rules a replacement must follow, so the **Animation** and **OAR mod** tabs can
fit your clip to the game's own version of the animation it replaces (read from your game, nothing is copied):

1. In **Replaces**, pick the animation: runs (`mt_runforward.hkx`), walks, sprints and attacks are in the list;
   open the list for every animation in your game (needs your game folders, see the 3D preview's *Game folders*).
2. Tick **Match the game's animation**. The line under it shows the game's version: its length, whether it loops,
   its footstep events and, for attacks, its hit timing.
3. Mark the part of your clip to use, in seconds (the **▸** buttons take the time of the frame shown in the video on
   the right, so scrub to it first):
   - **Runs and walks:** **From** = the moment the left foot lands, **To** = when it lands again (one full stride).
     It becomes a seamless loop of the game's length, with the game's footstep sounds.
   - **Attacks:** From / To around the swing, and **Impact** = the moment the blow lands. The game registers the
     hit at its own fixed time (for example 0.367 s into the right-hand one-handed attack), so AR27 retimes your clip
     to put your impact exactly there.
   - **Hit in game:** only when AR27 can't find the game's hit time (the unarmed attacks are stored under other
     names): type it in seconds.
4. **In place** (on by default) removes the travel across the clip: for runs and walks the game moves the
   character itself. **Face forward** turns the animation so the body faces the character's forward.
5. Make it. Male and female files go where the game expects them (runs have separate male and female folders).

The Studio, its time ranges and the 3D preview work on the fitted animation as usual (times are then in the
game's timing).

### Beasts and custom races: werewolves, werebears, vampire lords

The **Animation** and **OAR mod** tabs can make animations for beasts as well as people. Next to *Bodies*, pick the
**Skeleton**:
- **Human (XPMSSE):** people, as before (male and / or female files).
- **Werewolf / werebear:** the werebear uses the werewolf's skeleton and animations.
- **Vampire lord.**
- **Custom skeleton...:** a new bipedal race from a mod. Pick its `skeleton.hkx` (in the race's
  `meshes\actors\<race>\character assets` folder); AR27 puts the animations in that race's `animations` folder.

Beast skeletons are read from your game (set your game folders once: Studio tab, *3D preview*, *Game folders*).
A beast gets **one** animation file (beasts have no male / female versions), placed in its own animations folder
(for example `meshes\actors\werewolfbeast\animations\`), as an OAR mod or loose. *Match the game's animation* lists
the beast's own animations (werewolf ones start with `ww_`) and reads their timing.

How it works: the performer's motion is put onto the beast's own bones. The beast keeps its own build and posture
(the werewolf's hunch, its long feet, the tail, ears and wings stay as they are), so a person's way of moving shows
on the beast: film or generate a performer who moves like the creature (heavy, hunched, wide). The Studio and its
time ranges fix the rest (more hunch, wider arms...). Custom skeletons work when their bones follow the game's
`NPC ...` names; any that don't keep their rest pose. In the 3D preview the beast's body is shown (werewolf or
werebear; male or female vampire lord, *Body* choice); a custom race shows its skeleton only.

**Video shows the creature** (the box next to *Skeleton*, beasts only): tick it when the video shows the creature itself, for example an AI-generated werewolf. Its back, neck and feet then follow the video's posture instead of adding the beast's own hunch on top of the creature's (a double hunch). The head is also kept looking ahead on average (the tracker reads a long muzzle as a face looking down); its nods and turns stay. Leave it off when a person acts the part.

**A creature the tracker doesn't see:** the body tracker looks for people. When it finds nobody in the whole clip (a dark, shaggy werewolf can score as "not a person"), AR27 says so in the log and tracks the whole frame instead, then a box around the body it found. This takes about twice as long. It only happens when nobody at all was found, so clips of people are not affected.

**Floor and tilt for creatures:** a werewolf stands on its toes, so its soles don't show which way is level. AR27 notices this (the log says *level from the camera ... not believed*) and uses the camera's up instead. Parts that would sink into the floor (knees, back, head) are lifted onto it, and hands that would go through it are bent onto it. A camera that looks down steeply can still leave a creature lying on the ground a little tipped: fix it in the Studio for that time range (turn *NPC Pelvis* and the spine).

#### Walkthrough: a new werewolf attack

> **Not tested in game yet.** Beast animations are built and checked off-game (the files convert, the motion
> looks right in the preview), but nobody has seen one play in game yet. If yours doesn't play, see the
> notes at the end of this walkthrough.

1. **Pick the clip.** One person doing the move, whole body in frame, static camera (section 2). For a werewolf,
   choose a performer who moves heavily: hunched, wide, low. For an attack, a clip of about 1-3 s around one
   swipe is enough.
2. **Set your game folders once** (Studio tab, *3D preview...*, *Game folders...*), if you haven't already.
   AR27 reads the werewolf's skeleton and animations from your game.
3. **Choose the tab:** **OAR mod** (recommended: it wins over other mods) or **Animation** (loose files).
4. **Skeleton: Werewolf / werebear.** You don't need to tick *Male* or *Female*: a beast gets one file. If the video shows a werewolf (not a person acting), also tick *Video shows the creature*.
5. **Replaces:** open the list. With a beast skeleton it shows the werewolf's own animations (`ww_...`), for
   example `ww_attackleft.hkx`. The list needs your game folders.
6. **Tick Match the game's animation.** The line under it shows the game's version: its length and, for attacks,
   the hit time.
7. **Mark the moments.** Scrub the video on the right, then press the **▸** button next to each field to take
   that frame's time:
   - **From:** the start of the wind-up.
   - **To:** when the arm is back.
   - **Impact:** the moment the claws land.
   - If the line under the Match tick says the game's hit time wasn't found (this happens with
     `ww_attackright`), type it into **Hit in game** in seconds.
   - Leave **In place** and **Face forward** ticked.
8. **Optional: check it first.** In the Studio, *3D preview...*, set *Body* to the werewolf or werebear and play
   it. Use the Studio to add hunch or widen the arms.
9. **Make it.** The file goes into `meshes\actors\werewolfbeast\animations\` (inside an OAR folder on the OAR
   tab). Install the mod with your mod manager.
10. **Run Pandora (or Nemesis), then start the game.**
11. **See it in game:** turn into a werewolf and attack.
    - If your character can't transform yet, add the power from the console. Type `help "beast form" 4` to see
      its ID, then `player.addspell <ID>`.
    - For a werebear, use the werebear transformation (it needs the Dragonborn content); it plays the werewolf
      animations.
    - For a vampire lord, choose *Vampire lord* as the skeleton instead. Its animations live in
      `meshes\actors\vampirelord\animations\`. Transforming needs the Dawnguard power (`help "vampire lord" 4`).
    - Look at it from the front **and** the side.

**If it doesn't play:** make sure the mod is enabled and Pandora ran after you installed it. In MO2's *Data*
tab, check that the file under `meshes\actors\werewolfbeast\animations\` comes from your mod. If it still doesn't
play, try the **Animation** tab's loose file instead of the OAR mod, and tell us which one worked (beast
animations are new; your report helps).

## 4. Videos with several people

When a video has more than one person, AR27 tracks everyone. It then **stops and asks** who to convert:

1. Look at the **Who to convert** panel on the right. Every person has a numbered box, and you can move through
   the video with the slider.
2. **Click the person** you want. Their box turns gold.
3. Press the tab's **Make ...** button again. The tracking is saved, so it carries on from where it stopped.

*Clear choice* removes your pick.

**Leaving people out (a crowd, a dance club).** Under the preview, every person has a **tick box**. Untick
everyone you don't want; *All* and *None* tick or untick everyone at once. Unticked people get a thin grey box
and are ignored in every tab: you don't have to mark them, and if only one person is left ticked, AR27 converts
that person without asking. With many people, the list scrolls.

**When someone is hidden.** In a hug or a close hold, one person can disappear behind the other for a second or
two. AR27 recognises them when they come back out, so they keep the same number. (Older versions showed them as an
extra person, for example "3 people" in a two-person video.)

AR27 can only convert a person it **sees in at least 75% of the clip**. Below that, it would have to invent too
much of their motion, and they would freeze in place while hidden. Very short misses (a quarter of a second or
less, which the tracker often has when two people overlap) don't count against this: AR27 blends over them.

When someone is hidden for too long, the Log shows a warning right after body tracking, for example:

> WARNING: person 1 is only visible in 46% of the clip: hidden (probably behind someone) for 4.3 s of 8.0 s ...

Your options:
- use a clip, or a different **camera angle**, where everyone stays in view: side by side to the camera works
  better than one behind the other;
- trim the clip to a part where everyone is visible;
- mark the hidden person **–** (left out) and convert the others;
- add **more camera angles** that show them (see [Camera angles](#camera-angles-two-to-five-cameras)).

## 5. OStim scenes (1 to 4 people)

*Experimental: built and checked outside the game; in-game testing is under way.*

1. Load a video with the people you want. **Two is recommended.** Three or four work, but overlapping bodies
   confuse the trackers more, so expect more deformation.
2. Open the **OStim pack** tab and leave **From** on *the video*. *Scene name* is optional and becomes the name
   shown in OStim's menu.
3. Press **Make OStim pack**. After body tracking, AR27 stops and asks you to mark each person.
4. In the **Who to convert** panel, for each person:
   - press **M** or **F** for their sex, or **–** to leave them out (bystanders, for example). This also picks the
     body shape the animation is fitted to;
   - check the **actor** number. OStim always puts **men first**, so the men get the lowest numbers. Between two
     men or two women, **actor 1 is the one who leads**, and you can swap them with the actor box. In game, OStim
     lets the player choose their role for same-sex scenes;
   - tick **any sex** if either sex can play that role. Otherwise OStim only plays the scene for the exact mix
     of men and women you marked: a man-and-woman scene won't play for two men. With *any sex*, the scene also
     shows up for those other mixes.

   Each box shows the person's number and their actor, for example **1 A1M** (person 1 is actor 1, male). This is
   how a man dipping a woman in a dance never gets swapped with her.
5. Press **Make OStim pack** again.

The animation files are named by **actor number and sex**, for example `MyScene_1M.hkx` and `MyScene_2F.hkx`, so
you can always see who is who.

**Partners that touch.** The tracker sees each person on their own from one camera, so it has to guess how far apart
people are toward or away from the camera. Three options in the OStim pack tab (all on by default) fix the worst
of it:
- **Seated stay put:** someone sitting on the ground keeps their seat. Hips, legs and feet stay on one spot while
  the upper body moves as filmed (waving, leaning over, a head on a shoulder). Without it, the distance guess jumps
  when people lean on each other, and a seated person slides away or behind their partner. Untick it only if
  someone really scoots along the ground. The log says how much slide it removed (*actor 2: seated ... kept on the
  seat*).
- **Keep bodies apart:** where the guess puts two bodies inside each other (a hug, a close hold), both actors are
  pushed apart just enough that their spines never overlap. It allows for **slim** bodies only.
- **Join hands that nearly meet:** where two actors' hands come within about 30 cm, both arms bend so the hands
  meet, as in a hand-hold. Hands are about the same size on every body, so this works for any BodySlide preset.

**Your own actor positions.** If people stand too far apart (or too close) all through a scene, or one of them is
off, open the **Partners (OStim)** tab in *4. Manual adjustment*, tick **Adjust actor positions** and move the
sliders:
- **Pair: closer / further apart** (cm): actors 1 and 2, along the line between them, through the whole scene, even
  when they circle each other. Both move half, so the pair stays centred.
- **Pair: sideways** (cm): slides actors 1 and 2 past each other.
- **Each actor on its own:** pick **Actor 1** to **Actor 4** in the list, then move that actor with **X** (left /
  right, as seen in the video), **Y** (away from / toward the camera) and **Z** (down / up, e.g. a taller partner or
  someone sitting on a step). Each actor keeps its own values; *Reset to 0* clears them all.

The sliders move **whole bodies**, hands included: in a close hold, hips, heads and hands are usually off by the
same amount, so one slider fixes them together, and *Join hands that nearly meet* closes the rest. Make the pack
once, check the preview or the game, then move the sliders and make it again: re-runs take seconds. *Keep bodies
apart* still runs afterwards; untick it to go closer than it allows. Example: the ballroom close hold, 18 cm closer,
brought the hips from 45 to 29 cm and the clasped hands from 25 to 10 cm, and in game the couple went from standing
a foot apart to a real close hold, cheek to cheek with the hands clasped.

BodySlide changes body shapes but not the skeleton the animation moves, so no converter can know how much room
your bodies need. For curvier or more muscular bodies, use **OStim's Align menu** in game (the align icon in OStim's
scene menu) to move the actors apart or together; OStim saves it for that scene.

<a id="ostimnet-intent-and-description"></a>
**OStimNet intent and description** (in the **OStim pack** tab, for OStimNet and SkyrimNet users):
- **OStimNet intent** is a free text field, filled in with **platonic**. OStimNet uses the intent to decide which
  encounters a scene may be used in; *platonic* keeps it out of romantic, lustful, dominant and aggressive ones.
  - You can type any intent, including new ones OStimNet adds later (for example *dancing*). Commas add several.
    Leave it blank for none.
  - **AR27 only ever fills in platonic.** If you type something else, what the scene is used for is your choice
    and your responsibility.
- **Scene description** is optional. It tells OStimNet / SkyrimNet what happens in the scene, so the AI can talk
  about it. Leave it blank and OStimNet describes the scene automatically. Use `{{scenedata.actors.0}}`,
  `{{scenedata.actors.1}}` and so on for the actors' names, for example:
  `{{scenedata.actors.0}} leads {{scenedata.actors.1}} in a slow ballroom dance, then dips her.`

**What you get:**
- one animation per person, all from the same scene, so they keep the distances and facing they have in the
  video;
- the files Pandora needs;
- an OStim scene file under the AR27 icon;
- a **scene preview video** showing the original, all the skeletons together, and a top-down view with facing
  arrows.

Check the preview before going in game. Everyone should face the way they do in the video, never pass through
each other, and never swap sides. If the preview looks wrong, the game will show the same thing: the preview
plays the exact animation files.

**Building a pack of several scenes.** Keep the same *Output folder* and *Mod name* and make one scene after
another: each new scene is **added** to the pack next to the earlier ones, and in game they all appear under the
AR27 icon. Run Pandora after every change. Things to know:
- give each scene its own **Scene name**: the window keeps the last one, and two scenes with the same name look
  the same in OStim's menu;
- the pack's `README_AR27_OStim.txt` describes only the **latest** scene;
- to take a scene out, delete its four parts (they all carry the scene id, `AR27_<name>`): the folder
  `meshes/actors/character/animations/AR27_<name>`, the file
  `meshes/actors/character/behaviors/FNIS_AR27_<name>_Behavior.hkx`, the file
  `SKSE/Plugins/OStim/scenes/AR27/AR27_<name>.json`, and the file
  `SKSE/Plugins/OStimNet/animationsDescriptions/AR27_<name>.json`. Then run Pandora. Leave `AR27_hub_*.json`
  alone: that file is the AR27 menu.

**Limits:**
- Positions come from the camera, so **feet can slide a little**.
- Depth between people is estimated from a single camera.
- **Close contact** (an arm around a back, a hand on the far shoulder, an embrace): from one camera, the limbs one
  body hides are guessed, usually folded in front. Partners apart, side by side, mirrored moves and arm's-length
  hand-holds work well. For close contact, add more camera angles (below), or touch the arms up in Blender.

<a id="second-angle-two-camera-angles"></a>
<a id="camera-angles-two-to-five-cameras"></a>
### Camera angles (two to five cameras)

*Experimental.* One camera can't see what is behind a body, or exactly how far each person is from it. A video of
the **same scene from another angle** sees both from the side. The **Camera angles** tab merges up to **five**
videos of one scene: for every person, joint and frame it trusts the cameras that see best, and it takes the
distance between partners from the cameras that see it across the picture.

**Each extra video** can be:
- **another camera** filming at the same time (a second or third phone): real footage, the best result;
- **a generated re-angle** of the first video (for example MiniMax's "same scene from another angle"). It works only
  as well as the generator's invention: whatever the first video hid, the generator had to make up.

Either way: a still camera, the same length and timing, everyone head to feet in frame. For two cameras, about
**90 degrees** apart (from the side) adds the most; for an embrace, the side where the hidden arm is visible.

**When two cameras aren't enough** (a group of three or four, or someone hidden from both views), tick **More
cameras** and add cameras 3, 4 and 5: pick the camera in the little list next to the tick, then its video. Spread
the cameras around the scene (for example front, both sides and behind). Each camera's video is tracked too, so
each one adds tracking time (the GPU memory needed stays the same: the videos are tracked one after another).
Real cameras help with every one you add; every generated re-angle is one more guess.

**Steps:**
1. Open the **Camera angles** tab. *Video* (at the top) is camera 1, *Camera 2 video* the second angle; tick *More
   cameras* for cameras 3-5. The trim applies to every video.
2. Press **Make multi-angle pack**. AR27 tracks camera 1 and stops: mark its people **M / F** as for an OStim scene
   (section 5).
3. Press it again. AR27 tracks each other camera's video in turn and stops at each one; the preview then shows that
   camera. For each person there, choose **which person from the first video** they are (or *not in the scene*).
   Untick anyone you don't need.
4. Press it once more after the last camera. AR27 merges them all and builds the pack. Switch the preview between
   the cameras at any time with *Preview on the right: camera 1 2 3 4 5*.

**Check the Log.** For every extra camera it reports how it lines up with camera 1:
- the **time offset** (found automatically) and how well the motion matches;
- the **camera angle** from camera 1;
- per person, how far that camera disagrees with camera 1 on arms and legs, and how much was taken from it.

If a camera disagrees a lot, the Log warns you about it by number: that video invented something different from what
really happened, and the merge can only be as good as that. Leave that camera out (empty its box) and compare, and
check the scene preview before going in game.

## 6. OStim test packs from animations you already have

This is for modders who already have animations (made in Blender, ported from another mod, made with AR27
earlier) and want a quick, clean way to check them in game.

1. Open the **OStim pack** tab and set **From** to *.hkx files I already have*. The video rows disappear; you
   only need an output folder.
2. Under **Actor 1**, **Actor 2** and so on, pick **one `.hkx` per actor** and choose **male**, **female** or
   **any** (either sex can play that role). Files AR27 made (`..._1M.hkx`, `..._2F.hkx`) fill in the sex by
   themselves. *+ Add actor* and *Remove last* change how many actors there are (1 to 5).
3. Enter a **Scene name**, check the **OStimNet intent** (platonic unless you change it), optionally write a
   **Scene description** (see section 5), and choose an **Output folder**.
4. Press **Make OStim pack**. It takes a few seconds.

AR27 handles the fiddly parts for you:
- **Actor order:** men are put first, which is OStim's convention. Otherwise your order is kept, so between two
  men or two women, put the one who leads as actor 1.
- **Format:** both **Skyrim SE** and **old Skyrim (LE)** `.hkx` files work. LE files are converted.
- **Scene length** is read from the animation.
- **Menu entry:** solo, couple and group scenes of up to 5 get an AR27 menu entry wherever OStim has a matching
  standing pose, under every mix of men and women the scene can play for. Any other mix is started by its scene
  ID, which the pack's README gives you.

<a id="building-a-real-ostim-pack-the-pack-builder"></a>
### Building a real OStim pack: the Pack builder

Test packs all sit under the AR27 icon, one scene at a time. When your scenes work, the **Pack builder** tab puts
them together into **your own pack**: your pack's name and icon in OStim's menu, and the scenes arranged in
**series** that you step through with Next and Back.

```
Main hub ─┬─ Series 1: scene 1 ── scene 2 ── scene 3
          ├─ Series 2: scene 1 ── scene 2 ── scene 3
          └─ Series 3: scene 1 ── scene 2
```

1. Open the **Pack builder** tab. Choose an **Output folder** and type your pack's name in **Mod name**: it is the
   name in OStim's menu, and every scene id in the pack starts with it, so it never clashes with AR27 test packs or
   other packs. Pick a name no other pack uses.
2. **Hub icon:** *Choose...* a picture (`.png`, `.jpg` or `.dds`; AR27 makes it into an OStim icon). Leave it and
   the pack uses the AR27 icon.
3. The tree shows the hub and the **first scene's box**. Click a box, then *Scene pack...* (a pack folder) or
   *.zip...*, or **drop the pack folder or zip on the box**. Use the finished packs the **OStim pack** or **Camera
   angles** tab made (the folder or its zip). If that pack holds several scenes, choose one in the list.
4. **Name** is the text on the scene's button (blank = the scene's own name). **Icon** is the picture on the button
   that leads to the scene; *Pack's* uses the icon its pack had. Use the same picture for several scenes and the
   pack carries it only once.
5. **+ Add after** adds the next scene of the same series (a progression: Next from this scene, Back from the next
   one). **+ Add below (new series)** starts a new series off the hub. *Remove*, *< Move* and *Move >* rearrange.
   You can also drop a pack on the empty space below the tree to start a new series with it.
6. Tick **Last scene of each series: 'Back to the start'** if you want a button from the end of each series back to
   its first scene.
7. Press **Build OStim pack**. You get the mod folder and its zip; install it, **run Pandora** and restart.

**In game:** start an OStim scene with the actors, pick your pack's icon from the standing idle, then a series. In a
scene, the next scene's icon moves on and **Back** (the arrow) goes one scene back; from a series' first scene,
Back returns to your pack's menu.

Rules the builder checks for you:
- **Every scene in a series needs the same actors** (for example all MF). OStim can't step between scenes with
  different casts, so the builder says which series mixes them; put the others in a series of their own. Different
  series can have different casts: each shows only for the actors it fits.
- Clothes stay on and the scenes keep the OStimNet intent and description they were made with.
- There is **no climax or orgasm button**: AR27 packs are not adult content (see section 12).

Your plan is saved with the job (*Save job...*), and every built pack has a `pack_plan.json` (the scene packs by
name only, never the folders they were in). A built pack can also
be used as a source in a new pack.

## 7. Putting it in the game

**Check first that these mods are in your game** (install them like any other mod):
- **XP32 Maximum Skeleton (XPMSSE)**: always;
- **Pandora** (or Nemesis): always;
- **Open Animation Replacer**: for the OAR mod tab (idles, runs, attacks...);
- **OStim Standalone**: only for OStim scenes.

**Then, every time you make something, do these three steps:**

1. **Install the zip with your mod manager.** AR27 saves a ready-made **`<mod name>.zip`** in your output folder.
   Press *Open output folder* in AR27 to find it. (The Animation tab only makes a zip when *Also make a zip* is
   ticked.)
   - **Mod Organizer 2:** click the *Install a new mod from an archive* button (top left), pick
     the zip, press OK, then tick the new mod's box in the left list to turn it on.
   - **Vortex:** drag the zip onto the Vortex window, then enable the new mod.
2. **Put it last, so it wins.** Many mod lists already change the same animation (Nolvus, for example, has about 60
   idle replacers). In Mod Organizer 2, drag your mod to the **bottom** of the left list. AR27's OAR mods are
   already set to win over other OAR mods, but this makes sure.
3. **Run Pandora (or Nemesis), then start the game.** Start Pandora from your mod manager the way you normally
   do, let it finish, then start Skyrim. **Never skip this step:** without it, the game doesn't know your
   animation exists, and you keep seeing the old one.

Made a new version of the same animation? Install the new zip over the old mod (MO2 asks: choose *Replace*), and
run Pandora again.

**Testing an idle replacer:** stand still for a moment and it plays. (*Plays for* in AR27 chooses who uses it:
everyone, only your character, or only other people.)

**Testing an OStim scene:**
1. Start an OStim scene with the right actors (for example, a man and a woman).
2. From the standing idle, pick the **AR27 icon** (*AR27 test scenes*).
3. Pick your scene.

**When you check it**, look at it from the **front and the side**. Problems such as leaning, sliding feet or wrong
spacing often only show from one angle.

### Privacy: nothing of your video goes into the mod

A mod is made to be shared, so AR27 keeps everything that could point back to your video out of it:

- **Names:** if you leave Mod name, Animation name and Scene name blank, they are neutral (`anim_4c6741d1`),
  never the video's file name. A video called "Smith family Christmas.mp4" gives no hint of that. Names you
  type yourself are used as you type them.
- **The mod folder and its zip hold only game files:** the animations (.hkx: bone movements only, no picture,
  no file names, no dates), the behaviour and scene files, meta.ini and a short README that says only *made with
  AR27*, the date, and how to install it. Nothing in a mod names the programs AR27 uses inside or says it was
  made from a video. (AR27's own licence rules, such as non-commercial use, are in this manual and on its
  download pages, not in the mods.)
- **Kept on your PC, in the work folder** `<output folder>\_vid2hkx_work\<animation name>\`: `job.json` (the video's path, which
  contains your Windows user name), the log (paths, your PC's graphics card) and the preview videos (they show
  the frames of your video). Delete that folder whenever you like; AR27 only re-tracks the video next time.
- **The window remembers your last job** (in AR27's own folder, `app\tools\app\last_job.json`): the video, the
  folders, the names, the description, the people picks and the Studio. Press **New project** (next to *Load
  job...*) between projects, or before you record or share your screen: every setting goes back to the default
  and that memory is wiped. Your mods, work folders and saved job files stay; the game folders stay set.
  *Factory reset...* also deletes the program's own cache and the *New from scratch* starting poses (section 8).
- **Your video's own metadata** (the phone, the date, a GPS location) is dropped from the working copy AR27 makes.
- A mod folder made by an earlier AR27 may still hold `job.json`, the log or a preview video: the next Make into
  that folder moves them to the work folder, and the zip never includes them. Mods made before 0.0.11 keep their
  old names (often the video's name): rename them, or make them again, before you share them.

## 8. Making it look better

**Re-running is fast:** move a slider and press the *Make ...* button again; a re-run takes seconds. Then compare the
previews.

| Problem | Try |
|---|---|
| Shoulders look dropped or shrugged | **4. Manual adjustment**: *Shoulder height at rest* for that body (raise if dropped, lower if shrugged) |
| Shoulders rise too much or too little when the arms go up | *Shoulder lift when arms go up* |
| A "pop" in the skin between shoulder and bicep | Raise *Upper-arm twist smoothing* |
| Fingers curl too far | Lower *Max finger bend (degrees)* |
| A salute looks like a wave | Turn on *Hand orientation from FAH* |
| Hands don't reach the head (salutes, scratching) | Turn on *Hand-to-head contact fix* |
| Feet slide while standing | Turn on *Lock planted feet* |
| A seated couple slides apart or behind each other (often when they lean together) | Keep *Seated stay put* ticked (OStim pack tab) and press Make again |
| Jumps are flattened | Turn on *Keep jumps* |
| The loop snaps back to the start | Raise *Loop blend*. Use 0 for one-shot animations |
| Junk at the start or end | Use *Trim (s)* |
| One bone is off for the whole clip (a shoulder angle, legs spread too wide for a Skyrim horse) | The **Studio** (below) |

*Reset to male/female preset* puts that body's sliders back.

**Save job...** saves every setting to a `.json` file, so you can redo or share it later. **Load job...** brings
the settings back. Every job also saves the `job.json` that made it in its work folder,
`<output folder>\_vid2hkx_work\<animation name>\` (not in the mod, see *Privacy* in section 7).
**New project** starts clean: every setting back to the default, the remembered last job wiped (it asks first;
to keep the current job, *Save job...* before). Files you already made are not touched.

**Factory reset...** (next to *New project*) puts AR27 back to how it was when freshly installed: everything
*New project* does, plus the remembered last job deleted, the program's own cache deleted (the edit, chain and
beast-skeleton copies; they are rebuilt when needed) and the starting poses made by *New from scratch* deleted.
It asks first and can't be undone. Kept: your program settings and game folders, the downloaded models, and every
mod, work folder and saved job you made. It waits if something is still running.

<a id="the-studio"></a>
### The Studio: bone by bone

The **Studio** tab fixes what the video can't: a person whose shoulders need a different angle than the sliders
give, or a rider filmed on a broad draught horse whose legs are spread too wide for a slimmer Skyrim horse, so the
knees need to come together.

This part is long because the Studio does a lot. **You don't need all of it.** Read the four steps just below,
then jump to what you need:
- turn a bone or a body with the mouse: *The rings*; move it: *The arrows*;
- fix only part of the clip: *Edits apply to*;
- shorter or longer: *Cut and hold*;
- a head nodding, a foot tapping: *Sway*;
- skirts, wings, weapons: *All bones*;
- made a mistake: *Undo / Redo* (Ctrl+Z).

1. Make the animation (or OStim pack) once in its own tab and look at the preview or the game.
2. Open the **Studio** tab. It shows **"For: <tab>"**, the tab you came from. Tick **Use the Studio** (in the button
   bar of every tab).
3. Every main bone has a row, named as the skeleton calls it (`NPC L Thigh [LThg]`, ...), with **X / Y / Z** sliders
   for two actors side by side. Actor 2 is for scenes only (OStim, or several imported characters); for Animation
   and OAR mods its columns are greyed out, and actor 1's values go on both the male and the female file. With three
   or more people (up to 6, e.g. a group hug), a list above each column picks which actor it shows; clicking someone
   in the 3D view brings them into a column.
4. Press **Make again**: it re-runs the tab you came from, in seconds (the tracking is reused).

**What the sliders do** (whole clip, degrees). They are measured in the body's own axes where the bone joins its
parent: a thigh turns about the hips, a forearm about the elbow.
- **Arms and legs:** **X** swings the bone forward (+) or back, **Y** moves it sideways (+ toward the actor's left),
  **Z** turns it about its own length.
- **Spine and neck:** the other way round: **X +** bends **back**, **Y +** tilts to the actor's **right**.
- The easiest way: drag the **rings** in the 3D view (below). A ring always turns the way you drag it, so you don't
  need to know the signs. To **move** a joint instead of turning it, use the **arrows** (below).

Two rows at the top are for the whole body:
- **NPC COM** **moves** the whole body, in cm (X right, Y forward, Z up).
- **Whole body (turn)** **turns** the whole body about the hips, up to 180 degrees: **X +** leans it forward, **Y +**
  tilts it to the actor's left, **Z +** turns it to the left (seen from above). The feet turn with it, so a big lean
  lifts them off the floor: plant them (below) or move the body down with NPC COM.

**Move rows** (tick **Show moves (cm)**, or use the 3D view's arrows): the head, shoulders, elbows, hands, knees and
feet can also be **moved**, in cm (X right, Y forward, Z up), for example `NPC L Calf [LClf] (move)` = the left
knee. The limb bends to get there; bones never stretch. Use them when your bodies are thicker or thinner than the
people in the video: two knees that rest on each other in the video can sink into each other in the game, so lift
one knee a few cm. With *Mirror L / R* on, a sideways (X) move is mirrored and up / down and forward / back are copied.

**Mirror L / R** (on by default) copies a left bone's change to the right one, mirrored, and back. Examples:
- **Knees together** (a thinner horse): `NPC L Thigh` **Y** to about **-10**. With Mirror on, the right thigh follows.
- **Shoulders lower or higher:** `NPC L Clavicle` **X** or **Y**, a few degrees.
- **Fingers:** tick *Show fingers* for the 30 finger bones.
- **One leg only:** untick *Mirror L / R* first, or the other leg moves too.

**Plant on the ground** (under the help line): tick *left foot* or *right foot* for actor 1 or 2 to put that foot flat on the floor and keep it still where it stood (on average). The hip and knee bend to reach it. It applies to the adjustment chosen in the box above: the whole clip, or a range (with its fade). Use it for a leg the video only half shows, such as the far leg of a creature filmed from the side. Mirror doesn't copy it. Your bone sliders apply first, so you can swing a thigh inward and then plant the foot where it lands.

**Cut and hold: shorter or longer than the video.** Under *Loop blend* (the Options panel, and the Edit animation
tab):
- **Cut (s): from ... to ...** keeps only that part of the animation, in seconds of the whole clip (empty = from
  the start / to the end). Unlike *Trim*, it doesn't track the video again: a new Make takes seconds. Forgot to
  trim a 10-second clip? Cut it here.
- **In the 3D view (the easy way):** the **Length** row under *Edits apply to* does it live, no Make needed to
  see it. Scrub to the moment and press **Cut before here** (the animation now starts here) or **Cut after here**
  (it now ends here); the timeline shrinks to what's
  kept. **Uncut** brings the whole clip back. **Hold first / last** and **breathe** are there too: type the seconds
  and the timeline grows. Then press Make again (or *Save edited animation*) to write the files. These are the
  same settings as the boxes under Loop blend.
- A 3D view of a Make from before this version, or one with *Match the game's animation* on, can't show them
  live: it says so; press Make again to see them.
- **Hold (s): first + last** makes it longer: the first pose is held before the motion starts (left box), the
  last pose after it ends (right box). **breathe** (on by default) lets the chest rise and fall gently, so a long
  hold doesn't look like a statue.
- Example: a couple sits, she nuzzles into him, then sits back up. Cut the end where she is still nuzzled
  (*Cut after here*), Hold last 20 s: she stays cuddled while you pan the game camera out.
- **Cut and hold work together:** cut first, then hold; the hold repeats the pose where you cut. Cutting the end
  (*Cut after here*) or holding the last pose turns *Loop blend* off by itself (the 3D view says *loop blend off:
  the end stays put*), so the animation really ends on the moment you picked and doesn't ease back toward the
  opening pose. In game it then starts over from the beginning when it loops. Without a cut end or a hold, *Loop
  blend* works as before.
- **Back to start** (tick box next to *breathe*): when you do want a smooth loop, tick it and the end eases
  back into the opening pose. With *Hold last* it happens during the hold; without one, over the last half
  second. The 3D view shows it live (*the end eases back to the start pose*). Example:
  1. Make the animation from the video. 2. Fix it in the Studio. 3. *Cut after here* where they lean in.
  4. *Hold last* 2 s with *breathe*. 5. Tick *Back to start*: they stay close, breathe, then settle back to
  where they began, and the loop in game joins with no jump.
- A hold is real animation time: add a Studio time range over it (*+ New range from here* in the 3D view) and
  pose something new there with the rings and arrows, such as a punch finished on its own.
- Studio time ranges count on the result (after the cut and the first hold): cut first, then set your ranges.

**Time ranges: when something is off only mid-scene.** Use the **Adjustment** box at the top of the Studio:
- **Whole clip** (the default) applies all the time, as described above.
- **+ Add range** adds a range with its own sliders. Set **From** and **To** (seconds), or scrub the 3D preview to
  the moment and press **Set From** / **Set To**. **Fade** (seconds) eases the range in and out, so nothing snaps.
- A range has its own **bone sliders** and its own **Partners in this range** sliders (sideways, closer / further,
  actor 2 up), on top of the whole-clip values.
- Pick a range or *Whole clip* in the box to edit it; *Remove* deletes the selected range; *Reset all* zeroes the
  adjustment being edited. The 3D preview marks every range in gold under its timeline (the one being edited
  brighter) and plays it live.
- A range that starts at the clip's first moment, or runs to its very end, doesn't fade there: it holds.
- The same choice is in the 3D view, next to the rings (*Edits apply to*, below).

Example: the ballroom close hold is too far apart only from 3 to 5 seconds. Add a range From 3.0 To 5.0, Fade 0.4,
Partners closer / further -18: the couple dances apart normally, closes in for the hold, and separates again.

**3D preview.** Press **3D preview...** (top of the Studio tab) after making the animation once. A window shows the
skeletons playing the animation, with every Studio and Partners slider applied **live**: move a slider and watch it
change before you export. Drag to turn the view; hold the **middle button** (the wheel) and drag to
slide the scene up, down or side to side, like NifSkope (a right-drag does the same); use the wheel to zoom; *Play* and the
timeline step through the clip. For an OStim scene both actors are shown together (actor 1 blue, actor 2 gold); for
Animation and OAR mods you pick the male or female version.

The preview shows the **last Make** of the video. If you have picked another **Skeleton** since (a werewolf instead
of a person, say) or switched between an OStim scene and an animation, *3D preview...* offers to make it again first
(seconds: the tracking is reused) and then opens on the new one. An open preview also reloads after every Make.

**The rings: turn the body or a bone with the mouse.** Three coloured rings sit around the character: **red** turns
about X, **green** about Y, **blue** about Z (the same X / Y / Z as the Studio's sliders). Point at a ring (it
turns gold) and drag along it; the body follows as you drag, and the number goes into the Studio's row for it.
- Around the hips, the rings turn the **whole body** (the *Whole body (turn)* row).
- **Click a bone** and the rings move to it: they turn just that bone (its own row; a twist bone uses its arm's row,
  a finger opens *Show fingers*). With *Mirror L / R* on, the other side follows.
- **Click empty space** to put the rings back around the body. Untick **Rings** to hide them.
- **Fine steps: the mouse wheel.** Point at a ring and roll the wheel: 1 degree per notch (hold **Shift** for 5).
  Away from the rings, the wheel zooms as before. It works on the arrows too (1 cm per notch).
- **A ring seen at a slant** (nearly edge-on, a thin oval) no longer needs to be dragged around: drag **along it
  where you grabbed it**, like a slider. Back the other way turns it back.
- The turn goes into the adjustment chosen in the Studio's **Adjustment** box: the whole clip, or the selected time
  range. Dragging a ring also ticks *Use the Studio*.
- Dragging anywhere else still turns the view.

**The arrows: move the body or a joint with the mouse.** Tick **Arrows** (this unticks *Rings*; tick *Rings* to go
back). Three arrows point out of the character: **red** moves sideways (X, the actor's right), **green** forward and
back (Y), **blue** up and down (Z). Point at an arrow (it turns gold) and drag along it; the number, in **cm**, goes
into the Studio.
- Around the hips, the arrows move the **whole body** (the *NPC COM* row).
- **Click a knee, foot, elbow, hand, shoulder or head** and the arrows move to it: they move just that joint (its
  *(move)* row; *Show moves (cm)* opens by itself). With *Mirror L / R* on, the other side follows (sideways moves
  mirror, up / down and forward / back stay the same).
- The limb bends to reach the new spot; bones keep their length, so a knee or elbow moves on a curve around the hip
  or shoulder (a little sideways too), and its foot or hand stays where it was. A moved foot or hand bends the whole
  leg or arm to reach it.
- The **head** moves exactly where you drag it (up to 15 cm): the neck stretches or shrinks a little. Use it when
  your game heads are bigger or smaller than the people's in the video (heads touching, a hand on a head). A click
  on the neck picks the head too.
- The spine, hips, collarbones and thighs can't be moved on their own: clicking one keeps the arrows on the whole
  person, and the line under the view says so. Turn those bones with the rings instead.
- What it's for: **your bodies are not the ones in the video.** A thin man's knee resting on hers sinks into a
  thicker body in the game: lift his knee (or lower hers) a few cm until they just touch. Everyone's bodies differ,
  so check it on yours in the 3D preview with **Meshes** on.
- Like the rings, the move goes into the adjustment chosen in **Adjustment** (the whole clip or a time range).

**Sway: a bone swinging back and forth.** For small repeating motions: her head turning a little from side to
side while she nuzzles in, a nod, a foot tapping, a gentle rock of the whole body. Tick **Sway** (this unticks
*Rings* and *Arrows*). The rings come back **dashed**: drag one, or roll the wheel over it, and the number is **how
far the bone swings each way**, in degrees (4 = 4 degrees one way, then 4 the other). A row under the view sets the
rhythm:
- **every ___ s**: how long one swing there and back takes (3 s if you leave it).
- **offset ___ s**: start the swing later, so two people (or a head and a hand) don't move in step.
Click a bone to put the sway rings on it, as with the rings (fingers don't sway). Sway goes into the adjustment
chosen in **Edits apply to**, so it can run over just part of the animation. For a couple: cut before she sits
back up, hold the last pose 5 s, then **+ New range from here** at the start of the hold, Sway on her head, blue
ring 3 or 4, every 2-3 s. Inside a range the swing starts from zero at the range's start and fades in and out with
the range, so there's no jump. The values are in the Studio too (tick **Show sways**: the *(sway)* rows, and *Sway
timing*: X = every, Y = offset).

**All bones: the bones the video doesn't move.** The video gives AR27 the body, arms, legs, head and fingers.
The skeleton has more: skirt chains, the weapon, shield and quiver bones, held props (*AnimObject*), the eye,
pauldrons, magic nodes, and (XPMSSE) item chains, **wings** and the **belly**. Tick **All bones** under the view:
they appear in violet and can be clicked, posed with the rings, keyed (*Pose keys*) and swayed like any bone, on top
of the motion from the video. **Select Chain** picks a whole chain at once (all five wing bones; a skirt panel).
In the Studio, *Show all bones* lists their rows.
- Example: a winged character waving: the waving comes from the video; tick *All bones*, Select *Chain*, click
  the left wing's first bone, *+ Pose key here* and fold the wing; *Sway* on the wing tips for a slow flap.
- Posing a wing, the belly or an item bone makes the animation drive **116 bones** instead of 99 (the bones every
  XPMSSE-based skeleton shares; the log says so). Skirt, weapon and the other bones are already in the 99.
- Some of these bones are also moved by physics in your game (skirts, belly with HDT-SMP): physics may soften or
  override what you set. Wings and weapon / prop bones follow the animation.
- Khajiit and Argonian tails are not in the animation skeleton at all (physics moves them), so no animation can
  pose them; a werewolf's tail can (use the Werewolf skeleton).

**Selecting: whole people or bones, one or several.** The **Select** switch under the view says what a click picks:
- **Bones** (the start): a click picks the bone under the mouse; the rings or arrows sit on it.
- **Person:** a click anywhere on a character picks that whole person; the rings turn them about their hips,
  the arrows move them.
- **Chain:** a click picks that bone **and every bone below it** (a whole arm from the shoulder, the fingers of a
  hand, a wing, a skirt panel); one drag turns them all by the same amount, so the chain curls. The rings sit on
  the bone you clicked.
- **Ctrl+click** adds another bone or person to the selection (they get gold dots); Ctrl+click one that is already
  selected to take it out again. A plain click starts a new selection; a click on empty space goes back to one
  whole person.
- With several selected, one drag changes **all of them by the same amount**: both knees of a couple down 3 cm, or
  both people turned 10 degrees. The rings or arrows sit between them.
- **Turn about:** *Own hips* turns each selected person where they are; *Group* turns them together
  like one piece, round the point between them (each one also moves: their *NPC COM* row). Switch any time; it
  only matters for the rings with several whole people selected.
- With *Mirror L / R* on, a selected left knee still brings the right one along; if you selected both, each simply
  gets the drag.
- A press on a ring or arrow only grabs it once you move the mouse: a click without moving always picks the joint
  under it, even under a ring.

**Edits apply to: the whole clip, or only part of it in time.** The row under *Select* says what your ring and
arrow drags change:
- **Whole clip** (the start): the change applies all the time.
- **+ New range from here:** scrub the timeline to where the problem starts and press it. It makes a time range from
  that moment to the end of the clip and switches to it; from now on your drags change only that range. The range
  shows bright gold under the timeline.
- **Start here / End here:** scrub to a moment and press one to move the range's start or end there.
- **Fade** (seconds; Enter to apply): how gently the range eases in and out. A range that runs to the clip's end
  holds right to the end.
- Pick **Whole clip** or another range in the box to edit that one instead; **Remove** deletes the range.
- It is the same list as the Studio's **Adjustment** box: a change in one shows in the other.

Example: a couple sits together waving, then cuddles. About 2/3 of the way through, he slides back a little and she
slides away. Scrub to where she starts to slide, press **+ New range from here**, pick **Person**, click her
and drag her arrows back to where she sat (then him, a little). The start of the scene stays exactly as it was.
If the slide builds up slowly, set a longer **Fade** (for example 1.5 s) so the fix grows with it.

**Click a bone** (one of the white dots; a click without dragging) and the Studio jumps to it: the bone turns gold
in the preview, its row in the Studio is highlighted, and the cursor waits in that actor's **X** box, ready to type
or drag. Bones without a row of their own go to the nearest one (a twist bone to its forearm or upper arm), a
finger opens *Show fingers*. A click on actor 3 to 6 brings that actor into the Studio's second column.

**Show: Skeleton / Meshes / Textures.** Switch freely between the bare skeletons, the bodies, and the bodies with
their skin textures (or bodies with the skeleton drawn on top). The bodies are **your own**, read from your game
like BodySlide does: body, hands and feet for each actor's sex (from your BodySlide output first), plus the vanilla
male or female head. Nothing is copied: the preview only reads your files.
- **Game folders...** (first time): your **Skyrim Data** folder and, if you use Mod Organizer 2, its **mods** folder
  and **profile** (AR27 then uses that profile's load order, so the preview shows the same files as your game).
  A Nolvus install is found automatically. Vortex and manual installs only need the Data folder.
- The textures look darker than in game: the game adds lighting and skin tint on top.
- Physics and collision helper shapes (3BA, HIMBO) are left out; physics bones follow their body part.

**The 3D view's rows** wrap onto the next line when the window is narrow, and scroll up and down (scroll bar on
the right, or the mouse wheel over them) when the window is short; the view itself always keeps room to work in.

**Undo / Redo.** Dragged the wrong bone, or not sure what you just changed? Press **Ctrl+Z** (in the 3D view or
the main window), or *Undo* (the Studio's *Plant on the ground* row, and the 3D view's *Pose keys* row). **Ctrl+Y** (or
Ctrl+Shift+Z, or *Redo*) puts it back again. One drag is one step, however far it went; so is a slider pull, a
new range or pose key, a cut or a hold. AR27 remembers the last 200 steps of the animation you are working on;
opening another job, *New project* or *New from scratch* starts a fresh history.

*Reset all* puts every slider back to 0. The Studio's values are saved in the job (`job.json`, *Save job*). Untick
*Use the Studio* to make the animation exactly as tracked again. The arm twist bones are recalculated after the
Studio, so the skin follows. For changes in only part of a clip, use a time range (above); for anything the Studio
can't do, use Blender (below).

### Fine-tune in Blender

For detailed work, send the animation to Blender as a `.glb` (glTF, the open 3D format). Blender opens it by itself:
no add-on, any recent Blender (tested with 5.3). Two ways:
- **Export .glb...** (Edit animation tab, next to *Also export for Blender*): saves the animation in the File box as
  one `.glb`, where you choose, with your Studio changes, Cut / Hold, loop blend and chain applied (what *Save edited
  animation* would make). No mod is made. Works for any `.hkx` you have, from AR27 or another mod.
- **Also export for Blender** (every tab): each animation the job makes is also saved as a `.glb` in the mod folder's
  `_for_blender` folder.

1. In Blender: a new file, then *Output Properties > Format > Frame Rate*: **30** (Blender starts at 24; that works
   too, but the keys are then resampled and the result is no longer exact).
2. *File > Import > glTF 2.0*, pick the `.glb`. In the import options, under *Bones & Skin*, tick **Disable Bone
   Shape** (otherwise Blender draws every bone as a ball). You get an armature named "skeleton" with the game's
   bones and the animation on it.
3. Edit it (pose mode, keyframes, the Graph Editor). Keep the bones' names; don't add or delete bones.
4. *File > Export > glTF 2.0*, format *glTF Binary (.glb)*. Under *Include*, tick **Custom Properties**: it keeps the
   events (footsteps, hits) and the frame rate.
5. In AR27, press **Import .glb...** (Edit animation tab, next to *New from scratch...*; it opens that tab from any
   other), pick the file(s) and answer who is in each (below), or drop one `.glb` on the drop zone, and press *Save
   edited animation*: the game `.hkx` files,
   with the usual checks. Set *Loop blend* to 0 if the end shouldn't ease back to the start. Install, run Pandora.

A round trip with no edits gives back the same animation (tested: under 0.001 cm and 0.001 degrees on every bone).

#### Several files: scenes and longer animations

*Import .glb...* takes one or more files at once (Ctrl-click or Shift-click them in the file box). For each file AR27
asks two things:
- **Who is it?** Male, Female, Werewolf / werebear, Vampire lord, or **Other (own skeleton)**: then pick that race's
  `skeleton.hkx` and, if you like, its body meshes (`.nif`, only for the 3D view).
- **Same character or a different one?** (from the second file on). **Same character:** the file plays right after
  that character's files, joined into one longer animation (AR27 lines it up on the floor where the one before ends
  and smooths the seam over *Chain* blend s). **A different character:** another body, e.g. the second actor of an
  OStim scene.

AR27 suggests the answers from the file names: its own OStim exports end in `_1M` / `_2F` (actor 1 male, actor 2
female), so importing both gives the right two characters. The line under the drop zone lists the characters;
*Clear characters* goes back to one file.

Then edit and save as usual. The 3D view plays the characters together (the shorter ones hold their last pose); the
Studio poses every character (up to 6). *Save as*: **.hkx files** (one per character, `<name>_1_male.hkx` ...), or
**an OStim scene** (people only, 1 to 5 actors: OStim's own menus go up to 5, in import order: the same zip the OStim pack tab makes). *Export .glb...*
saves one `.glb` per character (`<name>_1.glb`, `<name>_2.glb` ...). An OAR mod is for one character.
Characters on different skeletons (a person and a werewolf, or your own race) are shown together too, each on its
own skeleton and with its own body (*Meshes*; an Other race shows the `.nif` files you picked, else its skeleton).
Click any of them to pose it. Each file starts where it was made, so two characters can stand in one spot: move one
with *Arrows*.

What else is handled:
- **Moving the whole character** (the armature in Object mode) is kept: it becomes the character's travel in game.
- **Several actions in the file** (Blender exports every action: the original and your copies): an *Animation*
  list appears next to the drop zone. AR27 picks your edited copy by default; pick another there.
- **Custom Properties forgotten on export:** AR27 takes the events and frame rate from its own copy, made when it
  exported the `.glb` (same PC), and says so.
- **Renamed or deleted bones, scaled bones, another frame rate:** the line under the file says what happened
  (renamed bones keep their rest pose; the game's bones don't scale).
The folder also has a how-to, and 32-bit `_LE.hkx` copies for the older blender-hkx add-on (Blender 3.2).

## 9. Reference: every control in the window

**Hover help:** point the mouse at any button, tick box or list (main window and 3D view) and a small box says
what it does.

**Sliders:** every slider has a number box beside it. Drag the bar, or click the box, type a value and press
**Enter** (or Tab, or click elsewhere). A typed value is kept within the slider's range and rounded to its step; if it
isn't a number, the old value comes back.

| Section | Control | What it does |
|---|---|---|
| Tabs | Edit animation / Animation / OAR mod / OStim pack ... | What you're making. Each tab shows its own settings (2.) next to the shared options (3.) |
| 2. Edit animation (tab) | File / Browse / drop zone | The animation to edit (`.hkx` SE or LE, `.xml`, or a `.glb` back from Blender). A `.glb` with several animations shows an *Animation* list to pick one. The line under it: length, frames, bone tracks, events |
| | Bodies, Skeleton | Which skeleton the animation is for (picked for you when the file tells), and the bodies to save it for |
| | Save as | *.hkx files* in the mod folder, *an OAR mod, replacing* a game animation, or *an OStim scene* (each imported character is an actor; one file: a one-actor scene) |
| | Loop blend | 0 = the animation exactly as it is |
| | Edit it in the Studio + 3D view | Opens the Studio and the 3D view on this animation (rings) |
| | Import .glb... | Opens one or more `.glb` files (back from Blender, or ones AR27 exported) in this tab, from any tab. Asks for each who it is (male, female, werewolf, vampire lord, other: own skeleton + meshes) and whether it is the same character (joined, plays after) or another one. Bones must keep the game's names |
| | Clear characters | Forgets the imported characters: back to one file |
| | Export .glb... | Saves the animation (or one `.glb` per imported character) for Blender, where you choose, with Studio changes, Cut / Hold, loop blend and chain applied. Makes no mod |
| | New from scratch... | A new animation with no video or file: Standing, the game's T-pose, or a pose from a file (first / last frame), held for the length you give; opens in the Studio + 3D view |
| Studio | Whole body (turn) | Turns the whole body about the hips, degrees (X + forward, Y + to the actor's left, Z + to the left) |
| 3D preview | Mouse | Drag: turn the view. **Middle-drag** (or right-drag): slide the scene up, down or sideways. Wheel: zoom. Click: pick a bone or person |
| | Rings | Show the rotation rings |
| | Turn about: Own hips / Group | Several people on the rings: each turns in place, or the group turns round its centre |
| | Select: Person / Bones / Chain | What a click picks: a whole character, one bone, or a bone and everything below it. **Ctrl+click** adds or removes more; one drag changes them all |
| | All bones | Show (violet) and pose the bones the video doesn't move: skirt chains, weapons and props, the eye, pauldrons, magic nodes, item chains, wings, belly |
| | Edits apply to / + New range from here / Start here / End here / Fade / Remove | What the rings and arrows change: the whole clip or a time range (the Studio's Adjustment list) |
| | Length: Cut before here / Cut after here / Uncut, Hold first / last, breathe, Back to start | Cut and hold, shown live in the view (the same settings as *Cut* / *Hold* under Loop blend); *Back to start* eases the end into the opening pose |
| | Chain: Continue from... / Lead into... / Clear, ease ___ s | Start exactly where another animation ends / end where one starts (one file per actor); ease = how long it blends |
| | Gold numbers (Chain row) | Where the clicked bone is at this frame, cm from the scene centre on the floor (X right, Y forward, Z up); nothing clicked: the hips and which way the person faces |
| | Arrows | Show the move arrows instead: drag to move the whole body or a clicked knee, foot, elbow, hand, shoulder or head (cm) |
| | Pose keys: + Pose key here / Ease in from... / Natural % | A key here: pose the bones, then say when the move starts; AR27 fills in the motion and holds the pose. Natural: 0 mechanical, more = the body leads, the hands follow, a small settle |
| | Sway / every ___ s / offset ___ s | Dashed rings: drag = how far the bone swings back and forth (degrees each way); every = one swing there and back (3 s if empty); offset = start it later |
| | Mouse wheel over a ring or arrow | Nudge it: 1 degree (or 1 cm) per notch, Shift + wheel 5. Elsewhere the wheel zooms |
| | Undo / Redo (Ctrl+Z / Ctrl+Y) | Take back the last drag or change, or put it back (the same history as the Studio's buttons) |
| Studio | Show all bones | Also list the bones the video doesn't move (the 3D view's *All bones*) |
| Studio | Show sways | Also list the sway rows (*(sway)*, degrees each way) and *Sway timing* (X every s, Y offset s) |
| Studio | Show moves (cm) | Also list the move rows (*(move)*): a knee, foot, elbow, hand, shoulder or head moved in cm (X right, Y forward, Z up) |
| 1. Video and output | Video / Browse / drop zone | The source video (hidden for OStim packs made from .hkx files) |
| | Output folder | Where the mod folder and its `<mod name>.zip` are written (plus a `_vid2hkx_work` folder with intermediate files) |
| | Mod name | The mod's folder name (blank = `AR27 - <animation name>`) |
| 2. Animation (tab) | Bodies: Male / Female | One file per ticked body |
| | Animation name | The file names: `<name>_male.hkx`, `<name>_female.hkx` (blank = a neutral `anim_<8 letters/digits>`, never the video's name) |
| | Also place it as a vanilla replacement for | Also copies the files to the game's own path for that animation (male: `animations\<file>`, female: `animations\female\<file>`) |
| | Also make a zip | Also makes `<mod name>.zip` with everything in the folder (the OAR and OStim tabs always do) |
| 2. OAR mod (tab) | Bodies: Male / Female | One file per ticked body. OAR picks the right one for each character |
| | Replaces | Which game animation is replaced (default `mt_idle.hkx`, the standing idle). You can type any file name |
| | OAR priority | Higher beats other OAR mods. The default beats nearly everything |
| | Plays for | Everyone / player only / NPCs only |
| | Also write loose (non-OAR) files | Also copies the file to the vanilla path (only used when no OAR replacer wins) |
| | Trim (s): start / end | Seconds to cut; end 0 = to the end of the clip (also in the other tabs) |
| 2. Animation / OAR mod (tabs) | Skeleton | Human (XPMSSE), Werewolf / werebear, Vampire lord, or Custom skeleton... (a race's skeleton.hkx). Beasts: one file in their own animations folder |
| | Match the game's animation, In place, Face forward | Fit the clip to the game's own version of the animation it replaces (length, attack hit time, footsteps) |
| | From / To / Impact (▸) / Hit in game | The part of the clip to use, the impact moment (s; ▸ takes the video's current time), the game's hit time if not found |
| 2. OStim scene (tab) | From | *the video (1-4 people)* or *.hkx files I already have* |
| | Scene name | The OStim scene name (blank = `AR27 <animation name>`; in the Pack builder, the first file's name) |
| | OStimNet intent | Intent tag(s) for OStimNet, free text, default *platonic* (section 5) |
| | Scene description | What happens, for OStimNet / SkyrimNet (blank = automatic) |
| | Actor rows (.hkx) | One file per actor + male / female / any; *+ Add actor*, *Remove last* |
| | Keep bodies apart | Pushes actors apart where their spines would overlap (slim bodies; fine-tune with OStim's Align menu) |
| | Join hands that nearly meet | Bends both arms so hands that come within ~30 cm meet |
| | Seated stay put | People sitting on the ground keep their seat (hips, legs, feet), so they don't slide when they lean on each other |
| Studio (tab) | For: / Mirror L / R / Show fingers / Reset all | Which tab *Make again* re-runs; mirrored left/right changes; finger rows; all sliders to 0 |
| | Undo / Redo (Ctrl+Z / Ctrl+Y) | Take back the last change (a drag, a slider, a range, a pose key, a cut) or put it back; also in the 3D view |
| | Adjustment / + Add range / Remove | Edit the whole clip or a time range; add or delete a range |
| | From / To / Fade, Set From / Set To | The range's times in seconds (or the 3D preview's current time); fade = ease in and out |
| | Partners in this range | Sideways, closer / further, actor 2 up (cm), only inside the range |
| | Bone rows, X / Y / Z per actor | Turns that bone (degrees) in the selected adjustment; NPC COM moves the whole body (cm). Actor 2: OStim only ([The Studio](#the-studio)) |
| | Use the Studio (button bar) | Applies the Studio's values in every tab; off = as tracked |
| | 3D preview... | A live 3D view of the animation with the Studio and Partners settings (needs one Make run first) |
| 2. Camera angles (tab) | Camera 2 video | The same scene from another camera angle (same timing); scene name, intent, description, trim and the two couple options as in the OStim tab |
| | More cameras: [Camera 3-5] | Tick for up to 5 cameras in all; pick camera 3, 4 or 5 in the list, then its video. Empty boxes are skipped |
| | Preview on the right: camera | Shows camera 1 (the first video: mark M / F) or camera 2-5 (who is who) in the panel |
| 2. Pack builder (tab) | Hub icon: Choose... / AR27 icon | Your pack's icon in OStim's menu (.png / .jpg / .dds; made into an OStim icon) |
| | Last scene of each series: 'Back to the start' | A button from the end of each series to its first scene |
| | The tree | The hub and one row per series; click a box to edit it, drop a pack folder / zip on it |
| | Scene pack... / .zip... / scene list | The finished AR27 pack for this box, and which of its scenes |
| | Name / Icon: Choose... / Pack's | The scene's button text and icon |
| | + Add after / + Add below (new series) / Remove / < Move / Move > | Build the series |
| 3. Options | Track fingers (FAH) | Finger animation and better hand turns. Adds about 30 s |
| | Hand orientation from FAH | Takes the hand turn from the hand tracker |
| | Hand-to-head contact fix | Makes hands actually reach the head |
| | Lock planted feet | Stops feet sliding when the person isn't stepping |
| | Keep jumps | Lets the body leave the ground when no foot is planted |
| | Make a preview video | The video next to the skeleton, front and side |
| | Also export for Blender | A `.glb` of each animation for Blender (File > Import > glTF 2.0), plus 32-bit LE copies for the older blender-hkx add-on |
| | Loop blend | Seconds at the end blended back into the start (off while the last pose is held) |
| | Cut (s): from / to | Keep only that part of the animation (no re-tracking); empty = all |
| | Hold (s): first + last, breathe, back to start | Hold the first / last pose for that long (breathing gently): a longer animation. *back to start*: the end eases into the opening pose (a smooth loop) |
| | Chain: From... / Into... / Clear, ___ s | The same as the 3D view's Chain row (see *Chain animations* in section 3) |
| 4. Manual adjustment | Partners (OStim) tab | *Adjust actor positions*: pair closer / further and sideways (actors 1-2), then for the actor picked in the list (1-4) X left / right, Y away / toward the camera, Z down / up (cm); *Reset to 0*. The section scrolls (scroll bar or mouse wheel) when your screen is too short for it |
| | Male / Female tabs | Shoulder height at rest, Shoulder lift when arms go up, Upper-arm twist smoothing, Max finger bend, *Reset to ... preset* (hover any slider for help) |
| Who to convert | Preview and slider | The video, with a numbered box for every person after tracking |
| | Click a box / Clear choice | Picks who is converted (gold box) |
| | Tick boxes, All / None | Leave people out (unticked people are ignored in every tab) |
| | M / F / – buttons | OStim scenes: marks each person male or female, or leaves them out |
| | Person ... is [ ] | Camera angles, cameras 2-5: which person from the first video this is |
| | actor / any sex | OStim scenes: the person's actor number (men first) and whether either sex can play the role |
| Banner | WARNING button (left) / Version (right) | The disclaimer and a warning about malware in mods, with sources ([Disclaimer and warning](#disclaimer-and-warning)); the program's version |
| This PC | GPU memory / GPU load / RAM | Live use of the whole PC, every second (green; orange above 80%, red above 95%) |
| Buttons | Make animation / Make OAR mod / Make OStim pack / Make multi-angle pack / Build OStim pack, Cancel | Runs the open tab's job, or stops it |
| | Which way is up? (asked at every Make from a video) | How the floor is found: *Automatic*, *Camera (as filmed)* or *Sit up straight* (section 3, step 5) |
| | Save job... / Load job... | Saves or restores every setting (including which tab) |
| | New project | Every setting back to the default, the remembered last job wiped (between projects, before recording your screen) |
| | Factory reset... | AR27 as freshly installed: New project + the last job, the program's cache and the New from scratch poses deleted (settings, game folders, downloads and mods kept) |
| | Open output folder / Open preview | After a run |

## 10. Troubleshooting

**In the program**

The **This PC** bars at the bottom right show GPU memory, GPU load and RAM for the whole PC, live. Every job's log
(`vid2hkx_log.txt`, in the work folder) also records your GPU and RAM at the start and the **peak use** at the end, so include it when you
report a problem: it shows how close your PC came to its limits.

| What you see | What to do |
|---|---|
| "Windows refused to start..." or "Access is denied" on the first run | Your antivirus is scanning the newly installed programs. Wait a minute, or allow the AR27 folder, then press the **Make ...** button again |
| "Path too long" | Pick a shorter output folder, such as `D:\AR27mods` |
| It stops and asks you to pick a person, or to mark M / F | That's expected (sections 4 and 5). Make the choice and press the **Make ...** button again |
| "a bone jumps ... degrees in one frame ... not exporting" | The tracker flipped a limb. Trim out that part of the clip, or use a clearer video. If the bone is a finger (`Finger` in its name), you can also untick *Track fingers (FAH)*. AR27 already ignores brief glimpses of hidden hands, so this is now rare |
| "person N is only visible in ...% of the clip: hidden (probably behind someone) ..." | They are hidden for too long (section 4, "When someone is hidden"). Use a clip or camera angle where everyone stays in view, trim the clip, or mark them **–** |
| A two-person video shows 3 people | Made with an older AR27: one person hid behind the other and came back as a "new" person. Update AR27 and process again (the tracking is reused) |
| "OStim puts men first" | Give the men the lowest actor numbers |
| "...takes at most 4" | Leave some people out with **–** |
| The scene doesn't show for two men (or two women) | It was made for a man and a woman. Remake it with **any sex** ticked on the role that can be played by either |
| It stops or crashes during body tracking, and *This PC* shows GPU memory or RAM at red | The PC ran out of memory. Close other programs that use the graphics card (games, browsers with video), or use a shorter clip (trim it) |
| Anything else that failed | The Log shows the reason. The work folder's `vid2hkx_log.txt` (`<output folder>\_vid2hkx_work\<animation name>\`) has the full record; include it when you report a problem |

**In game**

| What you see | What to do |
|---|---|
| Nothing changed | Did you **run Pandora** after installing? Is the mod enabled, with high priority? |
| OStim: the AR27 icon is there, but the scene doesn't move | Run Pandora again, then restart. In Pandora's `Engine.log` (in its output mod), look for a line like `FNIS Mod ... : AR27_<scene>`. If it's missing, the animations weren't registered; please report it with the log |
| No AR27 icon in OStim | Check that the pack's `SKSE\Plugins\OStim\scenes\AR27\` and `Interface\OStim\icons\` folders made it into the game (the right side of MO2, *Data* tab) |
| The character floats, sinks or leans | Check the preview. If it looks right there but wrong in game, report it, with front and side screenshots |
| Sitting, kneeling or lying people come out tipped (knees sticking up, leaning back or forward) | Make it again and pick another answer to **Which way is up?** (*Camera (as filmed)* for lying down or getting up; *Sit up straight* for people sitting straight). Turn what's left with the rings or *Whole body (turn)* |
| Knees, hands or bodies sink into each other (your bodies are thicker than the people in the video) | In the 3D preview (Meshes on), tick **Arrows**, click the knee or hand and drag it a few cm apart. Then *Make again* and run Pandora |
| OStim partners stand inside each other or too far apart | Report it with screenshots and the source clip's name. Two-person placement is still being tuned |
| Characters undress | They shouldn't: AR27 scenes tell OStim to keep clothes on. Please report it |

## 11. Command line

`vid2hkx_cli.py` runs the same engine as the window, for scripting and batch runs. Run it with the Python in your
AR27 install:

```
python tools\app\vid2hkx_cli.py --video clip.mp4 --out D:\mods [--output animation|oar|ostim] [--bodies male,female] [--target mt_idle.hkx]
python tools\app\vid2hkx_cli.py --job "D:\mods\_vid2hkx_work\<anim>\job.json"  (re-run a saved job)
python tools\app\vid2hkx_cli.py --job job.json --set loop_blend=0             (change any setting)
python tools\app\vid2hkx_cli.py --job job.json --set level=camera            (which way is up: auto, camera, upright)
python tools\app\vid2hkx_cli.py --job job.json --set chain_from='["D:/mods/a/Wave_1M.hkx", "D:/mods/a/Wave_2F.hkx"]'
                                                   (start where those end; chain_into, chain_blend likewise)
python tools\app\vid2hkx_cli.py --edit run.hkx --out D:\mods [--edit-as animation|oar] [--target mt_runforward.hkx]
    [--job studio_job.json]                      (edit an animation you have: the job's Studio settings)
python tools\app\vid2hkx_cli.py --video two.mp4 --out D:\mods --output ostim --sex 0=male,1=female[,2=skip]
    [--actors 0=1,1=2] [--any-sex 1] --scene-name "Dance"
    [--intent platonic] [--description "..."]   (OStim scenes and test packs)
python tools\app\vid2hkx_cli.py --hkx him.hkx --hkx her.hkx --hkx-sex male,female --scene-name "My dance" --out D:\mods
python tools\app\vid2hkx_cli.py --video front.mp4 --video-b side.mp4 --out D:\mods --sex 0=male,1=female
    --match 0=0,1=1[,2=skip]                     (camera 2: its id = first-video id)
    [--video3 back.mp4 --match3 0=1,1=0]          (cameras 3-5: --video3..5, --match3..5, --ignore3..5)
    [--ignore 2,3] [--ignore-b 2]                (leave people out, any mode)
python tools\app\vid2hkx_cli.py --job my_pack_job.json                       (Pack builder: a job saved from that
                                                                            tab, output "builder")
```

**Exit codes:**
- **0:** done.
- **1:** failed; the reason is on the last line.
- **2:** bad arguments.
- **3:** a choice is needed. The run lists the people and saves a labelled picture. Re-run with
  `--person ID` (idle replacer), `--sex ID=male,ID=female,ID=skip` (OStim) or `--match B=A,B=skip` / `--match3 ...` (camera
  angles). The re-run reuses the tracking.

## 12. Rules and licences

- **Non-commercial only.** The tracking models (FAB/FAH) are licensed for research and non-commercial use. Don't
  sell animations made with AR27 or put them behind a paywall.
- **No adult content.**
- **Use videos you have the rights to,** with the consent of the people in them.
- **Credit:** AR27 is Apache 2.0. Keep the NOTICE file crediting Coronerra / AR27 when you share or modify it,
  and in any public release credit That Guy (Coronerra) somewhere people will see it.
- SMPL, MANO and SAM 3D Body have their own licences, which you accepted when you downloaded them.

<a id="disclaimer-and-warning"></a>
### Disclaimer and warning (the WARNING button in the window)

#### Disclaimer

AR27 is free, open-source software, provided as is, without warranty of any kind (Apache License 2.0). Coronerra is not liable for any misuse of AR27 or of the animations made with it, or for any damage to a computer that is not adequate to run it. AR27 needs an NVIDIA RTX GPU (CUDA) with at least 12 GB of GPU memory: a 6-second, two-person clip used 10.1 GB on our test PC.

Beyond that, this is a public service announcement:

### DON'T GET SCAMMED!
- Mods and tools should be free, unless they are sold through Bethesda's official channels.
- Never download a mod that contains a .dll or .exe from a site that doesn't check them. [Nexus Mods](https://www.nexusmods.com/games/skyrimspecialedition) scans every upload before anyone can download it, and [Dwemer Mods](https://dwemermods.com/) automatically flags uploaded DLLs and asks the author for the source code (we had to provide ours). Even scanning isn't perfect (see the Schedule I case below), so stay careful everywhere.
- Skyrim's SKSE plugins are .dll files: real programs that run with your user rights. A malicious one can do anything from damaging your system to stealing your passwords, accounts, identity and money. Antivirus programs often miss malware hidden inside a mod's DLL.
- The world of AI is here: making convincing malware is easier than ever, and AI tools themselves have been used to spread it (see the ComfyUI case below).
- Keep supporting your favourite artists and mod authors on Patreon, such as [Min (SkyrimNet)](https://www.patreon.com/cw/SkyrimNet), [Vektor (Nolvus)](https://www.patreon.com/cw/nolvus), [VersuchDrei (OStim)](https://www.patreon.com/cw/VersuchDrei), [Nether (Nether's Follower Framework)](https://www.patreon.com/cw/nethermods), [Gunslicer (animations)](https://www.patreon.com/cw/Gunslicer/) and many more. But never install a Patreon or LoversLab download that contains .dll files or compiled programs. Get those only from sites that scan or audit them.

**You have been warned, and happy modding!**

A note to LoversLab: if the new kid on the block, [Dwemer Mods](https://dwemermods.com/), can require source code for DLLs, so can you. Without it you are falling behind and putting your community at risk.

To LoversLab modders whose mods don't meet the British laws that [Nexus Mods](https://www.nexusmods.com/games/skyrimspecialedition) rightfully upholds: I recommend you move to [Dwemer Mods](https://dwemermods.com/). Everyone else: move to [Nexus Mods](https://www.nexusmods.com/games/skyrimspecialedition), for your own safety.

About AR27 itself: it is open source (Python you can read), and the programs its installer downloads come from their official releases, with their checksums verified.

#### Proof: real malware hidden in game mods
- [Schedule I, 2025: a popular mod on Nexus Mods was sold to a new owner, who uploaded a trojan (KitGuru)](https://www.kitguru.net/gaming/matthew-wilson/malware-discovered-in-two-popular-schedule-1-mods/)
- [Minecraft, 2023: 'Fractureiser', a password and crypto stealer pushed into popular mods through hacked mod-author accounts (BleepingComputer)](https://www.bleepingcomputer.com/news/security/new-fractureiser-malware-used-curseforge-minecraft-mods-to-infect-windows-linux/)
- [Fractureiser: the community investigation, with how to check your PC](https://github.com/fractureiser-investigation/fractureiser)
- [Minecraft: infected mods drop a DLL info-stealer, 'hook.dll' (Bitdefender Labs)](https://www.bitdefender.com/en-us/blog/labs/infected-minecraft-mods-lead-to-multi-stage-multi-platform-infostealer-malware)
- [Disney, 2024: a data breach traced to an employee's malicious game mod download (The Drive)](https://www.thedrive.com/news/culture/hackers-exploited-a-pc-driving-sim-to-pull-off-massive-disney-data-breach)
- [NullBulge: the group behind it poisoned a BeamNG mod and a ComfyUI AI extension (SentinelOne Labs)](https://www.sentinelone.com/labs/nullbulge-threat-actor-masquerades-as-hacktivist-group-rebelling-against-ai/)
- [The Sims 4, 2024: an info-stealer spread through hijacked mod pages (F-Secure)](https://www.f-secure.com/en/articles/malicious-mods-the-sims-4-infostealer-threatens-gamers-security)
- [Cities: Skylines II: a popular mod updated with an unauthorised, malicious .dll (Neowin)](https://www.neowin.net/news/paradox-warns-a-popular-cities-skylines-ii-mod-may-have-spread-malware/)
- [How Nexus Mods scans every upload (Nexus Mods help)](https://help.nexusmods.com/article/128-anti-virus-false-positives)
