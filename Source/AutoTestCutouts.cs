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
    // cutposes and cutanims (2026-12-08): pawns photographed for cut-outs on a transparent background, stills for the
    // Workshop thumbnail and animations (running, shooting, talking, a sword swing). Run as a video (the default, not
    // --stills): each game tick then gets exactly a tick of frame time and the time is frozen between ticks, so nothing
    // moves between the pictures of one moment.
    //
    // Each moment is photographed offscreen (Api.CaptureView) once with everyone, then once for each subject with that
    // subject left out (CaptureViewOptions.FirstPersonPawn: IsoRim skips drawing that person in the photo, as its first
    // person does, without despawning them, so the pose, job and animation go on as if nothing happened). The pawn is what
    // differs between the pair; anim_scripts/cutout_frames.py cuts it out. The ground round the scene is laid with one
    // even carpet (CutGround), so the difference has a plain floor behind it to work with.
    //
    // cutposes: each scene (a pose: aiming, swinging, running, sitting at a campfire, felling, mining, chatting) with a
    // cast of different looks (genders, body types, ages, xenotypes, outfits, hair), photographed at CutPoseWidth from two
    // three-quarter sides at several moments, into cutpose_<scene>/. cutanims (cutanims_run, _shoot, _talk, _swing):
    // a frame every CutAnimEvery ticks at CutAnimWidth into cutanim_<take>/, the camera following the pawn where it moves.
    internal static partial class AutoTest
    {
        private const int CutPoseWidth = 2560, CutPoseHeight = 1440;
        private const int CutAnimWidth = 1280, CutAnimHeight = 720;

        // The animation frames' size: M3AT_CUT_ANIM_SIZE=<w>x<h> (1920x1080 for the animated lineup), else CutAnimWidth.
        private static Vector2Int CutAnimSize()
        {
            string v = LaunchEnv.Get("M3AT_CUT_ANIM_SIZE");
            string[] wh = v?.Split('x');
            return wh != null && wh.Length == 2 && int.TryParse(wh[0], out int w) && int.TryParse(wh[1], out int h) && w >= 16 && h >= 16
                ? new Vector2Int(Mathf.Min(w, 4096), Mathf.Min(h, 4096)) : new Vector2Int(CutAnimWidth, CutAnimHeight);
        }
        private const int CutAnimEvery = 2;   // ticks a frame: 30 frames a second of game time

        // M3AT_CUT_ANIM_EVERY=1: a frame every tick (60 a second), for takes to be played slowed down and still smooth.
        private static int CutEvery()
        {
            return int.TryParse(LaunchEnv.Get("M3AT_CUT_ANIM_EVERY"), out int n) && n >= 1 && n <= 10 ? n : CutAnimEvery;
        }
        private const float CutFov = 40f;

        // One look: who the pawn is and what it wears and holds. Colours are #rrggbb (null: as made).
        private sealed class CutLook
        {
            public Gender gender = Gender.Female;
            public string body;           // BodyTypeDef name (null: the gender's own)
            public int age = 25;
            public string xenotype;       // null: baseliner
            public string hair;
            public string hairColour;
            public string skin;           // only for baseliners (a xenotype's skin genes are kept) ..
            public bool skinAlways;       // .. unless this is set
            public string beard;
            public (string, string)[] wear = new (string, string)[0];
            public string weapon;
        }

        private sealed class CutScene
        {
            public string name;
            public Pawn[] subjects;
            public Func<Vector3> focus;
            public Action<int> each;      // every tick, with the take's tick
            public float[] yaws = { -25f, 25f };
            public float distance = 3.3f, pitch = 16f, height = 0.65f;
            public int settle = 60;       // ticks before the first picture (a job under way, an aim drawn)
            public Func<bool> ready;      // and then until this holds (at most CutReadyMost ticks more): a reload done, the aim up
        }

        private static IEnumerator CutPosesTest(string only)
        {
            if (only == null || only.Length == 0)
            {
                only = null;
            }
            CutDaylight();
            foreach ((string name, Func<CutScene> make) in CutPoseScenes())
            {
                if (only != null && only != name)
                {
                    continue;
                }
                CutScene scene = make();
                if (scene == null)
                {
                    continue;
                }
                IEnumerator run = CutPoses(scene, 8, 15);
                while (run.MoveNext())
                {
                    yield return run.Current;
                }
            }
            CutEnd();
        }

        private static IEnumerator CutAnimsTest(string only)
        {
            CutDaylight();
            foreach ((string name, Func<CutScene> make, int ticks) in new (string, Func<CutScene>, int)[]
                { ("run", CutSceneRunAnim, 100), ("shoot", () => CutSceneShoot(false), 240), ("talk", CutSceneTalk, 330), ("swing", () => CutSceneSwing(false), 200),
                  // (for the animated lineup: the rest of b_lineup's cast, each from its still's side)
                  ("runchild", CutSceneRunChild, 150), ("carry", CutSceneCarry, 220), ("revolver", CutSceneRevolver, 240), ("spear", CutSceneSpear, 200),
                  // (more candidates for the animated thumbnail, 2026-12-08)
                  ("chop", CutSceneChop, 240), ("mine", CutSceneMine, 240), ("cook", CutSceneCook, 240),
                  ("bow", CutSceneBow, 300), ("punch", CutScenePunch, 200), ("marine", CutSceneMarine, 240) })
            {
                if (only != null && only != name)
                {
                    continue;
                }
                CutScene scene = make();
                if (scene == null)
                {
                    continue;
                }
                IEnumerator run = CutAnim(scene, ticks);
                while (run.MoveNext())
                {
                    yield return run.Current;
                }
            }
            CutEnd();
        }

        private static (string, Func<CutScene>)[] CutPoseScenes()
        {
            return new (string, Func<CutScene>)[]
            {
                ("aimrifle", () => CutSceneShoot(true)),
                ("aimrevolver", CutSceneRevolver),
                ("swing", () => CutSceneSwing(true)),
                ("spear", CutSceneSpear),
                ("run", CutSceneRunChild),
                ("talk", CutSceneTalk),
                ("cook", CutSceneCook),
                ("chop", CutSceneChop),
                ("mine", CutSceneMine),
                ("stand", CutSceneStand),
                ("carry", CutSceneCarry),
            };
        }

        // ---- the scenes ----

        // A hulking soldier with an assault rifle shooting at sandbags off to the south-east (towards the camera's side).
        private static CutScene CutSceneShoot(bool still)
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, body = "Hulk", age = 34, hair = "Recruit", hairColour = "#3a2a1e", skin = "#e0b896", beard = "Scruffy",
                wear = new[] { ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", null), ("Apparel_AdvancedHelmet", null) },
                weapon = "Gun_AssaultRifle",
            });
            Thing target = CutTarget(new IntVec3(10, 0, still ? -2 : 0));
            p.drafter.Drafted = true;
            return new CutScene
            {
                name = still ? "aimrifle" : "shoot",
                subjects = new[] { p },
                focus = () => p.DrawPos,
                each = t => CutShootAt(p, target),
                ready = () => CutAiming(p),
                yaws = still ? new[] { -30f, 0f } : new[] { -30f },
                pitch = 8f,
                settle = 90,
            };
        }

        // An older, heavier man in a duster and cowboy hat with a revolver, shooting off to the south-west.
        private static CutScene CutSceneRevolver()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, body = "Fat", age = 61, hair = "Elder", hairColour = "#bdb6ad", skin = "#c99a78", beard = "Moustache",
                wear = new[] { ("Apparel_CollarShirt", "#d9c89a"), ("Apparel_Pants", "#4a3a2e"), ("Apparel_Duster", "#8a5a34"), ("Apparel_CowboyHat", "#4a3020") },
                weapon = "Gun_Revolver",
            });
            Thing target = CutTarget(new IntVec3(-10, 0, -2));
            p.drafter.Drafted = true;
            return new CutScene { name = "aimrevolver", subjects = new[] { p }, focus = () => p.DrawPos, each = t => CutShootAt(p, target), ready = () => CutAiming(p), yaws = new[] { 30f, 0f }, pitch = 8f, settle = 90 };
        }

        // A Yttakin (fur, ears, tail) with a longsword hacking at sandbags to its east.
        private static CutScene CutSceneSwing(bool still)
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, age = 27, xenotype = "Yttakin", hair = "Bob", hairColour = "#d8d0c0",
                wear = new[] { ("Apparel_BasicShirt", "#e6dcc6"), ("Apparel_Pants", "#3b3550"), ("Apparel_Jacket", "#7a2f34") },
                weapon = "MeleeWeapon_LongSword",
            });
            p.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            Thing bags = CutTarget(new IntVec3(1, 0, 0));
            return new CutScene
            {
                name = "swing",
                subjects = new[] { p },
                focus = () => p.DrawPos + new Vector3(0.25f, 0f, 0f),
                each = t => CutMeleeAt(p, bags),
                yaws = still ? new[] { -30f, 0f } : new[] { -30f },
            };
        }

        // A Highmate in tribal wear and a war veil with a spear, at sandbags to its west.
        private static CutScene CutSceneSpear()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, age = 23, xenotype = "Highmate", hair = "Long", hairColour = "#2a1c18",
                skin = "#62a6d8", skinAlways = true,   // (the blue the night's still had; a Highmate given its genes after generating came out pale)
                wear = new[] { ("Apparel_TribalA", "#b08a5a"), ("Apparel_WarVeil", "#8c2f2a") },
                weapon = "MeleeWeapon_Spear",
            });
            p.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            Thing bags = CutTarget(new IntVec3(-1, 0, 0));
            return new CutScene { name = "spear", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(-0.25f, 0f, 0f), each = t => CutMeleeAt(p, bags), yaws = new[] { 30f, 0f } };
        }

        // A child sprinting back and forth across the carpet; the camera keeps up.
        private static CutScene CutSceneRunChild()
        {
            CutGround(12, 4);
            Pawn p = CutPawn(middle + new IntVec3(-10, 0, 0), new CutLook   // (from the far west: the slowed take wants 150 ticks of running east)
            {
                gender = Gender.Female, age = 9, hair = "Pigtails", hairColour = "#c8682e", skin = "#f2d2b6",
                wear = new[] { ("Apparel_KidShirt", "#f0c040"), ("Apparel_KidPants", "#3d6fa8") },
            });
            return CutRunner(p, "run");
        }

        // A grown runner for the animation: a woman in a shirt, trousers and a scarf-coloured cape, sprinting east.
        private static CutScene CutSceneRunAnim()
        {
            CutGround(12, 4);
            Pawn p = CutPawn(middle + new IntVec3(-8, 0, 0), new CutLook
            {
                gender = Gender.Female, age = 24, hair = "Ponytails", hairColour = "#6a3a1e", skin = "#f0cfb0",
                wear = new[] { ("Apparel_CollarShirt", "#e8e0d0"), ("Apparel_Pants", "#33445e"), ("Apparel_Jacket", "#3d8a6e") },
            });
            CutScene s = CutRunner(p, "run");
            s.yaws = new[] { -30f };
            s.settle = 25;
            return s;
        }

        // (the ground laid first: CutGround clears the patch, taking away what was spawned before)
        private static CutScene CutRunner(Pawn p, string name)
        {
            bool east = true;
            void Go()
            {
                Job job = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(east ? 9 : -9, 0, 0));
                job.locomotionUrgency = LocomotionUrgency.Sprint;
                job.playerForced = true;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go();
            return new CutScene
            {
                name = name,
                subjects = new[] { p },
                focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Goto)
                    {
                        east = !east;
                        Go();
                    }
                },
                settle = 20,
            };
        }

        // Two chatting face to face: a slight woman in a dress (M3AT Apparel's if loaded) and an Impid in marine armour
        // with a charge rifle on his back. They take turns talking (WalkFigures.TalkTestPawn), each turn opened with a
        // chitchat (the wave, the glance, the mouths).
        private static CutScene CutSceneTalk()
        {
            CutGround(10, 5);
            bool dress = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Dress") != null;
            Pawn a = CutPawn(middle + new IntVec3(-1, 0, 0), new CutLook
            {
                gender = Gender.Female, body = "Thin", age = 21, hair = "Ponytails", hairColour = "#b8472c", skin = "#f6dcc4",
                wear = dress ? new[] { ("Apparel_Dress", "#7f5aa8"), ("Apparel_Tights", "#2a2a33") }
                    : new[] { ("Apparel_ShirtRuffle", "#f1ecdf"), ("Apparel_Pants", "#5a4a6e") },
            });
            Pawn b = CutPawn(middle + new IntVec3(1, 0, 0), new CutLook
            {
                gender = Gender.Male, age = 29, xenotype = "Impid", hair = "Mohawk", hairColour = "#1c1c22",
                wear = new (string, string)[] { ("Apparel_PowerArmor", null) },
                weapon = "Gun_ChargeRifle",
            });
            Hold(a);
            Hold(b);
            int turn = -1;
            return new CutScene
            {
                name = "talk",
                subjects = new[] { a, b },
                focus = () => (a.DrawPos + b.DrawPos) / 2f,
                each = t =>
                {
                    a.Rotation = Rot4.East;
                    b.Rotation = Rot4.West;
                    int now = t / 150;
                    if (now != turn)
                    {
                        turn = now;
                        Pawn talker = turn % 2 == 0 ? a : b;
                        WalkFigures.TalkTestPawn = talker.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                        talker.interactions.TryInteractWith(talker == a ? b : a, InteractionDefOf.Chitchat);
                    }
                },
                yaws = new[] { -12f, 12f },
                distance = 4f,
                settle = 30,
            };
        }

        // A Sanguophage cook sat at a campfire to its east, roasting (the stick), side on to the camera.
        private static CutScene CutSceneCook()
        {
            CutGround(10, 5);
            ThingDef fireDef = ThingDef.Named("Campfire");
            IntVec3 firePos = middle + new IntVec3(1, 0, 0);
            Rot4 fireRot = Rot4.South;
            foreach (Rot4 r in new[] { Rot4.North, Rot4.South, Rot4.East, Rot4.West })
            {
                if (ThingUtility.InteractionCellWhenAt(fireDef, firePos, r, map).x < firePos.x)
                {
                    fireRot = r;
                }
            }
            Thing fire = ThingMaker.MakeThing(fireDef, fireDef.MadeFromStuff ? GenStuff.DefaultStuffFor(fireDef) : null);
            fire.SetFaction(Faction.OfPlayer);
            fire = Spawn(fire, firePos, fireRot);
            fire.TryGetComp<CompRefuelable>()?.Refuel(50f);
            Thing raw = ThingMaker.MakeThing(ThingDef.Named("RawPotatoes"));
            raw.stackCount = 75;
            Spawn(raw, firePos + new IntVec3(0, 0, 1));
            Bill_Production bill = (Bill_Production)DefDatabase<RecipeDef>.GetNamed("CookMealSimple").MakeNewBill();
            bill.repeatCount = 10;
            ((IBillGiver)fire).BillStack.AddBill(bill);
            WorkGiverDef giver = DefDatabase<WorkGiverDef>.AllDefsListForReading.FirstOrDefault(wg => typeof(WorkGiver_DoBill).IsAssignableFrom(wg.giverClass)
                && wg.fixedBillGiverDefs != null && wg.fixedBillGiverDefs.Contains(fireDef) && wg.workType != null && wg.workType.defName == "Cooking");
            Pawn p = null;
            for (int i = 0; i < 20; i++)
            {
                p = CutPawn(fire.InteractionCell, new CutLook
                {
                    gender = Gender.Female, age = 32, xenotype = "Sanguophage", hair = "FancyBun", hairColour = "#1e1a22",
                    wear = new[] { ("Apparel_CollarShirt", "#b8473c"), ("Apparel_Pants", "#2e2e3a"), ("Apparel_Jacket", "#2f3a52") },
                });
                if (giver == null || !p.WorkTypeIsDisabled(giver.workType))
                {
                    break;
                }
                p.Destroy();
            }
            if (p.needs.food != null)
            {
                p.needs.food.CurLevel = 1f;
            }
            return new CutScene
            {
                name = "cook",
                subjects = new[] { p },
                focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.DoBill && giver != null)
                    {
                        Job job = ((WorkGiver_Scanner)giver.Worker).JobOnThing(p, fire, true);
                        if (job != null)
                        {
                            job.playerForced = true;
                            p.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                    }
                },
                yaws = new[] { -30f, 0f },
                height = 0.5f,
                settle = 300,
            };
        }

        // A Neanderthal in tribal wear and headdress felling a tree to its west with the axe.
        private static CutScene CutSceneChop()
        {
            CutGround(10, 5);
            IntVec3 treeAt = middle + new IntVec3(-1, 0, 0);
            Plant tree = PreviewTree(treeAt);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, age = 41, xenotype = "Neanderthal", hair = "Primal", hairColour = "#4a2e1c", beard = "Full",
                wear = new[] { ("Apparel_TribalA", "#8a6a44"), ("Apparel_TribalHeaddress", null) },
            });
            p.skills.GetSkill(SkillDefOf.Plants).Level = 0;
            return new CutScene
            {
                name = "chop",
                subjects = new[] { p },
                focus = () => p.DrawPos + new Vector3(-0.25f, 0f, 0f),
                each = t =>
                {
                    if (tree == null || tree.Destroyed)
                    {
                        tree = PreviewTree(treeAt);
                    }
                    if (tree != null && p.CurJobDef != JobDefOf.CutPlant)
                    {
                        Job chop = JobMaker.MakeJob(JobDefOf.CutPlant, tree);
                        chop.playerForced = true;
                        p.jobs.StartJob(chop, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { 30f, 0f },
            };
        }

        // A thin young miner in a helmet picking at granite to its west.
        private static CutScene CutSceneMine()
        {
            ThingDef granite = DefDatabase<ThingDef>.GetNamedSilentFail("Granite");
            if (granite == null)
            {
                Note("cutposes: no Granite def, mine left out");
                return null;
            }
            CutGround(10, 5);
            Thing rock = null;
            for (int dz = 0; dz <= 1; dz++)   // (not south of it: from the camera's side the face hid the miner)
            {
                Thing r = Spawn(ThingMaker.MakeThing(granite), middle + new IntVec3(-1, 0, dz));
                rock = dz == 0 ? r : rock;
            }
            map.designationManager.AddDesignation(new Designation(rock, DesignationDefOf.Mine));
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, body = "Thin", age = 22, hair = "Mop", hairColour = "#d8b060", skin = "#8a5e40",
                wear = new[] { ("Apparel_BasicShirt", "#d8c690"), ("Apparel_Pants", "#5a4632"), ("Apparel_SimpleHelmet", null) },
            });
            p.skills.GetSkill(SkillDefOf.Mining).Level = 12;
            Job job = JobMaker.MakeJob(JobDefOf.Mine, rock, 20000, true);
            job.playerForced = true;
            p.jobs.StartJob(job, JobCondition.InterruptForced);
            return new CutScene { name = "mine", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(-0.25f, 0f, 0f), yaws = new[] { 30f, 0f } };
        }

        // A woman in a parka and tuque, drafted with a sniper rifle held at the ready, standing (the idle).
        private static CutScene CutSceneStand()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, body = "Female", age = 38, xenotype = "Hussar", hair = "Wavy", hairColour = "#e8d8a0",
                wear = new[] { ("Apparel_BasicShirt", "#c8d0d8"), ("Apparel_Pants", "#3a4048"), ("Apparel_Parka", "#c04848"), ("Apparel_Tuque", "#2f6b5e") },
                weapon = "Gun_SniperRifle",
            });
            p.drafter.Drafted = true;
            return new CutScene { name = "stand", subjects = new[] { p }, focus = () => p.DrawPos, ready = () => p.CurJobDef?.defName != "ReloadWeapon", yaws = new[] { -25f, 25f }, pitch = 8f, settle = 90 };
        }

        // A rescuer carrying a downed (anaesthetised) Genie to a bed nine cells east, the camera keeping up (the old
        // preview's carry). Leaving the carrier out of a photo leaves out who it carries too (drawn by the carrier).
        private static CutScene CutSceneCarry()
        {
            CutGround(12, 4);
            Building_Bed bed = Build("Bed", ThingDefOf.Cloth, new IntVec3(10, 0, 0), Rot4.South) as Building_Bed;
            Pawn carrier = CutPawn(middle + new IntVec3(-7, 0, 0), new CutLook
            {
                gender = Gender.Male, age = 30, hair = "Rockstar", hairColour = "#2b2b30", skin = "#d8a888",
                wear = new[] { ("Apparel_CollarShirt", "#c8c0b0"), ("Apparel_FlakPants", null), ("Apparel_FlakJacket", null), ("Apparel_SimpleHelmet", null) },
            });
            Pawn downed = CutPawn(middle + new IntVec3(-6, 0, 0), new CutLook
            {
                gender = Gender.Female, age = 22, xenotype = "Genie", hair = "Fringe", hairColour = "#e0a060",
                wear = new[] { ("Apparel_BasicShirt", "#7fa8d8"), ("Apparel_Pants", "#40404a") },
            });
            downed.health.AddHediff(HediffDefOf.Anesthetic);
            if (bed == null)
            {
                Note("cutposes carry: no bed");
                return null;
            }
            bool started = false;
            return new CutScene
            {
                name = "carry",
                subjects = new[] { carrier },
                focus = () => DrawnAt(carrier),
                each = t =>
                {
                    if (!started && downed.Downed)
                    {
                        started = true;
                        Job job = JobMaker.MakeJob(JobDefOf.Rescue, downed, bed);
                        job.count = 1;
                        job.playerForced = true;
                        carrier.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                ready = () => carrier.carryTracker.CarriedThing == downed && carrier.pather.Moving,
                yaws = new[] { -30f, 20f },
                settle = 10,
            };
        }

        // A tribal archer with a recurve bow loosing at sandbags ten cells east (the bow's draw, nock and loose).
        private static CutScene CutSceneBow()
        {
            CutGround(12, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, age = 26, hair = "BraidedKnot", hairColour = "#5a2e18", skin = "#c88e64",
                wear = new[] { ("Apparel_TribalA", "#9a7448"), ("Apparel_TribalHeaddress", null) },
                weapon = "Bow_Recurve",
            });
            p.skills.GetSkill(SkillDefOf.Shooting).Level = 10;
            Thing target = CutTarget(new IntVec3(10, 0, -1));
            p.drafter.Drafted = true;
            return new CutScene
            {
                name = "bow", subjects = new[] { p }, focus = () => p.DrawPos, each = t => CutShootAt(p, target),
                ready = () => p.CurJobDef == JobDefOf.AttackStatic, yaws = new[] { -30f, 0f }, pitch = 8f, settle = 60,
            };
        }

        // A hulking brawler punching sandbags bare-handed.
        private static CutScene CutScenePunch()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, body = "Hulk", age = 31, xenotype = "Dirtmole", hair = "Spikes", hairColour = "#c8a050", beard = "Stubble",
                wear = new[] { ("Apparel_BasicShirt", "#3a3a40"), ("Apparel_Pants", "#5a4a38") },
            });
            p.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            Thing bags = CutTarget(new IntVec3(1, 0, 0));
            return new CutScene
            {
                name = "punch", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.25f, 0f, 0f), each = t => CutMeleeAt(p, bags),
                yaws = new[] { -30f, 0f },
            };
        }

        // A woman in marine (power) armour, helmet off, firing a charge rifle west.
        private static CutScene CutSceneMarine()
        {
            CutGround(12, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, body = "Female", age = 33, hair = "Bob", hairColour = "#e8e0d8", skin = "#f0d0b8",
                wear = new (string, string)[] { ("Apparel_PowerArmor", null) },
                weapon = "Gun_ChargeRifle",
            });
            Thing target = CutTarget(new IntVec3(-10, 0, -1));
            p.drafter.Drafted = true;
            return new CutScene
            {
                name = "marine", subjects = new[] { p }, focus = () => p.DrawPos, each = t => CutShootAt(p, target),
                ready = () => CutAiming(p), yaws = new[] { 30f, 0f }, pitch = 8f, settle = 90,
            };
        }

        // ---- taking the pictures ----

        // A scene's stills: after it settles, moments every gap ticks, each from every yaw, a with/without pair per subject.
        private static IEnumerator CutPoses(CutScene s, int moments, int gap)
        {
            HoldOthersAway(s.subjects);
            yield return CutWaitBuilt(s);
            for (int t = 0; t < s.settle; t++)
            {
                s.each?.Invoke(t - s.settle);
                yield return CutTick();
                lookAt = s.focus();
            }
            int waited = 0;
            for (; s.ready != null && !s.ready() && waited < CutReadyMost; waited++)
            {
                s.each?.Invoke(-1);
                yield return CutTick();
                lookAt = s.focus();
            }
            if (s.ready != null)
            {
                Note("cut " + s.name + ": ready " + s.ready() + " after " + waited + " more ticks");
            }
            string dir = Path.Combine(outDir, "cutpose_" + s.name);
            Directory.CreateDirectory(dir);
            int tick = 0;
            for (int m = 0; m < moments; m++)
            {
                for (int g = 0; g < gap; g++)
                {
                    s.each?.Invoke(tick++);
                    yield return CutTick();
                    lookAt = s.focus();
                }
                ClearMotes();
                ClearFlecks();
                PreviewAnimalsAway();
                foreach (float yaw in s.yaws)
                {
                    string tag = "m" + m + "_y" + Mathf.RoundToInt(yaw);
                    yield return CutMoment(dir, tag, s, yaw, CutPoseWidth, CutPoseHeight);
                }
            }
            Note("cutposes " + s.name + ": " + moments + " moments x " + s.yaws.Length + " sides in `cutpose_" + s.name + "/`, subjects "
                + string.Join(", ", s.subjects.Select(p => p.LabelShort + " (" + (p.genes?.Xenotype?.defName ?? "-") + ", " + p.story?.bodyType?.defName + ", "
                + p.ageTracker.AgeBiologicalYears + ", job " + (p.CurJobDef?.defName ?? "none") + ", work " + (Field<string>(p, "workKind") ?? "-") + ")")));
            CutTidy(s);
        }

        // A take: a frame every CutAnimEvery ticks for ticks ticks, from the scene's first yaw.
        private static IEnumerator CutAnim(CutScene s, int ticks)
        {
            HoldOthersAway(s.subjects);
            yield return CutWaitBuilt(s);
            for (int t = 0; t < s.settle; t++)
            {
                s.each?.Invoke(t - s.settle);
                yield return CutTick();
                lookAt = s.focus();
            }
            int waited = 0;
            for (; s.ready != null && !s.ready() && waited < CutReadyMost; waited++)
            {
                s.each?.Invoke(-1);
                yield return CutTick();
                lookAt = s.focus();
            }
            if (s.ready != null)
            {
                Note("cut " + s.name + ": ready " + s.ready() + " after " + waited + " more ticks");
            }
            string dir = Path.Combine(outDir, "cutanim_" + s.name);
            Directory.CreateDirectory(dir);
            int frames = 0;
            for (int t = 0; t < ticks; t++)
            {
                s.each?.Invoke(t);
                yield return CutTick();
                lookAt = s.focus();
                if (t % CutEvery() != 0)
                {
                    continue;
                }
                ClearMotes();
                ClearFlecks();
                Vector2Int size = CutAnimSize();
                yield return CutMoment(dir, "f" + frames.ToString("D4"), s, s.yaws[0], size.x, size.y);
                frames++;
            }
            File.WriteAllText(Path.Combine(dir, "take.txt"), "frames " + frames + "\nfps " + (60 / CutEvery()) + "\nsubjects " + s.subjects.Length + "\n");
            Note("cutanims " + s.name + ": " + frames + " frames at " + (60 / CutEvery()) + " a second in `cutanim_" + s.name + "/`");
            CutTidy(s);
        }

        // One game tick as Ticks steps it, but without feeding the run's own video: its raw frames (1600x900, every
        // other tick) came to 7 GB for one run of both scenarios, and the photos are what is wanted. Rendered (a video
        // run): a tick of frame time, then frozen; stills: a single tick.
        private static IEnumerator CutTick()
        {
            if (video && !screen)
            {
                yield return RenderTick();
            }
            else
            {
                Find.TickManager.DoSingleTick();
                foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
                {
                    p.Drawer?.tweener?.ResetTweenedPosToRoot();
                }
                yield return null;
            }
        }

        // One moment: the camera at the scene's focus from this yaw; the picture with everyone, then one without each subject.
        private static IEnumerator CutMoment(string dir, string tag, CutScene s, float yaw, int width, int height)
        {
            Vector3 f = s.focus();
            Vector3 forward = new Vector3(Mathf.Sin(yaw * Mathf.Deg2Rad), 0f, Mathf.Cos(yaw * Mathf.Deg2Rad));
            Vector3 target = new Vector3(f.x, s.height, f.z);
            Vector3 eye = target - forward * (s.distance * Mathf.Cos(s.pitch * Mathf.Deg2Rad)) + Vector3.up * (s.distance * Mathf.Sin(s.pitch * Mathf.Deg2Rad));
            IsoRim.ViewPose pose = IsoRim.ViewPose.FromEye(eye, yaw, s.pitch, CutFov);
            yield return CutPhoto(Path.Combine(dir, tag + "_with.png"), pose, width, height, null);
            for (int k = 0; k < s.subjects.Length; k++)
            {
                yield return CutPhoto(Path.Combine(dir, tag + "_wo" + k + ".png"), pose, width, height, s.subjects[k]);
            }
        }

        private static IEnumerator CutPhoto(string file, IsoRim.ViewPose pose, int width, int height, Pawn leftOut)
        {
            bool done = false;
            bool asked = IsoRim.Api.CaptureView(map, pose, new IsoRim.CaptureViewOptions { Width = width, Height = height, FirstPersonPawn = leftOut }, tex =>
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
            if (!asked)
            {
                Note("cut: photo not taken for " + Path.GetFileName(file));
            }
        }

        // Real seconds for the models, hair and garments to be built, the camera already on the scene (the map's drawing of
        // the carpet laid there is only made again where the game's own view looks).
        private static IEnumerator CutWaitBuilt(CutScene s)
        {
            lookAt = s.focus();
            lookYaw = s.yaws[0];
            lookPitch = s.pitch;
            lookDistance = s.distance + 1f;
            lookHeight = s.height;
            yield return WaitReal(3f);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(0.25f);
            }
            yield return WaitReal(1f);
        }

        private static void CutTidy(CutScene s)
        {
            WalkFigures.TalkTestPawn = -1;
            WalkFigures.TalkTestClip = null;
            foreach (Pawn p in s.subjects)
            {
                if (p.Spawned)
                {
                    p.jobs.StopAll();
                }
            }
        }

        private static void CutEnd()
        {
            WalkFigures.TalkTestPawn = -1;
            WalkFigures.TalkTestClip = null;
            lookPitch = LookPitch;
            lookHeight = LookHeight;
            lookDistance = LookDistance;
            Note("Look: cut the pairs out with python3 anim_scripts/cutout_frames.py <run>/cutpose_<scene> or <run>/cutanim_<take> (dev_notes/previews.md).");
        }

        // Midday and clear, and the patch's campfire smoke and wild animals out of the way.
        private static void CutDaylight()
        {
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            PutOutSmoke(30f);
            PreviewAnimalsAway();
        }

        // The patch cleared and an even floor laid xr cells east and west of the middle and zr north and south: the carpet
        // nearest CutGroundColour (M3AT_CUT_GROUND names another terrain). The floor is put back when the scenario ends.
        private static readonly Color CutGroundColour = new Color(0.30f, 0.42f, 0.36f);

        private static void CutGround(int xr, int zr)
        {
            ClearPatch();
            ClearRock(Mathf.Max(xr, zr) + 1);
            TerrainDef ground = null;
            string named = LaunchEnv.Get("M3AT_CUT_GROUND");
            if (named != null)
            {
                ground = DefDatabase<TerrainDef>.GetNamedSilentFail(named);
            }
            if (ground == null)
            {
                ground = DefDatabase<TerrainDef>.AllDefsListForReading.Where(t => t.defName.StartsWith("Carpet") && !t.defName.Contains("Mindbend") && !t.defName.Contains("Burned"))
                    .OrderBy(t => Mathf.Abs(t.DrawColor.r - CutGroundColour.r) + Mathf.Abs(t.DrawColor.g - CutGroundColour.g) + Mathf.Abs(t.DrawColor.b - CutGroundColour.b))
                    .FirstOrDefault() ?? DefDatabase<TerrainDef>.GetNamedSilentFail("Concrete");
            }
            if (ground == null)
            {
                return;
            }
            Note("cut: ground " + ground.defName + " " + ground.DrawColor);
            for (int dx = -xr; dx <= xr; dx++)
            {
                for (int dz = -zr; dz <= zr; dz++)
                {
                    IntVec3 c = middle + new IntVec3(dx, 0, dz);
                    if (!c.InBounds(map) || c.GetEdifice(map) != null)
                    {
                        continue;
                    }
                    foreach (Thing t in c.GetThingList(map).ToList())
                    {
                        if (t is Plant || t is Filth || t.def.category == ThingCategory.Item && !spawned.Contains(t))
                        {
                            t.Destroy();
                        }
                    }
                    floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                    map.terrainGrid.SetTerrain(c, ground);
                }
            }
        }

        // A sandbag the pawn shoots or swings at, offset from the middle.
        private static Thing CutTarget(IntVec3 offset)
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Sandbags") ?? ThingDefOf.Wall;
            Thing bags = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
            bags.SetFaction(Faction.OfPlayer);
            return Spawn(bags, middle + offset);
        }

        private const int CutReadyMost = 900;

        // Aiming: the attack job on, no reload under way (Combat Extended's guns start empty), the aim fully up.
        private static bool CutAiming(Pawn p)
        {
            return p.CurJobDef == JobDefOf.AttackStatic && Field<float>(p, "aim") >= 0.99f;
        }

        private static void CutShootAt(Pawn p, Thing target)
        {
            if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon" && target.Spawned)
            {
                Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, target);
                job.playerForced = true;
                job.expiryInterval = 100000;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
        }

        private static void CutMeleeAt(Pawn p, Thing target)
        {
            if (p.CurJobDef != JobDefOf.AttackMelee && target.Spawned)
            {
                Job job = JobMaker.MakeJob(JobDefOf.AttackMelee, target);
                job.playerForced = true;
                job.expiryInterval = 100000;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
        }

        // A pawn with this look, standing at a cell facing south. Generated under a fixed seed (per look), then set by hand.
        private static Pawn CutPawn(IntVec3 at, CutLook look)
        {
            XenotypeDef xeno = look.xenotype != null ? DefDatabase<XenotypeDef>.GetNamedSilentFail(look.xenotype) : null;
            if (look.xenotype != null && xeno == null)
            {
                Note("cut: no xenotype " + look.xenotype + ", baseliner instead");
            }
            bool child = look.age < 13;
            Pawn pawn = null;
            // (the generator threw once for the Highmate, 2026-12-08, run first in a fresh game: another seed then)
            for (int attempt = 0; pawn == null; attempt++)
            {
                Rand.PushState(20261208 + (look.hair ?? "").GetHashCode() + look.age + attempt * 7919);
                try
                {
                    PawnGenerationRequest req = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedGender: look.gender, fixedBiologicalAge: look.age, fixedChronologicalAge: look.age,
                        developmentalStages: child ? DevelopmentalStage.Child : DevelopmentalStage.Adult,
                        forcedXenotype: attempt < 2 ? xeno ?? XenotypeDefOf.Baseliner : XenotypeDefOf.Baseliner, mustBeCapableOfViolence: !child, allowAddictions: false);
                    pawn = PawnGenerator.GeneratePawn(req);
                    if (attempt >= 2 && xeno != null)
                    {
                        pawn.genes?.SetXenotype(xeno);   // (generated as a baseliner, the xenotype's genes added after)
                        Note("cut: " + xeno.defName + " given after generating a baseliner");
                    }
                }
                catch (Exception e) when (attempt < 4)
                {
                    Note("cut: generating " + (look.xenotype ?? "a baseliner") + " failed (" + e.GetType().Name + "), another seed");
                }
                finally
                {
                    Rand.PopState();
                }
            }
            pawn.health.RemoveAllHediffs();
            BodyTypeDef body = look.body != null ? DefDatabase<BodyTypeDef>.GetNamedSilentFail(look.body) : null;
            if (body != null && !child)
            {
                pawn.story.bodyType = body;
            }
            HairDef hair = look.hair != null ? DefDatabase<HairDef>.GetNamedSilentFail(look.hair) : null;
            if (hair != null)
            {
                pawn.story.hairDef = hair;
            }
            if (look.hairColour != null && ColorUtility.TryParseHtmlString(look.hairColour, out Color hc))
            {
                pawn.story.HairColor = hc;
            }
            if ((xeno == null || pawn.genes?.Xenotype != xeno || look.skinAlways) && look.skin != null && ColorUtility.TryParseHtmlString(look.skin, out Color sc))
            {
                pawn.story.skinColorOverride = sc;
            }
            if (pawn.style != null)
            {
                pawn.style.beardDef = look.beard != null ? DefDatabase<BeardDef>.GetNamedSilentFail(look.beard) ?? BeardDefOf.NoBeard : BeardDefOf.NoBeard;
                pawn.style.FaceTattoo = TattooDefOf.NoTattoo_Face;
                pawn.style.BodyTattoo = TattooDefOf.NoTattoo_Body;
            }
            pawn.equipment.DestroyAllEquipment();
            Spawn(pawn, at);
            PreviewDress(pawn, look.wear);
            if (look.weapon != null && DefDatabase<ThingDef>.GetNamedSilentFail(look.weapon) is ThingDef wd)
            {
                pawn.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(wd, wd.MadeFromStuff ? GenStuff.DefaultStuffFor(wd) : null));
                GiveAmmo(pawn);
            }
            if (pawn.needs?.food != null)
            {
                pawn.needs.food.CurLevel = 1f;
            }
            if (pawn.needs?.rest != null)
            {
                pawn.needs.rest.CurLevel = 1f;
            }
            pawn.Rotation = Rot4.South;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            return pawn;
        }
    }
}
#endif
