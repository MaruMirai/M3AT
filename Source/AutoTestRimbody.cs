#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // Rimbody body morphing (RimbodyBuild.cs; wants M3AT_ADD_MODS="Maux36.Rimbody"): a row of grown men given Rimbody fat
        // and muscle values from very lean to very heavy and very muscular, set on their CompPhysique by reflection; checks
        // each shape's Thin, Fat and Hulk amounts are what the values give (and change when the values do, without a new
        // body type), pictured from the front and the side; then with the option off, checks they go back to their body type.
        private static readonly float[][] RimbodyRow =
        {
            new[] { 2f, 8f }, new[] { 14f, 14f }, new[] { 25f, 25f }, new[] { 36f, 20f }, new[] { 50f, 20f },
            new[] { 22f, 36f }, new[] { 20f, 50f }, new[] { 45f, 45f },
        };

        private static IEnumerator RimbodyShapeTest()
        {
            System.Type physique = AccessTools.TypeByName("Maux36.Rimbody.CompPhysique");
            if (physique == null)
            {
                Check("rimbodyshape", false, "Rimbody isn't loaded (run with M3AT_ADD_MODS=\"Maux36.Rimbody\")");
                yield break;
            }
            FieldInfo fatField = AccessTools.Field(physique, "BodyFat"), muscleField = AccessTools.Field(physique, "MuscleMass");
            bool was = SettingsMod.Settings.rimbodyShapes;
            ClearPatch();
            List<Pawn> row = new List<Pawn>();
            try
            {
                SettingsMod.Settings.rimbodyShapes = true;
                for (int k = 0; k < RimbodyRow.Length; k++)
                {
                    Pawn p;
                    Rand.PushState(20261209 + k);
                    try
                    {
                        p = NewPawn(middle + new IntVec3(-7 + 2 * k, 0, 0), null);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    p.equipment?.DestroyAllEquipment();
                    p.apparel?.DestroyAll();
                    p.gender = Gender.Male;
                    p.ageTracker.AgeBiologicalTicks = 30L * GenDate.TicksPerYear;
                    p.story.bodyType = BodyTypeDefOf.Male;
                    p.Rotation = Rot4.South;
                    Hold(p);
                    row.Add(p);
                }
                yield return Ticks(30, "rimbodyshape", row[0]);   // Rimbody sets its values up on the pawns' first ticks
                for (int k = 0; k < row.Count; k++)
                {
                    ThingComp comp = row[k].AllComps.Find(c => physique.IsInstanceOfType(c));
                    if (comp == null)
                    {
                        Check("rimbodyshape comp " + k, false, "no CompPhysique on " + row[k].LabelShort);
                        continue;
                    }
                    fatField.SetValue(comp, RimbodyRow[k][0]);
                    muscleField.SetValue(comp, RimbodyRow[k][1]);
                    row[k].story.bodyType = BodyTypeDefOf.Male;   // the body type left as it was: the shape must come from the values
                    row[k].Drawer.renderer.SetAllGraphicsDirty();
                }
                WalkFigures.ForgetRimbodyValues();
                yield return WaitReal(4f);   // hair built
                for (int k = 0; k < row.Count; k++)
                {
                    float fat, muscle;
                    bool has = WalkFigures.RimbodyValuesForTest(row[k], out fat, out muscle);
                    List<KeyValuePair<string, float>> mix = WalkFigures.ShapeMixForTest(row[k]);
                    float thin = Amount(mix, "Thin"), fatKey = Amount(mix, "Fat"), hulk = Amount(mix, "Hulk");
                    float strength = WalkFigures.BodyShapeStrengthForTest;
                    float weight = fat < 25f ? (fat - 25f) / 25f : (fat - 25f) / 25f;
                    float wantThin = Mathf.Round(Mathf.Max(0f, -weight) * 16f) / 16f * strength;
                    float wantFat = Mathf.Round(Mathf.Max(0f, weight) * 16f) / 16f * strength;
                    float wantHulk = Mathf.Round(Mathf.Clamp01((muscle - 25f) / 25f) * 16f) / 16f * strength;
                    bool right = has && Mathf.Abs(thin - wantThin) < 0.01f && Mathf.Abs(fatKey - wantFat) < 0.01f && Mathf.Abs(hulk - wantHulk) < 0.01f;
                    Check("rimbodyshape " + k + " fat " + RimbodyRow[k][0] + " muscle " + RimbodyRow[k][1], right,
                        (has ? "read fat " + fat.ToString("0.0") + " muscle " + muscle.ToString("0.0") : "no values read") + "; Thin " + thin.ToString("0.000")
                        + " Fat " + fatKey.ToString("0.000") + " Hulk " + hulk.ToString("0.000") + " (want " + wantThin.ToString("0.000") + " / "
                        + wantFat.ToString("0.000") + " / " + wantHulk.ToString("0.000") + "); body type " + row[k].story.bodyType.defName
                        + "; mix " + MixText(mix));
                }
                lookAt = (row[0].DrawPos + row[row.Count - 1].DrawPos) / 2f;
                lookDistance = 14f;
                lookHeight = 0.7f;
                lookPitch = 8f;
                oneView = true;
                lookYaw = 0f;
                yield return Shot("rimbody_front");
                lookYaw = 90f;
                yield return Shot("rimbody_side");
                lookYaw = 30f;
                yield return Shot("rimbody_three_quarter");
                // Training: the third pawn (average) put on muscle a step at a time; its shape follows without a new body type.
                ThingComp trained = row[2].AllComps.Find(c => physique.IsInstanceOfType(c));
                float lastHulk = -1f;
                bool grew = true;
                foreach (float m in new[] { 25f, 31f, 37f, 43f, 50f })
                {
                    muscleField.SetValue(trained, m);
                    WalkFigures.ForgetRimbodyValues();
                    yield return Ticks(2, "rimbodyshape_train", row[2]);
                    float hulk = Amount(WalkFigures.ShapeMixForTest(row[2]), "Hulk");
                    grew &= hulk > lastHulk;
                    Note("rimbodyshape training: muscle " + m + " gives Hulk " + hulk.ToString("0.000"));
                    lastHulk = hulk;
                }
                Check("rimbodyshape training", grew, "Hulk grew with every step of muscle, last " + lastHulk.ToString("0.000"));
                // Option off: each back to its body type's build (no Rimbody amounts).
                SettingsMod.Settings.rimbodyShapes = false;
                yield return Ticks(2, "rimbodyshape_off", row[0]);
                List<KeyValuePair<string, float>> off = WalkFigures.ShapeMixForTest(row[row.Count - 1]);
                Check("rimbodyshape off", WalkFigures.RimbodyBuildForTest(row[row.Count - 1]) == null,
                    "option off: no Rimbody build; mix " + MixText(off));
                yield return Shot("rimbody_off_three_quarter");
                oneView = false;
            }
            finally
            {
                SettingsMod.Settings.rimbodyShapes = was;
                foreach (Pawn p in row)
                {
                    if (!p.Destroyed)
                    {
                        p.Destroy();
                    }
                }
            }
        }

        // Rimbody's workouts on the chibi (RimbodyMotion.cs; wants M3AT_ADD_MODS="Maux36.Rimbody adaptive.storage.framework
        // GVLT.IsoRim.rimbody" and an export with the gym clips, M3AT_MODELS if not yet in the mod): every machine, item
        // and spot workout set out in a row, a grown man at each started on Rimbody's own job for it; checks each is drawn
        // by the chibi in the workout's gym clip (its lead-in first where it has one), pictured close from two sides early
        // (a lead-in) and later (the loop); then the plank and pull-up ended, checking their way out plays.
        private sealed class GymCase
        {
            public string name, thing, job, want;
            public bool item, chunk, spot;
            public int workout = -1;   // which of its machine's workouts (Rimbody picks one itself), -1: whichever
            public Pawn pawn;
            public Thing target;
        }

        private static IEnumerator GymTest()
        {
            if (AccessTools.TypeByName("Maux36.Rimbody.JobDriver_RimbodyBaseDriver") == null)
            {
                Check("gym", false, "Rimbody isn't loaded (M3AT_ADD_MODS)");
                yield break;
            }
            Pawn first = NewPawn(middle + new IntVec3(-8, 0, -6), null);
            Look(first, 0f);
            for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
            {
                yield return WaitReal(1f);
            }
            first.Destroy();
            if (WalkFigures.Skin == null || !WalkFigures.Skin.Has("gym_bench"))
            {
                Check("gym", false, "this export has no gym clips (run with M3AT_MODELS at an export that has them)");
                yield break;
            }
            ClearPatch();
            List<GymCase> cases = GymCases();
            for (int k = 0; k < cases.Count; k++)
            {
                StartGymCase(cases[k], middle + new IntVec3(-10 + 5 * (k % 6), 0, k < 6 ? 4 : -4), k);
            }
            GymEnds.Clear();
            new Harmony("M3AT.autotest.gym").Patch(AccessTools.Method(typeof(Pawn_JobTracker), nameof(Pawn_JobTracker.EndCurrentJob)),
                prefix: new HarmonyMethod(typeof(AutoTest), nameof(GymEndPrefix)));
            // Each into its workout: drawn as the gym, in its clip (or its lead-in), within a few game seconds of starting.
            Dictionary<GymCase, string> seenClips = new Dictionary<GymCase, string>();
            // (the whole yard in view while waiting: IsoRim draws only the figures on screen)
            lookAt = middle.ToVector3Shifted() + new Vector3(2.5f, 0f, 0f);
            lookYaw = 0f;
            lookDistance = 46f;
            lookHeight = 0.5f;
            lookPitch = 45f;
            for (int i = 0; i < 35; i++)   // (Rimbody's workouts end about 800 ticks in)
            {
                yield return Ticks(10, "gym", cases[0].pawn);
                GymFresh(cases);
                if (i % 10 == 5)
                {
                    foreach (GymCase c in cases)
                    {
                        JobDriver d = c.pawn != null ? c.pawn.jobs.curDriver : null;
                        if (d == null || seenClips.ContainsKey(c))
                        {
                            continue;
                        }
                        object tick = AccessTools.Field(d.GetType(), "tickProgress")?.GetValue(d);
                        object toil = AccessTools.Field(typeof(JobDriver), "curToilIndex")?.GetValue(d);
                        Note("gym " + c.name + " at " + i * 10 + ": " + d.GetType().Name + " toil " + toil + " tickProgress " + tick + " moving " + (c.pawn.pather != null && c.pawn.pather.Moving)
                            + " carrying " + (c.pawn.carryTracker?.CarriedThing?.def.defName ?? "nothing") + " at " + c.pawn.Position);
                    }
                }
                foreach (GymCase c in cases)
                {
                    string clip;
                    if (c.pawn != null && WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out clip) && !seenClips.ContainsKey(c))
                    {
                        seenClips[c] = clip;
                        Note("gym " + c.name + ": first drawn in " + clip + " at tick " + i * 10);
                    }
                }
                if (seenClips.Count == cases.Count)
                {
                    break;
                }
            }
            oneView = false;
            foreach (GymCase c in cases)
            {
                if (c.pawn == null)
                {
                    continue;
                }
                string got;
                seenClips.TryGetValue(c, out got);
                string driver = c.pawn.jobs.curDriver != null ? c.pawn.jobs.curDriver.GetType().Name : "none";
                Look(c.pawn, 30f);
                lookDistance = 3.2f;
                lookHeight = 0.6f;
                lookPitch = 12f;
                yield return Ticks(2, "gym_look", c.pawn);
                string close;
                WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out close);
                Note("gym " + c.name + " close up: " + (close ?? "no gym clip") + ", drawn as " + (WalkFigures.DrawnAs.ContainsKey(c.pawn.thingIDNumber) ? WalkFigures.DrawnAs[c.pawn.thingIDNumber] : "?"));
                if (got == null && close != null)
                {
                    got = close;   // (off the wide view's edge, IsoRim culled it: seen close up)
                }
                Check("gym " + c.name, got != null && got.StartsWith(c.want), (got ?? "never drawn in a gym clip") + "; job " + (c.pawn.CurJob != null ? c.pawn.CurJob.def.defName : "none")
                    + " (" + driver + "), drawn as " + (WalkFigures.DrawnAs.ContainsKey(c.pawn.thingIDNumber) ? WalkFigures.DrawnAs[c.pawn.thingIDNumber] : "?"));
                yield return Shot("gym_" + c.name + "_early");
            }
            // The ways out: the plank and the pull-up ended while still at it.
            foreach (GymCase c in cases)
            {
                if (c.pawn == null || c.name != "plank" && c.name != "pullup")
                {
                    continue;
                }
                c.pawn.jobs.EndCurrentJob(JobCondition.InterruptForced, true);
                Hold(c.pawn);
                yield return Ticks(20, "gym_out", c.pawn);
                string after;
                WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out after);
                Check("gym " + c.name + " way out", after != null && after.EndsWith("_out"), after ?? "none");
                Look(c.pawn, 30f);
                yield return Shot("gym_" + c.name + "_out");
            }
            for (int i = 0; i < 20; i++)
            {
                yield return Ticks(10, "gym_loop", cases[0].pawn);
                GymFresh(cases);
            }
            foreach (KeyValuePair<int, string> e in GymEnds)
            {
                GymCase c = cases.Find(x => x.pawn != null && x.pawn.thingIDNumber == e.Key);
                if (c != null)
                {
                    Note("gym " + c.name + " job ends: " + e.Value);
                }
            }
            foreach (GymCase c in cases)
            {
                if (c.pawn == null)
                {
                    continue;
                }
                if (c.pawn.CurJob == null || !c.pawn.CurJob.def.defName.StartsWith("Rimbody_"))
                {
                    continue;   // its workout over (Rimbody's are short)
                }
                string now;
                WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out now);
                Note("gym " + c.name + " later: " + (now ?? "none") + ", job " + (c.pawn.CurJob != null ? c.pawn.CurJob.def.defName : "none"));
                Look(c.pawn, 30f);
                lookDistance = 3.2f;
                lookHeight = 0.6f;
                lookPitch = 12f;
                yield return Shot("gym_" + c.name + "_loop");
            }
            new Harmony("M3AT.autotest.gym").UnpatchAll("M3AT.autotest.gym");
            foreach (GymCase c in cases)
            {
                if (c.pawn != null && !c.pawn.Destroyed)
                {
                    c.pawn.Destroy();
                }
            }
        }

        // Each Rimbody workout filmed on its own, from the man standing two cells off through his walk to it, the lead-in,
        // the loop, Rimbody's end of the job (about 800 ticks in) and the way out: one video each, gymvideos_<name>.mp4,
        // close from his front quarter (the bench, push-up and plank from the side), the colony's own people held away.
        // M3AT_GYM_CASES (comma separated names) films only those; M3AT_GYM_YAW sets the camera's turn (degrees) for
        // all. Wants what the gym test wants. Four workouts fit in one run (the script stops the game after 30 minutes).
        private static IEnumerator GymVideosTest()
        {
            if (AccessTools.TypeByName("Maux36.Rimbody.JobDriver_RimbodyBaseDriver") == null)
            {
                Check("gymvideos", false, "Rimbody isn't loaded (M3AT_ADD_MODS)");
                yield break;
            }
            Pawn first = NewPawn(middle + new IntVec3(-8, 0, -6), null);
            Look(first, 0f);
            for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
            {
                yield return WaitReal(1f);
            }
            first.Destroy();
            if (WalkFigures.Skin == null || !WalkFigures.Skin.Has("gym_bench"))
            {
                Check("gymvideos", false, "this export has no gym clips (run with M3AT_MODELS at an export that has them)");
                yield break;
            }
            ClearPatch();
            GymEnds.Clear();   // (why each job ends, noted per workout)
            new Harmony("M3AT.autotest.gymvideos").Patch(AccessTools.Method(typeof(Pawn_JobTracker), nameof(Pawn_JobTracker.EndCurrentJob)),
                prefix: new HarmonyMethod(typeof(AutoTest), nameof(GymEndPrefix)));
            string only = LaunchEnv.Get("M3AT_GYM_CASES");
            float setYaw;
            bool yawSet = float.TryParse(LaunchEnv.Get("M3AT_GYM_YAW") ?? "", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out setYaw);
            List<GymCase> cases = GymCases();
            int filmed = 0;
            // Where each man starts from, cells from the workout's spot (M3AT_GYM_FROM=x,z; 0,-2 by default, south of it):
            // from one side and then the other shows which side of the bench or bike he gets on from.
            IntVec3 from = new IntVec3(0, 0, -2);
            string[] fromText = (LaunchEnv.Get("M3AT_GYM_FROM") ?? "").Split(',');
            int fx, fz;
            if (fromText.Length == 2 && int.TryParse(fromText[0], out fx) && int.TryParse(fromText[1], out fz))
            {
                from = new IntVec3(fx, 0, fz);
            }
            string tag = LaunchEnv.Get("M3AT_GYM_FROM") != null ? "_from" + from.x + "_" + from.z : "";
            for (int k = 0; k < cases.Count; k++)
            {
                GymCase c = cases[k];
                if (only != null && !only.Split(',').Any(x => x.Trim() == c.name))
                {
                    continue;
                }
                IntVec3 at = middle;
                StopRenderer();
                StartRecording("gymvideos_" + c.name + tag);
                StartGymCase(c, at, k, from);
                if (c.pawn == null || c.pawn.CurJob == null)
                {
                    continue;
                }
                HoldOthersAway(c.pawn);   // (the colony's own people walked through the first takes)
                List<GymCase> one = new List<GymCase> { c };
                // From his front quarter (the machines face north, so he works facing north); the lying workouts from the side.
                bool lying = c.name == "bench" || c.name == "pushup" || c.name == "plank";
                Look(c.pawn, yawSet ? setYaw : lying ? 280f : 210f);
                lookAt = (c.pawn.DrawPos + at.ToVector3Shifted()) * 0.5f;
                lookDistance = 3.8f;
                lookHeight = 0.6f;
                lookPitch = 14f;
                string lastClip = null;
                List<string> clips = new List<string>();
                List<string> barStates = new List<string>();
                int ended = -1;
                // M3AT_GYM_REPEAT=1: when the job ends the same workout is given again at once (a repeat carries on
                // its loop with no lead-in); M3AT_GYM_DRAFT=<tick>: the pawn drafted then (its quick way out).
                bool repeatOnce = LaunchEnv.Get("M3AT_GYM_REPEAT") == "1";
                // M3AT_GYM_NATURAL=1: the job left to run out on Rimbody's own count (its planned way out, played in the
                // job's last seconds), not ended by the test at 1000.
                bool natural = LaunchEnv.Get("M3AT_GYM_NATURAL") == "1";
                int draftAt = -1;
                int.TryParse(LaunchEnv.Get("M3AT_GYM_DRAFT") ?? "", out draftAt);
                if (draftAt == 0) draftAt = -1;
                Job firstJob = c.pawn.CurJob;
                WalkFigures.GymRepeats.Clear();
                for (int t = 0, tEnd = repeatOnce ? 2600 : natural ? 3300 : 1600; t < tEnd; t += 5)
                {
                    yield return Ticks(5, "gymvideos_" + c.name, c.pawn);
                    if (t < 600 || repeatOnce || natural)
                    {
                        GymFresh(one);   // (later let tire, so Rimbody ends the job and the way out is filmed)
                    }
                    if (c.workout >= 0 && c.target != null)
                    {
                        // The barbell's model as IsoRim has it built now: the empty one while it is lifted.
                        string state = IsoRim.StateModels.StateReport(c.target) == WalkFigures.GymBarInUse ? "in use" : "on the floor";
                        if (barStates.Count == 0 || barStates[barStates.Count - 1] != state)
                        {
                            barStates.Add(state);
                        }
                    }
                    string clip;
                    WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out clip);
                    if (clip != lastClip)
                    {
                        clips.Add((clip ?? "none") + " at " + t);
                        lastClip = clip;
                    }
                    bool working = c.pawn.CurJob != null && c.pawn.CurJob.def.defName.StartsWith("Rimbody_");
                    if (working && repeatOnce && firstJob != null && t >= 900)
                    {
                        // (queued while the first runs, so it starts as that one ends, as Rimbody's own repeat would)
                        Job again = JobMaker.MakeJob(firstJob.def, firstJob.targetA, firstJob.targetB, firstJob.targetC);
                        again.playerForced = true;
                        c.pawn.jobs.jobQueue.EnqueueFirst(again);
                        clips.Add("same workout queued again at " + t);
                        firstJob = null;
                    }
                    if (repeatOnce && firstJob == null && t >= 1300)
                    {
                        repeatOnce = false;   // (the second let tire, so it ends: then its way out)
                    }
                    if (draftAt > 0 && t == draftAt && c.pawn.drafter != null)
                    {
                        c.pawn.drafter.Drafted = true;
                        clips.Add("drafted at " + t);
                    }
                    if (!working && ended < 0 && c.pawn.jobs.jobQueue.Count == 0)
                    {
                        ended = t;
                        if (repeatOnce || natural || LaunchEnv.Get("M3AT_GYM_REPEAT") == "1")
                        {
                            Hold(c.pawn);   // (kept in view for its way out)
                        }
                    }
                    // (filmed on until its way out, if it has one, is over: the plank's getting up is 6.4 s)
                    string drawnAs;
                    bool gymDrawn = WalkFigures.DrawnAs.TryGetValue(c.pawn.thingIDNumber, out drawnAs) && drawnAs == "gym";
                    if (ended >= 0 && t - ended >= 90 && !gymDrawn)
                    {
                        break;
                    }
                    if (t == 1000 && ended < 0 && !repeatOnce && draftAt < 0 && !natural)
                    {
                        c.pawn.jobs.EndCurrentJob(JobCondition.InterruptForced, true);   // (still at it: ended, for the way out)
                        Hold(c.pawn);
                        ended = t;
                        clips.Add("job ended by the test at " + t);
                    }
                }
                string sideNote;
                if (WalkFigures.GymSideNotes.TryGetValue(c.pawn.thingIDNumber, out sideNote))
                {
                    Note("gymvideos " + c.name + " side: " + sideNote);
                }
                Note("gymvideos " + c.name + ": the pawn's size " + WalkFigures.SizeForApi(c.pawn).ToString("0.000") + " (a standard grown pawn 1.08)");
                string endsNote;
                if (GymEnds.TryGetValue(c.pawn.thingIDNumber, out endsNote))
                {
                    Note("gymvideos " + c.name + " jobs ended: " + endsNote);
                }
                if (WalkFigures.GymRepeats.Count > 0)
                {
                    Note("gymvideos " + c.name + " repeats: " + string.Join("; ", WalkFigures.GymRepeats));
                }
                Note("gymvideos_" + c.name + tag + ".mp4: " + string.Join(", ", clips) + (ended >= 0 ? "; job over at tick " + ended : ""));
                if (c.workout >= 0)
                {
                    Check("gymvideos " + c.name + " barbell", barStates.Contains("in use") && barStates[barStates.Count - 1] == "on the floor", string.Join(", ", barStates));
                }
                Check("gymvideos " + c.name, clips.Any(x => x.StartsWith(c.want)), string.Join(", ", clips));
                filmed++;
                c.pawn.Destroy();
                if (c.target != null && !c.target.Destroyed)
                {
                    c.target.Destroy();
                }
                foreach (Thing th in GenRadial.RadialDistinctThingsAround(at, Find.CurrentMap, 3f, true).ToList())
                {
                    if (th.def.category == ThingCategory.Item && !th.Destroyed)
                    {
                        th.Destroy();   // (a chunk or dumbbell left where he set it down)
                    }
                }
            }
            StopRenderer();
            Check("gymvideos: filmed", filmed > 0, filmed + " workouts");
        }

        // The workouts the gym tests set out.
        private static List<GymCase> GymCases()
        {
            return new List<GymCase>
            {
                new GymCase { name = "treadmill", thing = "Rimbody_Treadmill", job = "Rimbody_DoCardioBuilding", want = "gym_treadmill" },
                new GymCase { name = "bike", thing = "Rimbody_ExerciseBike", job = "Rimbody_DoCardioBuilding", want = "gym_bike" },
                new GymCase { name = "bench", thing = "Rimbody_WeightBench", job = "Rimbody_DoStrengthBuilding", want = "gym_bench" },
                new GymCase { name = "pullup", thing = "Rimbody_PullupBars", job = "Rimbody_DoStrengthBuilding", want = "gym_pullup" },
                new GymCase { name = "deadlift", thing = "Rimbody_Barbell", job = "Rimbody_DoStrengthBuilding", want = "gym_deadlift", workout = 0 },
                new GymCase { name = "squat", thing = "Rimbody_Barbell", job = "Rimbody_DoStrengthBuilding", want = "gym_squat", workout = 1 },
                new GymCase { name = "dummy", thing = "Rimbody_SpinningDummy", job = "Rimbody_DoBalanceBuilding", want = "gym_dummy" },
                new GymCase { name = "dumbbells", thing = "Rimbody_Dumbbells", job = "Rimbody_DoStrengthLifting", want = "gym_", item = true },
                new GymCase { name = "kettlebell", thing = "Rimbody_Kettlebell", job = "Rimbody_DoStrengthLifting", want = "gym_kettle", item = true },
                new GymCase { name = "ball", thing = "Rimbody_ExerciseBall", job = "Rimbody_DoBalanceLifting", want = "gym_ball", item = true },
                new GymCase { name = "pushup", job = "Rimbody_DoStrengthPushUps", want = "gym_pushup", spot = true },
                new GymCase { name = "plank", job = "Rimbody_DoBodyWeightPlank", want = "gym_plank", spot = true },
                new GymCase { name = "chunksquat", thing = "ChunkGranite", job = "Rimbody_DoChunkSquats", want = "gym_chunk_squat", chunk = true },
                new GymCase { name = "chunkpress", thing = "ChunkGranite", job = "Rimbody_DoChunkOverheadPress", want = "gym_chunk_press", chunk = true },
            };
        }

        // Sets one workout out at a cell (its machine, item or chunk there, a grown man two cells south) and starts him on
        // Rimbody's own job for it, as its givers make them.
        private static void StartGymCase(GymCase c, IntVec3 at, int k, IntVec3? from = null)
        {
            if (c.thing != null)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(c.thing);
                if (def == null)
                {
                    Check("gym " + c.name, false, "no " + c.thing);
                    return;
                }
                Thing t = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                if (t.def.category == ThingCategory.Building)
                {
                    t.SetFaction(Faction.OfPlayer);
                }
                c.target = Spawn(t, at, Rot4.North);
            }
            Pawn p;
            Rand.PushState(20261210 + k);
            try
            {
                p = NewPawn(at + (from ?? new IntVec3(0, 0, -2)), null);
            }
            finally
            {
                Rand.PopState();
            }
            p.equipment?.DestroyAllEquipment();
            p.gender = Gender.Male;
            p.ageTracker.AgeBiologicalTicks = 28L * GenDate.TicksPerYear;
            p.story.bodyType = BodyTypeDefOf.Male;
            c.pawn = p;
            JobDef jobDef = DefDatabase<JobDef>.GetNamedSilentFail(c.job);
            if (jobDef == null)
            {
                Check("gym " + c.name, false, "no job " + c.job);
                return;
            }
            Job job;
            if (c.spot)
            {
                job = JobMaker.MakeJob(jobDef, at);
            }
            else if (c.target != null && c.target.def.hasInteractionCell)
            {
                job = JobMaker.MakeJob(jobDef, c.target, c.target.InteractionCell);
            }
            else if (c.item || c.chunk)
            {
                // As Rimbody's own givers make them (JobGiver_DoStrengthBuilding.DoTryGiveTargetJob, DoTryGiveChunkJob;
                // the ball by the balance giver's).
                System.Type giver = AccessTools.TypeByName(c.job == "Rimbody_DoBalanceLifting" ? "Maux36.Rimbody.JobGiver_DoBalanceBuilding" : "Maux36.Rimbody.JobGiver_DoStrengthBuilding");
                MethodInfo make = c.chunk ? AccessTools.Method(giver, "DoTryGiveChunkJob") : AccessTools.Method(giver, "DoTryGiveTargetJob");
                job = make == null ? null : (Job)make.Invoke(null, c.chunk ? new object[] { p, c.target, jobDef } : new object[] { p, c.target });
                if (job == null)
                {
                    Check("gym " + c.name, false, "Rimbody's giver made no job");
                    return;
                }
            }
            else
            {
                job = JobMaker.MakeJob(jobDef, c.target);
            }
            job.playerForced = true;
            p.jobs.StartJob(job, JobCondition.InterruptForced);
            Note("gym " + c.name + ": started " + job.def.defName + " on " + job.targetA + " / " + job.targetB + " / " + job.targetC);
        }

        private static readonly Dictionary<int, string> GymEnds = new Dictionary<int, string>();

        // Notes why a Rimbody job ended (for the gym test's pawns).
        private static void GymEndPrefix(Pawn_JobTracker __instance, JobCondition condition, Pawn ___pawn)
        {
            Job job = __instance.curJob;
            if (___pawn != null && job != null && job.def.defName.StartsWith("Rimbody_"))
            {
                string was;
                GymEnds.TryGetValue(___pawn.thingIDNumber, out was);
                GymEnds[___pawn.thingIDNumber] = (was != null ? was + "; " : "") + job.def.defName + " " + condition + " at " + Find.TickManager.TicksGame;
            }
        }

        // Keeps the test's pawns fresh, so Rimbody doesn't end their workouts as they tire or reach the most they gain.
        private static void GymFresh(List<GymCase> cases)
        {
            System.Type physique = AccessTools.TypeByName("Maux36.Rimbody.CompPhysique");
            foreach (GymCase c in cases)
            {
                ThingComp comp = c.pawn != null && !c.pawn.Destroyed ? c.pawn.AllComps.Find(x => physique.IsInstanceOfType(x)) : null;
                if (comp == null)
                {
                    continue;
                }
                JobDriver driver = c.pawn.jobs != null ? c.pawn.jobs.curDriver : null;
                System.Reflection.FieldInfo index = c.workout >= 0 && driver != null ? AccessTools.Field(driver.GetType(), "workoutIndex") : null;
                if (index != null)
                {
                    index.SetValue(driver, c.workout);
                }
                AccessTools.Field(physique, "gain").SetValue(comp, 0f);
                AccessTools.Field(physique, "exhaustion").SetValue(comp, 0f);
                System.Collections.Generic.List<float> parts = AccessTools.Field(physique, "partFatigue").GetValue(comp) as System.Collections.Generic.List<float>;
                for (int i = 0; parts != null && i < parts.Count; i++)
                {
                    parts[i] = 0f;
                }
            }
        }

        private static float Amount(List<KeyValuePair<string, float>> mix, string key)
        {
            if (mix == null)
            {
                return 0f;
            }
            foreach (KeyValuePair<string, float> kv in mix)
            {
                if (kv.Key == key)
                {
                    return kv.Value;
                }
            }
            return 0f;
        }

        private static string MixText(List<KeyValuePair<string, float>> mix)
        {
            if (mix == null)
            {
                return "none";
            }
            List<string> parts = new List<string>();
            foreach (KeyValuePair<string, float> kv in mix)
            {
                parts.Add(kv.Key + " " + kv.Value.ToString("0.000"));
            }
            return string.Join(", ", parts);
        }
    }
}
#endif
