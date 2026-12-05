# Rimbody to-do

[Rimbody](https://steamcommunity.com/sharedfiles/filedetails/?id=3354086860) (Maux, `Maux36.Rimbody`) adds exercise. Someone else is making the 3D models of its equipment, so our side is the clips and fitting them to those models. The installed copy (1.2.13) lists 1.5 and 1.6 only: check it runs on 1.7 before starting. Moved here from `ANIMATION_TODO.md`.

Each workout is listed in a `ModExtensionRimbodyTarget` on its building or item (`workouts`, `name`). That entry says which way the pawn faces (`pawnDirection`, e.g. `FaceOpposite`, `LyingFrontSame`), how Rimbody bobs the 2D pawn (`pawnAnimOffset`, `pawnAnimPeak`), and where the moving part (the bar) sits (`movingpartAnimOffset`, `movingpartAnimPeak`). Key our clips by that `name`, not by job: the job classes (`Rimbody_DoStrengthBuilding`, `_DoBalanceBuilding`, `_DoCardioBuilding`, `_DoStrengthLifting`, `_DoBalanceLifting`) are shared by many workouts.

Each motion is marked **body** (whole figure) or **upper** (arms, spine and head over the idle), as in `ANIMATION_TODO.md`.

## To agree with the modeller first
- [ ] Hand and foot places on each model (bar, handles, pedals, pull-up bar), as named empties or a short list of points, so the hands can be IK'd to them as the instruments are (`walk.MUSIC`)
- [ ] Heights: bench top, bike seat, treadmill belt, bar at rest and at the top of a lift
- [ ] Who draws the moving part (the barbell bar, the dumbbells): their model on Rimbody's offsets, or ours in the hands like the tools (`DrawTool`). Either way the bar and the hands must keep the same stroke timing (Rimbody's tick, the deadlift's `DeadliftTickhandler`)
- [ ] Whether IsoRim draws the equipment from their files, or they need an Api hook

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
