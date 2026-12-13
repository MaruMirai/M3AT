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
            public string weapon;         // (a|b: the first of these that is loaded; also in wear names)
            public string race;           // a race's ThingDef (Kiiro_Race...): made by a kind of that race, null: a human
            public int seed;              // not 0: the generator's seed, so one person can be filmed in several hairstyles
            public string mouth;          // Facial Animation's mouth type (a|b: the first loaded), set once the face is drawn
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
            public Func<IEnumerable<Thing>> hide;   // things taken out of both photos of a moment (despawned for them, put
            // back before the next tick): what stands in front of the subject, which the cut-out would otherwise lose there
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
                  ("bow", CutSceneBow, 300), ("punch", CutScenePunch, 200), ("marine", CutSceneMarine, 240) }.Concat(CutNightTakes()))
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
            }.Concat(CutNightTakes().Select(t => (t.Item1, t.Item2))).ToArray();   // (cutposes_<any night take> for its stills)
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
            return CutRunner(p, "runchild");   // (its own folder: the adult run wrote over it, 2026-12-10)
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
            CutScene s = CutRunner(p, "runadult");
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
                hide = () => new Thing[] { tree },   // (its canopy stood in front of the chopper's helmet: 2026-12-11)
            };
        }

        // A thin young miner in a helmet picking at granite to its west.
        private static CutScene CutSceneMine() => CutSceneMine(true);

        // hat false (2026-12-13, Maru): bare-headed, his hair showing.
        private static CutScene CutSceneMine(bool hat)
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
                wear = hat ? new[] { ("Apparel_BasicShirt", "#d8c690"), ("Apparel_Pants", "#5a4632"), ("Apparel_SimpleHelmet", null) }
                    : new[] { ("Apparel_BasicShirt", "#d8c690"), ("Apparel_Pants", "#5a4632") },
            });
            p.skills.GetSkill(SkillDefOf.Mining).Level = 12;
            Job job = JobMaker.MakeJob(JobDefOf.Mine, rock, 20000, true);
            job.playerForced = true;
            p.jobs.StartJob(job, JobCondition.InterruptForced);
            return new CutScene { name = hat ? "mine" : "mine_nohat", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(-0.25f, 0f, 0f), yaws = new[] { 30f, 0f } };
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
        private static CutScene CutSceneCarry() => CutSceneCarry(null);

        // carriedMouth: the carried pawn's mouth type (2026-12-13, Maru: a different mouth).
        private static CutScene CutSceneCarry(string carriedMouth)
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
                gender = Gender.Female, age = 22, xenotype = "Genie", hair = "Fringe", hairColour = "#e0a060", mouth = carriedMouth,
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
                name = carriedMouth != null ? "carry_mouth" : "carry",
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

        // ---- more takes (2026-12-10 night, for the thumbnail's cut-out library) ----

        // A gunner drafted and shooting at sandbags off to one side (east when off.x > 0: then seen from yaw -30, facing
        // the picture's right). waitAim: the first frame waits for the aim to be up (else the reload or raise is filmed).
        private static CutScene CutGunner(string name, CutLook look, IntVec3 off, bool waitAim = true, float pitch = 8f)
        {
            CutGround(12, 5);
            Pawn p = CutPawn(middle, look);
            if (p.skills != null)
            {
                p.skills.GetSkill(SkillDefOf.Shooting).Level = 12;
            }
            Thing target = CutTarget(off);
            p.drafter.Drafted = true;
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => p.DrawPos, each = t => CutShootAt(p, target),
                ready = waitAim ? () => CutAiming(p) : (Func<bool>)null, yaws = new[] { off.x > 0 ? -30f : 30f, 0f }, pitch = pitch, settle = waitAim ? 90 : 5,
            };
        }

        // A fighter at sandbags beside it (east when east), as CutSceneSwing.
        private static CutScene CutFighter(string name, CutLook look, bool east)
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, look);
            if (p.skills != null)
            {
                p.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            }
            Thing bags = CutTarget(new IntVec3(east ? 1 : -1, 0, 0));
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(east ? 0.25f : -0.25f, 0f, 0f), each = t => CutMeleeAt(p, bags),
                yaws = new[] { east ? -30f : 30f, 0f },
            };
        }

        // Back and forth across the carpet at this pace, the camera keeping up (CutRunner at another urgency).
        private static CutScene CutMover(string name, CutLook look, LocomotionUrgency pace, string ground = null)
        {
            CutGround(12, 4, ground);
            Pawn p = CutPawn(middle + new IntVec3(-8, 0, 0), look);
            bool east = true;
            void Go()
            {
                Job job = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(east ? 9 : -9, 0, 0));
                job.locomotionUrgency = pace;
                job.playerForced = true;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go();
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Goto)
                    {
                        east = !east;
                        Go();
                    }
                },
                yaws = new[] { -30f, 20f }, settle = 25,
            };
        }

        // A pawn at work on a bill at a bench (as the cook), the bench turned so the pawn stands west of it, facing east.
        private static CutScene CutBench(string name, string benchName, string recipeName, string stuffName, int count, CutLook look)
        {
            ThingDef benchDef = DefDatabase<ThingDef>.GetNamedSilentFail(benchName);
            RecipeDef recipe = DefDatabase<RecipeDef>.GetNamedSilentFail(recipeName);
            ThingDef stuff = DefDatabase<ThingDef>.GetNamedSilentFail(stuffName);
            if (benchDef == null || recipe == null || stuff == null)
            {
                Note("cut " + name + ": no " + (benchDef == null ? benchName : recipe == null ? recipeName : stuffName) + ", left out");
                return null;
            }
            CutGround(10, 5);
            IntVec3 at = middle + new IntVec3(1, 0, 0);
            Rot4 rot = Rot4.South;
            foreach (Rot4 r in new[] { Rot4.North, Rot4.South, Rot4.East, Rot4.West })
            {
                if (benchDef.hasInteractionCell && ThingUtility.InteractionCellWhenAt(benchDef, at, r, map).x < at.x)
                {
                    rot = r;
                }
            }
            Thing bench = ThingMaker.MakeThing(benchDef, benchDef.MadeFromStuff ? GenStuff.DefaultStuffFor(benchDef) : null);
            bench.SetFaction(Faction.OfPlayer);
            bench = Spawn(bench, at, rot);
            bench.TryGetComp<CompRefuelable>()?.Refuel(50f);
            Thing pile = ThingMaker.MakeThing(stuff);
            pile.stackCount = Mathf.Min(count, stuff.stackLimit);
            Spawn(pile, bench.InteractionCell + new IntVec3(0, 0, 1));
            Bill_Production bill = (Bill_Production)recipe.MakeNewBill();
            bill.repeatCount = 10;
            ((IBillGiver)bench).BillStack.AddBill(bill);
            WorkGiverDef giver = DefDatabase<WorkGiverDef>.AllDefsListForReading.FirstOrDefault(wg => typeof(WorkGiver_DoBill).IsAssignableFrom(wg.giverClass)
                && wg.fixedBillGiverDefs != null && wg.fixedBillGiverDefs.Contains(benchDef));
            Pawn p = null;
            for (int i = 0; i < 20; i++)
            {
                look.age += i == 0 ? 0 : 1;   // (another seed)
                p = CutPawn(bench.InteractionCell, look);
                if (giver == null || giver.workType == null || !p.WorkTypeIsDisabled(giver.workType))
                {
                    break;
                }
                p.Destroy();
            }
            foreach (SkillRecord sk in p.skills?.skills ?? new List<SkillRecord>())
            {
                sk.Level = Mathf.Max(sk.Level, 8);
            }
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.DoBill && giver != null)
                    {
                        Job job = ((WorkGiver_Scanner)giver.Worker).JobOnThing(p, bench, true);
                        if (job != null)
                        {
                            job.playerForced = true;
                            p.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                    }
                },
                yaws = new[] { 8f, -20f }, height = 0.55f, settle = 300,   // (side on: from -20 the bench hid the legs)
            };
        }

        // Playing an instrument (Royalty's harp, Ideology's drum...), standing, turned so the player faces east.
        private static CutScene CutInstrument(string name, string instrumentName, CutLook look, float yaw)
        {
            JobDef play = DefDatabase<JobDef>.GetNamedSilentFail("Play_MusicalInstrument");
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(instrumentName);
            if (play == null || def == null)
            {
                Note("cut " + name + ": no " + instrumentName + ", left out");
                return null;
            }
            CutGround(10, 5);
            IntVec3 at = middle + new IntVec3(1, 0, 0);
            Rot4 rot = Rot4.South;
            foreach (Rot4 r in new[] { Rot4.North, Rot4.South, Rot4.East, Rot4.West })
            {
                if (def.rotatable && def.hasInteractionCell && ThingUtility.InteractionCellWhenAt(def, at, r, map).x < at.x)
                {
                    rot = r;
                }
            }
            Thing instrument = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
            instrument.SetFaction(Faction.OfPlayer);
            instrument = Spawn(instrument, at, rot);
            IntVec3 cell = instrument.InteractionCell;
            Pawn p = CutPawn(cell, look);
            bool west = cell.x < at.x;
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(west ? 0.3f : 0f, 0f, 0f),
                each = t =>
                {
                    if (p.CurJobDef != play)
                    {
                        if (p.needs?.joy != null)
                        {
                            p.needs.joy.CurLevel = 0f;
                        }
                        Job job = JobMaker.MakeJob(play, instrument, cell);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { yaw, 0f }, height = 0.55f, settle = 120,   // (yaw by eye: from 0 the instrument hid the player)
            };
        }

        // Waving and chatting to a friend standing behind the camera (out of the picture), so the wave comes at the camera.
        private static CutScene CutSceneWave() => CutSceneWave(null);

        // hair: the same woman (a fixed seed) bare-headed in that hairstyle (2026-12-11, Maru: a few hairstyles instead of
        // the hood); null: the first take's look, curly hair under a yellow hood.
        private static CutScene CutSceneWave(string hair) => CutSceneWave(hair, null);

        private static CutScene CutSceneWave(string hair, string mouth)
        {
            CutGround(10, 6);
            Pawn a = CutPawn(middle, new CutLook
            {
                gender = Gender.Female, age = 19, hair = hair ?? "Curly", hairColour = "#e86a8a", skin = "#f4d6c0", seed = hair != null ? 1919 : 0, mouth = mouth,
                wear = hair != null ? new[] { ("Apparel_ShirtRuffle|Apparel_BasicShirt", "#fff4e0"), ("Apparel_Skirt|Apparel_Pants", "#2f5fa8") }
                    : new[] { ("Apparel_ShirtRuffle|Apparel_BasicShirt", "#fff4e0"), ("Apparel_Skirt|Apparel_Pants", "#2f5fa8"), ("Apparel_HatHood|Apparel_Tuque", "#f0d040") },
            });
            Pawn b = CutPawn(middle + new IntVec3(4, 0, -5), new CutLook { gender = Gender.Male, age = 30, hair = "Mop", hairColour = "#302018" });
            Hold(a);
            Hold(b);
            int nextTry = 0;
            return new CutScene
            {
                name = (hair != null ? "wave_" + hair.ToLowerInvariant() : "wave") + (mouth != null ? "_mouth" : ""), subjects = new[] { a }, focus = () => a.DrawPos,
                each = t =>
                {
                    a.Rotation = Rot4.South;
                    WalkFigures.TalkTestPawn = a.thingIDNumber;
                    WalkFigures.TalkTestClip = "talk";
                    if (t >= nextTry && a.interactions.TryInteractWith(b, InteractionDefOf.Chitchat))
                    {
                        nextTry = t + 150;
                    }
                },
                yaws = new[] { -30f, 0f }, settle = 10,
            };
        }

        // Eating a meal standing, a new one handed over as each is finished.
        private static CutScene CutSceneEat()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, body = "Fat", age = 45, hair = "Shaved", hairColour = "#6a4a30", skin = "#a87050", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#e0e0d8"), ("Apparel_Pants", "#4a5a7a"), ("Apparel_CowboyHat|Apparel_HatTop", "#7a4a2a") },
            });
            return new CutScene
            {
                name = "eat", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Ingest)
                    {
                        if (p.needs?.food != null)
                        {
                            p.needs.food.CurLevel = 0.1f;
                        }
                        Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), p.Position);
                        Job job = JobMaker.MakeJob(JobDefOf.Ingest, meal);
                        job.count = 1;
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -25f, 25f }, settle = 120,
            };
        }

        // Hauling a stack of wood back and forth (the carry of an item in both hands), the camera keeping up.
        private static CutScene CutSceneHaul()
        {
            CutGround(12, 4);
            Pawn p = CutPawn(middle + new IntVec3(-7, 0, 0), new CutLook
            {
                gender = Gender.Male, age = 27, hair = "Messy", hairColour = "#c86020", skin = "#e8c0a0",
                wear = new[] { ("Apparel_BasicShirt", "#3a7a4a"), ("Apparel_Pants", "#3a3a48"), ("Apparel_Tuque", "#d83a30") },
            });
            Thing wood = ThingMaker.MakeThing(ThingDefOf.WoodLog);
            wood.stackCount = 40;
            wood = Spawn(wood, middle + new IntVec3(-6, 0, 0));
            bool east = true;
            return new CutScene
            {
                name = "haul", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.HaulToCell && !wood.Destroyed)
                    {
                        Thing w = wood.Spawned ? wood : p.carryTracker.CarriedThing;
                        if (w == null)
                        {
                            return;
                        }
                        Job job = JobMaker.MakeJob(JobDefOf.HaulToCell, w, middle + new IntVec3(east ? 7 : -7, 0, 0));
                        job.count = w.stackCount;
                        job.haulMode = HaulMode.ToCellNonStorage;
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                        east = !east;
                    }
                },
                ready = () => p.carryTracker.CarriedThing != null && p.pather.Moving,
                yaws = new[] { -30f, 20f }, settle = 10,
            };
        }

        // Knocked out where it stands (an anaesthetic): the fall, then lying.
        private static CutScene CutSceneFall()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle, new CutLook
            {
                gender = Gender.Male, age = 35, hair = "Spikes", hairColour = "#202024", skin = "#c89070",
                wear = new[] { ("Apparel_CollarShirt", "#5a7ab8"), ("Apparel_Pants", "#40342a"), ("Apparel_FlakVest", null) },
                weapon = "Gun_AssaultRifle",
            });
            bool hit = false;
            return new CutScene
            {
                name = "fall", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (!hit && t >= 20)
                    {
                        hit = true;
                        p.health.AddHediff(HediffDefOf.Anesthetic);
                    }
                },
                yaws = new[] { -30f, 30f }, pitch = 24f, distance = 4.2f, height = 0.35f, settle = 10,   // (from 3.3 the fall left the picture)
            };
        }

        // A wounded man crawling (downed by the pain of both legs badly bruised, awake, ordered back and forth).
        private static CutScene CutSceneCrawl()
        {
            CutGround(12, 4);
            Pawn p = CutPawn(middle + new IntVec3(-2, 0, 0), new CutLook
            {
                gender = Gender.Male, age = 29, hair = "Recruit", hairColour = "#4a3020", skin = "#d8b090", beard = "Stubble",
                wear = new[] { ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", null) },
            });
            HediffDef bruise = DefDatabase<HediffDef>.GetNamedSilentFail("Bruise");
            foreach (BodyPartRecord part in p.health.hediffSet.GetNotMissingParts().Where(b => b.def == BodyPartDefOf.Leg || b.def.defName == "Torso").ToList())
            {
                for (int i = 0; i < 3 && bruise != null && !p.Downed; i++)
                {
                    Hediff h = HediffMaker.MakeHediff(bruise, p, part);
                    h.Severity = Mathf.Max(1f, part.def.hitPoints * 0.25f);
                    p.health.AddHediff(h, part);
                }
            }
            Note("cut crawl: downed " + p.Downed + ", conscious " + p.health.capacities.GetLevel(PawnCapacityDefOf.Consciousness).ToString("F2"));
            if (p.drafter != null)
            {
                p.drafter.Drafted = true;
            }
            bool east = true;
            return new CutScene
            {
                name = "crawl", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Goto)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(east ? 4 : -4, 0, 0));
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                        east = !east;
                    }
                },
                yaws = new[] { -30f, 20f }, pitch = 22f, settle = 30,
            };
        }

        // Swimming (Odyssey's GoSwimming) back and forth across water laid in place of the carpet.
        private static CutScene CutSceneSwim()
        {
            JobDef swim = DefDatabase<JobDef>.GetNamedSilentFail("GoSwimming");
            if (swim == null)
            {
                Note("cut swim: no GoSwimming job (Odyssey off?), left out");
                return null;
            }
            CutGround(12, 4, "WaterMovingChestDeep|WaterShallow");
            Pawn p = CutPawn(middle + new IntVec3(-6, 0, 0), new CutLook
            {
                gender = Gender.Female, age = 24, hair = "Bob", hairColour = "#e0b040", skin = "#e8c4a4",
                wear = new[] { ("Apparel_BasicShirt", "#f05a6a") },
            });
            bool east = true;
            return new CutScene
            {
                name = "swim", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != swim)
                    {
                        if (p.needs?.joy != null)
                        {
                            p.needs.joy.CurLevel = 0f;
                        }
                        Job job = JobMaker.MakeJob(swim, middle + new IntVec3(east ? 7 : -7, 0, 0));
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                        east = !east;
                    }
                },
                ready = () => p.Swimming, yaws = new[] { -30f, 20f }, pitch = 22f, settle = 30,
            };
        }

        // One Wolfein (a fixed seed) felling a tree to her east, seen as the carrier is (from 30 degrees round, 16 up), in the
        // hairstyle given (null: her race's own); the tree left out of the photos (2026-12-11, Maru: the Wolfein doing the
        // axe swing, with other hairstyles).
        private static CutScene CutSceneWolfChop(string hair)
        {
            CutGround(10, 5);
            IntVec3 treeAt = middle + new IntVec3(1, 0, 0);
            Plant tree = PreviewTree(treeAt);
            Pawn p = CutPawn(middle, new CutLook
            {
                race = "Wolfein_Race", gender = Gender.Female, age = 24, seed = 4242, hair = hair,
                wear = new (string, string)[] { ("Wolfein_MaidOutfit", null) },
            });
            if (p.skills != null)
            {
                p.skills.GetSkill(SkillDefOf.Plants).Level = 0;
            }
            return new CutScene
            {
                name = "wolfchop_" + (hair ?? "own").ToLowerInvariant(),
                subjects = new[] { p },
                focus = () => p.DrawPos + new Vector3(0.25f, 0f, 0f),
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
                yaws = new[] { -30f, 0f },
                hide = () => new Thing[] { tree },
            };
        }

        // Pistol shooters for the thumbnail (2026-12-11; vanilla people only, Maru): each fires an autopistol east, seen as the
        // carrier is.
        private static readonly (string, CutLook)[] CutPistolCast =
        {
            ("genie", new CutLook { gender = Gender.Female, age = 24, xenotype = "Genie", hair = "Ponytails", hairColour = "#1e1a2a", skin = "#f0d4bc",
                wear = new[] { ("Apparel_CollarShirt", "#f0c040"), ("Apparel_Pants", "#2a3a5e"), ("Apparel_Jacket", "#c03a3a") } }),
            ("cowgirl", new CutLook { gender = Gender.Female, age = 29, hair = "Long", hairColour = "#d8a040", skin = "#f0c8a0",
                wear = new[] { ("Apparel_CollarShirt", "#f0e8d8"), ("Apparel_Pants", "#3a4a6a"), ("Apparel_Duster", "#9a5a2a"), ("Apparel_CowboyHat", "#5a3a20") } }),
            ("soldier", new CutLook { gender = Gender.Female, body = "Female", age = 31, xenotype = "Hussar", hair = "Bob", hairColour = "#e8d8a0",
                wear = new[] { ("Apparel_BasicShirt", "#5a6a48"), ("Apparel_Pants", "#3a4030"), ("Apparel_FlakVest", null), ("Apparel_SimpleHelmet", null) } }),
            ("impid", new CutLook { gender = Gender.Male, age = 27, xenotype = "Impid", hair = "Mohawk", hairColour = "#1c1c22",
                wear = new (string, string)[] { ("Apparel_PowerArmor", null) } }),
            ("sanguophage", new CutLook { gender = Gender.Male, body = "Thin", age = 35, xenotype = "Sanguophage", hair = "GreasySwoop", hairColour = "#e8e8f0",
                wear = new[] { ("Apparel_CollarShirt", "#1a1a22"), ("Apparel_Pants", "#1a1a22"), ("Apparel_Duster", "#8a1a2a") } }),
            ("yttakin", new CutLook { gender = Gender.Female, age = 23, xenotype = "Yttakin", hair = "BraidedKnot", hairColour = "#d8d0c0",
                wear = new[] { ("Apparel_BasicShirt", "#e6dcc6"), ("Apparel_Pants", "#3b3550"), ("Apparel_Jacket", "#2f6b8e") } }),
            ("parka", new CutLook { gender = Gender.Male, age = 45, hair = "Mop", hairColour = "#9a8a7a", skin = "#f0d0b8", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#c8c0b0"), ("Apparel_Pants", "#3a3a48"), ("Apparel_Parka", "#2f6fb0"), ("Apparel_Tuque", "#e0c040") } }),
            ("tribal", new CutLook { gender = Gender.Female, age = 26, xenotype = "Neanderthal", hair = "Primal", hairColour = "#5a2e18",
                wear = new[] { ("Apparel_TribalA", "#9a7448"), ("Apparel_TribalHeaddress", null) } }),
        };

        private static IEnumerable<(string, Func<CutScene>, int)> CutNightTakes()
        {
            // (AFU's women's hairstyles and Gloomy's, built by M3AT: Maru, 2026-12-11, not vanilla ones nor Roland's AFU pack,
            // run with M3AT_SKIP_MODS="roland.afuhair.m3at")
            foreach (string hair in new[] { null, "AFUhairF05", "AFUhairF12", "AFUhairF23", "AFUhairF38", "longA", "ponyA", "twinA", "side_ponyA" })
            {
                yield return ("wolfchop_" + (hair ?? "own").ToLowerInvariant(), () => CutSceneWolfChop(hair), 240);
            }
            foreach ((string who, CutLook look) in CutPistolCast)
            {
                yield return ("pistol_" + who, () =>
                {
                    look.weapon = "Gun_Autopistol";
                    return CutGunner("pistol_" + who, look, new IntVec3(10, 0, -1), true, 16f);
                }, 240);
            }
            // Guns
            yield return ("minigun", () => CutGunner("minigun", new CutLook
            {
                gender = Gender.Male, body = "Hulk", age = 38, xenotype = "Pigskin", hair = "Shaved", hairColour = "#3a2a20",
                wear = new (string, string)[] { ("Apparel_ArmorCataphract|Apparel_PowerArmor", null), ("Apparel_ArmorHelmetCataphract|Apparel_PowerArmorHelmet", null) },
                weapon = "Gun_Minigun|Gun_LMG",
            }, new IntVec3(10, 0, -1)), 240);
            yield return ("lance", () => CutGunner("lance", new CutLook
            {
                gender = Gender.Female, body = "Thin", age = 28, xenotype = "Waster", hair = "Mohawk", hairColour = "#40c0a0",
                wear = new (string, string)[] { ("Apparel_ArmorRecon|Apparel_FlakJacket", null), ("Apparel_ArmorHelmetRecon|Apparel_AdvancedHelmet", null) },
                weapon = "Gun_ChargeLance|Gun_ChargeRifle",
            }, new IntVec3(-10, 0, -1)), 240);
            yield return ("pistol", () => CutGunner("pistol", new CutLook
            {
                gender = Gender.Female, age = 24, xenotype = "Genie", hair = "Ponytails", hairColour = "#1e1a2a", skin = "#f0d4bc",
                wear = new[] { ("Apparel_CollarShirt", "#f0c040"), ("Apparel_Pants", "#2a3a5e"), ("Apparel_Jacket", "#c03a3a") },
                weapon = "Gun_Autopistol|Gun_Revolver",
            }, new IntVec3(10, 0, -2)), 240);
            yield return ("shotgun", () => CutGunner("shotgun", new CutLook
            {
                gender = Gender.Male, age = 33, hair = "Recruit", hairColour = "#2a2a2a", skin = "#8a5e40",
                wear = new (string, string)[] { ("Apparel_PowerArmor", null), ("Apparel_PowerArmorHelmet", null) },
                weapon = "Gun_ChainShotgun|Gun_PumpShotgun",
            }, new IntVec3(-10, 0, -1)), 240);
            yield return ("sniper", () => CutGunner("sniper", new CutLook
            {
                gender = Gender.Female, body = "Female", age = 38, xenotype = "Hussar", hair = "Wavy", hairColour = "#e8d8a0",
                wear = new[] { ("Apparel_BasicShirt", "#c8d0d8"), ("Apparel_Pants", "#3a4048"), ("Apparel_Parka", "#c04848"), ("Apparel_Tuque", "#2f6b5e") },
                weapon = "Gun_SniperRifle",
            }, new IntVec3(12, 0, -2)), 240);
            yield return ("reload", () => CutGunner("reload", new CutLook
            {
                gender = Gender.Male, age = 26, hair = "Fringe", hairColour = "#b04020", skin = "#f0d0b0",
                wear = new[] { ("Apparel_BasicShirt", "#2a2a2a"), ("Apparel_FlakPants", null), ("Apparel_FlakJacket", null), ("Apparel_SimpleHelmet", null) },
                weapon = "Gun_LMG|Gun_AssaultRifle",
            }, new IntVec3(10, 0, -1), false), 240);
            yield return ("grenade", () => CutGunner("grenade", new CutLook
            {
                gender = Gender.Male, body = "Male", age = 31, xenotype = "Impid", hair = "Spikes", hairColour = "#1c1c22",
                wear = new[] { ("Apparel_BasicShirt", "#c8a040"), ("Apparel_Pants", "#3a3a30"), ("Apparel_FlakVest", null), ("Apparel_SimpleHelmet", null) },
                weapon = "Weapon_GrenadeFrag|Weapon_GrenadeMolotov",
            }, new IntVec3(9, 0, -1), false), 300);
            // Melee
            yield return ("plasma", () => CutFighter("plasma", new CutLook
            {
                gender = Gender.Female, age = 26, xenotype = "Highmate", hair = "Long", hairColour = "#f0e0f0", skin = "#62a6d8", skinAlways = true,
                wear = new[] { ("Apparel_RobeRoyal|Apparel_Robe", "#6a2a8a"), ("Apparel_Coronet|Apparel_Crown", null) },
                weapon = "MeleeWeapon_PlasmaSword|MeleeWeapon_LongSword",
            }, true), 200);
            yield return ("zeus", () => CutFighter("zeus", new CutLook
            {
                gender = Gender.Male, body = "Hulk", age = 40, hair = "Elder", hairColour = "#d8d0c8", skin = "#e0b896", beard = "Full",
                wear = new (string, string)[] { ("Apparel_ArmorMarinePrestige|Apparel_PowerArmor", null) },
                weapon = "MeleeWeapon_Zeushammer|MeleeWeapon_Mace",
            }, false), 200);
            yield return ("axe", () => CutFighter("axe", new CutLook
            {
                gender = Gender.Male, age = 35, xenotype = "Neanderthal", hair = "Primal", hairColour = "#c86a2a", beard = "Full",
                wear = new[] { ("Apparel_TribalA", "#6a5a44"), ("Apparel_WarMask|Apparel_TribalHeaddress", null) },
                weapon = "MeleeWeapon_Axe|MeleeWeapon_Mace|MeleeWeapon_Club",
            }, true), 200);
            yield return ("knife", () => CutFighter("knife", new CutLook
            {
                gender = Gender.Female, body = "Thin", age = 22, xenotype = "Sanguophage", hair = "Bob", hairColour = "#e8e8f0",
                wear = new[] { ("Apparel_CollarShirt", "#1a1a22"), ("Apparel_Pants", "#1a1a22"), ("Apparel_Duster", "#8a1a2a") },
                weapon = "MeleeWeapon_Gladius|MeleeWeapon_Knife",
            }, false), 200);
            // Moving
            yield return ("walk", () => CutMover("walk", new CutLook
            {
                gender = Gender.Female, body = "Thin", age = 21, hair = "Ponytails", hairColour = "#b8472c", skin = "#f6dcc4",
                wear = new[] { ("Apparel_Dress|Apparel_ShirtRuffle", "#7f5aa8"), ("Apparel_Tights|Apparel_Pants", "#2a2a33"), ("Apparel_SunHat|Apparel_HatHood", "#f0e0b0") },
            }, LocomotionUrgency.Walk), 150);
            yield return ("winter", () => CutMover("winter", new CutLook
            {
                gender = Gender.Male, age = 50, hair = "Mop", hairColour = "#9a8a7a", skin = "#f0d0b8", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#c8c0b0"), ("Apparel_Pants", "#3a3a48"), ("Apparel_Parka", "#2f6fb0"), ("Apparel_Tuque", "#e0c040") },
            }, LocomotionUrgency.Walk), 150);
            yield return ("jog", () => CutMover("jog", new CutLook
            {
                gender = Gender.Male, body = "Thin", age = 20, xenotype = "Yttakin", hair = "Messy", hairColour = "#302820",
                wear = new[] { ("Apparel_BasicShirt", "#f06a30"), ("Apparel_Pants", "#30303a") },
                weapon = "MeleeWeapon_Spear",
            }, LocomotionUrgency.Jog), 150);
            yield return ("wade", () => CutMover("wade", new CutLook
            {
                gender = Gender.Female, age = 30, hair = "BraidedKnot", hairColour = "#5a2e18", skin = "#c88e64",
                wear = new[] { ("Apparel_TribalA", "#9a7448"), ("Apparel_TribalHeaddress", null) },
                weapon = "Bow_Recurve",
            }, LocomotionUrgency.Walk, "WaterShallow"), 150);
            yield return ("haul", CutSceneHaul, 200);
            yield return ("crawl", CutSceneCrawl, 240);
            yield return ("swim", CutSceneSwim, 200);
            // Life
            yield return ("wave", CutSceneWave, 300);
            foreach (string hair in new[] { "Curly", "AFUhairF05", "AFUhairF12", "AFUhairF23", "AFUhairF38", "longA", "ponyA", "twinA" })
            {
                yield return ("wave_" + hair.ToLowerInvariant(), () => CutSceneWave(hair), 300);
            }
            // (2026-12-13, Maru: the miner bare-headed; the waver and the carried pawn with other mouths: the face retexture
            // mod's, barb.facetexture, else Facial Animation Experimentals' or the normal one)
            yield return ("mine_nohat", () => CutSceneMine(false), 240);
            yield return ("wave_twina_mouth", () => CutSceneWave("twinA", "MouthSmiling|MouthLips|MouthFang"), 300);
            yield return ("carry_mouth", () => CutSceneCarry("MouthDot|MouthLips|MouthFang"), 220);
            yield return ("eat", CutSceneEat, 300);
            yield return ("fall", CutSceneFall, 180);
            yield return ("smith", () => CutBench("smith", "FueledSmithy", "Make_MeleeWeapon_Mace", "Steel", 75, new CutLook
            {
                gender = Gender.Male, body = "Hulk", age = 44, hair = "Bob", hairColour = "#3a2a1e", skin = "#b07850", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#c8b090"), ("Apparel_Pants", "#4a3a2a") },
            }), 240);
            yield return ("tailor", () => CutBench("tailor", "HandTailoringBench", "Make_Apparel_BasicShirt", "Cloth", 75, new CutLook
            {
                gender = Gender.Female, age = 52, hair = "FancyBun", hairColour = "#c8c0c8", skin = "#f2d2b6",
                wear = new[] { ("Apparel_CollarShirt", "#e86a8a"), ("Apparel_Pants", "#4a4a6a") },
            }), 240);
            yield return ("harp", () => CutInstrument("harp", "Harp", new CutLook
            {
                gender = Gender.Female, age = 23, xenotype = "Highmate", hair = "Long", hairColour = "#d8b060", skin = "#e8b8d8", skinAlways = true,
                wear = new[] { ("Apparel_Dress|Apparel_RobeRoyal|Apparel_Robe", "#e8e0f8") },
            }, 70f), 240);
            yield return ("drum", () => CutInstrument("drum", "Drum", new CutLook
            {
                gender = Gender.Male, age = 27, xenotype = "Neanderthal", hair = "Primal", hairColour = "#2a1a10", beard = "Stubble",
                wear = new[] { ("Apparel_TribalA", "#a06a3a"), ("Apparel_TribalHeaddress", null) },
            }, 45f), 240);
            // Races (want the race mods: M3AT_ADD_MODS)
            yield return ("kiiro", () => CutFighter("kiiro", new CutLook
            {
                race = "Kiiro_Race", gender = Gender.Female, age = 22,
                wear = new (string, string)[] { ("Kiiro_CasualDress|Apparel_ShirtRuffle", null) },
                weapon = "Kiiro_TwoHandSword|MeleeWeapon_LongSword",
            }, true), 200);
            yield return ("kiirogun", () => CutGunner("kiirogun", new CutLook
            {
                race = "Kiiro_Race", gender = Gender.Female, age = 24,
                wear = new (string, string)[] { ("Kiiro_MaidDressV|Apparel_ShirtRuffle", null) },
                weapon = "Kiiro_TRWeapon_SMG|Gun_HeavySMG",
            }, new IntVec3(-10, 0, -1)), 240);
            yield return ("milira", () => CutFighter("milira", new CutLook
            {
                race = "Milira_Race", gender = Gender.Female, age = 22,
                wear = new (string, string)[] { ("Milira_BasicDressI|Apparel_ShirtRuffle", null) },
                weapon = "MeleeWeapon_Spear",
            }, true), 200);
            yield return ("miliwalk", () => CutMover("miliwalk", new CutLook
            {
                race = "Milira_Race", gender = Gender.Female, age = 24,
                wear = new (string, string)[] { ("Milira_ArtemisArmor|Milira_BasicDressI", null) },
            }, LocomotionUrgency.Walk), 150);
            yield return ("miho", () => CutGunner("miho", new CutLook
            {
                race = "Alien_Miho", gender = Gender.Female, age = 22,
                wear = new (string, string)[] { ("Miho_Apparel_OnSkin_OrnatedMiho", null) },
                weapon = "Miho_Pistol|Gun_Autopistol",
            }, new IntVec3(10, 0, -2)), 240);
            yield return ("ratkin", () => CutMover("ratkin", new CutLook
            {
                race = "Ratkin", gender = Gender.Female, age = 20,
                wear = new (string, string)[] { ("RK_SummerDress", null), ("RK_StrawHat", null) },
            }, LocomotionUrgency.Sprint), 120);
            yield return ("ratkingun", () => CutGunner("ratkingun", new CutLook
            {
                race = "Ratkin", gender = Gender.Male, age = 24,
                wear = new (string, string)[] { ("RK_GaurdenUniform|Apparel_BasicShirt", null) },
                weapon = "RK_Rifle|Gun_BoltActionRifle",
            }, new IntVec3(-10, 0, -1)), 240);
            yield return ("wolfein", () => CutFighter("wolfein", new CutLook
            {
                race = "Wolfein_Race", gender = Gender.Female, age = 24,
                wear = new (string, string)[] { ("Wolfein_MaidOutfit", null) },
                weapon = "MeleeWeapon_LongSword",
            }, false), 200);
            yield return ("maru", () => CutMover("maru", new CutLook
            {
                race = "Maru", gender = Gender.Female, age = 22,
                wear = new (string, string)[] { ("MR_HuntingCoat", null), ("MR_Gadabouthat", null) },
            }, LocomotionUrgency.Walk), 150);
            yield return ("wardog", () => CutGunner("wardog", new CutLook
            {
                gender = Gender.Male, age = 30, xenotype = "CaneBellum",
                wear = new (string, string)[] { ("CG_ArmyUniform|Apparel_BasicShirt", null), ("CG_Armycoat|Apparel_Duster", null), ("CG_NewHelmet|Apparel_SimpleHelmet", null) },
                weapon = "CGGun_MauserRifle|Gun_BoltActionRifle",
            }, new IntVec3(10, 0, -1)), 240);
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
            Note("cutanims " + s.name + ": drawn as " + string.Join(", ", s.subjects.Select(p => p.def.defName + " " + IsoRim.Api.FigureModeOf(p) + " (kind " + p.kindDef?.defName + ")")));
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
            List<(Thing, IntVec3, Rot4)> hidden = new List<(Thing, IntVec3, Rot4)>();
            foreach (Thing h in s.hide?.Invoke() ?? Enumerable.Empty<Thing>())
            {
                if (h != null && h.Spawned)
                {
                    hidden.Add((h, h.Position, h.Rotation));
                    h.DeSpawn();
                }
            }
            if (CutMainView())
            {
                // The main view on the same pose (Pose reads these), the subject hidden from our drawer for its pictures.
                lookAt = new Vector3(f.x, 0f, f.z);
                lookYaw = yaw;
                lookPitch = s.pitch;
                lookDistance = s.distance;
                lookHeight = s.height;
                cutViewFov = CutFov;
                WalkFigures.SeenGap = 15;   // (the subject's hidden frames don't break its eases)
                yield return null;
                yield return null;
                yield return CutScenePicture(Path.Combine(dir, tag + "_with.png"));
                for (int k = 0; k < s.subjects.Length; k++)
                {
                    WalkFigures.HiddenTestPawn = s.subjects[k].thingIDNumber;
                    yield return null;
                    yield return null;
                    yield return CutScenePicture(Path.Combine(dir, tag + "_wo" + k + ".png"));
                }
                WalkFigures.HiddenTestPawn = -1;
            }
            else
            {
                yield return CutPhoto(Path.Combine(dir, tag + "_with.png"), pose, width, height, null);
                for (int k = 0; k < s.subjects.Length; k++)
                {
                    yield return CutPhoto(Path.Combine(dir, tag + "_wo" + k + ".png"), pose, width, height, s.subjects[k]);
                }
            }
            foreach ((Thing h, IntVec3 at, Rot4 rot) in hidden)
            {
                if (!h.Spawned && !h.Destroyed)
                {
                    GenSpawn.Spawn(h, at, map, rot);
                }
            }
        }

        // M3AT_CUT_VIEW=main (2026-12-13): the pictures taken from the main view (Api.RequestSceneImage) rather than IsoRim's
        // offscreen photo (Api.CaptureView). The photo makes no scene grabs, so our screen-space outline is drawn there as the
        // plain silhouette (no lines inside the figure, none at clothing edges, lighter); the main view draws it as in play.
        // The subject is left out of its picture by our drawer (WalkFigures.HiddenTestPawn), not despawned. Slower, and the
        // window's size: each picture is halved (2x2 pixels averaged), so a 4K window gives about 1900x1060, the framing of
        // the photos' 1920x1080.
        private static bool CutMainView()
        {
            return LaunchEnv.Get("M3AT_CUT_VIEW") == "main";
        }

        private static float cutViewFov;   // (Pose: the main view's field of view while cut-out pictures are taken from it; 0 off)

        private static IEnumerator CutScenePicture(string file)
        {
            bool done = false;
            bool asked = IsoRim.Api.RequestSceneImage(tex =>
            {
                if (tex != null)
                {
                    int w = tex.width / 2, h = tex.height / 2, W = tex.width;
                    Color32[] px = tex.GetPixels32();
                    Color32[] half = new Color32[w * h];
                    for (int y = 0; y < h; y++)
                    {
                        for (int x = 0; x < w; x++)
                        {
                            Color32 a = px[2 * y * W + 2 * x], b = px[2 * y * W + 2 * x + 1], c = px[(2 * y + 1) * W + 2 * x], d = px[(2 * y + 1) * W + 2 * x + 1];
                            half[y * w + x] = new Color32((byte)((a.r + b.r + c.r + d.r + 2) / 4), (byte)((a.g + b.g + c.g + d.g + 2) / 4),
                                (byte)((a.b + b.b + c.b + d.b + 2) / 4), 255);
                        }
                    }
                    Texture2D small = new Texture2D(w, h, TextureFormat.RGBA32, false);
                    small.SetPixels32(half);
                    small.Apply(false, false);
                    File.WriteAllBytes(file, small.EncodeToPNG());
                    UnityEngine.Object.Destroy(small);
                    UnityEngine.Object.Destroy(tex);
                }
                done = true;
            }, new IsoRim.SceneImageOptions { IncludeOverlays = false });
            for (int i = 0; asked && i < 180 && !done; i++)
            {
                yield return null;
            }
            if (!asked)
            {
                Note("cut: main view picture not taken for " + Path.GetFileName(file));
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
            CutSetMouths();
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
            WalkFigures.HiddenTestPawn = -1;
            WalkFigures.SeenGap = 2;
            cutViewFov = 0f;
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

        private static void CutGround(int xr, int zr, string terrain = null)
        {
            ClearPatch();
            ClearRock(Mathf.Max(xr, zr) + 1);
            CutClearBuildings(45f);
            TerrainDef ground = null;
            string named = terrain ?? LaunchEnv.Get("M3AT_CUT_GROUND");   // (terrain: a|b, the first loaded; water for the swim)
            if (named != null && named.Contains("|"))
            {
                named = named.Split('|').FirstOrDefault(n => DefDatabase<TerrainDef>.GetNamedSilentFail(n) != null);
            }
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
            // The same floor laid far out behind the scene (the camera looks north from the south), rocks and plants taken off
            // it (2026-12-11, Maru: the green area didn't reach far enough). From the low camera what is seen behind a pawn's
            // head and weapon lies 15-20 cells off; there grey rocks and walls matched a grey blade and were cut through it.
            for (int dx = -CutFarSide; dx <= CutFarSide; dx++)
            {
                for (int dz = zr + 1; dz <= CutFarBack; dz++)
                {
                    IntVec3 c = middle + new IntVec3(dx, 0, dz);
                    if (!c.InBounds(map))
                    {
                        continue;
                    }
                    foreach (Thing t in c.GetThingList(map).ToList())
                    {
                        if (!t.Destroyed && !spawned.Contains(t) && !(t is Pawn) && (t is Plant || t is Filth || t.def.category == ThingCategory.Item
                            || t.def.building != null && t.def.building.isNaturalRock) && t.def.destroyable)
                        {
                            t.Destroy(DestroyMode.Vanish);
                        }
                    }
                    if (c.GetEdifice(map) != null)
                    {
                        continue;
                    }
                    floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                    map.terrainGrid.SetTerrain(c, ground);
                }
            }
        }

        private const int CutFarBack = 35, CutFarSide = 25;   // cells behind the scene, and to each side, the floor reaches

        // The quick-test base's walls (and roofs) round the scene taken away (2026-12-11): a grey blade, hair or helmet seen in
        // front of the grey walls changed too little between the two photos and was cut through (thin see-through lines
        // across the Wolfein's sword, a notch in the chopper's helmet). What the scene itself spawned is kept.
        private static void CutClearBuildings(float radius)
        {
            foreach (Thing t in map.listerThings.ThingsInGroup(ThingRequestGroup.BuildingArtificial).ToList())
            {
                if (!t.Destroyed && t.def.destroyable && !spawned.Contains(t) && (t.Position - middle).LengthHorizontal <= radius)
                {
                    t.Destroy(DestroyMode.Vanish);
                }
            }
            foreach (IntVec3 c in GenRadial.RadialCellsAround(middle, Mathf.Min(radius, GenRadial.MaxRadialPatternRadius - 1f), true))
            {
                if (c.InBounds(map) && map.roofGrid.RoofAt(c) is RoofDef roof && !roof.isNatural)
                {
                    map.roofGrid.SetRoof(c, null);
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
            PawnKindDef raceKind = null;
            if (look.race != null)
            {
                raceKind = RaceKindOf(DefDatabase<ThingDef>.GetNamedSilentFail(look.race));
                if (raceKind == null)
                {
                    Note("cut: no race " + look.race + " (mod not loaded?), a human instead");
                }
            }
            Pawn pawn = null;
            // (the generator threw once for the Highmate, 2026-12-08, run first in a fresh game: another seed then)
            for (int attempt = 0; pawn == null; attempt++)
            {
                Rand.PushState(20261208 + (look.seed != 0 ? look.seed : (look.hair ?? "").GetHashCode()) + look.age + attempt * 7919);
                try
                {
                    PawnGenerationRequest req = new PawnGenerationRequest(raceKind ?? PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedGender: look.gender, fixedBiologicalAge: look.age, fixedChronologicalAge: look.age,
                        developmentalStages: child ? DevelopmentalStage.Child : DevelopmentalStage.Adult,
                        forcedXenotype: raceKind != null ? null : attempt < 2 ? xeno ?? XenotypeDefOf.Baseliner : XenotypeDefOf.Baseliner, mustBeCapableOfViolence: !child, allowAddictions: false);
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
            PreviewDress(pawn, look.wear.Select(w => (CutFirstDef(w.Item1)?.defName ?? w.Item1, w.Item2)).ToArray());
            if (look.weapon != null && CutFirstDef(look.weapon) is ThingDef wd)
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
            if (look.mouth != null)
            {
                cutMouths[pawn.thingIDNumber] = look.mouth;
            }
            return pawn;
        }

        private static readonly Dictionary<int, string> cutMouths = new Dictionary<int, string>();

        // The mouths asked for (CutLook.mouth) set on Facial Animation's mouth controller, once the faces have been drawn
        // (its controllers are set up on the first draws), as the stubble scenario sets a skin type.
        private static void CutSetMouths()
        {
            foreach (Pawn pawn in map.mapPawns.AllPawns.ToList())
            {
                if (!cutMouths.TryGetValue(pawn.thingIDNumber, out string names))
                {
                    continue;
                }
                cutMouths.Remove(pawn.thingIDNumber);
                ThingComp mouth = pawn.AllComps.FirstOrDefault(c => c.GetType().Name == "MouthControllerComp");
                if (mouth == null)
                {
                    Note("cut: no Facial Animation mouth controller on " + pawn.LabelShort);
                    continue;
                }
                Type t = mouth.GetType();
                PropertyInfoOf(t, "FaceTypeDefName", out System.Reflection.PropertyInfo byName);
                string had = (string)byName.GetValue(mouth);
                string set = null;
                foreach (string name in names.Split('|'))
                {
                    byName.SetValue(mouth, name);
                    if ((string)byName.GetValue(mouth) == name)
                    {
                        set = name;
                        break;
                    }
                }
                t.GetMethod("SetDirty")?.Invoke(mouth, null);
                t.GetMethod("ReloadIfNeed")?.Invoke(mouth, null);
                Note("cut: " + pawn.LabelShort + "'s mouth " + had + " -> " + (set ?? had + " (none of " + names + " loaded)"));
            }
        }

        private static void PropertyInfoOf(Type t, string name, out System.Reflection.PropertyInfo p)
        {
            p = t.GetProperty(name);
        }

        // The first loaded ThingDef of "a|b|c".
        private static ThingDef CutFirstDef(string names)
        {
            return names?.Split('|').Select(n => DefDatabase<ThingDef>.GetNamedSilentFail(n)).FirstOrDefault(d => d != null);
        }
    }
}
#endif
