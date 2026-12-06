#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // gifs (gifs_camp, gifs_walk, gifs_melee, gifs_mine, gifs_firefight, gifs_duel, gifs_base): short takes for animated pictures (the Workshop page, Discord), each filmed
    // at once from two cameras that never move the player's view (Api.CaptureView): a perspective one turning slowly round
    // the action, as the freecam would see it, and IsoRim's isometric camera (orthographic, at its own isoPitch, looking
    // north as the game does). Run with --stills: the game is stepped a tick a frame and a frame of each camera taken every
    // GifEvery ticks, written as PNGs into gif_<take>_persp/ and gif_<take>_iso/ in the run's folder;
    // anim_scripts/gifs_from_frames.sh makes the GIFs. Photos draw the outline as the silhouette, not the screen-space one
    // (dev_notes/options.md).
    internal static partial class AutoTest
    {
        private const int GifEvery = 3;   // ticks a frame: 20 frames a second of game time
        private const int GifWidth = 960, GifHeight = 540;

        private static IEnumerator GifsTest(string only)
        {
            // Midday and a clear sky for every take.
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            foreach ((string name, Func<IEnumerator> take) in new (string, Func<IEnumerator>)[]
                { ("firefight", GifFirefight), ("duel", GifDuel), ("base", GifBase) })
            {
                if (only == null || only == name)
                {
                    IEnumerator run = take();
                    while (run.MoveNext())
                    {
                        yield return run.Current;
                    }
                }
            }
            if (only == null || only == "camp")
            {
                IEnumerator camp = PreviewTest(true);
                while (camp.MoveNext())
                {
                    yield return camp.Current;
                }
            }
            if (only == null || only == "walk")
            {
                IEnumerator walk = GifWalk();
                while (walk.MoveNext())
                {
                    yield return walk.Current;
                }
            }
            if (only == null || only == "mine")
            {
                IEnumerator mine = GifMine();
                while (mine.MoveNext())
                {
                    yield return mine.Current;
                }
            }
            if (only == null || only == "melee")
            {
                IEnumerator melee = GifMelee();
                while (melee.MoveNext())
                {
                    yield return melee.Current;
                }
            }
        }

        // A colonist jogging east across the patch, then sprinting back west (Walk is the slow amble: 5 cells in 5 s).
        private static IEnumerator GifWalk()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle + new IntVec3(-4, 0, 0), null);
            PreviewDress(pawn, ("Apparel_CollarShirt", "#e6d7b0"), ("Apparel_Pants", "#3b4f6e"), ("Apparel_Duster", "#7a4e2d"), ("Apparel_CowboyHat", "#4a3020"));
            HoldOthersAway(pawn);
            yield return WaitReal(4f);
            bool back = false;
            void Go(IntVec3 to, LocomotionUrgency urgency)
            {
                Job job = JobMaker.MakeJob(JobDefOf.Goto, to);
                job.locomotionUrgency = urgency;
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go(middle + new IntVec3(4, 0, 0), LocomotionUrgency.Jog);
            yield return GifTake("walk", () => pawn.DrawPos, 300, 0f, 40f, 3f, 1.8f, pawn, t =>
            {
                if (!back && pawn.Position.x >= middle.x + 4)
                {
                    back = true;
                    Go(middle + new IntVec3(-5, 0, 0), LocomotionUrgency.Sprint);
                }
            });
            Check("gifs walk: turned back", back, back ? "walked there, jogging back" : "never got there");
        }

        // A miner picking at a short granite face to its west, so it is side on to both cameras.
        private static IEnumerator GifMine()
        {
            ThingDef granite = DefDatabase<ThingDef>.GetNamedSilentFail("Granite");
            if (granite == null)
            {
                Check("gifs mine", false, "no Granite def");
                yield break;
            }
            ClearPatch();
            Thing rock = null;
            for (int dz = -1; dz <= 1; dz++)
            {
                Thing r = Spawn(ThingMaker.MakeThing(granite), middle + new IntVec3(-1, 0, dz));
                rock = dz == 0 ? r : rock;
            }
            map.designationManager.AddDesignation(new Designation(rock, DesignationDefOf.Mine));
            Pawn miner = NewPawn(middle, null);
            miner.skills.GetSkill(SkillDefOf.Mining).Level = 12;
            PreviewDress(miner, ("Apparel_BasicShirt", "#d8c690"), ("Apparel_Pants", "#5a4632"), ("Apparel_SimpleHelmet", null));
            HoldOthersAway(miner);
            yield return WaitReal(4f);
            Job job = JobMaker.MakeJob(JobDefOf.Mine, rock, 20000, true);
            job.playerForced = true;
            miner.jobs.StartJob(job, JobCondition.InterruptForced);
            yield return Ticks(30, "gif_mine", miner);
            Vector3 at = middle.ToVector3Shifted() + new Vector3(-0.4f, 0f, 0f);
            string kind = null;
            yield return GifTake("mine", () => at, 300, -30f, 30f, 3.8f, 1.5f, miner, t => kind = Field<string>(miner, "workKind") ?? kind);
            Check("gifs mine: with the pick", kind == "pickaxe", "work kind " + (kind ?? "none"));
        }

        // ---- combat ----

        private static Faction Raiders()
        {
            return Find.FactionManager.FirstFactionOfDef(FactionDefOf.Pirate) ?? Find.FactionManager.RandomEnemyFaction();
        }

        // A raider of that kind, as the game generates one (its own clothes and weapon), standing at a cell; a ranged one
        // given an assault rifle instead (a gunner can come with a flamethrower, whose jet covered the whole take), and ammo.
        private static Pawn NewRaider(string kind, IntVec3 at, bool ranged)
        {
            PawnKindDef def = DefDatabase<PawnKindDef>.GetNamedSilentFail(kind) ?? PawnKindDefOf.Colonist;
            Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(def, Raiders()));
            Spawn(pawn, at);
            ThingWithComps held = pawn.equipment.Primary;
            if (ranged && (held == null || held.def.defName != "Gun_AssaultRifle"))
            {
                pawn.equipment.DestroyAllEquipment();
                pawn.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named("Gun_AssaultRifle")));
            }
            GiveAmmo(pawn);
            return pawn;
        }

        // Kept shooting (or swinging) at the nearest standing foe, the job given again whenever it ended (a reload aside).
        private static void KeepAttacking(Pawn pawn, IEnumerable<Pawn> foes, bool melee)
        {
            if (pawn.Dead || pawn.Downed || !pawn.Spawned || pawn.CurJobDef?.defName == "ReloadWeapon")
            {
                return;
            }
            Pawn target = foes.Where(f => f.Spawned && !f.Dead && !f.Downed).OrderBy(f => f.Position.DistanceToSquared(pawn.Position)).FirstOrDefault();
            JobDef want = melee ? JobDefOf.AttackMelee : JobDefOf.AttackStatic;
            if (target == null || pawn.CurJobDef == want && pawn.CurJob.targetA.Thing == target)
            {
                return;
            }
            Job job = JobMaker.MakeJob(want, target);
            job.playerForced = true;
            job.expiryInterval = 100000;
            pawn.jobs.StartJob(job, JobCondition.InterruptForced);
        }

        // Two drafted colonists behind a row of sandbags shooting it out with two mercenaries behind theirs five cells north.
        // Who is hit (and downed) is the game's.
        private static IEnumerator GifFirefight()
        {
            ClearPatch();
            ThingDef bagsDef = DefDatabase<ThingDef>.GetNamedSilentFail("Sandbags");
            List<Thing> allBags = new List<Thing>();
            for (int x = -2; x <= 2; x++)
            {
                foreach (int z in new[] { 0, 5 })
                {
                    if (bagsDef != null)
                    {
                        Thing bags = ThingMaker.MakeThing(bagsDef, bagsDef.MadeFromStuff ? GenStuff.DefaultStuffFor(bagsDef) : null);
                        bags.SetFaction(z == 0 ? Faction.OfPlayer : Raiders());
                        allBags.Add(Spawn(bags, middle + new IntVec3(x, 0, z)));
                    }
                }
            }
            Note("gifs firefight: " + allBags.Count + " sandbags spawned (" + (bagsDef?.defName ?? "no def") + "), standing " + allBags.Count(t => t.Spawned)
                + " at " + string.Join(" ", allBags.Where(t => t.Spawned).Select(t => (t.Position - middle).ToString())));
            Pawn a = NewPawn(middle + new IntVec3(-1, 0, -1), "Gun_AssaultRifle");
            Pawn b = NewPawn(middle + new IntVec3(1, 0, -1), "Gun_SniperRifle");
            PreviewDress(a, ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", null), ("Apparel_AdvancedHelmet", null));
            PreviewDress(b, ("Apparel_CollarShirt", "#8a8f99"), ("Apparel_FlakPants", null), ("Apparel_FlakJacket", null), ("Apparel_SimpleHelmet", null));
            Pawn[] ours = { a, b };
            Pawn[] theirs = { NewRaider("Mercenary_Gunner", middle + new IntVec3(-1, 0, 6), true), NewRaider("Mercenary_Gunner", middle + new IntVec3(1, 0, 6), true) };
            HoldOthersAway(ours);
            foreach (Pawn p in ours)
            {
                GiveAmmo(p);
                p.drafter.Drafted = true;
            }
            yield return WaitReal(4f);
            Vector3 at = middle.ToVector3Shifted() + new Vector3(0.3f, 0f, 1.8f);
            int shots = 0;
            yield return GifTake("firefight", () => at, 330, 20f, 24f, 6.5f, 3.1f, null, t =>
            {
                foreach (Pawn p in ours)
                {
                    KeepAttacking(p, theirs, false);
                }
                foreach (Pawn p in theirs)
                {
                    KeepAttacking(p, ours, false);
                }
                shots += ours.Concat(theirs).Count(p => p.stances?.curStance is Stance_Warmup);
            }, 1f, 0f, 18f);
            Note("gifs firefight: sandbags standing at the end " + allBags.Count(t => t.Spawned));
            Check("gifs firefight: shooting", shots > 0, shots + " pawn-ticks aiming; downed " + ours.Concat(theirs).Count(p => p.Downed || p.Dead));
        }

        // A colonist with a longsword against a mercenary with its own melee weapon, both swinging at each other.
        private static IEnumerator GifDuel()
        {
            ClearPatch();
            Pawn ours = NewPawn(middle + new IntVec3(-1, 0, 0), "MeleeWeapon_LongSword");
            ours.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            PreviewDress(ours, ("Apparel_BasicShirt", "#e0d6c0"), ("Apparel_Pants", "#3b3550"), ("Apparel_Duster", "#6a2f2f"));
            Pawn theirs = NewRaider("Mercenary_Slasher", middle, false);
            HoldOthersAway(ours);
            ours.drafter.Drafted = true;
            yield return WaitReal(4f);
            Vector3 at = middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 0f);
            int swings = 0;
            yield return GifTake("duel", () => at, 270, 0f, 40f, 3.2f, 1.6f, ours, t =>
            {
                KeepAttacking(ours, new[] { theirs }, true);
                KeepAttacking(theirs, new[] { ours }, true);
                swings += Field<float>(ours, "strike") > 0f ? 1 : 0;
            });
            Check("gifs duel: both fighting", ours.CurJobDef == JobDefOf.AttackMelee || theirs.Downed || theirs.Dead,
                "ours " + (ours.CurJobDef?.defName ?? "none") + ", theirs " + (theirs.CurJobDef?.defName ?? "none") + (theirs.Downed ? " (downed)" : ""));
        }

        // ---- a base ----

        // readroom's furnished room (wood floor, walls on three sides open to the north, bookcase, lamp, end table, armchair,
        // a rose in a pot) with a dining table and chairs and a bed: one colonist eating a meal at the table, one sweeping
        // up dirt, one asleep in the bed. Seen from the open north side.
        private static IEnumerator GifBase()
        {
            ClearPatch();
            BuildReadingRoom();
            Thing table = Build("Table2x2c", ThingDefOf.WoodLog, new IntVec3(0, 0, 1), Rot4.North);
            Build("DiningChair", ThingDefOf.WoodLog, new IntVec3(0, 0, 0), Rot4.North);
            Build("DiningChair", ThingDefOf.WoodLog, new IntVec3(1, 0, 3), Rot4.South);
            Building_Bed bed = Build("Bed", ThingDefOf.Cloth, new IntVec3(3, 0, 3), Rot4.South) as Building_Bed;
            Pawn eater = NewPawn(middle + new IntVec3(-1, 0, 4), null);
            Pawn sweeper = NewPawn(middle + new IntVec3(-2, 0, 0), null);
            Pawn sleeper = NewPawn(middle + new IntVec3(2, 0, 2), null);
            PreviewDress(eater, ("Apparel_ShirtRuffle", "#f1ecdf"), ("Apparel_Pants", "#5a4a6e"));
            PreviewDress(sweeper, ("Apparel_BasicShirt", "#9cc0a8"), ("Apparel_Pants", "#4a4038"));
            PreviewDress(sleeper, ("Apparel_BasicShirt", "#d8c4e0"), ("Apparel_Pants", "#3a3a48"));
            HoldOthersAway(eater, sweeper, sleeper);
            Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(-2, 0, 4));
            List<Thing> dirt = new List<Thing>();
            ThingDef dirtDef = DefDatabase<ThingDef>.GetNamedSilentFail("Filth_Dirt");
            for (int x = -3; x <= -1 && dirtDef != null; x++)
            {
                for (int z = -2; z <= 0; z++)
                {
                    Filth f = (Filth)ThingMaker.MakeThing(dirtDef);
                    f.thickness = 3;
                    dirt.Add(Spawn(f, middle + new IntVec3(x, 0, z)));
                }
            }
            if (eater.needs.food != null)
            {
                eater.needs.food.CurLevel = 0.1f;
            }
            if (sleeper.needs.rest != null)
            {
                sleeper.needs.rest.CurLevel = 0.05f;
            }
            if (bed != null)
            {
                bed.TryGetComp<CompAssignableToPawn>()?.TryAssignPawn(sleeper);
                Job lay = JobMaker.MakeJob(JobDefOf.LayDown, bed);
                lay.playerForced = true;
                sleeper.jobs.StartJob(lay, JobCondition.InterruptForced);
            }
            Job eat = JobMaker.MakeJob(JobDefOf.Ingest, meal);
            eat.count = 1;
            eat.playerForced = true;
            eater.jobs.StartJob(eat, JobCondition.InterruptForced);
            void Sweep()
            {
                List<Thing> left = dirt.Where(d => d.Spawned).ToList();
                if (left.Count == 0 || sweeper.CurJobDef == JobDefOf.Clean)
                {
                    return;
                }
                Job clean = JobMaker.MakeJob(JobDefOf.Clean);
                foreach (Thing d in left)
                {
                    clean.AddQueuedTarget(TargetIndex.A, d);
                }
                clean.playerForced = true;
                sweeper.jobs.StartJob(clean, JobCondition.InterruptForced);
            }
            Sweep();
            yield return WaitReal(4f);
            yield return Ticks(120, "gif_base", eater);   // (the meal carried to the table)
            Vector3 at = middle.ToVector3Shifted() + new Vector3(0.5f, 0f, 1.5f);
            string sweptKind = null;
            yield return GifTake("base", () => at, 300, 180f, 40f, 6f, 3.2f, null, t =>
            {
                Sweep();
                sweptKind = Field<string>(sweeper, "workKind") ?? sweptKind;
            }, 0f, 180f, 22f);
            Check("gifs base: sweeping", sweptKind == "broom", "work kind " + (sweptKind ?? "none"));
            Check("gifs base: asleep in bed", sleeper.InBed(), "job " + (sleeper.CurJobDef?.defName ?? "none"));
            Note("gifs base: the eater's job " + (eater.CurJobDef?.defName ?? "none") + ", sitting " + (eater.Position.GetEdifice(map)?.def.defName ?? "on the floor"));
        }

        // A longsword swung at sandbags, side on (meleetiming's setup).
        private static IEnumerator GifMelee()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle + new IntVec3(-1, 0, 0), "MeleeWeapon_LongSword");
            pawn.skills.GetSkill(SkillDefOf.Melee).Level = 10;
            PreviewDress(pawn, ("Apparel_BasicShirt", "#c9c2b0"), ("Apparel_Pants", "#4a4038"), ("Apparel_PlateArmor", null));
            ThingDef bagsDef = DefDatabase<ThingDef>.GetNamedSilentFail("Sandbags") ?? ThingDefOf.Wall;
            Thing bags = ThingMaker.MakeThing(bagsDef, bagsDef.MadeFromStuff ? GenStuff.DefaultStuffFor(bagsDef) : null);
            bags.SetFaction(Faction.OfPlayer);
            bags = Spawn(bags, middle);
            HoldOthersAway(pawn);
            Hold(pawn);
            yield return WaitReal(4f);
            Job job = JobMaker.MakeJob(JobDefOf.AttackMelee, bags);
            job.playerForced = true;
            job.expiryInterval = 100000;
            pawn.jobs.StartJob(job, JobCondition.InterruptForced);
            Vector3 at = middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 0f);
            yield return GifTake("melee", () => at, 240, 0f, 40f, 3f, 1.5f, pawn, null);
            Check("gifs melee: still swinging", pawn.CurJobDef == JobDefOf.AttackMelee, "job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none"));
        }

        // One take: ticks game ticks, a frame from each camera every GifEvery. The perspective camera stands distance cells
        // from the focus (lifted to chest height), turning from yaw - sweep / 2 to yaw + sweep / 2 over the take; the
        // isometric one is orthoSize cells from the middle of the picture to its top, centred isoNorth cells north of the
        // focus (standing figures rise up the picture from their feet, so a group's middle is north of its feet's).
        // each (may be null) runs every tick, with the tick's number.
        private static IEnumerator GifTake(string name, Func<Vector3> focus, int ticks, float yaw, float sweep, float distance,
            float orthoSize, Pawn probe, Action<int> each, float isoNorth = 0f, float isoYaw = 0f, float pitch = 14f)
        {
            string persp = Path.Combine(outDir, "gif_" + name + "_persp"), iso = Path.Combine(outDir, "gif_" + name + "_iso");
            Directory.CreateDirectory(persp);
            Directory.CreateDirectory(iso);
            float isoPitch = Mathf.Clamp(IsoRim.IsoRimMod.Settings.isoPitch, 1f, 89f);
            int frames = 0;
            for (int t = 0; t < ticks; t++)
            {
                each?.Invoke(t);
                yield return Ticks(1, "gif_" + name, probe);
                if (t % GifEvery != 0)
                {
                    continue;
                }
                ClearMotes();
                ClearFlecks();
                PreviewAnimalsAway();
                Vector3 f = focus();
                float y = yaw + sweep * ((float)t / ticks - 0.5f);
                // The game's own view kept on the scene too: the map's drawing of what was built or cleared there (sandbags,
                // plants taken away) is only made again where that view looks, and the photos showed the old one.
                lookAt = f;
                lookYaw = y;
                Vector3 forward = new Vector3(Mathf.Sin(y * Mathf.Deg2Rad), 0f, Mathf.Cos(y * Mathf.Deg2Rad));
                Vector3 target = new Vector3(f.x, 0.6f, f.z);
                Vector3 eye = target - forward * (distance * Mathf.Cos(pitch * Mathf.Deg2Rad)) + Vector3.up * (distance * Mathf.Sin(pitch * Mathf.Deg2Rad));
                string file = "f" + frames.ToString("D4") + ".png";
                yield return Photo(Path.Combine(persp, file), IsoRim.ViewPose.FromEye(eye, y, pitch, 40f));
                yield return Photo(Path.Combine(iso, file), IsoRim.ViewPose.Orbit(new Vector3(f.x, 0f, f.z) + Quaternion.Euler(0f, isoYaw, 0f) * new Vector3(0f, 0f, isoNorth), isoYaw, isoPitch, false, orthoSize));
                frames++;
            }
            Note("gif " + name + ": " + frames + " frames a camera, every " + GifEvery + " ticks, in `gif_" + name + "_persp/` and `gif_" + name + "_iso/`");
        }

        private static IEnumerator Photo(string file, IsoRim.ViewPose pose)
        {
            bool done = false;
            bool asked = IsoRim.Api.CaptureView(map, pose, new IsoRim.CaptureViewOptions { Width = GifWidth, Height = GifHeight }, tex =>
            {
                if (tex != null)
                {
                    File.WriteAllBytes(file, tex.EncodeToPNG());
                    UnityEngine.Object.Destroy(tex);
                }
                done = true;
            });
            for (int i = 0; asked && i < 120 && !done; i++)
            {
                yield return null;
            }
        }
    }
}
#endif
