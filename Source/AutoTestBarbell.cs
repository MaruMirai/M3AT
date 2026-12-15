#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // gymbarbell (2026-12-14 night): why the Rimbody barbell on the floor stays drawn while our pawn lifts it. Traces each
        // link of the byState route (GymBarbellPatch's entry on the pack's ModelDef, IsoRim's model entry for the def, the
        // realtime body layer standing in for it, our state function, the state IsoRim noted at its last build) before and
        // during a deadlift, with main-view stills (--stills), then forces the barbell's block to be built again
        // (MapMeshDirty, Things) and traces again. Wants what gymvideos wants (M3AT_ADD_MODS with Rimbody and the meshes pack).
        private static IEnumerator GymBarbellTest()
        {
            if (HarmonyLib.AccessTools.TypeByName("Maux36.Rimbody.JobDriver_RimbodyBaseDriver") == null)
            {
                Check("gymbarbell", false, "Rimbody isn't loaded (M3AT_ADD_MODS)");
                yield break;
            }
            Pawn first = NewPawn(middle + new IntVec3(-8, 0, -6), null);
            Look(first, 0f);
            for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
            {
                yield return WaitReal(1f);
            }
            first.Destroy();
            ClearPatch();
            foreach (IsoRim.ModelDef md in DefDatabase<IsoRim.ModelDef>.AllDefsListForReading)
            {
                if (md.thingDef == "Rimbody_Barbell" || md.thingDef == "Rimbody_PrimitiveBarbell")
                {
                    string states = md.byState == null ? "none" : md.byState.Count + ": "
                        + string.Join(", ", md.byState.ConvertAll(s => s.state + " -> " + s.model));
                    Note("gymbarbell def " + md.defName + " (" + (md.modContentPack != null ? md.modContentPack.PackageId : "no mod") + "): byState " + states);
                }
            }
            GymCase c = GymCases().Find(x => x.name == "deadlift");
            List<GymCase> one = new List<GymCase> { c };
            IntVec3 at = middle;
            StartGymCase(c, at, 4);
            if (c.target == null || c.pawn == null)
            {
                Check("gymbarbell", false, "the deadlift wasn't set out");
                yield break;
            }
            HoldOthersAway(c.pawn);
            oneView = true;
            Look(c.pawn, 210f);
            lookAt = at.ToVector3Shifted();
            lookDistance = 4.5f;
            lookHeight = 0.5f;
            lookPitch = 20f;
            BarbellTrace("start", c.target);
            yield return Shot("gymbarbell_start");
            bool sawUse = false, sawNoted = false;
            for (int t = 0; t < 900; t += 10)
            {
                yield return Ticks(10, "gymbarbell", c.pawn);
                GymFresh(one);
                string clip;
                WalkFigures.GymDrawn.TryGetValue(c.pawn.thingIDNumber, out clip);
                string now = IsoRim.StateModels.StateOf(c.target);
                sawUse |= now == WalkFigures.GymBarInUse;
                sawNoted |= IsoRim.StateModels.StateReport(c.target) == WalkFigures.GymBarInUse;
                if (t % 100 == 0)
                {
                    BarbellTrace("t " + t + " clip " + (clip ?? "none"), c.target);
                }
                if (t == 150 || t == 250)
                {
                    yield return Shot("gymbarbell_mid" + t);   // (the bar up off the floor: one bar, not two)
                }
                if (t == 400)
                {
                    yield return Shot("gymbarbell_lifting");
                    // The block built again by the game's own route; then traced and pictured again.
                    c.target.Map.mapDrawer.MapMeshDirty(c.target.Position, RimWorld.MapMeshFlagDefOf.Things);
                    yield return Ticks(2, "gymbarbell", c.pawn);
                    BarbellTrace("after MapMeshDirty", c.target);
                    yield return Shot("gymbarbell_rebuilt");
                }
            }
            Check("gymbarbell our state named", sawUse, "StateOf gave " + WalkFigures.GymBarInUse + " while lifted");
            Check("gymbarbell state built", sawNoted, "IsoRim built the barbell in that state");
            c.pawn.jobs.EndCurrentJob(Verse.AI.JobCondition.InterruptForced, true);
            yield return Ticks(60, "gymbarbell", c.pawn);
            BarbellTrace("job over", c.target);
            yield return Shot("gymbarbell_after");
            oneView = false;
            c.pawn.Destroy();
            c.target.Destroy();
        }

        private static void BarbellTrace(string when, Thing bar)
        {
            IsoRim.ThingForm f = IsoRim.Forms.For(bar.def);
            string entry = f.model == null ? "no entry" : "entry byState " + (f.model.byState == null ? "null" : string.Join(",", f.model.byState.Keys));
            Note("gymbarbell " + when + ": form " + f.form + ", " + entry
                + ", stands in " + IsoRim.SectionLayer_IsoRimBodies.StandsIn(bar)
                + ", state now " + (IsoRim.StateModels.StateOf(bar) ?? "null")
                + ", state built " + (IsoRim.StateModels.StateReport(bar) ?? "null (never built with byState)")
                + ", beingUsed " + HarmonyLib.Traverse.Create(bar).Field("beingUsed").GetValue()
                + ", " + BarbellMarks(bar));
        }

        // What WalkFigures.GymMarkProps has noted for this barbell (the frame its lifter was last drawn), against the frame now.
        private static string BarbellMarks(Thing bar)
        {
            Dictionary<int, int> marks = HarmonyLib.AccessTools.Field(typeof(WalkFigures), "gymBarDrawn")?.GetValue(null) as Dictionary<int, int>;
            if (marks == null)
            {
                return "gymBarDrawn not found";
            }
            int frame;
            string mine = marks.TryGetValue(bar.thingIDNumber, out frame) ? "marked at frame " + frame : "not marked";
            // IsoRim's state functions in the order it asks them (StateOf takes the first non-null answer).
            List<System.Func<Thing, string>> funcs = HarmonyLib.AccessTools.Field(typeof(IsoRim.StateModels), "stateFuncs")?.GetValue(null) as List<System.Func<Thing, string>>;
            string asked = funcs == null ? "stateFuncs not found" : string.Join("; ", funcs.ConvertAll(f =>
            {
                string a;
                try { a = f(bar); } catch (System.Exception e) { a = "threw " + e.GetType().Name; }
                return f.Method.DeclaringType?.Assembly.GetName().Name + ":" + f.Method.DeclaringType?.Name + "." + f.Method.Name + " = " + (a == null ? "null" : "\"" + a + "\"");
            }));
            // Whether PatchRimbody ran: Rimbody active by its id, and our prefix on the meshes pack's bench bar.
            System.Type part = HarmonyLib.AccessTools.TypeByName("GVLT.IsoRimRimbodyCompat.WorkoutPartGraphicPatch");
            System.Reflection.MethodBase replace = part != null ? HarmonyLib.AccessTools.Method(part, "ReplaceMovingPart") : null;
            HarmonyLib.Patches info = replace != null ? HarmonyLib.Harmony.GetPatchInfo(replace) : null;
            string ours = info == null ? "no patches" : string.Join(",", info.Prefixes.Select(p => p.owner + ":" + p.PatchMethod.Name));
            asked += "], Rimbody active " + ModsConfig.IsActive("Maux36.Rimbody") + ", bench bar prefixes [" + ours;
            return "state functions [" + asked + "], gymBarDrawn " + marks.Count + " (" + string.Join(",", marks.Keys) + "), this bar " + bar.thingIDNumber + " " + mine
                + ", frame now " + UnityEngine.Time.frameCount;
        }
    }
}
#endif
