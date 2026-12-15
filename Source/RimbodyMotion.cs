using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using HarmonyLib;
using IsoRim;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // Rimbody's workouts (Maux36.Rimbody, Workshop 3354086860) played on the chibi (2026-12-09): the gym clips made in
    // Blender (anim_scripts/mocap/gym_procedural.py and the pose dumps, gym_export.py; anim.txt's gym_* lines) at the
    // machine, with their props, from the moment Rimbody starts counting the workout (its driver's tickProgress, which
    // also times them). Which clips a workout plays (GymWorkouts) goes by the workout's name (its building's or item's
    // ModExtensionRimbodyTarget entry) or, for those without a building, the job. A machine's figure is set where the
    // clip has the machine (its gym_fixed line) against where IsoRim draws the building (its centre, turned by its
    // rotation; the pack's models face north and fit their footprint); anything else at the pawn, facing its way.
    // A lead-in (the bench's lying down, the jump to the pull-up rail, getting into the plank) plays first, then the
    // loop; a way out (the drop off the rail, getting up from the plank) plays when the workout ends, quickened to about
    // a second (the pawn is on to its next job), unless the same workout is taken again at once, which carries on the
    // loop with no lead-in (GymRepeatWait). The props: the bench's bar
    // (in place of the meshes pack's, WorkoutPartGraphicPatch), a dumbbell in each hand (one cut from the pack's pair at load, GymDumbbell), the carried kettlebell, chunk or ball
    // where the clip has it (Api.DrawItem), and the barbell of the deadlift and the back squat: Rimbody's barbell is a
    // building lying on the floor, lifted as it is worked with, so IsoRim's own model of it is left out meanwhile (a model
    // state, GymBarState, with an empty model: GymBarbellPatch). A body style with a version of a clip fitted to it
    // (<clip>@<style>, anim_styles.txt) plays that. Not yet: putting the barbell back down, dips, the dummy's turn.
    public static partial class WalkFigures
    {
        private enum GymAnchor { Machine, Pawn, Prop }

        private sealed class GymWorkout
        {
            public string lead, loop, wayOut;
            public string leadMirror;   // the lead-in mirrored (getting on from the machine's other side), or null
            public bool outByLead;      // no way out of its own: the lead-in it got on by (or its mirror) played backwards
            public float backTo;        // seconds into that lead-in where playing it backwards stops (0: its start)
            public bool quickByLead;    // a cancelled workout (drafted, too tired) gets up by its lead-in backwards instead,
            public float quickFrom;     // from this many seconds into it (0: its end), quickly: more directly than its way out
            public GymAnchor anchor;
            public string anchorSlot;   // GymAnchor.Prop: the prop whose first frame is the machine's place
            public string anchorClip => anchorSlot == "bar" && lead != null ? lead : loop;   // the clip that starts with it there (the squat's bar is on the back by its loop)
            public GymWorkout(string loop, GymAnchor anchor, string lead = null, string wayOut = null, string anchorSlot = null, string leadMirror = null, bool outByLead = false, float backTo = 0f,
                              bool quickByLead = false, float quickFrom = 0f)
            {
                this.quickByLead = quickByLead;
                this.quickFrom = quickFrom;
                this.outByLead = outByLead;
                this.backTo = backTo;
                this.loop = loop;
                this.anchor = anchor;
                this.lead = lead;
                this.wayOut = wayOut;
                this.anchorSlot = anchorSlot;
                this.leadMirror = leadMirror;
            }
        }

        // By workout name (a building's or item's), then by job def for the workouts without one.
        private static readonly Dictionary<string, GymWorkout> GymWorkouts = new Dictionary<string, GymWorkout>
        {
            { "treadmill_name", new GymWorkout("gym_treadmill", GymAnchor.Machine) },
            { "cycling_name", new GymWorkout("gym_bike", GymAnchor.Machine, "gym_bike_in", leadMirror: "gym_bike_in_m", outByLead: true) },
            { "benchpress_name", new GymWorkout("gym_bench", GymAnchor.Machine, "gym_bench_in", leadMirror: "gym_bench_in_m", outByLead: true, backTo: 1.0f,
                quickByLead: true, quickFrom: 1.7f) },
            { "pullups_name", new GymWorkout("gym_pullup", GymAnchor.Machine, "gym_pullup_in", "gym_pullup_out") },
            { "reactivetraining_name", new GymWorkout("gym_dummy", GymAnchor.Prop, anchorSlot: "dummy") },
            { "bicepcurl_name", new GymWorkout("gym_curl", GymAnchor.Pawn) },
            { "overheadshoulderpress_name", new GymWorkout("gym_press", GymAnchor.Pawn) },
            { "kettlebellswing_name", new GymWorkout("gym_kettle", GymAnchor.Pawn) },
            { "sbll_name", new GymWorkout("gym_ball", GymAnchor.Pawn) },
            { "deadlift_name", new GymWorkout("gym_deadlift", GymAnchor.Prop, anchorSlot: "bar") },
            { "squats_name", new GymWorkout("gym_squat", GymAnchor.Prop, "gym_squat_in", anchorSlot: "bar") },
            { "Rimbody_DoStrengthPushUps", new GymWorkout("gym_pushup", GymAnchor.Pawn, "gym_pushup_in", outByLead: true, backTo: 0.9f) },
            { "Rimbody_DoBodyWeightPlank", new GymWorkout("gym_plank", GymAnchor.Pawn, "gym_plank_in", "gym_plank_out", quickByLead: true, quickFrom: 2.6f, backTo: 0.9f) },
            { "Rimbody_DoChunkLifting", new GymWorkout("gym_chunk_lift", GymAnchor.Pawn) },
            { "Rimbody_DoChunkOverheadPress", new GymWorkout("gym_chunk_press", GymAnchor.Pawn) },
            { "Rimbody_DoChunkSquats", new GymWorkout("gym_chunk_squat", GymAnchor.Pawn) },
        };

        // Carried things drawn as the meshes pack's model with the clip's whole placing (tilted with the swing, at the
        // carried size), not as the item lies on the ground (Api.DrawItem, upright and at its ground size: the
        // kettlebell stood head-high over the hands at the top of the swing). The chunk stays an item: the game picks
        // which boulder it is.
        private static readonly Dictionary<string, string> GymSlotModels = new Dictionary<string, string>
        {
            { "kettle", "pack:Rimbody_Kettlebell" }, { "ball", "pack:Rimbody_ExerciseBall" },
        };

        // The carried thing's size on the ground against how the clip drew it: the pose dumps drew the chunk at 0.92 and
        // the kettlebell at 0.8, IsoRim's carried size (0.8 of the ground's).
        private static readonly Dictionary<string, float> GymGroundSize = new Dictionary<string, float>
        {
            { "chunk", 0.92f / 0.8f }, { "kettle", 1f }, { "ball", 1f },
        };

        private const float GymOutReach = 1.2f;   // cells: a way out plays only while the pawn is this near where it worked out
        // A workout's job over (Maru, 2026-12-13): the loop held on for GymRepeatWait ticks in case the pawn takes the
        // same workout again at once (Rimbody's jobs are fixed lengths, 800 to 2500 ticks, and a pawn still after
        // recreation often does), which then carries on the loop with no lead-in; else its way out, sped up to
        // GymOutQuick seconds (the pawn's next job has begun: drafted, it would look as if the draft hadn't taken), but
        // for its first GymOutRealtime seconds (the pull-up's let go and fall, which can't be quickened: gravity).
        private const int GymRepeatWait = 12;
        private const float GymOutQuick = 1.0f;
        // A way out that is the lead-in played backwards (the bike, the bench; Maru, 2026-12-13: get off as it got on, sped
        // up) at this many times its own speed, but never quicker than GymOutQuick: the bench's lie-down, 1 s, was a blur.
        private const float GymBackSpeed = 3f;
        private static float GymOutRealtime(string clip) => clip == "gym_pullup_out" ? 0.6f : 0f;
        private const float TicksPerSecond = 60f;

        private static bool gymLooked;
        private static Type gymDriverType, gymTargetExt;
        private static FieldInfo gymTick, gymIndex, gymWorkouts, gymName;
        private static ModContentPack gymPack;

        // Where and what each pawn last worked out (for its way out), by thingIDNumber.
        private sealed class GymSeen
        {
            public GymWorkout workout;
            public Vector3 at;
            public float yaw;
            public int lastTick;     // the last tick it was seen working out (or in its way out)
            public int outStart = -1;
            public int jobId = -1;   // the job (Job.loadID) it was last seen working out in
            public int workedTick;   // the last tick it was seen counting that job
            public Thing machine;
            public float loopPhase = -1f;   // the loop's phase at workedTick (-1: not yet in the loop)
            public float phaseBase;  // the loop's phase as this job started counting (a repeat carries on the last one's)
            public bool repeat;      // this job is the same workout started again straight after: no lead-in
            public string leadPlayed; // the lead-in it got on by (the mirror or not), for a way out that plays it backwards
        }
        private static readonly Dictionary<int, GymSeen> gymSeen = new Dictionary<int, GymSeen>();

        // Which side each pawn gets onto its machine from (the lead-in or its mirror), chosen as it comes near, by
        // thingIDNumber: the job it was chosen for (Job.loadID) and whether it is the mirror.
        private static readonly Dictionary<int, KeyValuePair<int, bool>> gymSide = new Dictionary<int, KeyValuePair<int, bool>>();

        // Cells from the end of its path over which a pawn walking to a machine is drawn walking instead to where the
        // workout's first frame stands (beside the bench, under the rail), so the lead-in starts where it arrives rather
        // than jumping there from the middle of its cell; and the share of that (the last part) over which it turns to
        // the first frame's facing.
        private const float GymApproachCells = 1.6f;
        private const float GymTurnShare = 0.5f;
        private const float GymSideChoose = 3f;

        // After a way out (getting up from the plank ends half a cell forward of where the pawn stands): the figure kept
        // where the way out left it, facing as it did, while the pawn stands there, and eased back to the pawn's own place
        // and facing over the first GymLeaveCells of its walk away, rather than snapping there. By thingIDNumber.
        private sealed class GymLeft
        {
            public Vector3 cell;     // the pawn's place when the way out ended
            public Vector3 offset;   // the way out's last frame's hips from there (cells, flat)
            public float yaw;        // and its facing
        }
        private static readonly Dictionary<int, GymLeft> gymLeft = new Dictionary<int, GymLeft>();
        private const float GymLeaveCells = 1.2f;   // cells from the end of its path at which the side it gets on from is chosen
        internal static readonly Dictionary<int, int> gymBenchDrawn = new Dictionary<int, int>();   // bench id: the frame its user was drawn by us
#if AUTOTEST
        internal static readonly Dictionary<int, string> GymDrawn = new Dictionary<int, string>();   // pawn id: the gym clip it was last drawn in
        internal static readonly List<string> GymRepeats = new List<string>();   // each new job at the same workout: whether it carried on (AUTOTEST)
        internal static readonly Dictionary<int, string> GymSideNotes = new Dictionary<int, string>();   // pawn id: how its side was chosen
#endif

        private static bool GymReady()
        {
            if (!gymLooked)
            {
                gymLooked = true;
                gymDriverType = AccessTools.TypeByName("Maux36.Rimbody.JobDriver_RimbodyBaseDriver");
                gymTargetExt = AccessTools.TypeByName("Maux36.Rimbody.ModExtensionRimbodyTarget");
                Type workout = AccessTools.TypeByName("Maux36.Rimbody.WorkOut");
                if (gymDriverType != null && gymTargetExt != null && workout != null)
                {
                    gymTick = AccessTools.Field(gymDriverType, "tickProgress");
                    gymIndex = AccessTools.Field(gymDriverType, "workoutIndex");
                    gymWorkouts = AccessTools.Field(gymTargetExt, "workouts");
                    gymName = AccessTools.Field(workout, "name");
                }
                if (gymTick == null || gymIndex == null || gymWorkouts == null || gymName == null)
                {
                    gymDriverType = null;
                }
                foreach (ModContentPack mod in LoadedModManager.RunningModsListForReading)
                {
                    if (mod.PackageId == "gvlt.isorim.rimbody")
                    {
                        gymPack = mod;
                    }
                }
                if (gymDriverType != null)
                {
                    Log.Message(Tag + "Rimbody found: workouts drawn on the chibi" + (gymPack != null ? ", with the meshes pack's props" : ""));
                }
            }
            return gymDriverType != null;
        }

        // Patched in from WalkFigures' constructor: the meshes pack's bench bar left off while we draw the lifter and the
        // bar in its hands.
        private static void PatchRimbody(Harmony harmony)
        {
            try
            {
                if (ModsConfig.IsActive("Maux36.Rimbody"))
                {
                    Api.AddModelState(GymBarState);
                }
                Type part = GenTypes.GetTypeInAnyAssembly("GVLT.IsoRimRimbodyCompat.WorkoutPartGraphicPatch");
                MethodInfo replace = part != null ? AccessTools.Method(part, "ReplaceMovingPart") : null;
                if (replace != null)
                {
                    harmony.Patch(replace, prefix: new HarmonyMethod(typeof(WalkFigures), nameof(PackBarPrefix)));
                }
                MethodInfo rest = part != null ? AccessTools.Method(part, "BenchBarPosition") : null;
                Type animated = GenTypes.GetTypeInAnyAssembly("Maux36.Rimbody.Building_WorkoutAnimated");
                packBenchUsed = animated != null ? AccessTools.Field(animated, "beingUsed") : null;
                if (rest != null && packBenchUsed != null)
                {
                    harmony.Patch(rest, postfix: new HarmonyMethod(typeof(WalkFigures), nameof(PackBarRestPostfix)));
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "The Rimbody meshes pack's bench bar is left as it is: " + e.Message);
            }
        }

        // A barbell whose lifter we drew within the last few frames is in this state, which GymBarbellPatch gives an empty
        // model: the lifter has it in hand. IsoRim builds the model again as the state changes.
        internal const string GymBarInUse = "m3at_barbell_in_use";
        private static readonly Dictionary<int, int> gymBarDrawn = new Dictionary<int, int>();   // barbell id: the frame its lifter was last drawn by us

        private static string GymBarState(Thing thing)
        {
            int frame;
            return gymBarDrawn.Count > 0 && thing != null && gymBarDrawn.TryGetValue(thing.thingIDNumber, out frame)
                && Time.frameCount - frame <= 3 ? GymBarInUse : null;
        }

        // The clip as the pawn's body style has it (<clip>@<style>), or the clip itself.
        private static string GymStyled(Pawn pawn, string clip)
        {
            string style = BodyStyleOf(pawn);
            if (style == null)
            {
                return clip;
            }
            string own = clip + "@" + style;
            return skin.Has(own) ? own : clip;
        }

        // Skips the pack's moving part (and the game's sprite under it) for a bench whose lifter we drew this frame.
        private static bool PackBarPrefix(Thing thing, ref bool __result)
        {
            int frame;
            if (thing != null && gymBenchDrawn.TryGetValue(thing.thingIDNumber, out frame) && Time.frameCount - frame <= 2)
            {
                __result = false;
                return false;
            }
            return true;
        }

        // The pack's bench bar at rest put on the hooks, where our lead-in takes it from (2026-12-13, Maru: the bar jumped down
        // as the pawn arrived): the pack rests it at 1.10 cells, its plates up over the uprights, half a cell above them. Its
        // whole lift is moved down with it (in use the pack lifts it from its rest; where we draw the lifter it is not drawn).
        private static FieldInfo packBenchUsed;
        private static float packBarRest = -1f;
        private const float PackBarRest = 1.10f;   // (the pack's BarRestHeight)

        private static void PackBarRestPostfix(Thing bench, ref Vector3 __result)
        {
            try
            {
                if (bench == null || packBenchUsed == null)
                {
                    return;
                }
                if (packBarRest < 0f)
                {
                    if (skin == null)
                    {
                        return;   // (not loaded yet: the pack's own height till it is)
                    }
                    // The lead-in's first frame: the bar's shaft on the hooks (for a figure of size 1, as the bench is drawn
                    // at its own size), the model's origin under it by its shaft's height, as the pack draws it unscaled.
                    Dictionary<string, SkinnedFigure.GymProp> props = skin.GymPropsOf("gym_bench_in");
                    SkinnedFigure.GymProp bar;
                    packBarRest = props != null && props.TryGetValue("bar", out bar) && bar.frames.Length > 0
                        ? bar.frames[0].MultiplyPoint3x4(GymShaft).y - GymShaft.y : 0f;
                }
                if (packBarRest > 0f)
                {
                    __result.y += packBarRest - PackBarRest;
                }
            }
            catch (Exception)
            {
                packBenchUsed = null;   // (the pack changed: its own height)
            }
        }

        // The workout the pawn is doing now and how far in (seconds of Rimbody's count), with its machine; false if it
        // isn't working out (on its way there, fetching the weights, or no Rimbody).
        private static bool GymNow(Pawn pawn, out GymWorkout workout, out float seconds, out Thing machine)
        {
            seconds = 0f;
            JobDriver driver;
            if (!GymJobOf(pawn, out workout, out machine, out driver) || pawn.pather != null && pawn.pather.Moving)
            {
                return false;
            }
            int tick = (int)gymTick.GetValue(driver);
            if (tick <= 0)
            {
                return false;
            }
            seconds = tick / TicksPerSecond;
            return true;
        }

        // The workout of the pawn's Rimbody job (and its machine), whether or not it has started it yet; false if it
        // isn't on one we have clips for.
        private static bool GymJobOf(Pawn pawn, out GymWorkout workout, out Thing machine, out JobDriver driver)
        {
            workout = null;
            machine = null;
            driver = null;
            if (!GymReady())
            {
                return false;
            }
            Job job = pawn.CurJob;
            driver = pawn.jobs != null ? pawn.jobs.curDriver : null;
            if (job == null || driver == null || !gymDriverType.IsInstanceOfType(driver))
            {
                return false;
            }
            Thing target = job.targetA.Thing;
            string key = null;
            if (target != null)
            {
                object ext = null;
                if (target.def.modExtensions != null)
                {
                    foreach (DefModExtension e in target.def.modExtensions)
                    {
                        if (gymTargetExt.IsInstanceOfType(e))
                        {
                            ext = e;
                        }
                    }
                }
                IList list = ext != null ? gymWorkouts.GetValue(ext) as IList : null;
                int index = (int)gymIndex.GetValue(driver);
                if (list != null && index >= 0 && index < list.Count)
                {
                    key = gymName.GetValue(list[index]) as string;
                }
            }
            if (key == null || !GymWorkouts.ContainsKey(key))
            {
                key = job.def.defName;
            }
            if (!GymWorkouts.TryGetValue(key, out workout) || !skin.Has(workout.loop))
            {
                return false;
            }
            machine = target != null && target.def.category == ThingCategory.Building ? target : null;
            return true;
        }

        // The lead-in the pawn plays: the mirrored one if it came at the machine from that side (gymSide).
        private static string GymLead(Pawn pawn, GymWorkout workout)
        {
            KeyValuePair<int, bool> side;
            if (workout.leadMirror != null && skin.Has(workout.leadMirror) && pawn.CurJob != null
                && gymSide.TryGetValue(pawn.thingIDNumber, out side) && side.Key == pawn.CurJob.loadID && side.Value)
            {
                return workout.leadMirror;
            }
            return workout.lead != null && skin.Has(workout.lead) ? workout.lead : null;
        }

        // Where a clip's first frame stands (its hips over the ground) and faces, with the figure placed at at, yaw.
        private static void GymStart(string clip, Vector3 at, float yaw, float size, out Vector3 start, out float startYaw)
        {
            Vector3 root = skin.RootOf(clip);
            start = at + Quaternion.AngleAxis(yaw, Vector3.up) * new Vector3(root.x, 0f, root.z) * size;
            startYaw = yaw + skin.FacingFrom(clip, Quaternion.identity, "idle");
        }

        // A point moved out across the machine to the side its workout starts on, when it is within the machine's width
        // (in the machine's own frame: across is its x, along its z), by how near the point's path is to coming
        // alongside it: fully once within GymBesideEase cells of its ends along it (left: cells still to walk, the
        // point being the path's end when 0). Nothing if the start is itself on the machine (the pull-up's, under the
        // rail; the bike's, beside the pedals within its cell).
        private static Vector3 GymBeside(Thing machine, Vector3 p, Vector3 start, float left)
        {
            Vector3 centre = machine.TrueCenter();
            Quaternion back = Quaternion.AngleAxis(-machine.Rotation.AsAngle, Vector3.up);
            Vector3 s = back * new Vector3(start.x - centre.x, 0f, start.z - centre.z);
            Vector3 q = back * new Vector3(p.x - centre.x, 0f, p.z - centre.z);
            float halfX = machine.def.size.x * 0.5f, halfZ = machine.def.size.z * 0.5f;
            if (Mathf.Abs(s.x) <= halfX || Mathf.Abs(q.x) >= Mathf.Abs(s.x) || Mathf.Sign(q.x) != Mathf.Sign(s.x) && Mathf.Abs(q.x) > halfX)
            {
                return p;   // (the start on the machine, or the point already out past it on that side or the other)
            }
            float along = Mathf.Max(0f, Mathf.Abs(q.z) - halfZ);   // cells short of the machine's end, along it
            float k = 1f - Mathf.Clamp01(Mathf.Min(along, left) / GymBesideEase);
            k = k * k * (3f - 2f * k);
            q.x += (s.x - q.x) * k;
            Vector3 r = Quaternion.AngleAxis(machine.Rotation.AsAngle, Vector3.up) * q;
            return new Vector3(centre.x + r.x, p.y, centre.z + r.z);
        }

        private const float GymBesideEase = 1.2f;   // cells before the machine's end over which the figure moves out to its side

        // A pawn on its way to a machine's workout (or standing at it before Rimbody starts counting): drawn walking to
        // where the lead-in's first frame stands, turning to its facing over the last stretch, so the lead-in carries on
        // from where it is drawn (GymApproachCells). Picks the side it gets on from (gymSide) as it comes near: the
        // lead-in or its mirror, whichever starts nearer.
        private static void GymApproach(Pawn pawn, ref FigurePlacement placed, float size)
        {
            GymLeft gone;
            if (gymLeft.Count > 0 && gymLeft.TryGetValue(pawn.thingIDNumber, out gone))
            {
                // Just out of a workout's way out: eased from where it left the figure back to the pawn's place.
                float d = new Vector2(placed.Position.x - gone.cell.x, placed.Position.z - gone.cell.z).magnitude;
                if (placed.Situation != FigureSituation.Standing || placed.Lift > 0f || d >= GymLeaveCells || !pawn.Spawned)
                {
                    gymLeft.Remove(pawn.thingIDNumber);
                }
                else
                {
                    float k = 1f - d / GymLeaveCells;
                    k = k * k * (3f - 2f * k);
                    placed.Position.x += gone.offset.x * k;
                    placed.Position.z += gone.offset.z * k;
                    placed.Yaw = Mathf.LerpAngle(placed.Yaw, gone.yaw, k);
                }
            }
            if (skin == null || placed.Situation != FigureSituation.Standing || placed.Lift > 0f || !GymReady())
            {
                return;
            }
            GymWorkout workout;
            Thing machine;
            JobDriver driver;
            if (!GymJobOf(pawn, out workout, out machine, out driver) || machine == null || workout.anchor == GymAnchor.Pawn
                || (int)gymTick.GetValue(driver) > 0)
            {
                return;
            }
            bool moving = pawn.pather != null && pawn.pather.Moving;
            IntVec3 end = moving ? pawn.pather.Destination.Cell : pawn.Position;
            if (!end.IsValid || (end.ToVector3Shifted() - machine.TrueCenter()).MagnitudeHorizontal() > 3f)
            {
                return;   // (on its way somewhere else first)
            }
            Vector3 endAt = end.ToVector3Shifted();
            float left = moving ? new Vector2(placed.Position.x - endAt.x, placed.Position.z - endAt.z).magnitude : 0f;
            Vector3 at;
            float yaw;
            GymPlace(pawn, workout, machine, size, out at, out yaw);
            int job = pawn.CurJob.loadID;
            KeyValuePair<int, bool> side;
            bool chosen = gymSide.TryGetValue(pawn.thingIDNumber, out side) && side.Key == job;
            if (!chosen && left <= GymSideChoose)
            {
                bool mirror = false;
                if (workout.lead != null && workout.leadMirror != null && skin.Has(workout.lead) && skin.Has(workout.leadMirror))
                {
                    Vector3 a, b;
                    float ay, by;
                    GymStart(workout.lead, at, yaw, size, out a, out ay);
                    GymStart(workout.leadMirror, at, yaw, size, out b, out by);
                    Vector3 from = placed.Position;
                    mirror = (b - from).MagnitudeHorizontal() < (a - from).MagnitudeHorizontal();
#if AUTOTEST
                    GymSideNotes[pawn.thingIDNumber] = "from " + from.ToString("F2") + ", path's end " + endAt.ToString("F2") + ", machine "
                        + machine.TrueCenter().ToString("F2") + " rot " + machine.Rotation.AsAngle + "; lead starts " + a.ToString("F2") + ", mirror " + b.ToString("F2")
                        + " -> " + (mirror ? "mirror" : "lead");
#endif
                }
                gymSide[pawn.thingIDNumber] = new KeyValuePair<int, bool>(job, mirror);
                if (gymSide.Count > 256)
                {
                    gymSide.Clear();   // (kept small: only pawns on their way matter)
                    gymSide[pawn.thingIDNumber] = new KeyValuePair<int, bool>(job, mirror);
                }
            }
            string first = GymLead(pawn, workout) ?? workout.loop;
            Vector3 start;
            float startYaw;
            GymStart(first, at, yaw, size, out start, out startYaw);
            // Rimbody stands the pawn on the machine itself (the bench's own cell), so its path runs into the machine;
            // where the workout starts beside it, the figure is kept out to that side as it comes alongside, walking
            // down the machine's side rather than through it (GymBeside), then on to the start.
            Vector3 drawn = GymBeside(machine, placed.Position, start, left);
            Vector3 endBeside = GymBeside(machine, endAt, start, 0f);
            placed.Position.x = drawn.x;
            placed.Position.z = drawn.z;
            if (left >= GymApproachCells)
            {
                return;
            }
            float w = 1f - left / GymApproachCells;
            w = w * w * (3f - 2f * w);
            Vector3 shift = (start - endBeside) * w;
            placed.Position.x += shift.x;
            placed.Position.z += shift.z;
            float turn = Mathf.Clamp01(1f - left / (GymApproachCells * GymTurnShare));
            placed.Yaw = Mathf.LerpAngle(placed.Yaw, startYaw, turn * turn * (3f - 2f * turn));
        }

        // Where the figure goes for the workout: at a machine, so that the clip's machine (or its anchor prop's first
        // frame) lands on the building as IsoRim draws it; else at the pawn, facing its way.
        private static void GymPlace(Pawn pawn, GymWorkout workout, Thing machine, float size, out Vector3 at, out float yaw)
        {
            // (the middle of its cell, not its DrawPos: Rimbody's driver moves that each tick by its ForcedBodyOffset, a
            // random sideways jiggle in the chunk squat, which shook the whole figure; the clips move it themselves)
            at = pawn.Position.ToVector3Shifted();
            at.y = 0f;
            yaw = pawn.Rotation.AsAngle;
            if (machine == null || workout.anchor == GymAnchor.Pawn)
            {
                return;
            }
            Matrix4x4 place;
            if (workout.anchor == GymAnchor.Machine)
            {
                SkinnedFigure.GymFixed f = skin.GymFixedOf(workout.loop);
                if (f == null)
                {
                    return;
                }
                place = f.place;
            }
            else
            {
                Dictionary<string, SkinnedFigure.GymProp> props = skin.GymPropsOf(workout.anchorClip);
                SkinnedFigure.GymProp anchor;
                if (props == null || !props.TryGetValue(workout.anchorSlot, out anchor) || anchor.frames.Length == 0)
                {
                    return;
                }
                place = anchor.frames[0];
            }
            float placeYaw = Mathf.Atan2(place.m02, place.m22) * Mathf.Rad2Deg;
            Vector3 centre = machine.TrueCenter();
            yaw = machine.Rotation.AsAngle - placeYaw;
            if (workout.anchorSlot == "bar" && Mathf.Abs(Mathf.DeltaAngle(yaw, pawn.Rotation.AsAngle)) > 90f)
            {
                yaw += 180f;   // (a barbell is the same either way round: the lifter on the side Rimbody has him face from)
            }
            Vector3 offset = new Vector3(place.m03, 0f, place.m23) * size;
            at = new Vector3(centre.x, 0f, centre.z) - Quaternion.AngleAxis(yaw, Vector3.up) * offset;
        }

        // Draws the pawn in its workout (or its way out of one); false to draw it as usual.
        private static bool GymDraw(FigureDrawContext ctx, out bool drawn)
        {
            drawn = false;
            Pawn pawn = ctx.Pawn;
            if (skin == null || ctx.ForOtherMod || !GymReady() || pawn.Dead || pawn.Downed || !pawn.Spawned)
            {
                return false;
            }
            int id = pawn.thingIDNumber;
            int now = Find.TickManager.TicksGame;
            float size = SizeOf(pawn);
            GymWorkout workout;
            float seconds;
            Thing machine;
            GymSeen seen;
            gymSeen.TryGetValue(id, out seen);
            string clip;
            float phase;
            Vector3 at;
            float yaw;
            if (GymNow(pawn, out workout, out seconds, out machine))
            {
                gymLeft.Remove(id);
                GymPlace(pawn, workout, machine, size, out at, out yaw);
                int jobId = pawn.CurJob.loadID;
                float loopLength = Mathf.Max(0.1f, skin.SecondsOf(workout.loop));
                if (seen == null || seen.workout != workout)
                {
                    gymSeen[id] = seen = new GymSeen { workout = workout, jobId = jobId };
                }
                else if (seen.jobId != jobId)
                {
                    // A new job at the same workout: straight after the last, at the same machine, place and facing
                    // (the plank's is picked at random each time), it carries on the loop where it was
                    seen.repeat = seen.loopPhase >= 0f && seen.outStart < 0 && now - seen.workedTick <= GymRepeatWait + 6
                                  && seen.machine == machine && (at - seen.at).MagnitudeHorizontal() < 0.05f
                                  && Mathf.Abs(Mathf.DeltaAngle(yaw, seen.yaw)) < 1f;
                    seen.phaseBase = seen.repeat
                        ? seen.loopPhase + (now - seen.workedTick) / TicksPerSecond / loopLength - seconds / loopLength : 0f;
                    seen.jobId = jobId;
#if AUTOTEST
                    GymRepeats.Add(id + " " + workout.loop + (seen.repeat ? " again, no lead-in" : " anew") + " at " + now);
#endif
                }
                seen.at = at;
                seen.yaw = yaw;
                seen.lastTick = now;
                seen.workedTick = now;
                seen.machine = machine;
                seen.outStart = -1;
                string leadClip = seen.repeat ? null : GymLead(pawn, workout);
                if (leadClip != null || seen.leadPlayed == null)
                {
                    seen.leadPlayed = leadClip ?? GymLead(pawn, workout);   // (a repeat keeps the side it got on from)
                }
                float lead = leadClip != null ? skin.SecondsOf(leadClip) : 0f;
                if (seconds < lead)
                {
                    clip = leadClip;
                    phase = OncePhase(clip, seconds / lead);
                    seen.loopPhase = -1f;
                }
                else
                {
                    clip = workout.loop;
                    phase = Mathf.Repeat(seen.phaseBase + (seconds - lead) / loopLength, 1f);
                    seen.loopPhase = phase;
                }
                GymMarkProps(workout, clip, machine);
            }
            else if (seen != null && seen.loopPhase >= 0f && seen.outStart < 0 && now - seen.workedTick <= GymRepeatWait
                     && !pawn.Drafted && (pawn.pather == null || !pawn.pather.Moving))
            {
                // Just finished: the loop held on a moment, in case the same workout is taken again (GymRepeatWait)
                workout = seen.workout;
                machine = seen.machine;
                at = seen.at;
                yaw = seen.yaw;
                clip = workout.loop;
                phase = Mathf.Repeat(seen.loopPhase + (now - seen.workedTick) / TicksPerSecond / Mathf.Max(0.1f, skin.SecondsOf(clip)), 1f);
                GymMarkProps(workout, clip, machine);
            }
            else if (seen != null && GymOutOf(seen, out GymOut o) && now - seen.lastTick < 30
                     && (pawn.DrawPos - seen.at).MagnitudeHorizontal() < GymOutReach * 4f)
            {
                // Then its way out, from where it worked out, quickly (the pawn's next job has begun: drafted, it would look
                // as if the draft hadn't taken).
                if (seen.outStart < 0)
                {
                    seen.outStart = now;
                }
                float spent = (now - seen.outStart) / TicksPerSecond;
                float t = spent / o.seconds;
                if (t >= 1f)
                {
                    gymSeen.Remove(id);
                    Vector3 root = skin.RootAt(o.clip, o.to);
                    Vector3 end = seen.at + Quaternion.AngleAxis(seen.yaw, Vector3.up) * new Vector3(root.x, 0f, root.z) * size;
                    Vector3 cell = pawn.DrawPos;
                    gymLeft[id] = new GymLeft
                    {
                        cell = new Vector3(cell.x, 0f, cell.z),
                        offset = new Vector3(end.x - cell.x, 0f, end.z - cell.z),
                        yaw = seen.yaw + skin.FacingAtFrom(o.clip, o.to, "idle"),
                    };
                    if (gymLeft.Count > 256)
                    {
                        gymLeft.Clear();
                    }
                    return false;
                }
                seen.lastTick = now;   // (kept going while it plays)
                clip = o.clip;
                phase = GymOutPhase(o, t);
                at = seen.at;
                yaw = seen.yaw;
                workout = seen.workout;
                machine = seen.machine;
                GymMarkProps(workout, clip, machine);   // (the bench's own bar left out while the clip's is drawn)
            }
            else
            {
                if (seen != null && now - seen.lastTick > 120)
                {
                    gymSeen.Remove(id);
                }
                return false;
            }
#if AUTOTEST
            GymDrawn[id] = clip;
#endif
            if (!SkinnedFigure.MaybeOnScreen(at, size))
            {
                drawn = true;
                return true;
            }
            clip = GymStyled(pawn, clip);
            SkinnedFigure.Shape shape = ShapeFor(pawn);
            SkinnedFigure.Posed fig = skin.For(id, shape);
            skin.Begin(fig);
            CutLimbs(pawn, fig);
            skin.Add(fig, clip, phase, 1f);
            skin.End(fig, Matrix4x4.identity);
            DrawDressed(pawn, fig, at, yaw, size);
            GymProps(pawn, clip, phase, machine, at, yaw, size);
            drawn = true;
            return true;
        }

        // A way out: a clip played from one phase to another (backwards when to < from), over seconds, the first real of
        // them (the pull-up's let go and fall) at the clip's own speed.
        private struct GymOut
        {
            public string clip;
            public float from, to, seconds, real, length;
        }

        // The way out of the workout seen, played quickly once its job is over (whether Rimbody's count ran out or it was
        // cut short: a planned way out in the job's last seconds was tried and left, Maru, 2026-12-14, as it would stand
        // a pawn that goes straight on with the same workout up and then back on). By its lead-in backwards from
        // quickFrom where that gets up more directly (quickByLead: the plank's get-down, a pop-up, not its kneeling
        // get-up; the bench's from where its legs come off the pad, 1.7 s, snapped to from lying: Maru, 2026-12-14, cut
        // the faffing about); else its own way out; else its lead-in backwards (outByLead: back only to backTo, as the
        // bench's walk-up turned round before it sat, which played backwards was a spin; Maru, 2026-12-13). Never slower
        // than the clip's own speed. False for none.
        private static bool GymOutOf(GymSeen seen, out GymOut o)
        {
            o = default(GymOut);
            GymWorkout w = seen.workout;
            string lead = seen.leadPlayed != null && skin.Has(seen.leadPlayed) ? seen.leadPlayed : null;
            float whole;
            if (w.quickByLead && lead != null)
            {
                whole = Mathf.Max(0.1f, skin.SecondsOf(lead));
                o.clip = lead;
                o.from = w.quickFrom > 0f ? Mathf.Clamp01(w.quickFrom / whole) : 1f;
                o.to = Mathf.Clamp(w.backTo / whole, 0f, o.from);
            }
            else if (w.wayOut != null && skin.Has(w.wayOut))
            {
                whole = Mathf.Max(0.1f, skin.SecondsOf(w.wayOut));
                o.clip = w.wayOut;
                o.from = 0f;
                o.to = 1f;
                o.real = Mathf.Min(GymOutRealtime(w.wayOut), whole);
            }
            else if (w.outByLead && lead != null)
            {
                whole = Mathf.Max(0.1f, skin.SecondsOf(lead));
                o.clip = lead;
                o.from = 1f;
                o.to = Mathf.Clamp(w.backTo / whole, 0f, 0.9f);
            }
            else
            {
                return false;
            }
            o.length = Mathf.Max(0.05f, whole * Mathf.Abs(o.to - o.from));
            o.real = Mathf.Min(o.real, o.length);
            bool back = o.to < o.from;
            o.seconds = back ? Mathf.Max(Mathf.Min(GymOutQuick, o.length), o.length / GymBackSpeed) : o.real + GymOutQuick;
            return true;
        }

        // The clip's phase t (0 .. 1) of the way through a way out's time: its real-time start at the clip's own speed, the
        // rest evenly.
        private static float GymOutPhase(GymOut o, float t)
        {
            float time = Mathf.Clamp01(t) * o.seconds;
            float clipTime = time < o.real ? time : o.real + (time - o.real) * (o.length - o.real) / Mathf.Max(1e-4f, o.seconds - o.real);
            float u = Mathf.Clamp01(clipTime / o.length);
            return OncePhase(o.clip, o.from + (o.to - o.from) * u);
        }

        // The machine's own moving part left out this frame where the clip draws it (the bench's bar, the barbell).
        private static void GymMarkProps(GymWorkout workout, string clip, Thing machine)
        {
            if (machine != null && clip.StartsWith("gym_bench"))
            {
                gymBenchDrawn[machine.thingIDNumber] = Time.frameCount;
            }
            if (machine != null && workout.anchorSlot == "bar" && skin.GymPropsOf(clip) != null && GymModel(GymBarOf(machine)) != null)
            {
                gymBarDrawn[machine.thingIDNumber] = Time.frameCount;
            }
        }

        // A one-shot clip's phase for t (0 .. 1 through it): its last frame at the end, not its first again.
        private static float OncePhase(string clip, float t)
        {
            int frames = skin.FramesOf(clip);
            return Mathf.Clamp01(t) * (frames - 1) / Mathf.Max(1, frames);
        }

        // The clip's props at phase: the bench's bar, the dumbbells, the carried kettlebell, chunk or ball.
        private static void GymProps(Pawn pawn, string clip, float phase, Thing machine, Vector3 at, float yaw, float size)
        {
            Dictionary<string, SkinnedFigure.GymProp> props = skin.GymPropsOf(clip);
            if (props == null)
            {
                return;
            }
            Thing carried = pawn.carryTracker != null ? pawn.carryTracker.CarriedThing : null;
            foreach (KeyValuePair<string, SkinnedFigure.GymProp> kv in props)
            {
                if (kv.Key == "dummy")
                {
                    continue;   // the dummy stands as IsoRim draws it
                }
                Matrix4x4 m = GymFrame(kv.Value, phase);
                try
                {
                    string named;
                    string modelName = GymSlotModels.TryGetValue(kv.Key, out named) && gymPack != null ? named : kv.Value.model;
                    if (kv.Key == "bar" && machine != null && !clip.StartsWith("gym_bench"))
                    {
                        modelName = GymBarOf(machine);   // (the barbell he is at: the primitive one's own model)
                    }
                    if (modelName == "carried")
                    {
                        if (carried == null)
                        {
                            continue;
                        }
                        Vector3 local = new Vector3(m.m03, m.m13, m.m23) * size;
                        Vector3 world = at + Quaternion.AngleAxis(yaw, Vector3.up) * local;
                        float ground;
                        float scale = new Vector3(m.m00, m.m10, m.m20).magnitude * size / (GymGroundSize.TryGetValue(kv.Key, out ground) ? ground : 1f);
                        Api.DrawItem(carried, world, yaw + Mathf.Atan2(m.m02, m.m22) * Mathf.Rad2Deg, scale);
                        continue;
                    }
                    ModelHandle model = GymModel(modelName);
                    if (model == null)
                    {
                        continue;
                    }
                    Thing tint = kv.Key == "bar" ? machine : carried;
                    Color colour = tint != null ? tint.DrawColor : Color.white;
                    string swatch = tint != null ? Api.StuffSwatch(tint) : null;
                    Matrix4x4 placed = Matrix4x4.Scale(new Vector3(size, size, size)) * m;
                    if (kv.Key == "bar" && machine != null)
                    {
                        // A building's bar is its own size, not the pawn's (2026-12-13, Maru: a big man's barbell drawn bigger
                        // than the one on the floor): its shaft kept where the hands hold it, its turn kept, its scale the
                        // building's (IsoRim stretches the pack's model to the footprint it was built for, which is the
                        // barbell's and the bench's own).
                        Vector3 shaft = placed.MultiplyPoint3x4(GymShaft);
                        float k = new Vector3(placed.m00, placed.m10, placed.m20).magnitude;
                        // (low, the plates on the floor as the barbell's are, not lifted by a big man's longer reach: eased
                        // into his hands by the time it is half again its resting height up)
                        float rest = GymShaft.y * k;
                        float low = Mathf.Clamp01((rest * 1.5f - shaft.y) / (rest * 0.5f));
                        shaft.y -= (k - 1f) * GymShaft.y * low * low * (3f - 2f * low);
                        Matrix4x4 turn = Matrix4x4.Scale(Vector3.one / Mathf.Max(k, 1e-5f)) * placed;
                        turn.SetColumn(3, new Vector4(0f, 0f, 0f, 1f));
                        turn = Matrix4x4.TRS(Vector3.zero, turn.rotation, Vector3.one);
                        placed = Matrix4x4.Translate(shaft - turn.MultiplyPoint3x4(GymShaft)) * turn;
                    }
                    Api.DrawModel(model, at, yaw, placed, colour, swatch);
                }
                catch (Exception e)
                {
                    Log.ErrorOnce(Tag + "Drawing a gym prop (" + clip + " " + kv.Key + ") failed: " + e, 0x4d3a7e21);
                }
            }
        }

        // The middle of the pack's barbell's shaft, in its model (IsoRim's loading: x, y, -z of the OBJ): the bar is scaled
        // about it (gym_procedural.DEADLIFT_SHAFT).
        private static readonly Vector3 GymShaft = new Vector3(0f, 0.3035f, 0f);

        // The meshes pack's model of a barbell building, as GymModel names it (its models are named as the things).
        private static string GymBarOf(Thing machine) => "pack:" + machine.def.defName;

        // The prop's placing at phase, between its two nearest frames.
        private static Matrix4x4 GymFrame(SkinnedFigure.GymProp prop, float phase)
        {
            int n = prop.frames.Length;
            float f = Mathf.Repeat(phase, 1f) * n;
            int a = Mathf.Min(n - 1, (int)f);
            int b = (a + 1) % n;
            float w = f - a;
            Matrix4x4 m = new Matrix4x4();
            for (int i = 0; i < 16; i++)
            {
                m[i] = Mathf.Lerp(prop.frames[a][i], prop.frames[b][i], w);
            }
            m.m30 = m.m31 = m.m32 = 0f;
            m.m33 = 1f;
            return m;
        }

        private static readonly Dictionary<string, ModelHandle> gymModels = new Dictionary<string, ModelHandle>();

        // A pack: model, loaded once from the meshes pack (the dumbbell cut out of its pair, GymDumbbell); null without it.
        private static ModelHandle GymModel(string name)
        {
            ModelHandle model;
            if (gymModels.TryGetValue(name, out model))
            {
                return model;
            }
            model = null;
            if (gymPack != null && name.StartsWith("pack:"))
            {
                string obj = name.Substring(5);
                if (!obj.StartsWith("dumbbell_") && !File.Exists(Path.Combine(gymPack.RootDir, "Models", obj + ".obj")))
                {
                    gymModels[name] = null;   // (a barbell the pack has no model of)
                    return null;
                }
                if (obj == "dumbbell_one")
                {
                    string cut = GymDumbbell();
                    model = cut != null ? Api.LoadModel(gymPack, cut) : null;
                }
                else
                {
                    model = Api.LoadModel(gymPack, "Models/" + obj + ".obj");
                }
            }
            gymModels[name] = model;
            return model;
        }

        // One weight cut from the meshes pack's Rimbody_Dumbbells.obj (a crossed pair), as gym_procedural.dumbbell_obj cuts
        // it: the handle (a stuff piece) whose ends run from -x-z to +x+z and the two heads at its ends, turned so the
        // handle runs along x and centred on it. Written once into the config folder (the pack's model, not shipped
        // here) with a copy of its material file; returns its path, or null.
        private static string GymDumbbell()
        {
            try
            {
                string src = Path.Combine(gymPack.RootDir, "Models", "Rimbody_Dumbbells.obj");
                if (!File.Exists(src))
                {
                    return null;
                }
                string folder = Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "gym");
                Directory.CreateDirectory(folder);
                string path = Path.Combine(folder, "dumbbell_one.obj");
                List<Vector3> verts = new List<Vector3>();
                List<int[]> faces = new List<int[]>();
                List<string> mats = new List<string>();
                string cur = null, mtllib = null;
                foreach (string raw in File.ReadAllLines(src))
                {
                    string[] t = raw.Trim().Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                    if (t.Length == 0)
                    {
                        continue;
                    }
                    if (t[0] == "v" && t.Length > 3)
                    {
                        verts.Add(new Vector3(float.Parse(t[1], System.Globalization.CultureInfo.InvariantCulture),
                            float.Parse(t[2], System.Globalization.CultureInfo.InvariantCulture), float.Parse(t[3], System.Globalization.CultureInfo.InvariantCulture)));
                    }
                    else if (t[0] == "usemtl" && t.Length > 1)
                    {
                        cur = t[1];
                    }
                    else if (t[0] == "mtllib" && t.Length > 1)
                    {
                        mtllib = t[1];
                    }
                    else if (t[0] == "f")
                    {
                        int[] f = new int[t.Length - 1];
                        for (int i = 1; i < t.Length; i++)
                        {
                            f[i - 1] = int.Parse(t[i].Split('/')[0]) - 1;
                        }
                        faces.Add(f);
                        mats.Add(cur);
                    }
                }
                int[] par = new int[verts.Count];
                for (int i = 0; i < par.Length; i++)
                {
                    par[i] = i;
                }
                Func<int, int> find = null;
                find = a =>
                {
                    while (par[a] != a)
                    {
                        par[a] = par[par[a]];
                        a = par[a];
                    }
                    return a;
                };
                foreach (int[] f in faces)
                {
                    for (int i = 1; i < f.Length; i++)
                    {
                        par[find(f[i])] = find(f[0]);
                    }
                }
                Dictionary<int, HashSet<int>> groups = new Dictionary<int, HashSet<int>>();
                Dictionary<int, string> groupMat = new Dictionary<int, string>();
                for (int k = 0; k < faces.Count; k++)
                {
                    int r = find(faces[k][0]);
                    HashSet<int> vs;
                    if (!groups.TryGetValue(r, out vs))
                    {
                        groups[r] = vs = new HashSet<int>();
                        groupMat[r] = mats[k];
                    }
                    vs.UnionWith(faces[k]);
                }
                Func<HashSet<int>, Vector3> mid = vs =>
                {
                    Vector3 sum = Vector3.zero;
                    foreach (int v in vs)
                    {
                        sum += verts[v];
                    }
                    return sum / vs.Count;
                };
                int handle = -1;
                float best = float.NegativeInfinity;
                foreach (KeyValuePair<int, HashSet<int>> g in groups)
                {
                    if (groupMat[g.Key] != "stuff")
                    {
                        continue;
                    }
                    Vector3 c = mid(g.Value);
                    float along = 0f;
                    foreach (int v in g.Value)
                    {
                        along += (verts[v].x - c.x) * (verts[v].z - c.z);
                    }
                    if (along > best)
                    {
                        best = along;
                        handle = g.Key;
                    }
                }
                if (handle < 0)
                {
                    return null;
                }
                Vector3 hc = mid(groups[handle]);
                HashSet<int> keep = new HashSet<int> { handle };
                foreach (KeyValuePair<int, HashSet<int>> g in groups)
                {
                    Vector3 d = mid(g.Value) - hc;
                    if (groupMat[g.Key] != "stuff" && Mathf.Abs(d.x - d.z) < 0.1f && Mathf.Abs(d.y) < 0.06f)
                    {
                        keep.Add(g.Key);
                    }
                }
                // Turned 45 degrees about y (+x+z onto +x), as mathutils' Matrix.Rotation(45, 'Y').
                float cs = Mathf.Cos(45f * Mathf.Deg2Rad), sn = Mathf.Sin(45f * Mathf.Deg2Rad);
                Dictionary<int, int> index = new Dictionary<int, int>();
                System.Text.StringBuilder sb = new System.Text.StringBuilder();
                sb.AppendLine("# One weight cut out of the Rimbody meshes pack's Rimbody_Dumbbells.obj by M3AT (RimbodyMotion.GymDumbbell)");
                if (mtllib != null)
                {
                    string mtl = Path.Combine(gymPack.RootDir, "Models", mtllib);
                    if (File.Exists(mtl))
                    {
                        File.Copy(mtl, Path.Combine(folder, mtllib), true);
                        sb.AppendLine("mtllib " + mtllib);
                    }
                }
                for (int v = 0; v < verts.Count; v++)
                {
                    if (!keep.Contains(find(v)))
                    {
                        continue;
                    }
                    Vector3 p = verts[v] - hc;
                    Vector3 q = new Vector3(cs * p.x + sn * p.z, p.y, -sn * p.x + cs * p.z);
                    index[v] = index.Count + 1;
                    sb.AppendLine(string.Format(System.Globalization.CultureInfo.InvariantCulture, "v {0:0.00000} {1:0.00000} {2:0.00000}", q.x, q.y, q.z));
                }
                string at = null;
                for (int k = 0; k < faces.Count; k++)
                {
                    if (!keep.Contains(find(faces[k][0])))
                    {
                        continue;
                    }
                    if (mats[k] != at)
                    {
                        sb.AppendLine("usemtl " + mats[k]);
                        at = mats[k];
                    }
                    sb.Append("f");
                    foreach (int v in faces[k])
                    {
                        sb.Append(' ').Append(index[v]);
                    }
                    sb.AppendLine();
                }
                File.WriteAllText(path, sb.ToString());
                return path;
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "Couldn't cut a dumbbell from the Rimbody meshes pack: " + e.Message);
                return null;
            }
        }
    }
}
