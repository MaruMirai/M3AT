# Preview pictures: pawns photographed in the game and cut out

How the Workshop previews of M3AT Apparel were made (2026-12-05 to 12-07): pawns dressed and posed by an autotest, photographed
from IsoRim's camera, cut out of the picture by taking a second picture with the pawn removed, and laid out beside other art
at the Workshop's 16:9. The same method can remake M3AT's own `About/Preview.png` (last section). The pack-specific notes
(which outfits, what was chosen) are in `dev_notes/apparel.md`; scenarios in general in `dev_notes/autotest.md`.

## What there is

- Autotest scenarios (`Source/AutoTest.cs`, `ClothingPreviewTest`):
  - `clothingpreview`: four pawns in a row in the pack's outfits, from 2.8 and 3.3 cells at three moments; then the left three
    from 2.1 and 2.4 cells, straight on and turned 12 degrees. Whole-scene pictures, for cropping (`--shot`).
  - `clothingcutout` (`ClothingPreviewTest(cutout: true)`): each of the left two pawns close up from nine angles, every
    picture taken twice on the same paused frame, with the pawn and with it despawned. For cut-outs (`--cutout`).
  - Both want the pack loaded: `M3AT_ADD_MODS="marumirai.m3atapparel" ./autotest.sh clothingcutout --stills`.
- `anim_scripts/clothing_pack.py`:
  - `--cutout <with.png> <without.png> <out.png>`: one pawn as a transparent PNG cropped to it (`cutout`).
  - `--combo together|sides <left cut-out> <right cut-out> <out.png>`: two cut-outs at full height with every item's
    picture in a grid under the title (`combo_preview`). `sides` is the pack's shipped preview (`PREVIEW_PAWNS`).
  - `--shot <scene picture> <out.png> [left,top,right] [--no-title]`: a whole-scene picture cropped to 16:9 (`shot_preview`).
  - A plain run of the script writes the pack and its preview: the `sides` layout while the two cut-outs named in
    `PREVIEW_PAWNS` are in `previews/clothing_pack/cutouts/`, else the item grid.
- Output: the autotest's pictures go to `~/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Config/M3AT/autotest/<date-time>/`
  (`autotest-latest/` links the newest); cut-outs and layouts to `previews/clothing_pack/` (not in git).

## Doing it, step by step

1. Run the scenario: `M3AT_ADD_MODS="marumirai.m3atapparel" ./autotest.sh clothingcutout --stills` (about two minutes).
   `--stills` matters: the game is paused and stepped a tick a frame, so nothing moves between the two pictures of a pair.
2. Cut every pair out, a few at a time (all 18 at once ran out of memory, and `earlyoom` kills Python first):
   ```
   D=<the run's folder>; O=previews/clothing_pack/cutouts
   for f in "$D"/*_with_a.png; do t=$(basename "$f" | sed 's/clothingcutout_[0-9]*_//; s/_with_a.png//')
     python3 anim_scripts/clothing_pack.py --cutout "$f" "$D"/*_${t}_without_a.png $O/$t.png; done
   ```
   Names are `cut<pawn>_p<pitch>_y<yaw>.png`.
3. Look at them on a loud background (pink shows faults best: grass and skin both hide on grey or green), whole and
   zoomed 2x at the waist, the hair and the feet.
4. Lay them out with `--combo`, and check the result at thumbnail size as well as full size.

## Pawns and camera

- **Same pawns every run.** The scenario pushes a fixed `Rand` seed while generating, then sets what matters by hand: gender,
  body type, age (22-28), hair style and colour, skin colour, no beard or tattoos, and `health.RemoveAllHediffs()` (a scar
  across the face spoiled the first try). Clothes are dyed (`CompColorable.SetColor`), as stuff-made items otherwise all
  come out the default cloth's white.
- **Wait for the hair.** Hair is built on the first draws; a pawn photographed at once can come out bald. Wait until
  `WalkFigures.HairBuilding` is 0, then some more ticks.
- **Idle fidgets.** A held pawn (`Hold`, a long Wait job) still fidgets: a hand to the hair, a look round. Take a few moments
  some ticks apart and pick one, or retake the whole pair.
- **The camera** is the autotest's pose (`lookAt`, `lookYaw`, `lookPitch`, `lookDistance`, `lookHeight`; `oneView = true` for
  one picture a shot, not the usual two at 90 degrees). For a chibi about 1.25 cells tall: 2 cells away fills the picture's
  height with margin (1.55 was too close), `lookHeight` 0.6 aims at its middle. Pitch 4 is level, 15 a little above (chosen),
  28 well above (more chibi, big head, but a fringe hides glasses). Pictures come out 3795 by 2125, a little under 16:9.
- **Turning.** Pawns face south and the camera turns about them: yaw -25 shows a pawn facing to the picture's right, +25 to
  its left. In a layout, a pawn on the left should face right, one on the right left, so both face the middle.
- **The sun.** It sits top right in a straight-on view, with glare rings; a camera turned 12 degrees away (yaw -12) keeps it
  out. A low sun casts long, soft shadows, which the cut-out has to tell from the pawn (below).
- **Neighbours.** Other pawns in the picture don't matter for a cut-out (only the removed pawn differs), but `HoldOthersAway`
  sends the map's colonists off the patch.
- **Despawn and respawn.** `pawn.DeSpawn()`, picture, then `GenSpawn.Spawn(pawn, at, map, Rot4.South)` and `Hold` again.
  No tick runs between a pair's two pictures.
- **Rand and frames.** Never wait a frame (`yield`) inside `Rand.PushState`: the game empties Rand's state stack every frame,
  and the `PopState` after fails with "Stack empty" (the `packwear` scenario hit this).

## How the cut-out works, and why

IsoRim's scene picture (`Api.RequestSceneImage`) has no transparency, and the ground behind a chibi is textured grass and
sand, so no colour key works. Instead each picture is taken twice, and the pawn is what changed. The traps, in the order
they turned up:

- **Shadow.** Removing the pawn also removes its shadow and ambient occlusion, which changed the ground too. A shadow dims
  the ground evenly: each colour channel by the same factor, measured 0.75-0.97 with the channels within a few hundredths
  of each other. The pawn's own pixels change colour. So a pixel dimmed evenly and mildly is shadow, not pawn.
- **Long shadows.** From 28 degrees up, the low sun's long shadow lies behind the pawn's shoulders, so the shadow test
  applies at every height. Only round the feet (from 0.78 of the pawn's height down, the shins: at 0.55, thigh skin over
  sand was lost) a looser evenness counts, for the softer ambient occlusion.
- **Dark hair over sky** can be as even, but dims far more (0.1-0.7), hence the brightness band in the shadow test.
- **Skin over sand.** The floor here is sandy and nearly skin-coloured, so skin barely changes against it. Holes inside the
  outline are filled back, unless they are mostly ground: unchanged to within 2 levels (the floor seen through a real gap is
  identical in both pictures; skin over sand never got under 10) or shadow, and over 50 pixels. That opens the gaps
  between the legs and between an arm and the waist, but keeps a belly or thigh that matches the sand. Holes in the top
  third (head and neck) are always kept: skin there matched the sand exactly.
- **Edge notches** (skin or hair that passes for shadow at the outline): a 15 px closing takes back only pixels that did
  change, so a broad shadow stays out.
- **Slivers** under 7 px thick are taken off (a glasses arm past the hair read as a stray dash), then only the piece nearest
  the picture's middle is kept (the camera looks at the pawn), which drops stray scraps of ground.
- **The edge** is feathered by a 0.8 px blur. The game's own dark outline round the figure comes with it, which helps it sit
  on any background.
- Tried and dropped: a closing before the hole fill (it sealed the leg and arm gaps, filled with grass), a 1500 px "small
  hole" rule (kept the narrow sand gaps at the waist as skin-coloured spots).
- A PIL image made by `Image.fromarray` shares the array, and `ImageDraw.floodfill` on it silently writes nothing: `.copy()`
  it first.

On another map or floor the numbers may need checking: a darker or greener ground makes the skin cases easier, snow or
sand makes them harder. Measure, as above, by sampling the difference where you know the answer (a gap, the belly).

## Layout for the Workshop

- 1280 by 720 (16:9, what the Workshop shows; M3AT's own preview is that size), under Steam's 1 MB (these are about 500 KB).
- The thumbnail in Workshop lists is small, so pawns are as large as the picture allows: full height in `combo_preview`,
  standing on a soft shadow ellipse, brightened 10% (the game's lighting reads dark on the plain background).
- Background: a dark blue-grey vertical gradient; title in DejaVu Sans Bold.
- Variants made for the pack, in `previews/clothing_pack/`: the item grid alone, a whole scene of four or three pawns with
  the title over the sky (`--shot`), cut-outs together on the left or one each side (`combo_*`). Maru chose `sides` at 15
  degrees.

## For M3AT's own preview

The current `About/Preview.png` is three cut-out chibis (a power-armoured gunner, one carrying a downed cat-eared pawn, one in
a duster with a pistol) on a dark purple background under "M3AT / Maru's 3D Animated Toons". It predates the v2 body and
the tailored clothes. The method above can remake it with poses, which the pack's preview didn't need:

- **Poses.** Anything the game can hold still on a paused frame cuts out: a drafted pawn aiming (`dev_notes/weapons.md`; the
  aim settles over game time, so step ticks until it holds, as the weapon scenarios do), a pawn carrying another (despawning
  the carrier takes the carried pawn with it, as it is in the carrier's container), sitting, working. Run with `--stills` so
  the frame stays frozen; a muzzle flash or a mote in the picture is drawn in both or neither, but motes should be cleared
  (`ClearMotes`) all the same.
- **Weapons and gear** are drawn with the pawn, so they are cut out with it. A held gun's barrel past the body is thin: check
  the sliver rule (7 px) doesn't eat it at the distance used; lower it (`MinFilter`/`MaxFilter` size in `cutout`) if it does.
- **Races, ears, tails** come out with the pawn. A tail lying on the ground behind it is drawn and removed with it too, but
  its own shadow and the ground under it need looking at.
- **A scenario per picture** would be wasteful. The next step worth taking is one general scenario that reads a short spec
  (pawns: kind or race, look, outfit, weapon, job or pose; camera: distance, pitch, yaw) from a launch setting or a file
  (`LaunchEnv`, like `M3AT_GENES`), so a new preview is a spec, not code. Not built yet.
- **Layout.** `combo_preview` is written for the pack (items in the middle). For M3AT a layout of three or four posed pawns
  overlapping a little, under the title as now, is the obvious one; the cut-outs' feet line up at the bottom if they were
  taken at the same distance and pitch.

## Posed pawns and animations without despawning (2026-12-08 night)

A second way to get the "without" picture, which works for any pose and for animations: IsoRim's offscreen photo
(`Api.CaptureView`, Api 76) takes `CaptureViewOptions.FirstPersonPawn`, the person left out of that photo, as its first
person leaves its colonist out. Nothing is despawned, so the job, the aim, the swing and the animation go on untouched, and
a carried pawn goes with its carrier (drawn by it). Two photos of one frozen frame, with everyone and with the subject left
out, differ only in the subject and its shadow: on the first try the pair was identical to the pixel everywhere else.

- **Scenarios** (`Source/AutoTestCutouts.cs`; run as a video, the default, not `--stills`: each tick then gets a tick of
  frame time and time is frozen between ticks, so hair, mouths and shaders can't move between the photos of a pair; the
  scenarios step ticks with `CutTick`, without feeding the run's own video, whose raw frames came to 7 GB):
  - `cutposes[_<scene>]`: each scene photographed at 2560x1440 from two sides at eight moments 15 ticks apart, into
    `cutpose_<scene>/` as `m<moment>_y<yaw>_with.png` and `_wo<k>.png` (one per subject). Scenes: `aimrifle` (Hulk, flak,
    assault rifle), `aimrevolver` (old Fat man, duster, cowboy hat), `swing` (Yttakin, longsword at sandbags), `spear`
    (Highmate, tribal wear, war veil), `run` (a child sprinting), `talk` (a woman in M3AT Apparel's dress and an Impid in
    marine armour), `cook` (Sanguophage roasting at a campfire), `chop` (Neanderthal felling), `mine`, `stand` (Hussar,
    parka, sniper rifle drafted), `carry` (a rescuer carrying an anaesthetised Genie to a bed). Looks are set by hand
    (`CutLook`); a xenotype's genes override the body type asked for.
  - `cutanims[_run|_shoot|_talk|_swing]`: a frame every 2 ticks (30 a second) at 1280x720, the camera following the pawn
    (the runner), into `cutanim_<take>/` with `take.txt`. Talk takes turns through `WalkFigures.TalkTestPawn`/`TalkTestClip`
    (`talk`, then `talk~2`, 150 ticks each), a chitchat opening each turn.
  - The ground round the scene is laid with one carpet (`CutGround`, the carpet nearest a muted sage, `CarpetSage`;
    `M3AT_CUT_GROUND` names another terrain), put back after.
  - Combat Extended's guns start empty: the gunners reloaded, heads down, through the whole first run. A scene's `ready`
    test (`CutAiming`: the attack job on and `aim` at 1) is waited for (at most 900 ticks) before the first picture.
  - Camera: 3.3 cells, 16 degrees down, at 0.65 cells high (8 degrees for the gunners, so faces show under brims), FOV 40;
    2.4 cells cut the head off. A target to the side (the shooter's sandbags 10 cells east) keeps the aim across the picture;
    one towards the camera foreshortened it into a lump.
- **Cutting** (`anim_scripts/cutout_frames.py`; `anim_scripts/cutout_run.sh <run> <out> --shadow` does a whole run, two at a time):
  - hard mask: changed by more than 9 levels, less what is only dimmed evenly (the subject's shadow) **over the carpet**
    (its hue from the bottom rows of the "without" picture: a dark grey helmet over the quick-test base's dark grey wall
    dimmed it evenly too and was cut away); holes filled unless they are floor (unchanged), slivers and scraps off;
  - soft edges: in 2 px round the edge the subject's colour is taken from the nearest inside pixel and the floor's from the
    "without" picture, the coverage is how far the pixel moved from floor to subject, and the colour is unmixed from the
    floor. No carpet green is left in the fringe; the game's dark outline is what remains (pink and white check sheets);
  - `--shadow` keeps the subject's own shadow as see-through black;
  - `--anim`: one crop box round every frame, written as `frames/`, animated WebP (lossless), APNG, GIF (one-bit, matted on
    dark grey at alpha 110) and `<name>_check.png`; `--encode <frames> <out> <name> [fps] [scale] [every]` re-encodes
    smaller copies; `--sheet <out.png> <cut-outs...>` a contact sheet on pink.
  - Grow and shrink are numpy (PIL's MaxFilter took 30 s a picture at 60 px) and the work is cropped to what changed: about
    9 s a 2560x1440 still, 3 s a 1280x720 frame.
- **Layouts**: `anim_scripts/thumb_layouts.py <spec.json> <out.png>` (background, title left or centred, each pawn's file,
  place, scale and order; see its top). Pawns taken at one distance keep their relative sizes with `scale`.
- **Limits seen**: what is drawn in front of the subject and isn't it (the campfire's flames over the roasting stick, a rock
  over a pickaxe's tip) is in both photos and leaves a gap; muzzle flashes and bullets are in both and so never in the
  cut-out; the pair in `talk` stood two cells apart, which leaves a wide gap in a layout.
- Output of the first runs: `previews/night_2026-12-08/previews/` (`picks/` chosen stills, `thumbs/` four draft layouts,
  `anims/` the four takes, `view.html` to watch them over pink, white, grass or a checker).
- **Animated layout** (2026-12-08, asked for b_lineup): `anim_scripts/thumb_animate.py <spec.json> <out> [--seconds 4]`
  takes thumb_layouts.py's spec with `"frames"` folders (cutout_frames.py `--anim` output) in place of files, `"photo"` the
  height of the photos a take was cut from (1440 stills, 1080 or 720 takes, so sizes match), `"from"`/`"to"` a frame range
  (Combat Extended's reload opens the gunners' takes: skip about 12) and `"start"` an offset so the loops don't start
  together; each take loops on its own. Writes MP4 (about 0.8 MB for 4 s at 1280x720), lossy WebP (about 4 MB) and a
  640-wide 15 fps GIF (about 2 MB), the frames and the first frame. The takes for it were filmed at 1920x1080
  (`M3AT_CUT_ANIM_SIZE=1920x1080 ./autotest.sh cutanims_runchild,cutanims_swing,cutanims_shoot,cutanims_carry,cutanims_revolver,cutanims_spear`);
  output in `previews/night_2026-12-08/previews/lineup_anim/` (spec `b_lineup_animated.json`). Steam's preview images
  must be under 1 MB, so on the Workshop page the GIF only fits made smaller (480 wide, fewer frames) or as a video.
- Forcing the Highmate xenotype threw in the pawn generator in a fresh game (2026-12-08 afternoon; it had worked that night):
  `CutPawn` retries with other seeds, then generates a baseliner and sets the xenotype after (skin then set by hand,
  `skinAlways`, as it came out pale).
- **Left four, filling the frame** (2026-12-08, `lineup_anim/four_animated.json`, output `lineup_anim/out4/`): child,
  sword, rifle, carrier at about 1.0 scale overlapping, title "M3AT" alone (`"subtitle": false`, `"title_size"`,
  `"title_at"`, thumb_layouts.py's `title_of`) in the top-left gap over the child. The child and carrier were re-filmed a
  frame a tick (`M3AT_CUT_ANIM_EVERY=1`, takes `takes60/`) and played slowed (`"speed"` 0.55 and 0.8 with `"src_fps": 60`),
  so they stay smooth. A take's crop box spans its whole motion, so a wide swing makes that pawn look smaller at one
  scale: the sword-wielder is at 1.08. Steam-sized GIFs: 480 wide at 10 fps with 48 colours is just under 1 MB (12 fps came to 1.07 MB) (ffmpeg
  palettegen command as thumb_animate.py's, `fps=10,scale=480`).
- **One seamless loop for every pawn** (`anim_scripts/thumb_loop.py <spec> <out spec> [--min 1.2] [--max 2.0]`): compares
  every pair of each take's frames (64 px high copies) and, for each loop length, picks each pawn's span that ends where it
  began, its speed nudged within `give` (default 15%), at least `min_span` frames (the sword's strikes come every 67
  frames and the rifle's bursts every 36, with long still stretches between: without it a 0.8 s loop of no swing won).
  Seams are measured against each take's mean frame-to-frame change. Writes `loop_frames` and each pawn's `loop`, which
  thumb_animate.py plays. The left four (`four_loop.json`, `lineup_anim/out5/`): 2.0 s, seams 0.03-1.2 of a frame's change,
  speeds child 0.48, sword 1.2, rifle 0.8, carrier 0.86. Being half as long as the 4 s cut, it fits Steam's 1 MB as an
  800-wide GIF at 10 fps with 48 colours (0.97 MB), or 720 wide with 64 (0.91 MB); full width (1280) GIFs stayed 1.8-3.6 MB
  however reduced (no gifsicle here).
- **More candidates** (2026-12-08 evening): `cutanims_chop`, `_mine`, `_cook`, `_bow`, `_punch` (a Hulk Dirtmole bare-handed
  at sandbags), `_marine` (marine armour, charge rifle, west), filmed at 1920x1080. Each take trimmed to its own seamless
  loop by `anim_scripts/loop_candidates.sh <out> <name>=<frames folder>[@min_span]...` (thumb_loop.py on one pawn at its
  own speed, then a half-size WebP/APNG/GIF of just those frames): `previews/night_2026-12-08/previews/candidates/loops/`.
  Cycles from the frame-to-frame motion: felling 52 frames, mining about 66, punching about 45, the charge rifle's bursts
  40, the sword 67, the revolver 36; the cook barely moves. The bow drew and held without ever loosing (Combat
  Extended's bow, arrows given: not looked into) and the talk pair never comes back to one pose (turns of 2.5 s), so
  neither loops. The cutter now keeps each subject's largest piece and what is within 40 px of it
  (`largest_and_near`): a grey scrap far off (a cloud or bird that differed between the photos) widened the chop take's
  box to the whole picture.
