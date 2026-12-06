#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // preview: a camp scene for the Workshop picture (About/Preview.png): at midday in clear weather, a colonist sat
    // cooking at a campfire, one felling an oak with the axe, a drafted soldier with an assault rifle and one chatting
    // (the wave) to the soldier, all facing the camera but the feller, who is side on. Run with --stills: every
    // PreviewEvery ticks a picture from each of PreviewViews (yaw, distance), at the screen's size with the outline as
    // players see it, to pick one from and put the title on (anim_scripts/preview_title.py).
    internal static partial class AutoTest
    {
        private const int PreviewMoments = 14, PreviewEvery = 45;
        private static readonly Vector2[] PreviewViews = { new Vector2(0f, 4f), new Vector2(12f, 3.8f), new Vector2(-12f, 3.8f), new Vector2(0f, 3.3f) };

        // gif: the scene filmed instead (GifTake: a perspective orbit and IsoRim's isometric camera) for gifs_camp.
        private static IEnumerator PreviewTest(bool gif = false)
        {
            ClearPatch();
            bool oneWas = oneView;
            oneView = true;
            // Midday-ish light and a clear sky, whatever the quick test map started with.
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;

            Dictionary<string, int> grounds = new Dictionary<string, int>();
            foreach (IntVec3 c in GenRadial.RadialCellsAround(middle, 5f, true))
            {
                string t = c.GetTerrain(map).defName;
                grounds[t] = grounds.TryGetValue(t, out int n) ? n + 1 : 1;
            }
            Note("preview: ground " + string.Join(", ", grounds) + "; at the middle " + middle.GetTerrain(map).defName);
            string evenGround = LaunchEnv.Get("M3AT_PREVIEW_GROUND");
            TerrainDef even = evenGround != null ? DefDatabase<TerrainDef>.GetNamedSilentFail(evenGround) : null;
            if (even != null)
            {
                foreach (IntVec3 c in GenRadial.RadialCellsAround(middle, 9f, true))
                {
                    if (c.InBounds(map) && c.GetEdifice(map) == null)
                    {
                        floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                        map.terrainGrid.SetTerrain(c, even);
                    }
                }
            }
            // The campfire, its cooking spot on its west side, so the cook sits side on to the camera, the fire not in front of it.
            ThingDef fireDef = ThingDef.Named("Campfire");
            Rot4 fireRot = Rot4.South;
            IntVec3 firePos = middle + new IntVec3(1, 0, 2);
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
            IntVec3 spot = fire.InteractionCell;
            Thing raw = ThingMaker.MakeThing(ThingDef.Named("RawPotatoes"));
            raw.stackCount = 75;
            Spawn(raw, firePos + new IntVec3(0, 0, 1));
            Bill_Production bill = (Bill_Production)DefDatabase<RecipeDef>.GetNamed("CookMealSimple").MakeNewBill();
            bill.repeatCount = 10;
            ((IBillGiver)fire).BillStack.AddBill(bill);
            WorkGiverDef cookGiver = null;
            foreach (WorkGiverDef wg in DefDatabase<WorkGiverDef>.AllDefsListForReading)
            {
                if (typeof(WorkGiver_DoBill).IsAssignableFrom(wg.giverClass) && wg.fixedBillGiverDefs != null && wg.fixedBillGiverDefs.Contains(fireDef)
                    && wg.workType != null && wg.workType.defName == "Cooking")
                {
                    cookGiver = wg;
                }
            }
            Pawn cook = null;
            for (int i = 0; i < 20; i++)
            {
                cook = NewPawn(spot, null);
                if (cookGiver == null || !cook.WorkTypeIsDisabled(cookGiver.workType))
                {
                    break;
                }
                cook.Destroy();
            }
            PreviewDress(cook, ("Apparel_BasicShirt", "#d9c89a"), ("Apparel_Pants", "#4a5a78"), ("Apparel_Duster", "#c9a66b"), ("Apparel_CowboyHat", "#5a3a22"));

            // The oak on the left, felled side on (low Plants skill, so it stands a while; a new one if it falls).
            IntVec3 treeAt = middle + new IntVec3(-3, 0, 2);
            Plant tree = PreviewTree(treeAt);
            Pawn feller = NewPawn(treeAt + IntVec3.East, null);
            feller.skills.GetSkill(SkillDefOf.Plants).Level = 0;
            PreviewDress(feller, ("Apparel_CollarShirt", "#b8473c"), ("Apparel_Pants", "#5b4a3a"), ("Apparel_Tuque", "#2f6b5e"));

            // The soldier on the right, drafted, and the one chatting to it in front.
            Pawn soldier = NewPawn(middle + new IntVec3(1, 0, 0), "Gun_AssaultRifle");
            PreviewDress(soldier, ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", "#3f4a3a"), ("Apparel_AdvancedHelmet", null));
            Pawn talker = NewPawn(middle + new IntVec3(-1, 0, 0), null);
            talker.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Ponytails") ?? talker.story.hairDef;
            if (DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Dress") != null)
            {
                PreviewDress(talker, ("Apparel_Dress", "#7f5aa8"), ("Apparel_Tights", "#2a2a33"));
            }
            else
            {
                PreviewDress(talker, ("Apparel_ShirtRuffle", "#f1ecdf"), ("Apparel_Jacket", "#3d6fa8"), ("Apparel_Pants", "#33343d"));
            }
            HoldOthersAway(cook, feller, soldier, talker);
            soldier.drafter.Drafted = true;
            Hold(talker);
            foreach (Pawn p in new[] { soldier, talker })
            {
                p.Rotation = Rot4.South;
            }
            if (cook.needs.food != null)
            {
                cook.needs.food.CurLevel = 1f;
            }

            lookAt = middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 1.0f);
            lookYaw = 0f;
            lookPitch = 9f;
            lookHeight = 0.7f;
            lookDistance = 4f;
            // IsoRim drops a tree's leaves near a colonist (so the pawn shows under it): off, so the feller's tree is in leaf.
            bool thinWas = IsoRim.IsoRimMod.Settings.treesNearColonists, pointerWas = IsoRim.IsoRimMod.Settings.treesNearPointer;
            IsoRim.IsoRimMod.Settings.treesNearColonists = false;
            IsoRim.IsoRimMod.Settings.treesNearPointer = false;
            yield return WaitReal(6f);   // (hair and garments built)
            HideFireSmoke(true);

            int cookJobs = 0, chats = 0;
            string cookKind = null, fellKind = null;
            // Each moment: the cook given the bill again if it stopped, a new tree if the last fell, the feller set on it, and
            // every fourth moment a chat (the wave).
            void Upkeep(int m)
            {
                if (cook.CurJobDef != JobDefOf.DoBill && cookGiver != null && cookJobs < 6)
                {
                    JobFailReason.Clear();
                    Job job = ((WorkGiver_Scanner)cookGiver.Worker).JobOnThing(cook, fire, true);
                    if (job == null && m < 3)
                    {
                        Note("preview: no cooking job from " + cookGiver.defName + (JobFailReason.HaveReason ? ": " + JobFailReason.Reason : "") + "; cook at " + cook.Position + ", fire's spot " + spot);
                    }
                    if (job != null)
                    {
                        job.playerForced = true;
                        cook.jobs.StartJob(job, JobCondition.InterruptForced);
                        cookJobs++;
                    }
                }
                if (tree == null || tree.Destroyed)
                {
                    tree = PreviewTree(treeAt);
                }
                if (tree != null && feller.CurJobDef != JobDefOf.CutPlant)
                {
                    Job chop = JobMaker.MakeJob(JobDefOf.CutPlant, tree);
                    chop.playerForced = true;
                    feller.jobs.StartJob(chop, JobCondition.InterruptForced);
                }
                if (m % 4 == 1 && talker.interactions.TryInteractWith(soldier, InteractionDefOf.Chitchat))
                {
                    chats++;
                }
            }
            if (gif)
            {
                Upkeep(1);
                yield return Ticks(120, "preview", null);   // (the cook at the fire with the potatoes)
                Upkeep(1);
                yield return GifTake("camp", () => lookAt, 210, 0f, 36f, 4.4f, 1.9f, null, t =>
                {
                    if (t == 60 && talker.interactions.TryInteractWith(soldier, InteractionDefOf.Chitchat))
                    {
                        chats++;
                    }
                    cookKind = Field<string>(cook, "workKind") ?? cookKind;
                    fellKind = Field<string>(feller, "workKind") ?? fellKind;
                }, 0.6f);
            }
            for (int m = 0; m < (gif ? 0 : PreviewMoments); m++)
            {
                Upkeep(m);
                yield return Ticks(PreviewEvery, "preview", null);
                cookKind = Field<string>(cook, "workKind") ?? cookKind;
                fellKind = Field<string>(feller, "workKind") ?? fellKind;
                if (m < 2)
                {
                    continue;   // (the cook still fetching the potatoes)
                }
                ClearMotes();
                ClearFlecks();
                PreviewAnimalsAway();
                for (int v = 0; v < PreviewViews.Length; v++)
                {
                    lookYaw = PreviewViews[v].x;
                    lookDistance = PreviewViews[v].y;
                    yield return null;
                    yield return Shot("t" + Find.TickManager.TicksGame + "_v" + v);
                }
                Note("t" + Find.TickManager.TicksGame + ": cook " + (Field<string>(cook, "workKind") ?? "-") + ", feller "
                    + (Field<string>(feller, "workKind") ?? "-") + ", wave " + Field<float>(talker, "waveAt").ToString("F2"));
            }
            Check("preview: the cook at the fire", cookKind == "stir_campfire", "work kind " + (cookKind ?? "none") + ", jobs " + cookJobs + ", giver " + (cookGiver != null ? cookGiver.defName : "none"));
            Check("preview: felling with the axe", fellKind == "axe", "work kind " + (fellKind ?? "none"));
            Check("preview: chatting", chats > 0, chats + " chitchats");
            HideFireSmoke(false);
            IsoRim.IsoRimMod.Settings.treesNearColonists = thinWas;
            IsoRim.IsoRimMod.Settings.treesNearPointer = pointerWas;
            oneView = oneWas;
            lookPitch = LookPitch;
            lookHeight = LookHeight;
            lookDistance = LookDistance;
            Note("Look: pick the best picture for About/Preview.png, then put the title on with anim_scripts/preview_title.py.");
        }

        private static Plant PreviewTree(IntVec3 at)
        {
            // The commonest grown tree on the map, so it suits the place (else an oak).
            ThingDef oak = map.listerThings.ThingsInGroup(ThingRequestGroup.Plant).Where(t => t.def.plant != null && t.def.plant.IsTree && !t.def.defName.Contains("Cactus")
                    && !t.def.defName.Contains("Saguaro") && t is Plant pl && !pl.LeaflessNow && pl.Growth > 0.9f)
                .GroupBy(t => t.def).OrderByDescending(g => g.Count()).Select(g => g.Key).FirstOrDefault()
                ?? DefDatabase<ThingDef>.GetNamedSilentFail("Plant_TreeOak");
            if (oak == null || at.GetPlant(map) != null)
            {
                return at.GetPlant(map);
            }
            Plant tree = (Plant)Spawn(ThingMaker.MakeThing(oak), at);
            tree.Growth = 1f;
            return tree;
        }

        // IsoRim's campfire smoke (Effects.Rise: a column of grey puffs over the fire, which read as floating rocks in a still)
        // left out while the scene is pictured: a prefix that skips it, taken off after. The flame stays.
        private const string PreviewHarmony = "marumirai.m3at.autotest.preview";

        private static bool SkipRise() => false;

        private static void HideFireSmoke(bool hide)
        {
            HarmonyLib.Harmony h = new HarmonyLib.Harmony(PreviewHarmony);
            System.Type effects = typeof(IsoRim.Api).Assembly.GetType("IsoRim.Effects");
            System.Reflection.MethodInfo rise = effects != null ? HarmonyLib.AccessTools.Method(effects, "Rise") : null;
            if (rise == null)
            {
                Note("preview: IsoRim's Effects.Rise not found; the smoke stays");
                return;
            }
            if (hide)
            {
                h.Patch(rise, prefix: new HarmonyLib.HarmonyMethod(typeof(AutoTest), nameof(SkipRise)));
            }
            else
            {
                h.Unpatch(rise, HarmonyLib.HarmonyPatchType.Prefix, PreviewHarmony);
            }
        }

        // Animals that aren't the colony's (a wild dog wandered into the scene) sent well off.
        private static void PreviewAnimalsAway()
        {
            foreach (Pawn p in map.mapPawns.AllPawnsSpawned.ToList())
            {
                if (p.RaceProps.Animal && p.Faction == null && p.Position.InHorDistOf(middle, 16f))
                {
                    p.Position = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(Clear + 20, 0, -20), map, 6);
                    p.Notify_Teleported();
                }
            }
        }

        // The smoke and the like (flecks, not motes): IsoRim draws campfire smoke as grey lumps that float over the scene.
        private static void ClearFlecks()
        {
            foreach (FleckSystem system in map.flecks.Systems)
            {
                foreach (string name in new[] { "dataRealtime", "dataGametime" })
                {
                    IList list = HarmonyLib.AccessTools.Field(system.GetType(), name)?.GetValue(system) as IList;
                    list?.Clear();
                }
            }
        }

        // Each garment in its colour (#rrggbb; null: as made), so the outfits aren't all cloth's off-white.
        private static void PreviewDress(Pawn pawn, params (string name, string colour)[] defs)
        {
            pawn.apparel.DestroyAll();
            foreach ((string name, string colour) in defs)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note("preview: no " + name + ", left off");
                    continue;
                }
                Apparel worn = (Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                if (colour != null && ColorUtility.TryParseHtmlString(colour, out Color c))
                {
                    worn.SetColor(c, false);
                }
                pawn.apparel.Wear(worn, false);
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
        }
    }
}
#endif
