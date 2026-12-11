# Handoff: the stylized body with its props, in Blender (written 2026-12-10 morning)

**Status 2026-12-10 afternoon:** step 1 done for the piano, chair and table, rifle and carried pawn (no bench picture):
`prop_lineup.py` and `camera_fit.py` built, results and how close each got in `dev_notes/body_v2.md` ("The style's clips
with their props, lined up with the game"). Piano and table match within 0.06 cells; weapons and the carrier's hands
need the game's grip code, which Blender doesn't have; fireman's carried pawn is off. Waiting on Maru before rendering
the rest (step 2-3): `videos/work_piano` and `videos/eat_sit` in `previews/style_props_2026-12-10/` show the video form.

## Goal

Check the stylized body's animations **with the things it touches**: workbenches, desks, instruments, stoves, chairs and
beds, carried pawns and animals, and weapons. Do it in **Blender renders** if that can be made faithful to the game,
because autotests are slow: 10-50 minutes a run, one game at a time on a lock shared by several sessions, and stuck
whenever Steam stalls. First find out whether Blender can place the props as the game does. If it can, render every
prop clip with chibi | style without IK | style with IK.

## Where things are (read first)

- `dev_notes/body_v2.md`, under "A stylized body key": the bullets "Arm IK for a style", "In the game", and the night of
  2026-12-09 "Animation QA on the style" (what was graded and fixed, what is open).
- The night's grades: `previews/night_2026-12-09/2_style_anim_qa/grades.html` (`grades.tsv`). The rows marked `small`,
  `not filmed`, and the object clips are what this work should settle.
- `anim_scripts/stylized/`: `clip_renders.py` (poses anim.txt on the chibi rig and the posable stylized copy
  `metarig_stylized` in `Models/unused/v2body_stylized_2026-12-08.blend`; the style's hip move scaled by its hip height),
  `arm_ik.py` (the Blender twin of `Source/StyleArms.cs`, keep them in step), `ik_videos.py` (chibi | no IK | IK videos),
  `render_worst.py` (stills of chosen `clip:frame`s), `measure.py` (all clips, faults and hands in the body).
  Run them with `STYLE_IK=1 STYLE_IK_HEAD=1 STYLE_IK_CONTACT=1`.

## The props exist as models

IsoRim's own OBJ models are in its Workshop folder (read-only):
`~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models/` (2465 files). Among them: `bench_*.obj`
(research, hitech_research, stove, fueled_stove, smithy, tailor, machining, butcher, drug, ...), `piano.obj`,
`harpsichord.obj`, `harp.obj`, a drum (name not checked), `dining_chair.obj`, `armchair.obj`, `bed.obj`, `bed_double.obj`,
`bedroll*.obj`, `crib.obj`, `campfire.obj`, `chess_table.obj`, `end_table.obj`, and weapons (`assault_rifle.obj`,
`bolt_rifle.obj`, `charge_rifle.obj`, ...). Docs/Api.md: OBJ, one unit = one cell, +y up, IsoRim flips the file's z.
Our own convention (CLAUDE.md): figure faces -Z, Blender (x, y, z) is written as (-x, z, y). In the stylized scripts one
cell is `29.63 / 1.25` Blender units (`CELL_UNITS`).

## What has to match the game (the hard part)

1. **Where the pawn stands against the prop.** `Source/WalkFigures.cs`: `BenchCloser` 0.3 cells, `InstrumentCloser`
   (piano 0.35, piano_sit 0.3, harp 0.62, harp_sit 0.33, drum 0.45, drum_sit 0.33), `FireCloser`, `FeedCloser`, applied
   along the work facing (around line 10370). Then the interaction cell's middle, the building's own position, rotation
   and draw height as IsoRim draws it (read IsoRim's source in the same Workshop folder for its building placement).
2. **The style's drawn size.** In the game a styled pawn is grown by its kept height (`KeptHeightScale(shrink, style)`,
   about x1.105 at the stylized head) so it stands as tall as the chibi. Blender's posable copy isn't grown. Grow it, or
   the props will look the wrong size against it. `StyleArms.StyleDrawnScale` shows how the game converts.
3. **Seats:** the hip move is scaled by `legScale` (the style's hip height over the chibi's; `SkinnedFigure.Chain`).
   clip_renders.py already does this. The chair's seat height comes from IsoRim.
4. **Carried pawns and animals:** `WalkFigures.DrawLoad` (line ~8050) and `DrawHeld`, the carry clips
   (carry_bridal, fireman, cradle, cuddle, play, tail; carried_* for the one carried), and `SkinnedFigure`'s
   `PetAlong`/`PetLift`/`PetBack` (the cuddled pet), plus the `cuddle_pet` line in anim.txt.
5. **Weapons:** the game places the weapon and the hands by grips after StyleArms (`HandContact.cs`, `WeaponAnchors.cs`,
   `GripFinder`/`ModelGripFinder`). `anim_scripts/preview.py` already draws IsoRim's weapon models in the chibi's hands
   with the same hand-contact code (kept in step with the C#). See whether it can take the stylized rig, rather than
   rebuilding grips in the stylized scripts.

## Suggested order

1. One prop per kind, made to match a game picture already taken, before trusting the rest:
   - piano: `previews/night_2026-12-09/2_style_anim_qa/fixes/music_stills_objects/` (with the object targets) and
     `music_stills_before/` (without);
   - rifle and pistol: `fixes/drawholster/.../drawholster.mp4`;
   - the eat scenario's chair and table: the other night session's `previews/night_2026-12-09/1_style_integration/`.

   If Blender can't be made to match within a few percent of a cell, say so and fall back to short autotests (8 clips or
   one scenario a run, under 30 minutes; see the memory on the autotest lock).
2. A Blender script, e.g. `anim_scripts/stylized/prop_renders.py`, that imports the prop for a clip (a table: clip ->
   prop obj, offset/closer, facing, seat) and renders chibi | style | style+IK, front and side, as videos like
   ik_videos.py's.
3. Then: benches and desks (`work_bench`, `work_research`, `work_hammer_bench`; they are object clips now, untested against
   a real bench), instruments, stove and campfire stirring, eating at a table, beds (sleep, lovin, spoon with two
   figures), carried pawns, weapons drafted and striking.

## Open points carried over

- The idle IK lifts every standing styled pawn's hanging hands 0.035 cells (Maru to decide).
- hurt_neck_R and rub are authored on the chibi in ways that look off on the style (walk.py, not changed).
- Steam was shut down overnight on 2026-12-10 (it stalled with the screen asleep); Maru restarts it.
