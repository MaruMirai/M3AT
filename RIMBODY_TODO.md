# Rimbody to-do

[Rimbody](https://steamcommunity.com/sharedfiles/filedetails/?id=3354086860) (Maux, `Maux36.Rimbody`) adds exercise. Someone else is making the 3D models of its equipment, so our side is the clips and fitting them to those models. The installed copy (1.2.13) lists 1.5 and 1.6 only: check it runs on 1.7 before starting. Moved here from `ANIMATION_TODO.md`.

Each workout is listed in a `ModExtensionRimbodyTarget` on its building or item (`workouts`, `name`). That entry says which way the pawn faces (`pawnDirection`, e.g. `FaceOpposite`, `LyingFrontSame`), how Rimbody bobs the 2D pawn (`pawnAnimOffset`, `pawnAnimPeak`), and where the moving part (the bar) sits (`movingpartAnimOffset`, `movingpartAnimPeak`). Key our clips by that `name`, not by job: the job classes (`Rimbody_DoStrengthBuilding`, `_DoBalanceBuilding`, `_DoCardioBuilding`, `_DoStrengthLifting`, `_DoBalanceLifting`) are shared by many workouts.

Each motion is marked **body** (whole figure) or **upper** (arms, spine and head over the idle), as in `ANIMATION_TODO.md`.

## The meshes pack is out (looked into 2026-12-06)
"Iso Rim - Rimbody Meshes" (GVLT, `GVLT.IsoRim.rimbody`, Workshop 3852012310, installed). Rimbody itself is now 1.3.0 and lists 1.7. The pack is plain `IsoRim.ModelDef`s (one OBJ per thing, one group each, `stuff`/`stuff_dark` materials) plus a small DLL (`Source/Compatibility.cs`) that hides Rimbody's moving-part sprites on every modelled workout building and, on the weight bench only, draws `Rimbody_Barbell.obj` at a fixed height (1.10 at rest, up to 1.40 at the top, the phase read back from Rimbody's `calculatedOffset`). Nothing in it knows about hands. No hand or foot points, no named empties: we measure them from the meshes ourselves.

How each kind of thing works, and what we have to do:
- **Hand-held items** (`Thing_WorkoutAnimated`: dumbbells, halteres, kettlebell, exercise ball). The pawn really carries them (`carryTracker`); during the workout Rimbody's `ModifyCarriedThingDrawPos` adds its 2D `itemOffset`. Our `DrawLoad` passes them to `Api.DrawCarried`, which takes that offset as a move on the map: the screen-up "lift" becomes a slide north, at a fixed hand height, the carry pose's. The second dumbbell (Rimbody's `ghostOffset`, drawn by the item's own `DrawAt`) is never drawn, and the dumbbells and halteres models are a **pair lying together** (dumbbells: 6 boxes, 3 a dumbbell; halteres: 2 parts), so one lump is drawn where one weight should be. Plan: in a Rimbody lifting job, draw them ourselves: split the pair into single weights by connected parts at load, one in each palm (grip on the handle, as tools are held), the clip's phase from the job (`tickProgress` and the cycle, or back from `itemOffset` against the workout's offset and peak, as the pack does). Kettlebell (0.33 wide, 0.42 tall) is one part, both hands on its handle. Exercise ball (0.65 across) is put down under the figure, not held.
- **Barbell and primitive barbell** (buildings, `RealtimeOnly`): bar and plates are one static model (bar centre 0.30 up, plates 0.64 across, the bar between the inner plates from x -0.79 to 0.79, 3 cells long). The pack hides Rimbody's moving bar and draws no moving one, so **during a deadlift or squat the bar stays on the floor**. We need: hide the building's model while `beingUsed` by a figure we draw (prefix on `Graphic.Draw` for that building's own graphic, after the pack's), and draw the same OBJ (`Api.LoadModel` on the pack's file, or a copy) in the hands, moved by the clip. Watch out: `DeadliftTickhandler` sets the pawn's posture to lying for east/west benches (a 2D lean trick): our figure must not lie down for it.
- **Weight bench**: the pack draws the bar itself at its fixed heights. Pad top 0.67, rack hooks at 0.87 to 1.32. Our lying figure's hands reach about 1.1 (the bar's rest height, good), but 1.40 at the top is past a chibi's reach. Better to take the bar over (skip the pack's draw while we draw the lifter, `WorkoutPartGraphicPatch.ReplaceMovingPart`, and draw it at our hands).
- **Fixed machines**: drawn by IsoRim from the models, nothing moves; only our figure's fit matters. Exercise bike seat about 0.80, pedals about 0.30 to 0.47 round the crank, bars 0.86 to 1.08 (our hips are about 0.52 up, so the legs reach the pedals). Treadmill belt top 0.11, rails 0.77 to 1.12. Flat bench top 0.77 (a seated chibi's feet hang about 0.25 off the floor: sit on the edge, or legs dangling). Pull-up bars 1.48 to 1.63 (a chibi with arms up reaches about there; the hanging body is lifted under them). Spinning dummy 1.63 tall. Exercise mat 0.05.

## To agree with the modeller first (mostly answered above)
- [ ] Hand and foot places on each model (bar, handles, pedals, pull-up bar), as named empties or a short list of points, so the hands can be IK'd to them as the instruments are (`walk.MUSIC`)
- [ ] Heights: bench top, bike seat, treadmill belt, bar at rest and at the top of a lift
- [ ] Who draws the moving part (the barbell bar, the dumbbells): their model on Rimbody's offsets, or ours in the hands like the tools (`DrawTool`). Either way the bar and the hands must keep the same stroke timing (Rimbody's tick, the deadlift's `DeadliftTickhandler`)
- [ ] Whether IsoRim draws the equipment from their files, or they need an Api hook

## Takes recorded 2026-12-06 (`animDLs/mocap/2026-12-06/`), imported, not yet in walk.py or the game
Elbow trackers, wands in the hands. Imported with `import_take.py` on `Models/v2body.blend` to `anim_scripts/<name>_clip.json`; contact sheets in `previews/gym_mocap/<name>/sheet.png`. Not judged by Maru yet.
- `gym_deadlift`: `bbdl_01.csv 43.5 53.5 --loop 6 10` (45.13..53.47 s, one rep, ends 0.08 m apart). Other reps in the take closed worse (0.11 to 0.21 m). At the bottom the chibi's hands are at its knees, about where the bar sits on its plates (0.30).
- `gym_squat`: `bbsq_02.csv 25 41.5 --loop 3.5 6` (35.90..39.47 s, bar on the shoulders). The same take's 5..21 s picks the bar up from the floor and lifts it over the head onto the back (unused). `bbsq_01` squats with the hands hanging low (unused).
- `gym_kettle`: `kettle_02.csv 9.5 18.5 --loop 1.5 2.6` (14.87..16.87 s, swing to shoulder height).
- `gym_chunk_squat`: `chunk_sq_01.csv 10 25 --loop 3 6` (17.73..22.63 s, hugged at the belly; starts mid-descent). `chunksquat_01` is a second take of the same.
- `gym_chunk_press`: `chunkoverhead_02.csv 9.0 16.4 --once` (chest to overhead; arms overhead is the recorder's stop gesture, so each take ends at the top of one press: the loop is the press up, then the same played backwards for the lowering (Maru), in walk.py). **At the top the arms go up through the chibi's big head**: the hands need moving forward and out there.
- `gym_chunk_lift`: `chunkoverhead_02.csv 4.3 9.3 --once` (floor to chest, for `Rimbody_DoChunkLifting`).
- Not recorded yet: recovering (hands on knees, panting).

## Worth mocapping (Maru)
Whole-body lifts and acting, where the weight shift, the hip and knee timing and the strain are what sell it, and a procedural loop would look stiff. A mocap take is retimed afterwards to Rimbody's stroke, so the takes needn't match its tempo. For the lifts, wear the knee trackers rather than the elbow ones (`record_mocap.sh` takes either), as the legs carry the motion.

- [ ] **Barbell** (`deadlift_name`, `squats_name`): deadlift, and back squat with the bar on the shoulders — body. A broomstick with the wands taped to it as on the makeshift pick, imported with `--tool`, gives the hands and the bar's line
- [ ] **Kettlebell** (`kettlebellswing_name`): the hip snap and the swing's momentum — body. Both hands on one handle: a bag or a bottle with the wands held either side
- [ ] **Stone chunk** (**Rimbody_DoChunkLifting**, **Rimbody_DoChunkOverheadPress**, **Rimbody_DoChunkSquats**): a heavy thing hugged in both hands, lifted, pressed overhead, squatted with — body. Something boxy and genuinely heavy reads best; drawn in the game as a carried item (`DrawLoad`). The chunk squat can come from the same session as the barbell squat
- [ ] **Recovering** (**Rimbody_RecoverWander**, **Rimbody_RecoverWait**): tired, hands on the knees or hips, panting, a slow wander — body. Acting, like `talk_01`: the breathing heave and the weary shifts are what procedural poses miss (the stand-in until then is `work_vomit`'s Catching_Breath pose without the heave)

Optional, only if the session is set up anyway (procedural would do, see below):
- Dumbbell curls and presses, with a wand in each hand, for the small lean and sway that comes with them

## Ones I can do as well procedurally (Claude)
Mostly motions fixed by the machine (the hands and feet IK'd to the modeller's points, so a take would be bent to fit anyway), lying or face-down poses the trackers lose (the hips tracker on the back of the belt, the chest tracker against the floor, as in the low work takes), or clips we already have.

- [ ] **Treadmill** (`treadmill_name`): the run in place, the figure not moved, the stride matched to the belt — body
- [ ] **Rimbody_Jogging**: the run at a jogging pace, likely just a run level — body
- [ ] **Exercise bike** (`cycling_name`): seated pedalling, the feet IK'd round the pedal circle, hands on the bars — body
- [ ] **Weight bench** (`benchpress_name`): lying on the back, the hands IK'd to the bar on its stroke — body
- [ ] **Pull-up bars** (`pullups_name`, `dips_name`): hanging pull-up and dips, the hands fixed on the bar and the body raised under them, a little leg swing — body
- [ ] **Rimbody_DoStrengthPushUps**, **Rimbody_DoBodyWeightPlank**: a stiff plank pivoting on the toes, and held with a little shake — body, on the ground (and on the exercise mat when there is one)
- [ ] **Dumbbells and halteres** (`bicepcurl_name` one arm at a time, `overheadshoulderpress_name` both) — upper over the idle
- [ ] **Exercise ball** (`sbll_name`): lying on or balanced on the ball, a slow procedural wobble — body
- [ ] **Spinning dummy** (`reactivetraining_name`): our melee blows aimed at the dummy's arms, plus a simple block — body. If the blocks look poor, a short take of blocks would be the one thing worth adding
- [ ] Workouts its `Mods/` folders add for other mods (Get Rimped, Dubs Bad Hygiene, Combat Training...), once the base set is in; sort each the same way then

## Beyond animation (Claude)
- [ ] Body shape from Rimbody's fat and muscle values: it switches the body type at thresholds, but our shape keys can blend (Thin to Fat, to Hulk) so a pawn slims or bulks gradually
- [ ] A row in `Docs/Compatibility.csv` once anything works
