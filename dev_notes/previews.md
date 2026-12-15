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

## The thumbnail cut-out library (2026-12-10 night, 3_thumb_cutouts)

Maru asked for many animated cut-out characters to assemble the Workshop thumbnail from, on the default chibi and the
stylized body. Output: `previews/night_2026-12-10/3_thumb_cutouts/library/` (`index.html` to pick from).

- **Bodies.** Tonight's export into `Models/chibi` carries the `Stylized` style (skin.txt `style Stylized`), so both bodies
  come from the shipped export with today's garments: the chibi plainly, the humanoid one with `M3AT_BODYSTYLE=Humanoid` (formerly Stylized)
  (children keep the chibi's body, so `runchild` is filmed once).
- **New takes** (`AutoTestCutouts.cs`, `CutNightTakes`, run as `cutanims_<take>`, also `cutposes_<take>` for stills):
  guns `minigun`, `lance`, `pistol`, `shotgun`, `sniper`, `reload` (CE's empty gun: the reload filmed, not waited out),
  `grenade`; melee `plasma`, `zeus`, `axe`, `knife`; moving `walk`, `winter`, `jog`, `wade` (shallow water laid in place of
  the carpet: cuts cleanly, the legs hidden under the water line), `haul`, `crawl` (both legs and the torso bruised until
  downed by pain, awake, drafted and ordered back and forth: it crawls), `swim`; life `wave`, `eat`, `fall` (an anaesthetic
  mid-take), `smith`, `tailor`, `harp`, `drum`; races `kiiro`, `kiirogun`, `milira`, `miliwalk`, `miho`, `ratkin`,
  `ratkingun`, `wolfein`, `maru`, `wardog` (want the race mods, `M3AT_ADD_MODS` list in the library's
  `../logs/race_mods.txt`). Helpers: `CutGunner`, `CutFighter`, `CutMover` (any pace, any ground), `CutBench` (any bill at
  any bench), `CutInstrument`. `CutLook.race` makes the pawn with a kind of that race (`RaceKindOf`); wear and weapon
  names take `a|b` fallbacks (`CutFirstDef`). The child's and the adult's runs had one folder name and the adult's was
  written over: now `cutanim_runchild` and `cutanim_runadult`.
- **Angles learnt:** a pawn at a bench or instrument faces it, so any view of the face has the furniture in front. Side
  on (yaw 8 with the pawn west of the bench) shows smith and tailor whole; the drum read from 45; the harp hid its player
  from 0 and 70 (dropped). The fall left the picture from 3.3 cells (4.2, pitch 24 now). Swimming shows only a head and an
  arm: dropped for cut-outs. CE gives one grenade: one throw, then standing (cut as a one-shot, like the fall).
- **`anim_scripts/cutout_library.py <take> <library> <body>`** (`cutout_library.sh <run> <library> <body> [takes]`, two
  at a time; per-take options in `<library>/spans.txt`): finds the seamless loop first on small copies of the photos (the
  "with" picture where it differs from the one without, a quarter size), then cuts only the loop's frames at full size
  (about 2 minutes a take instead of 10). Writes `loop/` frames, full-size lossless WebP and APNG, a half-size WebP for the
  page, `_still.png` (the frame whose outline spreads widest) and `_check.png` (last, first, second and two more frames over
  pink and dark: the seam and the fringes), `info.json`.
- **`anim_scripts/cutout_index.py <library>`** writes `index.html`: every take with its two bodies side by side, playing
  over pink / dark / white / grass / checker, filtered by body, action and race, links to each folder; stills, layouts and
  the drops (`<library>/drops.txt`) after.
- **`anim_scripts/thumb_library_layout.py <layout.json> <out>`**: an example thumbnail from library entries (take, body,
  x, scale...). Each take's loop is already seamless, so one length D (1.5-4 s) is picked in which every take plays a
  whole number of its own loops nearest its own speed; writes the still PNG, thumb_animate.py's MP4/WebP/GIF and a GIF
  stepped down until under Steam's 1 MB. Scale about 0.75 for 1080 takes fills the height.
- **Stills:** `anim_scripts/cutout_stills.py <run> <library> <body> [scenes]` cuts a `cutposes` run (every other moment,
  both sides, 2560x1440) into `<library>/stills/<take>/<body>/` with a contact sheet on pink. Night set: shoot, revolver,
  swing, carry, minigun, plasma, zeus, sniper, kiiro, milira, wolfein, wardog: 8 a scene and body, 192 in all, all clean.
- **One-shots:** `cutout_library.py --oneshot N` keeps the first N frames as they come (the grenade's single throw, the
  fall), shown as "one-shot" on the page. Loops with a visible seam (over about 1.5): eat, wave (the chat turns differ),
  ratkingun on the stylized body.
- **Results:** 46 takes on the chibi and 45 on the stylized body (adult run on both, the child's on the chibi only), every
  one judged on its check sheet; dropped swim and harp. Shields, the bow's loose and the hat tip weren't tried.
- Waiting on background jobs: a `pgrep -f '<pattern>'` loop matches its own command line (and the night's Claude
  sessions, whose prompts name the scripts): two chained waits deadlocked. Run a queue as one script file instead.

## Workshop gallery screenshots (2026-12-10 night, 2_screenshots)

Whole scenes for the Steam gallery (not the thumbnail), on the default chibi and the stylized body (`M3AT_BODYSTYLE=Humanoid`, formerly Stylized:
the mod's own export has carried the `Stylized` style since the chest rebuild export of 2026-12-11, so it needs no
`M3AT_MODELS`). Scenarios `showbase` (a loaded save) and `showcase[_<scene>]` (staged on the quick test map),
`Source/AutoTestShowcase.cs`; how to run them in `dev_notes/autotest.md`. Output, the picking page and tools:
`previews/night_2026-12-10/2_screenshots/` (`index.html`; `tools/collect.py` copies a run's PNGs as JPEG q92 with
thumbnails; `tools/make_index.py` builds `picks/` and the page from `picks.txt`, pairing each pick with the other body's
photo of the same name).

What worked, and the traps:
- **Photos**: `Api.CaptureView` at 2560x1440 (16:9), motes and flecks cleared before each, campfire smoke patched off
  (`HideFireSmoke`), IsoRim's tree thinning off. The game's own view (`lookAt` etc.) is kept on the photo's place, as the
  gifs do. Isometric "play" photos: `ViewPose.Orbit(focus, 0, isoPitch, false, orthoSize)`.
- **Comaro Tribe** (`Comaro Tribe.rws`, Nov 27, game 1.7, 16 days; copied to `M3AT night shots 2026-12-10.rws`, never the
  original): its colony is two groups 250 cells apart (the main hall with dining room, kitchen, labs and workshop at about
  (123, 140); the bedroom block at (121, 394)); framing on all the buildings' extent gave empty sky, so wide shots go by
  groups (`ShowClusters`). **Load the save's content mods** (`SAVEMODS` in `runs/queue.sh`: Gender Differences, Life
  Lessons, the storyteller, ...): without them every pawn carried null hediffs and the storyteller was null, IsoRim never
  offered most colonists to M3AT (`DrawnAs` "not offered") and drew its own peg figures, and party and raid threw. With
  them all fifteen were drawn as the chibi with no errors. Don't add Neat Storage (it needs Adaptive Storage Framework:
  the quick test's game then fails to start). At load most colonists were drafted, wounded and in the bedroom block:
  `ShowTidyColony` (enemies off, undraft, heal, blood mopped) and `ShowGather` (moved into the main hall, rested) then an
  hour at Superfast gave a busy, natural colony (teaching, hauling, roofing, harvesting, chalking).
- **Light**: 10:00-10:30 bright; 16:30 still midday-looking; 18:30-18:48 golden (the best); 19:50 dusky; 21:00 night with
  torches. IsoRim's painted sun draws concentric glare rings at the top right of views facing it (yaw about 0 to +40 in
  the morning): many otherwise good photos have them; pick ones without, or turn the camera.
- **Quick test map**: clear plants and the map's own buildings within 18 cells (`ShowClearAround`): a bush or tree stood in
  front of a third of the first run's cameras, and the start base's grey walls fill backgrounds (some still show further
  out). Line-ups need cameras at about 4.3 cells on a part of the row (`closeL/M/R`): at 8-10 cells the figures are tiny.
  Fighters must be healed through `RemoveHediff` each tick (`ShowHeal`), not by editing the hediff list (they stayed
  downed and Combat Extended dropped their ammo boxes round them). Race mods' own hooded robes hid half the faces: hoods
  and masks off, and anyone left bare given a shirt and trousers.
- **Close-ups turned to the face** use `Rotation` (IsoRim's drawn yaw, `stepYaw`, matched it: south 180 both), and still
  often catch backs (pawns turn as they work); several shots per colonist are taken so one usually shows the face.
- **Steam** stalled on an invisible launch dialog at 05:22 ("waiting for user response to CreatingProcess", after
  "ProcessingShaderCache"); launching `./RimWorld` directly *while Steam keeps running* works fully (Workshop mods
  mounted, Vulkan fine): `previews/night_2026-12-10/2_screenshots/tools/autotest_direct.sh` is autotest.sh with that one
  change.
- **Background fixes (2026-12-11, after Maru saw see-through lines across the Wolfein's sword and the chopper's helmet
  clipped):** the lines were where the grey blade crossed grey rocks and walls far behind: those pixels hardly changed
  between the photos, so they were cut as background. Maru's diagnosis was that the green area didn't reach far enough.
  `CutGround` now lays its floor out to 35 cells behind and 25 to each side (`CutFarBack`, `CutFarSide`), clearing rocks
  and plants there, and `CutClearBuildings` takes away the quick-test base's buildings and roofs within 45 cells. Below the
  horizon the figures then have plain carpet behind them; only sky is above it. The chop's problem was the tree itself: its
  canopy stood in front of the helmet, and side on or with a narrow cypress it was worse. `CutScene.hide` now despawns
  such things for the two photos of each moment and spawns them back before the next tick: the job goes on, and the
  cut-out is whole (he swings at air). Chop and wolfein were filmed again on both bodies and are clean. The game had to be
  launched straight (`2_screenshots/tools/autotest_direct.sh`) while Steam was stuck on a launch dialog. Takes filmed
  before this have the old background: re-film any that show the same fault.
- **Shorter loops and a title behind (2026-12-11, Maru: bigger characters, M3AT bigger, behind them, bottom right; a
  shorter loop for a better GIF):** `thumb_layouts.py` takes `"title_at": "br"` (the bottom right corner) and
  `"title_behind": true` (drawn on the background, under the pawns), as does `thumb_animate.py`; `thumb_library_layout.py`
  takes `"max_seconds"` (the shared loop's longest length; it may now go down to 1 s) and tries the Steam GIF from 960 wide
  and 128 colours down. `cutout_library.py --loop FIRST FRAMES` forces a span: the Wolfein's strike comes every 53 frames,
  so one strike starting in the rest before it loops in 51 frames (seam 0.72, chibi) / 49 (1.24, stylized) where the loop
  finder had picked 2.9 s. To find such a span: print each frame's change from the last to see where the strikes fall,
  then measure seams only for spans starting in the rest before one. Result `layouts/g_carry_chop_wolfein_*`: loops of
  1.6-1.7 s, Steam GIFs 720 wide with 96 colours (had been 560-640 wide with 48-64).
- **Pops and crossfades (2026-12-11/12):** Maru saw jerky jumps in the new pistol takes. They were in the game's own photos:
  for several shooters the upper body snaps to another pose for 1-3 frames just before each shot (every 15 frames) and
  back. **Probably a real draw glitch in play** (a tick or two before an autopistol shot), not looked into yet; the Genie
  and Yttakin barely show it. `cutout_library.py` now replaces such runs (1-3 frames that leave a pose and come straight
  back to it) with the frame before (`--keep-pops` leaves them); a recoil doesn't return that fast and is kept. Waves:
  one gesture of about 2.5 s from rest to rest whose ends never quite match (the mouth mid-word), so `--blend N` cuts N
  frames past the loop's end and crossfades them (premultiplied) into its first N; the waves use `--span 85 --min 2.8
  --max 3.6 --blend 6` (`spans.txt`). New takes: `wave_<hair>` (the same woman bare-headed, `CutSceneWave(hair)`, seed
  1919; her face layers still vary between takes), `wolfchop_<hair>`, `pistol_<who>` (vanilla people), all chibi, all from
  the carrier's angle but the waves. A take run without M3AT Apparel (the autotest's `w.xml` list lacks it) gets
  trousers for the wave's skirt.
- **In-game outlines in cut-outs (2026-12-13, Maru):** IsoRim's photo (`Api.CaptureView`) makes no scene grabs, so our
  screen-space outline is drawn there as the plain silhouette (lighter, no lines inside the figure or at clothing edges):
  every cut-out before this had it. `M3AT_CUT_VIEW=main` takes the pairs from the main view instead
  (`Api.RequestSceneImage`, `CutScenePicture`): the main camera put on the cut pose (the autotest's `Pose`, with the cut's
  40-degree field of view, `cutViewFov`), and the subject left out of its picture by our drawer
  (`WalkFigures.HiddenTestPawn`, test-only: `DrawFigure` returns true without drawing, so IsoRim draws nothing of it,
  shadow included; nothing was left behind in five takes). Each picture is halved (2x2 averaged) in the game; the window
  here was 2426x2125, so frames are 1213x1062. Cut into `<library>/<take>/mainview/`. `M3AT_BODYSTYLE=chibi` (new) forces
  the chibi's own body for a run whatever the player chose (Maru's settings were on Humanoid from 2026-12-13).
- **Hiding the subject broke its eases (2026-12-13):** the first main-view pistol take fired from the chest, never at eye
  level. Our drawer counts a pawn as drawn on only if it was drawn within 2 frames (`recent`, and about ten such checks:
  aim, duck, cover, step, getting up, pools, tail...); the main-view pair hides the subject for about 7 frames a moment,
  so every moment its eases started afresh and the aim snapped to the moment's target, lower between shots. They all read
  `WalkFigures.SeenGap` now (2 in play; the cut-outs set 15 while taking main-view pictures, `CutEnd` puts it back). The
  five main-view takes were filmed again after the fix; the first versions are in `<library>/_old/`.
- **Muzzle flash (2026-12-13):** in the main view M3AT's muzzle flash is drawn with the pawn, so it is in the cut-out; a
  faint warm glow (about +14 a channel at its middle) one frame a shot, apart from the gun. Unmixed from the carpet as a
  solid it came out a greenish blob. `cutout_library.py --specks R` drops what lies apart from the figure;
  `--glow G` keeps it instead as see-through light (colour the light added, opacity that times G). Cut as
  `pistol_sanguophage/mainview_flash` (G 1, as in the game) and `mainview_flash4` (G 4); the plain `mainview` has
  `--specks 2`. A few greenish pixels remain at the muzzle tip, where the flash's middle overlaps the gun.
- **Thumbnail picks so far (2026-12-13, Maru):** chibi only; the main-view takes (in-game outlines) of carry, mine,
  `pistol_sanguophage` and `wave_twina`; no logo; the Sanguophage as `mainview_flash` (the game's muzzle flash) in the
  final animated one. Comparisons in `library/layouts/`: `compare_nologo.html` (sized by position against one scale) and
  `compare_orders.html` (eight orders `o_<order>`, M miner, W waver, C carrier, S Sanguophage, all at scale 1.08, facing
  the middle: the left two face right, the right two left, flipped as needed; the carrier moved in on an end slot so his
  leg stays in frame). Specs in `layouts_specs/` (`o_*.json`, `orders.txt`).

## Workshop gallery screenshots from the main view (2026-12-14 night, 2_screenshots)

The 2026-12-10 gallery photos were IsoRim photos (`Api.CaptureView`), which draw our screen-space outline as a plain
silhouette. Since 2026-12-14 `showcase` and `showbase` take every photo from the **main view** by default
(`AutoTestShowcase.cs`, `ShowMainPhoto`): the photo's pose is handed to the main camera (`showMainPose`, which
`AutoTest.Pose` returns while it is set; orthographic iso poses too), four frames to settle, then
`Api.RequestSceneImage` with no interface, at the window's size (3795x2125 here, about 16:9; not halved).
`M3AT_SHOW_VIEW=photo` takes them the old way. Outlines checked by full-size crops: lines round the figure, inside it
and at sleeves, hems and collars, as in play. Output, tools and the picking page:
`previews/night_2026-12-14/2_screenshots/` (`index.html`: each current gallery picture beside its candidates, Chibi and
Humanoid side by side; `runs/queue.sh` the runs; `tools/collect.py`, `sheet.py`, `make_index.py`, `picks.txt`).

What changed in the scenes, and what was learnt:
- **Staged scenes on a loaded save** (`showcase[_<scene>] --load <save>`): Comaro Tribe's temperate forest instead of the
  quick test's desert. On a save the colony is tidied (`ShowTidyColony`), trees and bushes within 14 cells taken away
  (`ShowClearTrees`; grass and the colony's buildings kept), its colonists sent 50 cells off after each scene's set-up
  (`ShowSendAway`: `HoldOthersAway`'s place, 18 cells off, stood as a crowd in the wide views) and old blood mopped
  within 16. The patch there was (125, 255), an open meadow between the hall and the bedroom block: forest behind,
  no buildings; the colony's own life (`showbase`) gives the pictures with buildings. Off a save, the quick test base's
  grey walls are cleared within 45 cells (`CutClearBuildings`).
- **Grass** sown after each scene is set up (`ShowSowGrass`, 18 cells; thinner and short within 5-7 cells, tall grass
  only further out): the current gallery stands in grass; bare ground looked unlike play. `M3AT_SHOW_GRASS=0` leaves it bare.
- **Camera yaw**: yaw 0 looks north, so a pawn facing south is seen from yaw about 0, and one facing north from about
  180 (the first baby, beard and hat takes were all backs).
- **Sun glare**: IsoRim's painted sun draws concentric rings at the top of views facing it; at 10:30 they were in most
  north-facing views. `M3AT_SHOW_SCENE_HOURS` (e.g. `14.5,18.8`) replaces every scene's hours: 14:30 has fewer rings
  on the save (still some); 18:48 golden hour has few. On the quick test map 14:30 still had strong rings.
- **A second close view** of each scene's hero (`_hero2`: 32 degrees round, 16 down, 3.1 cells), as the gallery's
  freecam shots are taken a little from above.
- **New scenes**: `baby` (a mother holding her baby, `TryStartCarry` under a Wait job), `hurt` (cuts, cracked jaw,
  bruised leg; limping), `beards` (three bearded men round a campfire), `hats` (headgear built from sprites, one per mod;
  needs a hat mod: `oskarpotocki.vanillafactionsexpanded.core vanillaexpanded.viehar` gave the bishop hat, brimless
  cap, commissar cap and deer skull; the fez, fifth, showed nothing on its wearer), `fish` (Odyssey: a pond laid north of the patch with a fishing zone).
  Traps: `WalkFigures.BuildsHat` is false until the models are loaded (first figure drawn), so the hats scene calls
  `Ready` first; Odyssey's `Fish` job ends at once unless the fishing cell touches the stand cell (`WaitWith`'s touch
  check; a row of shallows between made it end every tick), and Dubs Bad Hygiene's `washAtCell` took the fishers into
  the pond until their needs were kept full. `M3AT_SHOW_FISHLOG=1` turns on the game's job log for the first fisher.
- Pairs: the Chibi and Humanoid photos of a name come from separate runs on the same seed and are mostly the same
  moment; where a subject moved or went down in one run (the firefight's hero in the Humanoid run) there is no pair.
- **Split screens (2026-12-14, Maru):** each pick as one Steam-ready picture, the Chibi's half-width crop beside the
  Humanoid's (`tools/split.py`: 2560x1434 JPEGs in `split/`, unlabelled copies in `split/nolabel/`, page `split.html`).
  The crop is found from the outline's near-black pixels of both photos per column, weighted to the middle, the
  same window for both; `split_overrides.txt` sets a crop by hand (8 were: duel close-ups where the opponent's back
  filled the half, hats and beards cut at an edge). Picks with no Humanoid photo of the moment are left out (71 of 74).
- **Knockback and limbs (2026-12-14, Maru: the gallery's warhammer picture shows the ragdoll fling, the sword one the
  archotech/bionic limbs):** `showcase_knockback` (a run of its own, `ShowKnockback`): a knight with a legendary
  plasteel warhammer and melee 20 strikes down hurt, unarmed raiders (pain raised to about 0.55 with bruises, so one
  blow downs or kills) one after another (8 rounds, `M3AT_SHOW_KNOCKS`); the game runs at normal speed in slices with
  a photo at each (`Unpaused`, as the ragdoll steps on frame time), 3 to 50 ticks after the blow; every round threw the
  body 2-3 cells. Cameras from the north (yaw 150-210): from the south the afternoon sun's glare rings were in view.
  Items are cleared before each round, though a victim's dropped gear still shows. `showcase_limbs`: one woman in only a
  shirt, archotech left arm and right leg, bionic right arm and left leg, an eye of each (Maru's own picture), drafted
  with a monosword, facing north; `showGrassClear` keeps grass (the land's own too) off the middle so the legs show.
- **"Hermine" (2026-12-14):** the gallery's sword picture is a quick-test colonist named Hermine, in no save (the
  Hermine in the older Comaro Tribe saves is a grey-haired tribal, another person). `showcase_limbs` copies her from
  the picture (dark brown bob, pale skin, navy shirt only, the same alternating parts) and, run off the save, stands
  on the quick-test desert as she did. A drafted pawn's draw from the holster moves only unpaused, so the scene runs
  2.5 s unpaused before its photos (`ShowScene.realRun`); without it the Humanoid kept the sword on her back.
  Her face (Maru: from Facial Animation - Retexture, Workshop 3271240549, which shares FA's packageId): LidSleepy (the
  flat, heavy half-closed lid), BrowShort, MouthImpish (the small wavy mouth), set on FA's controllers by
  `FaceTypeDefName` (`ShowFaceParts`; the controllers throw until the face has been drawn, so it is tried each tick);
  hair Cleopatra for her length; body forced Female (Maru thought the earlier take looked male or hulk).
  Second pass (Maru: her lids rise up and out; closer hair): LidSharpest (the long upward wing); hair from the test
  list's hair mods, Gloomy Hair mk2's `longB` in mid brown (#5a3822), the closest tried (AFU F012/F035 and Gloomy longF
  built with fringes over the eyes); takes `show_limbs_desert_b`..`_d` (`_d` the one picked). Overrides:
  `M3AT_SHOW_LIMBS_HAIR`, `M3AT_SHOW_LIMBS_LID`. Run with `M3AT_SKIP_MODS=roland.afuhair.m3at` so the hair is built.
