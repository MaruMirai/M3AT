#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // milira3d: HSK's "Milira 3D for IsoRim" (hsk.milira.isorim3d) beside ours. Its prefix on our DrawFigure has us leave
    // living adult Milira to its own figure hook. First who draws a Milira whole, without a finger, without a wing, healed
    // and dead; then the same crowd drawn by it, by us (its prefix taken off; with our outline as set and as the
    // silhouette) and by nobody, in turns. Run with --stills and
    // M3AT_ADD_MODS="erdelf.humanoidalienraces ancot.ancotlibrary ancot.milirarace ancot.miliraracefacialanimation hsk.milira.isorim3d"
    // (without the facial animation mod our Milira have no faces).
    internal static partial class AutoTest
    {
        private const string MiliraBridge = "hsk.milira.isorim3d.m3at";   // the Harmony id of its prefix on our DrawFigure
        private static MethodInfo miliraPrefix, miliraOurs;
        private static int miliraPriority;
        private static long miliraTicks, miliraCalls;

        private static void MiliraTimeFrom(out long __state) => __state = Stopwatch.GetTimestamp();

        private static void MiliraTimeTo(long __state)
        {
            miliraTicks += Stopwatch.GetTimestamp() - __state;
            miliraCalls++;
        }

        // Its prefix on (its figures) or off (ours).
        private static void MiliraTheirs(bool on)
        {
            Harmony h = new Harmony(MiliraBridge);
            h.Unpatch(miliraOurs, miliraPrefix);
            if (on)
            {
                h.Patch(miliraOurs, new HarmonyMethod(miliraPrefix) { priority = miliraPriority });
            }
        }

        private static Pawn NewMilira(int seed, IntVec3 at, params string[] wear)
        {
            Pawn pawn;
            Rand.PushState(seed);
            try
            {
                pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(RaceKindFor("Milira_"), Faction.OfPlayer, forceGenerateNewPawn: true,
                    fixedBiologicalAge: 22f, fixedChronologicalAge: 22f));
            }
            finally
            {
                Rand.PopState();
            }
            // Generated with none of the body's parts gone, so only the test's own are.
            foreach (Hediff_MissingPart m in pawn.health.hediffSet.hediffs.OfType<Hediff_MissingPart>().ToList())
            {
                pawn.health.RemoveHediff(m);
            }
            pawn.equipment.DestroyAllEquipment();
            Spawn(pawn, at);
            pawn.Rotation = Rot4.South;
            pawn.apparel.DestroyAll();
            foreach (string name in wear)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note(name + ": no such apparel");
                    continue;
                }
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
            }
            Hold(pawn);
            return pawn;
        }

        private static IEnumerator Milira3DTest()
        {
            Type figures = AccessTools.TypeByName("Milira.Adults.AdultFigures");
            miliraOurs = AccessTools.Method(typeof(WalkFigures), "DrawFigure");
            HarmonyLib.Patches patches = miliraOurs == null ? null : Harmony.GetPatchInfo(miliraOurs);
            Patch bridge = patches?.Prefixes.FirstOrDefault(p => p.owner == MiliraBridge);
            Check("Milira 3D loaded and its prefix on our DrawFigure", figures != null && bridge != null, "figures " + (figures != null) + ", prefix " + (bridge != null));
            if (figures == null || bridge == null)
            {
                yield break;
            }
            miliraPrefix = bridge.PatchMethod;
            miliraPriority = bridge.priority;
            MethodInfo handles = AccessTools.Method(figures, "HandlesEveryday"), last = AccessTools.Method(figures, "ReadLastDraw");
            Note("its mod says: " + figures.GetProperty("ClipCount").GetValue(null) + " clips, " + figures.GetProperty("FittedOutfitCount").GetValue(null)
                + " fitted outfits; IsoRim Api " + IsoRim.Api.Version);

            // ---- who draws it ----
            Pawn whole = NewMilira(1, middle + new IntVec3(-2, 0, 0), "Milira_DelicateDressD");
            Pawn finger = NewMilira(2, middle, "Milira_DelicateDressD");
            Pawn wing = NewMilira(3, middle + new IntVec3(2, 0, 0), "Milira_DelicateDressD");
            Pawn[] three = { whole, finger, wing };
            string[] names = { "whole", "finger", "wing" };
            HoldOthersAway(three);
            lookAt = Centre(three);
            lookYaw = 0f;
            lookDistance = 5f;
            lookPitch = 18f;
            lookHeight = 0.7f;
            oneView = true;
            yield return Ticks(10, "milira3d", null);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            string[] seen = new string[3];
            for (int step = 0; step < 4; step++)
            {
                string what = step == 0 ? "before" : step == 1 ? "parts_missing" : step == 2 ? "healed" : "ours_parts_missing";
                if (step == 1 || step == 3)
                {
                    BodyPartRecord f = finger.health.hediffSet.GetNotMissingParts().FirstOrDefault(p => p.def.defName.Contains("Finger"));
                    BodyPartRecord w = wing.health.hediffSet.GetNotMissingParts().FirstOrDefault(p => p.def.defName == "Milira_Wing");
                    Note("taken off: " + (f != null ? f.Label : "no finger found") + ", " + (w != null ? w.Label : "no wing found"));
                    if (f != null) { finger.health.AddHediff(HediffDefOf.MissingBodyPart, f); }
                    if (w != null) { wing.health.AddHediff(HediffDefOf.MissingBodyPart, w); }
                }
                else if (step == 2)
                {
                    foreach (Pawn p in three)
                    {
                        foreach (Hediff_MissingPart m in p.health.hediffSet.hediffs.OfType<Hediff_MissingPart>().ToList())
                        {
                            p.health.RemoveHediff(m);
                        }
                    }
                }
                if (step == 3)
                {
                    MiliraTheirs(false);
                }
                yield return Ticks(10, "milira3d", null);
                int from = Find.TickManager.TicksGame;
                foreach (Pawn p in three)
                {
                    WalkFigures.DrawnAs.Remove(p.thingIDNumber);
                }
                yield return Ticks(10, "milira3d", null);
                for (int i = 0; i < 3; i++)
                {
                    object d = last.Invoke(null, new object[] { three[i] });
                    int tick = d == null ? -1 : (int)d.GetType().GetProperty("Tick").GetValue(d);
                    string ours;
                    WalkFigures.DrawnAs.TryGetValue(three[i].thingIDNumber, out ours);
                    seen[i] = (tick > from ? "theirs" : "not theirs") + ", " + (ours == null ? "not ours" : "ours (" + ours + ")");
                    Note(what + ": " + names[i] + ": " + seen[i] + "; claimed by its HandlesEveryday: " + handles.Invoke(null, new object[] { three[i] })
                        + ", IsoRim's figure mode " + IsoRim.Api.FigureModeOf(three[i]));
                }
                if (step == 0 || step == 2)
                {
                    Check(what + ": all three drawn by Milira 3D only", seen.All(s => s == "theirs, not ours"), string.Join(" | ", seen));
                }
                else if (step == 1)
                {
                    Check("parts_missing: the whole one and the one without a wing still drawn by Milira 3D", seen[0] == "theirs, not ours" && seen[2] == "theirs, not ours", seen[0] + " | " + seen[2]);
                    Check("parts_missing: the one without a finger drawn by neither (the gap reproduced)", seen[1] == "not theirs, not ours", seen[1]);
                }
                else
                {
                    Check("ours_parts_missing: with its prefix off, all three drawn by M3AT", seen.All(s => s.EndsWith("ours (chibi)") && s.StartsWith("not theirs")), string.Join(" | ", seen));
                }
                yield return Shot(what);
            }
            MiliraTheirs(true);
            whole.Kill(null);
            yield return Ticks(60, "milira3d", null);
            WalkFigures.DrawnAs.Remove(whole.thingIDNumber);
            int killedFrom = Find.TickManager.TicksGame;
            yield return Ticks(10, "milira3d", null);
            string corpse;
            WalkFigures.DrawnAs.TryGetValue(whole.thingIDNumber, out corpse);
            object dead = last.Invoke(null, new object[] { whole });
            bool deadTheirs = dead != null && (int)dead.GetType().GetProperty("Tick").GetValue(dead) > killedFrom;
            Note("dead: " + (deadTheirs ? "theirs" : "not theirs") + ", ours: " + (corpse ?? "no"));
            yield return Shot("dead");
            whole.Corpse?.Destroy();
            finger.Destroy();
            wing.Destroy();

            // ---- the benchmark ----
            MethodInfo draw = AccessTools.Method(figures, "Draw", new[] { typeof(IsoRim.FigureFrame) });
            Harmony timer = new Harmony("M3AT.autotest.milira3d");
            if (draw != null)
            {
                timer.Patch(draw, new HarmonyMethod(typeof(AutoTest), nameof(MiliraTimeFrom)), new HarmonyMethod(typeof(AutoTest), nameof(MiliraTimeTo)));
            }
            string[][] outfits =
            {
                new[] { "Milira_BasicDressII" }, new[] { "Milira_DelicateDressA" }, new[] { "Milira_DelicateDressC" }, new[] { "Milira_DelicateDressD" },
                new[] { "Milira_HunterCloth" }, new[] { "Milira_ValkyrArmor" }, new[] { "Milira_ArtemisArmor" }, new[] { "Milira_ArtemisArmorII" },
                new[] { "Milira_DaedalusArmor" }, new[] { "Milira_BasicDressI" },
            };
            int count = IntArg("m3atPerfCrowd", 20), seconds = IntArg("m3atPerfSeconds", 4), rounds = IntArg("m3atPerfRounds", 6);
            List<Pawn> crowd = new List<Pawn>();
            for (int k = 0; k < count; k++)
            {
                crowd.Add(NewMilira(100 + k, middle + new IntVec3(k % 5 - 2, 0, k / 5 - 2), outfits[k % outfits.Length]));
            }
            HoldOthersAway(crowd.ToArray());
            lookDistance = 9f;
            lookPitch = 30f;
            lookHeight = 0.6f;
            lookAt = Centre(crowd.ToArray());
            Waylith.EngineWindow.TargetFrameRateOverride = 0;
            Waylith.EngineWindow.SetVSyncMode(Waylith.Graphics.VSyncMode.Off);
            Note("benchmark: " + count + " Milira, " + rounds + " rounds of " + seconds + " s each after 1.5 s to settle, " + Screen.width + "x" + Screen.height
                + ", vsync off, GPU skinning (ours) " + SkinnedFigure.GpuSkinning);
            string[] modes = { "Milira 3D", "M3AT", "none", "M3AT, silhouette outline" };
            OutlineMode outlineWas = SettingsMod.Settings.outlineMode;
            Note("our outline as set: " + outlineWas + ", clothes occlusion " + SettingsMod.Settings.clothesOcclusion + ", fewer poses " + SettingsMod.Settings.fewerPoses);
            // Only the crowd as chibis: the map's own colonists, held off to the side, were drawn by us in two of the three.
            WalkFigures.PerfAllowed = new HashSet<int>(crowd.Select(p => p.thingIDNumber));
            foreach (string scene in new[] { "unarmed", "armed", "armed_moving" })
            {
                bool moving = scene == "armed_moving";
                if (scene == "armed")
                {
                    foreach (Pawn p in crowd)
                    {
                        p.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named("Milira_PlasmaRifle")));
                        p.drafter.Drafted = true;
                    }
                }
                List<float>[] frames = { new List<float>(), new List<float>(), new List<float>(), new List<float>() };
                List<float>[] turns = { new List<float>(), new List<float>(), new List<float>(), new List<float>() };
                long[] bytes = new long[4], draws = new long[4], drawerTicks = new long[4], gen0 = new long[4], gen2 = new long[4], walking = new long[4];
                CloseMessageBoxes();
                for (int r = -1; r < rounds; r++)   // (-1: each warmed up, not measured)
                {
                    for (int i = 0; i < 4; i++)
                    {
                        int m = (i + Math.Max(0, r)) % 4;   // a different one first each round
                        MiliraTheirs(m == 0);
                        WalkFigures.PerfMode = m == 2 ? 2 : 0;
                        SettingsMod.Settings.outlineMode = m == 3 ? OutlineMode.Silhouette : outlineWas;
                        float settle = Time.realtimeSinceStartup + (r < 0 ? 6f : 1.5f);
                        while (Time.realtimeSinceStartup < settle || (r < 0 && WalkFigures.HairBuilding > 0 && Time.realtimeSinceStartup < settle + 60f))
                        {
                            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
                            yield return null;
                        }
                        if (r < 0)
                        {
                            if (m == 1 && scene == "unarmed")
                            {
                                foreach (Pawn p in crowd.Take(outfits.Length))
                                {
                                    Note("our triangles without hair, " + string.Join("+", p.apparel.WornApparel.Select(a => a.def.defName)) + ": " + WalkFigures.DrawnTriangles(p));
                                }
                            }
                            yield return Shot(scene + "_" + (m == 0 ? "theirs" : m == 1 ? "ours" : m == 2 ? "none" : "ours_silhouette"));
                            continue;
                        }
                        WalkFigures.PerfTicks = 0;
                        WalkFigures.PerfDraws = 0;
                        miliraTicks = miliraCalls = 0;
                        long b0 = GC.GetTotalAllocatedBytes(false);
                        int g0 = GC.CollectionCount(0), g2 = GC.CollectionCount(2);
                        List<float> turn = new List<float>();
                        float until = Time.realtimeSinceStartup + seconds;
                        float nextWalk = 0f;
                        int legs = 0;
                        while (Time.realtimeSinceStartup < until)
                        {
                            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
                            if (moving && Time.realtimeSinceStartup >= nextWalk)
                            {
                                // Sent on again before they arrive, to the same cells for each in a round.
                                nextWalk = Time.realtimeSinceStartup + 1f;
                                Rand.PushState(9000 + 100 * r + legs++);
                                foreach (Pawn p in crowd)
                                {
                                    Job go = JobMaker.MakeJob(JobDefOf.Goto, CellFinder.RandomClosewalkCellNear(middle, map, 4));
                                    go.locomotionUrgency = LocomotionUrgency.Jog;
                                    p.jobs.StartJob(go, JobCondition.InterruptForced);
                                }
                                Rand.PopState();
                            }
                            yield return null;
                            walking[m] += crowd.Count(p => p.pather != null && p.pather.MovingNow);
                            turn.Add(Time.unscaledDeltaTime * 1000f);
                        }
                        bytes[m] += GC.GetTotalAllocatedBytes(false) - b0;
                        gen0[m] += GC.CollectionCount(0) - g0;
                        gen2[m] += GC.CollectionCount(2) - g2;
                        draws[m] += m == 0 ? miliraCalls : WalkFigures.PerfDraws;
                        drawerTicks[m] += m == 0 ? miliraTicks : WalkFigures.PerfTicks;
                        frames[m].AddRange(turn);
                        turns[m].Add(Mean(turn));
                    }
                }
                report.AppendLine().AppendLine("### " + scene).AppendLine();
                report.AppendLine("| drawn by | frames | mean ms | FPS | median ms | p99 ms | turn means min..max | over none, ms | in its draw code, ms a frame | draws a frame | MB allocated a frame | GCs gen0/gen2 a minute | walking |");
                report.AppendLine("|---|---|---|---|---|---|---|---|---|---|---|---|---|");
                float none = Mean(frames[2]);
                for (int m = 0; m < 4; m++)
                {
                    List<float> f = frames[m];
                    f.Sort();
                    float mean = Mean(f);
                    double n = Math.Max(1, f.Count), minutes = Math.Max(0.001, mean * n / 60000.0);
                    report.AppendLine("| " + modes[m] + " | " + f.Count + " | " + mean.ToString("F2") + " | " + (1000f / mean).ToString("F1") + " | " + Pct(f, 0.5f).ToString("F2")
                        + " | " + Pct(f, 0.99f).ToString("F2") + " | " + turns[m].Min().ToString("F2") + ".." + turns[m].Max().ToString("F2")
                        + " | " + (mean - none).ToString("F2") + " | " + (drawerTicks[m] * 1000.0 / Stopwatch.Frequency / n).ToString("F2")
                        + " | " + (draws[m] / n).ToString("F1") + " | " + (bytes[m] / n / 1048576.0).ToString("F2")
                        + " | " + (gen0[m] / minutes).ToString("F0") + "/" + (gen2[m] / minutes).ToString("F0")
                        + " | " + ((float)(walking[m] / n / count)).ToStringPercent() + " |");
                }
                report.AppendLine();
            }
            Pause();
            WalkFigures.PerfMode = 0;
            WalkFigures.PerfAllowed = null;
            SettingsMod.Settings.outlineMode = outlineWas;
            MiliraTheirs(true);
            timer.UnpatchAll("M3AT.autotest.milira3d");
            Waylith.EngineWindow.TargetFrameRateOverride = null;
            Waylith.EngineWindow.SetVSyncMode(Waylith.Graphics.VSyncMode.VSync);
            Check("its prefix back on our DrawFigure", Harmony.GetPatchInfo(miliraOurs).Prefixes.Any(p => p.owner == MiliraBridge), "");
            oneView = false;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
        }
    }
}
#endif
