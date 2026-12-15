#if AUTOTEST
using System.Collections;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // devlog2_hats (2026-12-14 night, devlog pictures): headgear built from its sprites (BuiltHats.cs), each worn by a
        // woman with a Bob or a man with a Mop by turns, waited for until built (at most 20 s), close from the front,
        // three quarters and the side, framed for the chibi or the Humanoid (M3AT_BODYSTYLE). Wants the hat mods:
        // M3AT_ADD_MODS="oskarpotocki.vanillafactionsexpanded.core vanillaexpanded.vappe vanillaexpanded.varme
        // oskarpotocki.vfe.medieval2 vanillaexpanded.viehar oskarpotocki.vfe.classical oskarpotocki.vanillafactionsexpanded.settlersmodule".
        // M3AT_HAT_ITEMS: defNames, comma separated, instead of the list below. Today's build only (not in 0.5.0).
        private static IEnumerator DevlogHatsTest()
        {
            bool humanoid = string.Equals(LaunchEnv.Get("M3AT_BODYSTYLE") ?? "", "Humanoid", System.StringComparison.OrdinalIgnoreCase);
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            string list = LaunchEnv.Get("M3AT_HAT_ITEMS");
            string[] names = !string.IsNullOrEmpty(list) ? list.Split(',') : new[]
            {
                "VAE_Headgear_Fedora", "VAE_Headgear_BaseballCap", "VAE_Headgear_ChefsToque", "VAE_Headgear_Hardhat",
                "VAE_Headgear_RoyalTrooperHelmet", "VAE_Headgear_HeavyMarineHelmet", "VFEM2_Apparel_JesterHat", "VFEM2_Apparel_Chaperon",
                "VFEM2_Apparel_DameHat", "VFEM2_Apparel_HeavyLeatherHelmet", "VIEHAR_Apparel_WideHat", "VIEHAR_Apparel_BishopHat",
                "VIEHAR_Apparel_CommisarHat", "VIEHAR_Apparel_SpikedSkullcap", "VFEC_Apparel_CenturionHelmet", "VFES_Headgear_FlatCap",
            };
            bool oneWas = oneView;
            oneView = true;
            float eyes = humanoid ? 1.10f : 1.12f;
            float head = humanoid ? 1.15f : 1.06f;
            Pawn[] wearers = new Pawn[2];
            for (int w = 0; w < 2; w++)
            {
                Gender want = w == 0 ? Gender.Female : Gender.Male;
                for (int tries = 0; tries < 40 && wearers[w] == null; tries++)
                {
                    Rand.PushState(20261214 + w * 1013 + tries * 101);
                    Pawn pawn;
                    try
                    {
                        pawn = NewPawn(middle, null);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    if (pawn.gender == want && pawn.ageTracker.AgeBiologicalYears >= 20 && pawn.ageTracker.AgeBiologicalYears <= 55)
                    {
                        wearers[w] = pawn;
                    }
                    else
                    {
                        pawn.Destroy();
                    }
                }
                if (wearers[w] != null)
                {
                    Pawn pawn = wearers[w];
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(w == 0 ? "Bob" : "Mop") ?? pawn.story.hairDef;
                    if (pawn.style != null)
                    {
                        pawn.style.beardDef = BeardDefOf.NoBeard;
                    }
                    pawn.apparel.DestroyAll();
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(BasicShirtDef, ThingDefOf.Cloth), false);
                    Aside(pawn);
                }
            }
            int built = 0;
            for (int n = 0; n < names.Length; n++)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(names[n].Trim());
                Pawn pawn = wearers[n % 2] ?? wearers[0] ?? wearers[1];
                if (def == null || pawn == null)
                {
                    Note("devlog2 hats: not loaded: " + names[n]);
                    continue;
                }
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.apparel.WornApparel.Where(a => a.def != BasicShirtDef).ToList().ForEach(a => pawn.apparel.Remove(a));
                Apparel hat;
                Rand.PushState(GenText.StableStringHash(def.defName));   // its colour alike on both bodies' runs
                try
                {
                    hat = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                }
                finally
                {
                    Rand.PopState();
                }
                pawn.apparel.Wear(hat, false);
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                pawn.drafter.Drafted = true;   // drafted, the two wearers don't stop to chat (a wave and a speech bubble)
                pawn.Rotation = Rot4.South;
                Look(pawn, 0f);
                float waited = 0f;
                while (!WalkFigures.BuiltHatShown(pawn, def) && waited < 20f)
                {
                    yield return WaitReal(0.25f);
                    waited += 0.25f;
                }
                bool shown = WalkFigures.BuiltHatShown(pawn, def);
                built += shown ? 1 : 0;
                Note("devlog2 hats " + def.defName + " (" + (def.modContentPack?.PackageId ?? "?") + "), on " + pawn.gender + ": "
                    + (shown ? "built hat drawn" : "NO built hat after " + waited + " s") + "; sprite " + (def.apparel?.wornGraphicPath ?? "-")
                    + "; colour " + string.Join(",", pawn.apparel.WornApparel.Where(a => a.def == def).Select(a => a.DrawColor.r.ToString("0.000") + " " + a.DrawColor.g.ToString("0.000") + " " + a.DrawColor.b.ToString("0.000"))));
                yield return Ticks(20, "devlog2_hats", pawn);
                float size = WalkFigures.SizeForApi(pawn);
                lookDistance = (humanoid ? 0.72f : 1.1f) * size;
                lookHeight = (eyes + head) * 0.5f * size;
                lookPitch = 12f;
                string who = (n + 1).ToString("00") + "_" + def.defName;
                float[] yaws = { 0f, 35f, 90f };
                string[] views = { "front", "34", "side" };
                for (int v = 0; v < yaws.Length; v++)
                {
                    Look(pawn, yaws[v]);
                    yield return Ticks(8, "devlog2_hats", pawn);
                    yield return Shot(who + "_" + views[v]);
                }
                Aside(pawn);
            }
            Note("devlog2 hats: built and drawn " + built + " of " + names.Length);
            foreach (Pawn pawn in wearers)
            {
                if (pawn != null)
                {
                    pawn.Destroy();
                }
            }
            oneView = oneWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        private static ThingDef BasicShirtDef => DefDatabase<ThingDef>.GetNamed("Apparel_BasicShirt");

        // The wearer not in the picture stands eight cells south, behind the camera for every view taken.
        private static void Aside(Pawn pawn)
        {
            pawn.Position = middle + new IntVec3(0, 0, -8);
            pawn.Notify_Teleported();
            pawn.drafter.Drafted = true;
        }
    }
}
#endif
