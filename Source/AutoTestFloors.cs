#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RimWorld;
using RimWorld.Planet;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // floorpose (2026-12-15; wants M3AT_ADD_MODS="peren.isorimprojectz"): the same pawns holding weapons on the ground and
    // then on an upper floor of IsoRim Project Z straight over the same spot, pictured alike, standing drafted and shooting
    // at a dummy on the ground. Project Z's floors are bands of the map's rows drawn lifted into place
    // (ProjectZ.Api.ToVirtual); a save played there (Comaro Tribe) showed drafted archers' elbows bent backwards upstairs.
    // The quick test's map is given an upper floor by a floor planner (Api 9) registered as the run starts; wooden slabs are
    // laid over the spot once the ground pictures are taken (before, they would be a ceiling over the ground row). Each pawn
    // is noted (WalkFigures.PoseNote, IsoRim's aim pitch) and pictured from the front and the side, from the same yaws and at
    // the same height over its own floor on both. Reached by reflection, so the DLL doesn't need Project Z.
    internal static partial class AutoTest
    {
        private static readonly string[] FloorWeapons = { "Bow_Great", "MeleeWeapon_Knife", "Gun_AssaultRifle", "Gun_Autopistol" };

        private static Type ProjectZApi
        {
            get { return GenTypes.GetTypeInAnyAssembly("ProjectZ.Api"); }
        }

        // From the static constructor, before the quick test's map is made: every map planned with two storeys.
        private static void PlanUpperFloor()
        {
            Type api = ProjectZApi;
            Type plan = GenTypes.GetTypeInAnyAssembly("ProjectZ.MapFloorPlan");
            if (api == null || plan == null)
            {
                Log.Warning(Tag + "floorpose: IsoRim Project Z isn't loaded (M3AT_ADD_MODS=\"peren.isorimprojectz\")");
                return;
            }
            MethodInfo make = typeof(AutoTest).GetMethod(nameof(TwoStoreys), BindingFlags.NonPublic | BindingFlags.Static).MakeGenericMethod(plan);
            Type func = typeof(Func<,>).MakeGenericType(typeof(MapParent), typeof(Nullable<>).MakeGenericType(plan));
            api.GetMethod("RegisterMapFloorPlanner").Invoke(null, new object[] { Delegate.CreateDelegate(func, make) });
            Log.Message(Tag + "floorpose: maps planned with an upper floor");
        }

        private static T? TwoStoreys<T>(MapParent parent) where T : struct
        {
            object plan = new T();
            typeof(T).GetField("floors").SetValue(plan, 2);
            return (T)plan;
        }

        // Pictures each pawn from in front (yaws: the camera's way for each, kept from the ground so the floor above is seen
        // alike; set from the drawn aim where missing) and its right side, at the same height over its own floor, and notes it.
        private static IEnumerator FloorShots(Type api, List<Pawn> pawns, string prefix, Dictionary<Pawn, float> yaws, Action keepShooting = null)
        {
            foreach (Pawn p in pawns)
            {
                int floor = (int)api.GetMethod("FloorOf", new[] { typeof(Thing) }).Invoke(null, new object[] { p });
                Vector3 at = p.DrawPos;
                object[] args = { p.DrawPos, 0f, map, null };
                if ((bool)api.GetMethod("ToVirtual").Invoke(null, args))
                {
                    at = (Vector3)args[3];
                }
                // Aiming, framed on its own aim as drawn each time (the two floors' aims differ by up to 20 degrees, and a gun
                // turned that far toward a camera looking down seemed to point down, its arm pulled in); else the yaw kept
                // from the ground.
                float yaw;
                float? aimed = WalkFigures.AimDrawnOf(p);
                if (aimed.HasValue)
                {
                    yaw = aimed.Value + 180f;
                }
                else if (!yaws.TryGetValue(p, out yaw))
                {
                    yaw = p.Rotation.AsAngle + 180f;
                    yaws[p] = yaw;
                }
                // Shooting: caught in its warm-up, so every aiming picture is of the same moment (a cool-down lays the shot's
                // kick on, the muzzle risen, and a ground shooter caught there aimed 7 degrees less low than one upstairs
                // caught warming up, though both were pitched the same).
                if (prefix.StartsWith("aim"))
                {
                    for (int t = 0; t < 400 && !(p.stances.curStance is Stance_Warmup && Field<float>(p, "aim") >= 0.99f); t++)
                    {
                        keepShooting?.Invoke();
                        yield return Ticks(1, "floorpose_warmup", null);
                    }
                    if (!(p.stances.curStance is Stance_Warmup && Field<float>(p, "aim") >= 0.99f))
                    {
                        Note(p.LabelShort + ": not caught warming up fully aimed (" + p.stances.curStance?.GetType().Name + ", aim " + Field<float>(p, "aim").ToString("F2") + ")");
                    }
                    args = new object[] { p.DrawPos, 0f, map, null };
                    at = (bool)api.GetMethod("ToVirtual").Invoke(null, args) ? (Vector3)args[3] : p.DrawPos;
                    aimed = WalkFigures.AimDrawnOf(p);
                    yaw = aimed.HasValue ? aimed.Value + 180f : yaw;
                }
                lookAt = at;
                lookHeight = at.y + 0.6f;
                lookYaw = yaw;
                yield return null;
                yield return null;
                string name = prefix + (floor > 0 ? "upper_" : "ground_") + p.equipment.Primary?.def.defName;
                Note(name + ": " + p.LabelShort + " on floor " + floor + " at " + p.Position + ", drawn at " + at + ", job " + (p.CurJobDef != null ? p.CurJobDef.defName : "none")
                    + ", stance " + (p.stances.curStance != null ? p.stances.curStance.GetType().Name : "null")
                    + ", IsoRim's aim pitch at the hands " + IsoRim.Api.AimPitch(p, 0.6f).ToString("F1") + "\n  - " + WalkFigures.PoseNote(p));
                yield return Shot(name);
                // M3AT_FLOOR_ROUND=1: aiming, also eight pictures round it, every 45 degrees from the framing yaw (no tick runs
                // between pictures in stills, so all are the same moment), to match a view of another run whatever its aim.
                if (prefix.StartsWith("aim") && LaunchEnv.Get("M3AT_FLOOR_ROUND") == "1")
                {
                    bool oneWas = oneView;
                    oneView = true;
                    for (int k = 0; k < 8; k++)
                    {
                        lookYaw = yaw + 45f * k;
                        yield return Shot(name + "_r" + (45 * k).ToString("000"));
                    }
                    oneView = oneWas;
                    lookYaw = yaw;
                }
            }
        }

        // Drafted and standing still (settled), then shooting at the dummy (CE's guns given ammo and time to reload).
        private static IEnumerator FloorPhase(Type api, List<Pawn> pawns, List<Pawn> dummyBox, Dictionary<Pawn, float> standYaws, Dictionary<Pawn, float> aimYaws)
        {
            foreach (Pawn p in pawns)
            {
                p.jobs.StopAll();
                p.drafter.Drafted = true;
                p.drafter.FireAtWill = false;
                p.Rotation = Rot4.East;
            }
            yield return Ticks(120, "floorpose_settle", null);
            yield return FloorShots(api, pawns, "", standYaws);
            List<Pawn> shooters = pawns.FindAll(p => p.equipment.Primary != null && p.equipment.Primary.def.IsRangedWeapon);
            foreach (Pawn p in shooters)
            {
                GiveAmmo(p);   // (again upstairs: the ground phase used CE's ammo up)
            }
            for (int t = 0; t < 150; t++)   // (CE's guns reload first)
            {
                Pawn dummy = LiveDummy(dummyBox);
                ShowHeal(dummy);
                if (dummy.Spawned && dummy.CurJobDef != JobDefOf.Wait)
                {
                    Hold(dummy);
                }
                foreach (Pawn p in shooters)
                {
                    ShowHeal(p);
                    if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon")
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, dummy);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                }
                yield return Ticks(3, "floorpose_aim", null);
            }
            yield return FloorShots(api, shooters, "aim_", aimYaws, () => KeepShooting(shooters, dummyBox));
            // Shooting on, stood up (no cover crouch), as an archer upstairs stood in the Comaro Tribe save.
            WalkFigures.NoCoverForTest = true;
            foreach (Pawn p in shooters)
            {
                GiveAmmo(p);
            }
            for (int t = 0; t < 60; t++)
            {
                Pawn dummy = LiveDummy(dummyBox);
                ShowHeal(dummy);
                foreach (Pawn p in shooters)
                {
                    ShowHeal(p);
                    if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon")
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, dummy);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                }
                yield return Ticks(3, "floorpose_aim_standing", null);
            }
            Pawn last = dummyBox[0];
            Note("dummy: spawned " + last.Spawned + ", dead " + last.Dead + ", downed " + last.Downed + ", replaced " + dummiesMade + " times so far");
            yield return FloorShots(api, shooters, "aimstand_", aimYaws, () => KeepShooting(shooters, dummyBox));
            // On the ground, again aimed as far down as upstairs (M3AT_FLOOR_PITCH, -9 by default, about what the upstairs
            // row is given): whether the arms go wrong with the aim pitched down alone, floors or not.
            int floorNow = (int)api.GetMethod("FloorOf", new[] { typeof(Thing) }).Invoke(null, new object[] { shooters[0] });
            if (floorNow == 0)
            {
                float down;
                WalkFigures.PitchForTest = float.TryParse(LaunchEnv.Get("M3AT_FLOOR_PITCH"), out down) ? down : -9f;
                for (int t = 0; t < 40; t++)
                {
                    Pawn dummy = LiveDummy(dummyBox);
                    ShowHeal(dummy);
                    foreach (Pawn p in shooters)
                    {
                        ShowHeal(p);
                        if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon")
                        {
                            Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, dummy);
                            job.playerForced = true;
                            p.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                    }
                    yield return Ticks(3, "floorpose_aim_pitched", null);
                }
                Note("aim pitch forced to " + WalkFigures.PitchForTest.Value.ToString("F1") + " on the ground");
                yield return FloorShots(api, shooters, "aimpitch_", aimYaws, () => KeepShooting(shooters, dummyBox));
                WalkFigures.PitchForTest = null;
            }
            WalkFigures.NoCoverForTest = false;
        }

        private static int dummiesMade;

        // Every shooter kept shooting at a live dummy (orders given again as a shot or reload ends), all kept alive.
        private static void KeepShooting(List<Pawn> shooters, List<Pawn> dummyBox)
        {
            Pawn dummy = LiveDummy(dummyBox);
            ShowHeal(dummy);
            if (dummy.Spawned && dummy.CurJobDef != JobDefOf.Wait)
            {
                Hold(dummy);
            }
            foreach (Pawn p in shooters)
            {
                ShowHeal(p);
                if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon")
                {
                    Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, dummy);
                    job.playerForced = true;
                    p.jobs.StartJob(job, JobCondition.InterruptForced);
                }
            }
        }

        // The dummy shot at, a new one in the same spot once the last is dead (or gone).
        private static Pawn LiveDummy(List<Pawn> box)
        {
            Pawn d = box[0];
            if (d == null || d.Dead || !d.Spawned)
            {
                d = NewRaider("Mercenary_Gunner", middle + new IntVec3(0, 0, -9), false);
                d.equipment.DestroyAllEquipment();
                Hold(d);
                box[0] = d;
                dummiesMade++;
            }
            return d;
        }

        private static IEnumerator FloorPoseTest()
        {
            Type api = ProjectZApi;
            if (api == null)
            {
                Note("FAIL floorpose: IsoRim Project Z isn't loaded");
                yield break;
            }
            int count = (int)api.GetMethod("FloorCount").Invoke(null, new object[] { map });
            Note("map floors: " + count);
            if (count < 2)
            {
                Note("FAIL floorpose: the map has no upper floor (the planner wasn't asked?)");
                yield break;
            }
            // (M3AT_FLOOROPTS: Settings fields by name for the run, put back at the end, e.g. gpuSkinning=false)
            Dictionary<FieldInfo, object> optionsWere = SetTestOptions("M3AT_FLOOROPTS");
            ClearPatch();
            object[] slabArgs = { ThingDefOf.WoodLog, null };
            TerrainDef slab = (bool)api.GetMethod("TryGetFloorFor").Invoke(null, slabArgs) ? (TerrainDef)slabArgs[1] : null;
            Note("slab: " + (slab != null ? slab.defName : "none"));
            MethodInfo onFloor = api.GetMethod("CellOnFloor");
            List<Pawn> pawns = new List<Pawn>();
            List<IntVec3> spots = new List<IntVec3>();
            for (int i = 0; i < FloorWeapons.Length; i++)
            {
                IntVec3 spot = middle + new IntVec3(-6 + 4 * i, 0, 0);   // (4 apart: the front camera, 2.6 cells off, clear of the next one)
                spots.Add(spot);
                Pawn p = NewPawn(spot, FloorWeapons[i]);
                pawns.Add(p);
            }
            HoldOthersAway(pawns.ToArray());
            List<Pawn> dummyBox = new List<Pawn> { null };
            LiveDummy(dummyBox);
            api.GetMethod("SetViewedFloor").Invoke(null, new object[] { 1 });
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight, yawWas = lookYaw;
            lookPitch = 10f;
            lookDistance = 2.6f;
            Dictionary<Pawn, float> standYaws = new Dictionary<Pawn, float>(), aimYaws = new Dictionary<Pawn, float>();
            yield return FloorPhase(api, pawns, dummyBox, standYaws, aimYaws);
            // The same pawns moved straight up onto slabs over the same spots.
            for (int i = 0; i < pawns.Count; i++)
            {
                IntVec3 up = (IntVec3)onFloor.Invoke(null, new object[] { spots[i], 1, map });
                if (slab != null)
                {
                    foreach (IntVec3 c in GenRadial.RadialCellsAround(up, 1.5f, true))
                    {
                        if (c.InBounds(map))
                        {
                            map.terrainGrid.SetTerrain(c, slab);
                        }
                    }
                }
                pawns[i].jobs.StopAll();
                pawns[i].Position = up;
                pawns[i].Notify_Teleported();
            }
            yield return FloorPhase(api, pawns, dummyBox, standYaws, aimYaws);
            lookPitch = pitchWas;
            lookDistance = distanceWas;
            lookHeight = heightWas;
            lookYaw = yawWas;
            api.GetMethod("SetViewedFloor").Invoke(null, new object[] { 0 });
            PutTestOptionsBack(optionsWere);
        }
    }
}
#endif
