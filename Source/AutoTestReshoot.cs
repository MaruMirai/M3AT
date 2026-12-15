#if AUTOTEST
using System;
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
    // reshoot[_<group or take>] (2026-12-14 night, 4_anim_review): Maru's review of the Humanoid clip reel
    // (previews/style_anim_2026-12-11/, review(7)) asked for clips to be filmed as they really happen in play: with the
    // weapon or prop in hand, lying ones on the ground, the real situation, a steady camera close and angled to see the
    // motion. The clip reel's `clips` fallback (a clip laid over the idle, no props) is what this replaces. One plain video
    // per take, film_<take>.mp4 (StyleFilm), the take named for the clip it is made to show; the .clips.txt beside it
    // says what was posed. Groups: w (drafted stances, a weapon found that the game gives that stance), s (with a shield),
    // d (holster draws), m (blows), l (life), p (lying and pairs). M3AT_BODYSTYLE picks the body as for any run.
    internal static partial class AutoTest
    {
        private static IEnumerator ReshootTest(string only)
        {
            if (only != null && only.Length == 0)
            {
                only = null;
            }
            CutDaylight();
            int filmed = 0;
            foreach ((string group, string name, Func<CutScene> make, int ticks) in ReshootTakes())
            {
                if (only != null && only != group && only != name)
                {
                    continue;
                }
                CutScene scene = null;
                try
                {
                    scene = make();
                }
                catch (Exception e)
                {
                    Note("reshoot " + name + ": failed to set up: " + e.GetType().Name + " " + e.Message);
                }
                if (scene == null)
                {
                    continue;
                }
                // (the first run's takes, at the cut-out scenes' distances, showed the figure a quarter of the frame high;
                // M3AT_RESHOOT_CLOSE scales every take's distance, 0.6 by default)
                scene.distance *= float.TryParse(LaunchEnv.Get("M3AT_RESHOOT_CLOSE"), System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out float close) && close > 0.1f ? close : 0.6f;
                IEnumerator run = StyleFilm(scene, ticks);
                while (true)
                {
                    bool more;
                    try
                    {
                        more = run.MoveNext();
                    }
                    catch (Exception e)
                    {
                        Note("reshoot " + name + ": failed while filming: " + e.GetType().Name + " " + e.Message);
                        StopRenderer();
                        break;
                    }
                    if (!more)
                    {
                        break;
                    }
                    yield return run.Current;
                }
                ReshootTidy();
                filmed++;
            }
            CutEnd();
            Check("reshoot: filmed", filmed > 0, filmed + " takes");
        }

        private static void ReshootTidy()
        {
            WalkFigures.LovinSpoonTest = -1;
            WalkFigures.LovinCaressTest = -1;
            if (reshootBlanketsWere != null)
            {
                SettingsMod.Settings.bedBlankets = reshootBlanketsWere.Value;
                reshootBlanketsWere = null;
            }
        }

        private static bool? reshootBlanketsWere;

        private static IEnumerable<(string, string, Func<CutScene>, int)> ReshootTakes()
        {
            foreach (string clip in new[] { "drafted_rifle", "drafted_pistol", "drafted_melee", "drafted_launcher", "drafted_heavy", "drafted_OneHandedPistol" })
            {
                yield return ("w", clip, () => ReshootDrafted(clip, null), 300);
            }
            foreach (string clip in new[] { "drafted_shield_pistol", "drafted_shield_melee", "drafted_shield_unarmed", "drafted_shield_Gun_Revolver",
                "drafted_shield_OneHandedPistol", "drafted_shield_Gun_Autopistol" })
            {
                yield return ("s", clip, () => ReshootDrafted(clip, clip.Contains("melee") ? "CE_Apparel_MeleeShield" : "CE_Apparel_BallisticShield"), 330);
            }
            yield return ("d", "draw_back_melee_2h", () => ReshootDraw("draw_back_melee_2h", "MeleeWeapon_LongSword", false, false, 140f), 420);
            yield return ("d", "draw_pack_R_rifle", () => ReshootDraw("draw_pack_R_rifle", "Gun_AssaultRifle", true, false, 125f), 420);
            yield return ("d", "draw_pack_R_bow", () => ReshootDraw("draw_pack_R_bow", "Bow_Recurve", true, false, 125f), 420);
            yield return ("d", "draw_pack_R_melee_2h", () => ReshootDraw("draw_pack_R_melee_2h", "MeleeWeapon_LongSword", true, false, 125f), 420);
            yield return ("d", "draw_hip_R_handgun", () => ReshootDraw("draw_hip_R_handgun", "Gun_Autopistol", false, false, 45f), 420);
            yield return ("d", "draw_grenade_L_grenade", () => ReshootDraw("draw_grenade_L_grenade", "Weapon_GrenadeFrag", false, false, -20f), 420);
            yield return ("d", "draw_grenade_arm_grenade", () => ReshootDraw("draw_grenade_arm_grenade", "Weapon_GrenadeFrag", false, true, -40f), 420);

            yield return ("m", "melee_2h", () => ReshootBlow("melee_2h", w => false, false, -30f), 420);
            yield return ("m", "melee_down_2h", () => ReshootBlow("melee_down_2h", w => false, true, -30f), 420);
            yield return ("m", "melee_down_1h", () => ReshootBlow("melee_down_1h", w => false, true, -30f), 420);
            yield return ("m", "melee_down_fist_L", () => ReshootBlow("melee_down_fist_L", w => w == null, true, -30f), 480);
            yield return ("m", "melee_butt_bow", () => ReshootBlow("melee_butt_bow", w => w?.defName == "Bow_Recurve", false, -30f), 420);
            yield return ("m", "melee_down_butt_bow", () => ReshootBlow("melee_down_butt_bow", w => w?.defName == "Bow_Recurve", true, 35f), 420);
            yield return ("m", "melee_butt_CE_DisposableRocketLauncher", () => ReshootBlow("melee_butt_CE_DisposableRocketLauncher", w => w?.defName == "CE_DisposableRocketLauncher", false, -30f), 420);
            yield return ("m", "melee_down_butt_CE_DisposableRocketLauncher", () => ReshootBlow("melee_down_butt_CE_DisposableRocketLauncher", w => w?.defName == "CE_DisposableRocketLauncher", true, -30f), 420);
            yield return ("m", "melee_down_butt_rifle", () => ReshootBlow("melee_down_butt_rifle", w => w?.defName == "Gun_AssaultRifle", true, -30f), 420);
            yield return ("m", "melee_butt_heavy", () => ReshootBlow("melee_butt_heavy", w => w?.defName == "Gun_Minigun", false, -30f), 420);
            yield return ("m", "melee_down_butt_heavy", () => ReshootBlow("melee_down_butt_heavy", w => w?.defName == "Gun_Minigun", true, -30f), 420);
            yield return ("m", "melee_fist", () => ReshootBlow("melee_fist", w => w == null, false, -30f), 480);

            yield return ("l", "carry_cradle", ReshootCradle, 300);
            yield return ("l", "carry_play", () => ReshootBabyPlay("carry_play", "PlayWalking"), 420);
            yield return ("l", "work_play", () => ReshootBabyPlay("work_play", "PlayStatic"), 420);
            yield return ("l", "work_toys", () => ReshootBabyPlay("work_toys", "PlayToys"), 420);
            yield return ("l", "work_crouch", () => ReshootBenchAt("work_crouch", "CraftingSpot", "Make_SmokeleafJoint", "SmokeleafLeaves", false, -55f), 360);
            yield return ("l", "work_chair", () => ReshootBenchAt("work_chair", "CraftingSpot", "Make_SmokeleafJoint", "SmokeleafLeaves", true, -60f), 360);
            yield return ("l", "work_bench_sit", () => ReshootBenchAt("work_bench_sit", "DrugLab", "Make_SmokeleafJoint", "SmokeleafLeaves", true, -60f), 360);
            yield return ("l", "work_hammer_bench", () => ReshootBenchAt("work_hammer_bench", "TableStonecutter", "Make_StoneBlocksGranite", "ChunkGranite", false, -60f), 360);
            yield return ("l", "work_hammer_bench_sit", () => ReshootBenchAt("work_hammer_bench_sit", "TableStonecutter", "Make_StoneBlocksGranite", "ChunkGranite", true, -60f), 360);
            yield return ("l", "work_hammer", ReshootWall, 420);
            yield return ("l", "work_piano", () => ReshootInstrument("work_piano", "Piano", false), 360);
            yield return ("l", "work_piano_sit", () => ReshootInstrument("work_piano_sit", "Piano", true), 420);
            yield return ("l", "work_harp", () => ReshootInstrument("work_harp", "Harp", false), 360);
            yield return ("l", "work_harp_sit", () => ReshootInstrument("work_harp_sit", "Harp", true), 360);
            yield return ("l", "work_visit", ReshootVisit, 420);
            yield return ("l", "work_meditate", ReshootMeditate, 360);
            yield return ("l", "smoke", ReshootSmoke, 420);
            yield return ("l", "read", ReshootRead, 360);
            yield return ("l", "wave", ReshootWave, 360);
            yield return ("l", "burning", ReshootBurning, 300);
            yield return ("l", "work_tame_kneel", ReshootTameKneel, 360);
            yield return ("l", "work_research", () => ReshootResearch("work_research", true), 360);
            yield return ("l", "work_research_floor", () => ReshootResearch("work_research_floor", false), 360);
            yield return ("l", "work_scythe", ReshootHarvest, 360);
            yield return ("l", "work_hands", ReshootRefuel, 300);
            yield return ("l", "eat_stand", ReshootEatStand, 360);
            foreach (string part in new[] { "arm_L", "arm_R", "chest_L", "chest_R", "belly_R", "belly_L" })
            {
                yield return ("h", "hurt_" + part, () => ReshootHurt(part), 300);
            }

            yield return ("f", "cower", ReshootCower, 420);
            yield return ("f", "toss", ReshootToss, 420);
            yield return ("u", "sleep", ReshootSleep, 300);
            yield return ("u", "work_broom", ReshootBroom, 360);
            yield return ("p", "lovin", () => ReshootLovin("lovin", 0), 360);
            yield return ("p", "lovin_caress", () => ReshootLovin("lovin_caress", 0, 3), 360);
            yield return ("p", "spoon", () => ReshootLovin("spoon", 1), 360);
            yield return ("p", "downed", () => ReshootDowned("downed", false), 240);
            yield return ("p", "downed_side", () => ReshootDowned("downed_side", true), 240);
            yield return ("p", "dress_head", ReshootDressHead, 420);
        }

        // ---- finding a weapon the game gives a clip ----

        private static object WfCall(string name, params object[] args)
        {
            MethodInfo m = typeof(WalkFigures).GetMethods(BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Static)
                .FirstOrDefault(x => x.Name == name && x.GetParameters().Length == args.Length);
            return m?.Invoke(null, args);
        }

        private static IEnumerable<ThingDef> ReshootWeapons()
        {
            return DefDatabase<ThingDef>.AllDefsListForReading.Where(d => d.IsWeapon && d.equipmentType == EquipmentType.Primary && !d.destroyOnDrop
                && d.thingClass != null && typeof(ThingWithComps).IsAssignableFrom(d.thingClass) && d.weaponTags != null && !d.weaponTags.Contains("Bladelink")
                && d.IsWithinCategory(ThingCategoryDefOf.Weapons) && !d.IsDrug && d.ingestible == null)
                .OrderBy(d => d.modContentPack != null && d.modContentPack.IsOfficialMod ? 0 : 1).ThenBy(d => d.defName);
        }

        private static ThingWithComps ReshootMake(ThingDef def)
        {
            return (ThingWithComps)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
        }

        // A weapon whose drafted stance (or with a shield up, its shield stance) is that clip; null for bare hands (found
        // too: the unarmed stance); "forced" when no loaded weapon has it, and one of its kind is given it for the take.
        private static ThingDef WeaponForStance(string clip, bool shield, out bool none, out string how)
        {
            none = false;
            how = "found";
            if (clip.EndsWith("_unarmed"))
            {
                none = true;
                return null;
            }
            foreach (ThingDef def in ReshootWeapons())
            {
                string got;
                try
                {
                    ThingWithComps made = ReshootMake(def);
                    got = shield ? WfCall("ShieldClip", def) as string : WfCall("PlainDraftedClip", made) as string;
                    if (got == clip && WfCall("AsSlab", made) is bool slab && slab)
                    {
                        continue;   // (drawn as its sprite slab it plays the clip's _slab stance instead)
                    }
                }
                catch (Exception)
                {
                    continue;
                }
                if (got == clip)
                {
                    return def;
                }
            }
            // None loaded plays it (the kinds' stances are for other mods' weapons): one of the kind, its stance forced.
            string kind = clip.Substring(clip.LastIndexOf('_') + 1);
            string stand = kind == "rifle" ? "Gun_AssaultRifle" : kind == "pistol" || kind == "OneHandedPistol" ? "Gun_Autopistol" : kind == "melee" ? "MeleeWeapon_Knife"
                : kind == "launcher" ? "Gun_TripleRocket" : kind == "heavy" ? "Gun_Minigun" : "Gun_Autopistol";
            ThingDef forced = DefDatabase<ThingDef>.GetNamedSilentFail(stand);
            if (forced != null)
            {
                FieldInfo f = typeof(WalkFigures).GetField(shield ? "shieldStanceOf" : "stanceOf", BindingFlags.NonPublic | BindingFlags.Static);
                if (f?.GetValue(null) is Dictionary<ThingDef, string> table)
                {
                    table[forced] = clip;
                    how = "forced on " + stand + " (no loaded weapon plays it: it is the stance for other mods' weapons of the kind)";
                }
            }
            return forced;
        }

        private static ThingDef BlowWeapon(string clip, Func<ThingDef, bool> pick, out string how)
        {
            how = "named";
            if (clip == "melee_2h" || clip == "melee_down_2h" || clip == "melee_down_1h")
            {
                string type = clip.EndsWith("2h") ? "melee_2h" : "melee_1h";
                SkinnedFigure skin = WalkFigures.Skin;
                foreach (ThingDef def in ReshootWeapons())
                {
                    if (!def.IsMeleeWeapon)
                    {
                        continue;
                    }
                    string t = WfCall("TypeOf", def) as string;
                    string name = WfCall("WeaponName", def) as string;
                    if (t == type && skin != null && !skin.Has(type + "_" + name))
                    {
                        how = "found (" + type + " with no blows of its own)";
                        return def;
                    }
                }
                how = "none found";
                return null;
            }
            return ReshootWeapons().FirstOrDefault(d => pick(d));
        }

        private static CutLook ReshootSoldier(string weapon, int seed)
        {
            return new CutLook
            {
                gender = seed % 2 == 0 ? Gender.Male : Gender.Female, age = 29 + seed % 7, hair = seed % 2 == 0 ? "Recruit" : "Bob", hairColour = "#3a2a1e", skin = "#d8b090",
                wear = new[] { ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", null) },
                weapon = weapon, seed = 4100 + seed,
            };
        }

        // ---- the takes ----

        // Standing drafted with the weapon the game gives that stance (with a shield on, ShieldUp: the guard and its stance):
        // drawn from the holster at the start, then held.
        private static CutScene ReshootDrafted(string clip, string shield)
        {
            CutGround(8, 5);
            ThingDef def = WeaponForStance(clip, shield != null, out bool none, out string how);
            if (def == null && !none)
            {
                Note("reshoot " + clip + ": no weapon");
                return null;
            }
            Pawn p = CutPawn(middle, ReshootSoldier(def?.defName, clip.GetHashCode() & 7));
            if (shield != null)
            {
                ThingDef sd = DefDatabase<ThingDef>.GetNamedSilentFail(shield);
                if (sd == null)
                {
                    Note("reshoot " + clip + ": no " + shield + " (Combat Extended?)");
                    return null;
                }
                p.apparel.Wear((Apparel)ThingMaker.MakeThing(sd, GenStuff.DefaultStuffFor(sd)), false);
            }
            Note("reshoot " + clip + ": weapon " + (def?.defName ?? "none") + " (" + how + ")" + (shield != null ? ", shield " + shield : ""));
            return new CutScene
            {
                name = clip, subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    p.Rotation = Rot4.South;
                    if (t == 20)
                    {
                        p.drafter.Drafted = true;
                    }
                    if (t >= 20 && p.CurJobDef != JobDefOf.Wait_Combat && p.CurJobDef != JobDefOf.Wait)
                    {
                        Hold(p);
                    }
                },
                yaws = new[] { -28f }, pitch = 10f, distance = 2.6f, height = 0.62f, settle = 30,
            };
        }

        // Drafted, undrafted and drafted again, the weapon drawn from its holster each time (pack: Combat Extended's
        // backpack and a jump pack, so a big slot goes down the pack's side; belt: a shield belt, so the grenades go on the
        // arm).
        private static CutScene ReshootDraw(string clip, string weapon, bool pack, bool belt, float yaw)
        {
            CutGround(8, 5);
            if (DefDatabase<ThingDef>.GetNamedSilentFail(weapon) == null)
            {
                Note("reshoot " + clip + ": no " + weapon);
                return null;
            }
            Pawn p = CutPawn(middle, ReshootSoldier(weapon, 3));
            foreach (string gear in pack ? new[] { "CE_Apparel_Backpack", "Apparel_PackJump" } : belt ? new[] { "Apparel_ShieldBelt" } : new string[0])
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(gear);
                if (def == null)
                {
                    Note("reshoot " + clip + ": no " + gear);
                    continue;
                }
                p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
            }
            if (weapon == "Weapon_GrenadeFrag")
            {
                ThingWithComps more = ReshootMake(DefDatabase<ThingDef>.GetNamed(weapon));
                more.stackCount = 1;
                p.inventory.innerContainer.TryAdd(more);
            }
            return new CutScene
            {
                name = clip, subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    p.Rotation = Rot4.South;
                    if (t == 30 || t == 270)
                    {
                        p.drafter.Drafted = true;
                    }
                    if (t == 160)
                    {
                        p.drafter.Drafted = false;
                    }
                    if (p.CurJobDef != JobDefOf.Wait_Combat && p.CurJobDef != JobDefOf.Wait)
                    {
                        Hold(p);
                    }
                },
                yaws = new[] { yaw }, pitch = 12f, distance = 2.7f, height = 0.6f, settle = 40,
            };
        }

        // Blows at sandbags (down: at an enemy lying downed, its wounds taken off every tick so it lives) with the
        // weapon picked (null: bare hands).
        private static CutScene ReshootBlow(string clip, Func<ThingDef, bool> pick, bool down, float yaw)
        {
            ThingDef weapon = BlowWeapon(clip, pick, out string how);
            bool fists = clip.Contains("fist");
            if (weapon == null && !fists)
            {
                Note("reshoot " + clip + ": no weapon (" + how + ")");
                return null;
            }
            CutGround(10, 5);
            Pawn p = CutPawn(middle, ReshootSoldier(weapon?.defName, 5));
            p.skills.GetSkill(SkillDefOf.Melee).Level = 12;
            Thing target;
            Pawn lying = null;
            if (down)
            {
                lying = CutPawn(middle + IntVec3.East, new CutLook { gender = Gender.Male, age = 40, hair = "Shaved", hairColour = "#222222", seed = 777,
                    wear = new[] { ("Apparel_BasicShirt", "#8a3a30"), ("Apparel_Pants", "#3a3a3a") } });
                Faction enemy = Find.FactionManager.RandomEnemyFaction(false, false, true);
                if (enemy != null)
                {
                    lying.SetFaction(enemy);
                }
                lying.health.AddHediff(HediffDefOf.Anesthetic);
                target = lying;
            }
            else
            {
                target = CutTarget(IntVec3.East);
            }
            Note("reshoot " + clip + ": weapon " + (weapon?.defName ?? "fists") + " (" + how + ")" + (down ? ", at a downed enemy" : ", at sandbags"));
            return new CutScene
            {
                name = clip, subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (lying != null)
                    {
                        foreach (Hediff_Injury h in lying.health.hediffSet.hediffs.OfType<Hediff_Injury>().ToList())
                        {
                            lying.health.RemoveHediff(h);
                        }
                    }
                    if (lying == null)
                    {
                        CutMeleeAt(p, target);
                    }
                    else if (p.CurJobDef != JobDefOf.AttackMelee)
                    {
                        // (a target down: the attack ends at once unless it is to finish it off)
                        Job job = JobMaker.MakeJob(JobDefOf.AttackMelee, lying);
                        job.playerForced = true;
                        job.killIncappedTarget = true;
                        job.expiryInterval = 100000;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { yaw }, pitch = down ? 20f : 12f, distance = 3.0f, height = down ? 0.45f : 0.6f, settle = 60,
            };
        }

        private static Pawn ReshootBaby(IntVec3 at)
        {
            Pawn baby = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                fixedBiologicalAge: 0.6f, fixedChronologicalAge: 0.6f, developmentalStages: DevelopmentalStage.Baby));
            Spawn(baby, at);
            return baby;
        }

        private static CutLook ReshootParent()
        {
            return new CutLook { gender = Gender.Female, age = 27, hair = "Bob", hairColour = "#2a1a12", skin = "#c08a62", seed = 31,
                wear = new[] { ("Apparel_BasicShirt", "#7a9ab0"), ("Apparel_Pants", "#4a3a2a") } };
        }

        // A mother holding her baby, standing (carry_cradle).
        private static CutScene ReshootCradle()
        {
            if (!ModsConfig.BiotechActive)
            {
                return null;
            }
            CutGround(8, 5);
            Pawn mother = CutPawn(middle, ReshootParent());
            Pawn baby = ReshootBaby(middle + IntVec3.East);
            mother.carryTracker.TryStartCarry(baby, 1, false);
            return new CutScene
            {
                name = "carry_cradle", subjects = new[] { mother, baby }, focus = () => mother.DrawPos,
                each = t => mother.Rotation = Rot4.South,
                yaws = new[] { -25f }, pitch = 12f, distance = 2.4f, height = 0.6f, settle = 40,
            };
        }

        // Playing with a baby by the game's own baby play (Biotech): walking it about in the arms (PlayWalking:
        // carry_play, the baby carried_play), sat on the floor with it (PlayStatic: work_play), at a toy box (PlayToys:
        // work_toys). Begun again whenever it ends.
        private static CutScene ReshootBabyPlay(string name, string jobName)
        {
            if (!ModsConfig.BiotechActive)
            {
                return null;
            }
            CutGround(8, 5);
            Pawn mother = CutPawn(middle + IntVec3.West, ReshootParent());
            Pawn baby = ReshootBaby(middle + IntVec3.East);
            if (jobName == "PlayToys")
            {
                ThingDef box = DefDatabase<ThingDef>.GetNamedSilentFail("ToyBox");
                if (box != null)
                {
                    Thing made = ThingMaker.MakeThing(box, box.MadeFromStuff ? GenStuff.DefaultStuffFor(box) : null);
                    made.SetFaction(Faction.OfPlayer);
                    Spawn(made, middle + new IntVec3(1, 0, 1));
                }
            }
            JobDef jd = DefDatabase<JobDef>.GetNamedSilentFail(jobName);
            if (jd == null)
            {
                Note("reshoot " + name + ": no job " + jobName);
                return null;
            }
            void Go()
            {
                if (baby.needs?.play != null)
                {
                    baby.needs.play.CurLevel = 0f;
                }
                Job job = null;
                foreach (BabyPlayDef def in DefDatabase<BabyPlayDef>.AllDefsListForReading)
                {
                    if (def.jobDef != jd)
                    {
                        continue;
                    }
                    try
                    {
                        object worker = Traverse.Create(def).Property("Worker").GetValue();
                        MethodInfo give = worker?.GetType().GetMethods().FirstOrDefault(m => m.Name == "TryGiveJob");
                        if (give != null)
                        {
                            ParameterInfo[] ps = give.GetParameters();
                            object[] args = ps.Select(pi => pi.ParameterType == typeof(Pawn) ? null : pi.ParameterType == typeof(bool) ? (object)true : null).ToArray();
                            int pawns = 0;
                            for (int i = 0; i < ps.Length; i++)
                            {
                                if (ps[i].ParameterType == typeof(Pawn))
                                {
                                    args[i] = pawns++ == 0 ? mother : baby;
                                }
                            }
                            job = give.Invoke(worker, args) as Job;
                        }
                    }
                    catch (Exception e)
                    {
                        Note("reshoot " + name + ": " + def.defName + " TryGiveJob: " + e.GetBaseException().Message);
                    }
                }
                job = job ?? JobMaker.MakeJob(jd, baby);
                job.playerForced = true;
                mother.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go();
            return new CutScene
            {
                name = name, subjects = new[] { mother, baby }, focus = () => DrawnAt(mother),
                each = t =>
                {
                    if (mother.CurJobDef != jd)
                    {
                        Go();
                    }
                },
                yaws = new[] { -25f }, pitch = 18f, distance = 2.8f, height = 0.5f, settle = 150,
            };
        }

        // A bill at a bench, stood or sat (a dining chair put on the interaction cell), filmed from the front quarter.
        private static CutScene ReshootBenchAt(string name, string benchName, string recipe, string stuff, bool chair, float yaw)
        {
            CutScene s = CutBench(name, benchName, recipe, stuff, stuff.StartsWith("Chunk") ? 1 : 40, new CutLook
            {
                gender = Gender.Male, age = 36, hair = "Wavy", hairColour = "#4a3020", skin = "#d8a880", beard = "Stubble", seed = 52,
                wear = new[] { ("Apparel_CollarShirt", "#c8b890"), ("Apparel_Pants", "#4a4a5a") },
            });
            if (s == null)
            {
                return null;
            }
            Pawn p = s.subjects[0];
            if (stuff.StartsWith("Chunk"))
            {
                for (int i = 0; i < 4; i++)
                {
                    Spawn(ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed(stuff)), p.Position + new IntVec3(-1, 0, i - 1));
                }
            }
            if (chair)
            {
                Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                c.SetFaction(Faction.OfPlayer);
                Spawn(c, p.Position, Rot4.East);
            }
            // (from in front of the worker across the bench, above it: from behind, the chair's back hid the work)
            s.yaws = new[] { yaw };
            s.pitch = 26f;
            s.distance = 3.0f;
            return s;
        }

        // Building a wall: a wooden wall frame with its wood in, finished; a new one once built.
        private static CutScene ReshootWall()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 33, hair = "Recruit", hairColour = "#5a3a22", seed = 61,
                wear = new[] { ("Apparel_BasicShirt", "#c87050"), ("Apparel_Pants", "#4a4438") } });
            p.skills.GetSkill(SkillDefOf.Construction).Level = 0;
            IntVec3 at = middle + IntVec3.East;
            Frame frame = null;
            void NewFrame()
            {
                foreach (Thing t in at.GetThingList(map).ToList())
                {
                    if (t.def == ThingDefOf.Wall)
                    {
                        t.Destroy(DestroyMode.Vanish);
                    }
                }
                frame = (Frame)ThingMaker.MakeThing(ThingDefOf.Wall.frameDef, ThingDefOf.BlocksGranite);
                frame.SetFaction(Faction.OfPlayer);
                Spawn(frame, at);
                Thing blocks = ThingMaker.MakeThing(ThingDefOf.BlocksGranite);
                blocks.stackCount = 5;
                frame.resourceContainer.TryAdd(blocks);
            }
            NewFrame();
            return new CutScene
            {
                name = "work_hammer", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (frame == null || frame.Destroyed)
                    {
                        NewFrame();
                    }
                    if (p.CurJobDef != JobDefOf.FinishFrame)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.FinishFrame, frame);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -35f }, pitch = 12f, distance = 2.8f, height = 0.6f, settle = 60,
            };
        }

        private static CutScene ReshootInstrument(string name, string instrument, bool chair)
        {
            CutScene s = CutInstrument(name, instrument, new CutLook { gender = Gender.Female, age = 26, hair = "Long", hairColour = "#c09060", skin = "#f0d0b0", seed = 71,
                wear = new[] { ("Apparel_CollarShirt", "#e8e0d0"), ("Apparel_Pants", "#30304a") } }, -40f);
            if (s == null)
            {
                return null;
            }
            Pawn p = s.subjects[0];
            if (chair)
            {
                Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                c.SetFaction(Faction.OfPlayer);
                Spawn(c, p.Position, Rot4.East);
            }
            // (from in front of the player and a little above, the instrument to the right: the hands on it in sight)
            s.yaws = new[] { 15f };
            s.pitch = 28f;
            s.distance = 3.6f;
            s.settle = 150;
            return s;
        }

        // Visiting a patient lying on a sleeping spot: sat beside them (work_visit). The camera held on the pair.
        private static CutScene ReshootVisit()
        {
            CutGround(8, 5);
            Thing made = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("SleepingSpot"));
            made.SetFaction(Faction.OfPlayer);
            Building_Bed bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
            Pawn patient = CutPawn(middle + new IntVec3(1, 0, -1), new CutLook { gender = Gender.Male, age = 45, hair = "Elder", hairColour = "#9a9088", seed = 81,
                wear = new[] { ("Apparel_BasicShirt", "#a0a8b0"), ("Apparel_Pants", "#4a4a4a") } });
            Pawn visitor = CutPawn(middle + new IntVec3(-1, 0, 0), new CutLook { gender = Gender.Female, age = 24, hair = "Ponytails", hairColour = "#3a2416", seed = 82,
                wear = new[] { ("Apparel_BasicShirt", "#c06878"), ("Apparel_Pants", "#3a3a50") } });
            BodyPartRecord leg = patient.RaceProps.body.AllParts.FirstOrDefault(r => r.def == BodyPartDefOf.Leg);
            if (leg != null)
            {
                Hediff_Injury cut = (Hediff_Injury)HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed("Cut"), patient, leg);
                cut.Severity = 2f;
                patient.health.AddHediff(cut);
                cut.Tended(1f, 1f);
            }
            patient.jobs.Notify_TuckedIntoBed(bed);
            Vector3 hold = bed.TrueCenter();
            return new CutScene
            {
                name = "work_visit", subjects = new[] { visitor, patient }, focus = () => hold,
                each = t =>
                {
                    if (patient.needs.rest != null)
                    {
                        patient.needs.rest.CurLevel = 1f;
                    }
                    if (visitor.needs.joy != null)
                    {
                        visitor.needs.joy.CurLevel = 0f;
                    }
                    if (!patient.InBed())
                    {
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    if (visitor.CurJobDef != JobDefOf.VisitSickPawn)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.VisitSickPawn, patient);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        visitor.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -20f }, pitch = 30f, distance = 3.2f, height = 0.3f, settle = 200,
            };
        }

        private static CutScene ReshootMeditate()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 31, hair = "Long", hairColour = "#1a1a1a", skin = "#a07050", seed = 91,
                wear = new[] { ("Apparel_Robe", "#8a6aa0") } });
            JobDef jd = JobDefOf.MeditatePray ?? JobDefOf.Meditate;
            return new CutScene
            {
                name = "work_meditate", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (p.CurJobDef != jd)
                    {
                        Job job = JobMaker.MakeJob(jd, middle);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -25f }, pitch = 14f, distance = 2.4f, height = 0.45f, settle = 120,
            };
        }

        private static CutScene ReshootSmoke()
        {
            CutGround(8, 5);
            ThingDef drug = DefDatabase<ThingDef>.GetNamedSilentFail("SmokeleafJoint");
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 38, hair = "Shaved", hairColour = "#3a2a1e", beard = "Full", seed = 101,
                wear = new[] { ("Apparel_CollarShirt", "#6a8aa0"), ("Apparel_Pants", "#3a3a3a") } });
            void Go()
            {
                Thing taken = Spawn(ThingMaker.MakeThing(drug), middle + IntVec3.West);
                Job job = JobMaker.MakeJob(JobDefOf.Ingest, taken);
                job.count = 1;
                job.playerForced = true;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go();
            return new CutScene
            {
                name = "smoke", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Ingest)
                    {
                        Go();
                    }
                },
                yaws = new[] { 55f }, pitch = 8f, distance = 3.2f, height = 0.7f, settle = 90,   // (it faces west, where the joint lay)
            };
        }

        private static CutScene ReshootRead()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 34, hair = "Bob", hairColour = "#6a3a22", seed = 111,
                wear = new[] { ("Apparel_CollarShirt", "#d8d0c0"), ("Apparel_Pants", "#4a5060") } });
            Thing book = Spawn(BookUtility.MakeBook(ThingDefOf.Novel, ArtGenerationContext.Colony), middle + IntVec3.West);
            Vector3 hold = middle.ToVector3Shifted();
            return new CutScene
            {
                name = "read", subjects = new[] { p }, focus = () => hold,
                each = t =>
                {
                    if (p.needs.joy != null)
                    {
                        p.needs.joy.CurLevel = 0f;
                    }
                    if (p.CurJobDef != JobDefOf.Reading)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Reading, book);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    hold = Vector3.Lerp(hold, DrawnAt(p), 0.02f);
                },
                yaws = new[] { -30f }, pitch = 12f, distance = 2.3f, height = 0.65f, settle = 150,
            };
        }

        // On fire on its feet: the pawn set alight and held to a wait (else it rolls), its burns taken off each tick.
        private static CutScene ReshootBurning()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 30, hair = "Spikes", hairColour = "#c8a050", seed = 121,
                wear = new[] { ("Apparel_BasicShirt", "#5a7a5a"), ("Apparel_Pants", "#4a4438") } });
            return new CutScene
            {
                name = "burning", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (!p.IsBurning())
                    {
                        p.TryAttachFire(0.4f, null);
                    }
                    foreach (Hediff_Injury h in p.health.hediffSet.hediffs.OfType<Hediff_Injury>().ToList())
                    {
                        p.health.RemoveHediff(h);
                    }
                    if (p.CurJobDef != JobDefOf.Wait)
                    {
                        Hold(p);
                    }
                    p.Rotation = Rot4.South;
                },
                yaws = new[] { -20f }, pitch = 10f, distance = 2.6f, height = 0.6f, settle = 30,
            };
        }

        // Taming a low animal (a hare or a cat): knelt by it with the hand held out (work_tame_kneel).
        private static CutScene ReshootTameKneel()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 28, hair = "Bob", hairColour = "#8a5a32", seed = 131,
                wear = new[] { ("Apparel_BasicShirt", "#6a90a8"), ("Apparel_Pants", "#5a7088") } });
            p.skills.GetSkill(SkillDefOf.Animals).Level = 10;
            PawnKindDef kind = DefDatabase<PawnKindDef>.GetNamedSilentFail("Hare") ?? DefDatabase<PawnKindDef>.GetNamedSilentFail("Cat");
            Pawn animal = PawnGenerator.GeneratePawn(kind, null);
            Spawn(animal, middle + IntVec3.East);
            map.designationManager.AddDesignation(new Designation(animal, DesignationDefOf.Tame));
            return new CutScene
            {
                name = "work_tame_kneel", subjects = new[] { p, animal }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (animal.CurJobDef != JobDefOf.Wait)
                    {
                        Hold(animal);
                    }
                    animal.Position = middle + IntVec3.East;
                    if (p.CurJobDef != JobDefOf.Tame)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Tame, animal);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    if (animal.Faction != null)
                    {
                        animal.SetFaction(null);
                        map.designationManager.AddDesignation(new Designation(animal, DesignationDefOf.Tame));
                    }
                },
                yaws = new[] { -40f }, pitch = 14f, distance = 2.6f, height = 0.45f, settle = 120,
            };
        }

        // Research at a simple research bench, sat at it (work_research) or with no seat (work_research_floor).
        private static CutScene ReshootResearch(string name, bool chair)
        {
            CutGround(8, 5);
            ThingDef benchDef = DefDatabase<ThingDef>.GetNamed("SimpleResearchBench");
            IntVec3 at = middle + new IntVec3(1, 0, 0);
            Rot4 rot = Rot4.South;
            foreach (Rot4 r in new[] { Rot4.North, Rot4.South, Rot4.East, Rot4.West })
            {
                if (ThingUtility.InteractionCellWhenAt(benchDef, at, r, map).x < at.x)
                {
                    rot = r;
                }
            }
            Thing bench = ThingMaker.MakeThing(benchDef, GenStuff.DefaultStuffFor(benchDef));
            bench.SetFaction(Faction.OfPlayer);
            bench = Spawn(bench, at, rot);
            IntVec3 cell = bench.InteractionCell;
            if (chair)
            {
                Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                c.SetFaction(Faction.OfPlayer);
                Spawn(c, cell, Rot4.East);
            }
            if (Find.ResearchManager.GetProject() == null)
            {
                ResearchProjectDef project = DefDatabase<ResearchProjectDef>.AllDefsListForReading.FirstOrDefault(r => !r.IsFinished && r.CanStartNow);
                if (project != null)
                {
                    Find.ResearchManager.SetCurrentProject(project);
                }
            }
            Pawn p = CutPawn(cell, new CutLook { gender = Gender.Male, age = 42, hair = "Elder", hairColour = "#8a8070", beard = "Moustache", seed = 141,
                wear = new[] { ("Apparel_CollarShirt", "#e0e0e8"), ("Apparel_Pants", "#404858") } });
            p.skills.GetSkill(SkillDefOf.Intellectual).Level = 10;
            return new CutScene
            {
                name = name, subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Research)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Research, bench, cell);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -40f }, pitch = chair ? 18f : 34f, distance = 2.8f, height = 0.5f, settle = 120,
            };
        }

        // Harvesting a grown crop (potatoes), to see which clip the game plays for low plants.
        private static CutScene ReshootHarvest()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 40, hair = "Bob", hairColour = "#7a5030", seed = 151,
                wear = new[] { ("Apparel_BasicShirt", "#b0a060"), ("Apparel_Pants", "#5a4a38") } });
            ThingDef potato = DefDatabase<ThingDef>.GetNamed("Plant_Potato");
            Plant plant = null;
            void Grow()
            {
                plant = (Plant)ThingMaker.MakeThing(potato);
                plant.Growth = 1f;
                Spawn(plant, middle + IntVec3.East);
            }
            Grow();
            return new CutScene
            {
                name = "work_scythe", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (plant == null || plant.Destroyed)
                    {
                        Grow();
                    }
                    if (p.CurJobDef != JobDefOf.Harvest)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Harvest, plant);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -35f }, pitch = 14f, distance = 2.6f, height = 0.45f, settle = 60,
            };
        }

        // Refuelling a wood-fired generator, to see which clip the hands' work plays.
        private static CutScene ReshootRefuel()
        {
            CutGround(8, 5);
            ThingDef gen = DefDatabase<ThingDef>.GetNamed("WoodFiredGenerator");
            Thing g = ThingMaker.MakeThing(gen);
            g.SetFaction(Faction.OfPlayer);
            g = Spawn(g, middle + new IntVec3(2, 0, 0), Rot4.North);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 27, hair = "Recruit", hairColour = "#2a1a12", seed = 161,
                wear = new[] { ("Apparel_BasicShirt", "#707070"), ("Apparel_Pants", "#3a3a3a") } });
            CompRefuelable fuel = g.TryGetComp<CompRefuelable>();
            Thing logs = null;
            return new CutScene
            {
                name = "work_hands", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.4f, 0f, 0f),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Refuel)
                    {
                        fuel?.ConsumeFuel(fuel.Fuel);
                        if (logs == null || logs.Destroyed || !logs.Spawned)
                        {
                            logs = ThingMaker.MakeThing(ThingDefOf.WoodLog);
                            logs.stackCount = 75;
                            Spawn(logs, middle + IntVec3.West);
                        }
                        Job job = JobMaker.MakeJob(JobDefOf.Refuel, g, logs);
                        job.count = 20;
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -35f }, pitch = 14f, distance = 2.8f, height = 0.5f, settle = 60,
            };
        }

        // Eating standing with no furniture (eat_stand): the meal in hand.
        private static CutScene ReshootEatStand()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 29, hair = "Ponytails", hairColour = "#c07040", seed = 171,
                wear = new[] { ("Apparel_BasicShirt", "#8aa0c8"), ("Apparel_Pants", "#4a4a4a") } });
            void Go()
            {
                Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + IntVec3.West);
                if (p.needs.food != null)
                {
                    p.needs.food.CurLevel = 0.1f;
                }
                Job job = JobMaker.MakeJob(JobDefOf.Ingest, meal);
                job.count = 1;
                job.playerForced = true;
                p.jobs.StartJob(job, JobCondition.InterruptForced);
            }
            Go();
            return new CutScene
            {
                name = "eat_stand", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Ingest)
                    {
                        Go();
                    }
                    // (from the front quarter of whichever way it faces eating: it turned its back on a fixed camera)
                    lookYaw = Mathf.LerpAngle(lookYaw, p.Rotation.AsAngle - 210f, t < 0 ? 1f : 0.05f);
                },
                yaws = new[] { 55f }, pitch = 8f, distance = 3.2f, height = 0.65f, settle = 100,   // (it faces west, where the meal lay)
            };
        }

        // Standing hurt: wounds on one place (an arm, a side of the chest, the belly), then walking a little.
        private static CutScene ReshootHurt(string part)
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle + IntVec3.West, new CutLook { gender = Gender.Female, age = 25, hair = "Bob", hairColour = "#6a6a70", seed = 181,
                wear = new[] { ("Apparel_BasicShirt", "#6a90a8"), ("Apparel_Pants", "#5a7088") } });
            string side = part.EndsWith("_L") ? "left" : "right";
            List<BodyPartRecord> parts = p.health.hediffSet.GetNotMissingParts().ToList();
            BodyPartRecord where;
            if (part.StartsWith("arm"))
            {
                where = parts.FirstOrDefault(r => r.def.defName == "Arm" && (r.untranslatedCustomLabel ?? "").Contains(side));
            }
            else if (part.StartsWith("chest"))
            {
                where = parts.FirstOrDefault(r => r.def.defName == "Lung" && (r.untranslatedCustomLabel ?? "").Contains(side));
            }
            else
            {
                where = parts.FirstOrDefault(r => r.def.defName == "Kidney" && (r.untranslatedCustomLabel ?? "").Contains(side));
            }
            if (where == null)
            {
                Note("reshoot hurt_" + part + ": no part");
                return null;
            }
            Hediff cut = HediffMaker.MakeHediff(HediffDefOf.Cut, p, where);
            cut.Severity = Mathf.Min(where.def.GetMaxHealth(p) * 0.6f, 8f);
            p.health.AddHediff(cut, where);
            Note("reshoot hurt_" + part + ": a cut on the " + where.Label + ", downed " + p.Downed);
            return new CutScene
            {
                name = "hurt_" + part, subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    p.health.hediffSet.hediffs.OfType<Hediff_Injury>().ToList().ForEach(h => h.Severity = Mathf.Max(h.Severity, 1f));
                    if (t == 150)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(2, 0, 0));
                        job.locomotionUrgency = LocomotionUrgency.Walk;
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    if (t < 150)
                    {
                        p.Rotation = Rot4.South;
                    }
                },
                yaws = new[] { -20f }, pitch = 8f, distance = 2.3f, height = 0.65f, settle = 60,
            };
        }

        // Two spouses at lovin in a double bed, blankets off so the bodies show (spoon: the spooning way of lying),
        // seen from overhead, the camera held still on the bed. caress: WalkFigures.LovinCaressTest (0 neither, 3 both
        // with the upper hand on the other's cheek: lovin_L~2, lovin_R~2).
        private static CutScene ReshootLovin(string name, int spoon, int caress = 0)
        {
            CutGround(8, 5);
            reshootBlanketsWere = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = false;
            WalkFigures.LovinSpoonTest = spoon;
            WalkFigures.LovinCaressTest = caress;
            Thing made = ThingMaker.MakeThing(ThingDef.Named("DoubleBed"), ThingDefOf.WoodLog);
            made.SetFaction(Faction.OfPlayer);
            Building_Bed bed = (Building_Bed)Spawn(made, middle, Rot4.North);
            Pawn a = CutPawn(middle + new IntVec3(-2, 0, -2), new CutLook { gender = Gender.Male, age = 30, hair = "Wavy", hairColour = "#3a2416", seed = 191,
                wear = new (string, string)[0] });
            Pawn b = CutPawn(middle + new IntVec3(-1, 0, -2), new CutLook { gender = Gender.Female, age = 28, hair = "Long", hairColour = "#c09060", seed = 192,
                wear = new (string, string)[0] });
            a.relations.AddDirectRelation(PawnRelationDefOf.Spouse, b);
            CompAssignableToPawn assign = bed.TryGetComp<CompAssignableToPawn>();
            assign.TryAssignPawn(a);
            assign.TryAssignPawn(b);
            Pawn[] two = { a, b };
            Vector3 hold = bed.TrueCenter();
            return new CutScene
            {
                name = name, subjects = two, focus = () => hold,
                each = t =>
                {
                    for (int k = 0; k < 2; k++)
                    {
                        Pawn p = two[k], other = two[1 - k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 1f;
                        }
                        if (p.CurJobDef != JobDefOf.Lovin)
                        {
                            p.jobs.StartJob(JobMaker.MakeJob(JobDefOf.Lovin, other, bed), JobCondition.InterruptForced);
                        }
                    }
                },
                yaws = new[] { 0f }, pitch = 62f, distance = 3.2f, height = 0.2f, settle = 240,
            };
        }

        // Downed on the ground and awake: in pain shock from bruises (legs and torso, kept from healing), lying on its side
        // (downed_side); with a doctor tending it (downed: the game lays one being seen to on its back, OnBack).
        private static CutScene ReshootDowned(string name, bool side)
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 33, hair = "Recruit", hairColour = "#3a2a1e", seed = side ? 201 : 202,
                wear = new[] { ("Apparel_BasicShirt", "#7a8a60"), ("Apparel_Pants", "#4a4a3a") } });
            HediffDef bruise = DefDatabase<HediffDef>.GetNamed("Bruise");
            List<Hediff> hurts = new List<Hediff>();
            foreach (BodyPartRecord part in p.health.hediffSet.GetNotMissingParts().Where(r => r.def == BodyPartDefOf.Leg || r == p.RaceProps.body.corePart).ToList())
            {
                Hediff h = HediffMaker.MakeHediff(bruise, p, part);
                h.Severity = part.def.GetMaxHealth(p) * 0.7f;
                p.health.AddHediff(h, part);
                hurts.Add(h);
            }
            Pawn doctor = null;
            if (!side)
            {
                doctor = CutPawn(middle + new IntVec3(-2, 0, 0), new CutLook { gender = Gender.Female, age = 38, hair = "Bob", hairColour = "#2a2a2a", seed = 203,
                    wear = new[] { ("Apparel_CollarShirt", "#e8e8f0"), ("Apparel_Pants", "#40506a") } });
                doctor.skills.GetSkill(SkillDefOf.Medicine).Level = 0;
            }
            Note("reshoot " + name + ": downed " + p.Downed + ", awake " + p.Awake());
            Vector3 hold = middle.ToVector3Shifted();
            return new CutScene
            {
                name = name, subjects = doctor != null ? new[] { p, doctor } : new[] { p }, focus = () => hold,
                each = t =>
                {
                    if (p.needs.rest != null)
                    {
                        p.needs.rest.CurLevel = 1f;
                    }
                    foreach (Hediff h in hurts)
                    {
                        h.Severity = Mathf.Max(h.Severity, h.Part.def.GetMaxHealth(p) * 0.7f);
                    }
                    if (doctor != null && doctor.CurJobDef != JobDefOf.TendPatient)
                    {
                        // (tended bruises hurt less: new ones each time so there is always one to tend)
                        foreach (BodyPartRecord part in p.health.hediffSet.GetNotMissingParts().Where(r => r.def == BodyPartDefOf.Arm).Take(1))
                        {
                            Hediff h = HediffMaker.MakeHediff(bruise, p, part);
                            h.Severity = 2f;
                            p.health.AddHediff(h, part);
                        }
                        Job job = JobMaker.MakeJob(JobDefOf.TendPatient, p);
                        job.playerForced = true;
                        doctor.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -30f }, pitch = 32f, distance = 3.6f, height = 0.15f, settle = 150,
            };
        }

        // Fleeing and cowering (FleeAndCower): run a few cells off, then cower there standing (hunker), as a pawn does
        // from a threat it can't fight.
        private static CutScene ReshootCower()
        {
            CutGround(10, 5);
            Pawn p = CutPawn(middle + new IntVec3(-4, 0, 0), new CutLook { gender = Gender.Female, age = 22, hair = "Ponytails", hairColour = "#a05030", seed = 221,
                wear = new[] { ("Apparel_BasicShirt", "#d0a0b0"), ("Apparel_Pants", "#40405a") } });
            IntVec3 to = middle + new IntVec3(1, 0, 0);
            return new CutScene
            {
                name = "cower", subjects = new[] { p }, focus = () => DrawnAt(p),
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.FleeAndCower)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.FleeAndCower, p.Position == to ? (LocalTargetInfo)to : (LocalTargetInfo)to);
                        job.playerForced = true;
                        job.expiryInterval = 100000;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -25f }, pitch = 10f, distance = 3.4f, height = 0.55f, settle = 5,
            };
        }

        // Asleep in a single bed, blanket off so the pose shows (the sleep variant is the game's own pick per pawn).
        private static CutScene ReshootSleep()
        {
            CutGround(8, 5);
            reshootBlanketsWere = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = false;
            Thing made = ThingMaker.MakeThing(ThingDefOf.Bed, ThingDefOf.WoodLog);
            made.SetFaction(Faction.OfPlayer);
            Building_Bed bed = (Building_Bed)Spawn(made, middle, Rot4.North);
            Pawn p = CutPawn(middle + new IntVec3(-2, 0, 0), new CutLook { gender = Gender.Male, age = 34, hair = "Mop", hairColour = "#4a3020", seed = 231,
                wear = new[] { ("Apparel_BasicShirt", "#a0b0c0"), ("Apparel_Pants", "#4a4a5a") } });
            bed.TryGetComp<CompAssignableToPawn>()?.TryAssignPawn(p);
            Vector3 hold = bed.TrueCenter();
            return new CutScene
            {
                name = "sleep", subjects = new[] { p }, focus = () => hold,
                each = t =>
                {
                    if (p.needs.rest != null)
                    {
                        p.needs.rest.CurLevel = 0.05f;
                    }
                    if (p.CurJobDef != JobDefOf.LayDown)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.LayDown, bed);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -30f }, pitch = 40f, distance = 3.0f, height = 0.2f, settle = 300,
            };
        }

        // Sweeping up filth (Clean: work_broom), new dirt put down as it goes.
        private static CutScene ReshootBroom()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 45, hair = "Bob", hairColour = "#7a7068", seed = 241,
                wear = new[] { ("Apparel_BasicShirt", "#c0b080"), ("Apparel_Pants", "#5a5040") } });
            IntVec3 at = middle + IntVec3.East;
            Filth dirt = null;
            return new CutScene
            {
                name = "work_broom", subjects = new[] { p }, focus = () => p.DrawPos + new Vector3(0.3f, 0f, 0f),
                each = t =>
                {
                    if (dirt == null || dirt.Destroyed)
                    {
                        FilthMaker.TryMakeFilth(at, map, ThingDefOf.Filth_Dirt, 5);
                        dirt = at.GetThingList(map).OfType<Filth>().FirstOrDefault();
                        if (dirt != null)
                        {
                            dirt.thickness = 5;
                        }
                    }
                    if (p.CurJobDef != JobDefOf.Clean && dirt != null)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Clean);
                        job.AddQueuedTarget(TargetIndex.A, dirt);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -35f }, pitch = 14f, distance = 2.6f, height = 0.5f, settle = 60,
            };
        }

        // Greeting a friend: chats started every two seconds between two pawns standing apart, the first waving as it begins
        // one (the game's own interactions, WalkFigures' WaveOf), seen from in front of the waver.
        private static CutScene ReshootWave()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Female, age = 24, hair = "Bob", hairColour = "#c08040", seed = 251,
                wear = new[] { ("Apparel_CollarShirt", "#e0d8c8"), ("Apparel_Pants", "#3a4a7a") } });
            Pawn friend = CutPawn(middle + new IntVec3(3, 0, 0), new CutLook { gender = Gender.Male, age = 27, hair = "Mop", hairColour = "#2a1a12", seed = 252,
                wear = new[] { ("Apparel_BasicShirt", "#709060"), ("Apparel_Pants", "#4a4a4a") } });
            return new CutScene
            {
                name = "wave", subjects = new[] { p, friend }, focus = () => p.DrawPos + new Vector3(0.6f, 0f, 0f),
                each = t =>
                {
                    p.Rotation = Rot4.East;
                    friend.Rotation = Rot4.West;
                    if (t % 120 == 0)
                    {
                        p.interactions.TryInteractWith(friend, InteractionDefOf.Chitchat);
                    }
                },
                yaws = new[] { -55f }, pitch = 8f, distance = 3.4f, height = 0.6f, settle = 30,
            };
        }

        // Pitching horseshoes (Play_Horseshoes from the game's own watch cell): the underhand toss, seen side on and close.
        private static CutScene ReshootToss()
        {
            CutGround(10, 6);
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("HorseshoesPin");
            if (def == null)
            {
                return null;
            }
            Thing pin = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
            pin.SetFaction(Faction.OfPlayer);
            pin = Spawn(pin, middle + new IntVec3(0, 0, 3), Rot4.North);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 29, hair = "Wavy", hairColour = "#6a4020", seed = 261,
                wear = new[] { ("Apparel_BasicShirt", "#c06048"), ("Apparel_Pants", "#3a3a4a") } });
            if (!WatchBuildingUtility.TryFindBestWatchCell(pin, p, false, out IntVec3 spot, out Building chair))
            {
                Note("reshoot toss: no cell to throw from");
                return null;
            }
            p.Position = spot;
            p.Notify_Teleported();
            JobDef jd = DefDatabase<JobDef>.GetNamed("Play_Horseshoes");
            IntVec3 toPin = pin.Position - spot;
            return new CutScene
            {
                name = "toss", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (p.needs.joy != null)
                    {
                        p.needs.joy.CurLevel = 0f;
                    }
                    if (p.CurJobDef != jd)
                    {
                        Job job = JobMaker.MakeJob(jd, pin, spot);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { Mathf.Atan2(toPin.x, toPin.z) * Mathf.Rad2Deg - 70f }, pitch = 8f, distance = 3.6f, height = 0.6f, settle = 60,
            };
        }

        // Putting on a hat (dress_head): the cowboy hat dropped beside the pawn and worn by the game's Wear job.
        private static CutScene ReshootDressHead()
        {
            CutGround(8, 5);
            Pawn p = CutPawn(middle, new CutLook { gender = Gender.Male, age = 35, hair = "Wavy", hairColour = "#5a3a22", seed = 211,
                wear = new[] { ("Apparel_CollarShirt", "#c8b890"), ("Apparel_Pants", "#4a4438") } });
            ThingDef hat = DefDatabase<ThingDef>.GetNamed("Apparel_CowboyHat");
            Apparel worn = null;
            return new CutScene
            {
                name = "dress_head", subjects = new[] { p }, focus = () => p.DrawPos,
                each = t =>
                {
                    if (p.CurJobDef != JobDefOf.Wear && (t % 200) == 0)
                    {
                        foreach (Apparel a in p.apparel.WornApparel.Where(a => a.def == hat).ToList())
                        {
                            p.apparel.Remove(a);
                            a.Destroy();
                        }
                        worn = (Apparel)ThingMaker.MakeThing(hat, GenStuff.DefaultStuffFor(hat));
                        Spawn(worn, p.Position);
                        Job job = JobMaker.MakeJob(JobDefOf.Wear, worn);
                        job.playerForced = true;
                        p.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                yaws = new[] { -25f }, pitch = 10f, distance = 3.8f, height = 0.6f, settle = 1,
            };
        }
    }
}
#endif
