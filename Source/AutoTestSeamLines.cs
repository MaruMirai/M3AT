#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // The screen-space outline's lines where clothes and hair end on the skin (Settings.screenSeamLines, 2026-12-12, Maru:
        // a tribal wear's edge over the chest had no line, lying under the self-outline's step). A row of four (tribal wear
        // with a fringe, a shirt and trousers with long hair, a jacket over a shirt with a bob, a corset and a beard),
        // each close from the front, three quarters round and the side, and the row at play distance, the lines off, on, and on without hair's (nohair).
        private static IEnumerator SeamLinesTest()
        {
            Settings st = SettingsMod.Settings;
            OutlineMode modeWas = st.outlineMode;
            bool outlinesWas = st.outlines, seamWas = st.screenSeamLines, hairWas = st.screenHairLines;
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            ClearPatch();
            string[][] outfits =
            {
                new[] { "Apparel_TribalA" },
                new[] { "Apparel_BasicShirt", "Apparel_Pants" },
                new[] { "Apparel_CollarShirt", "Apparel_Jacket", "Apparel_Pants" },
                new[] { "Apparel_Corset", "Apparel_Pants" },
                new[] { "Apparel_CollarShirt", "Apparel_Pants" },   // Maru's screenshot: the crotch lined as if over the shirt's hem
            };
            string[] hairs = { "Bob", "Long", "Mop", "Afro", "Mop" };
            string[] beards = { null, null, null, "Full", null };
            List<Pawn> row = new List<Pawn>();
            for (int k = 0; k < outfits.Length; k++)
            {
                Pawn p;
                Rand.PushState(20261212 + k);
                try
                {
                    p = NewPawn(middle + new IntVec3(-4 + 2 * k, 0, 0), null);
                }
                finally
                {
                    Rand.PopState();
                }
                p.equipment?.DestroyAllEquipment();
                p.gender = beards[k] != null ? Gender.Male : Gender.Female;
                p.story.bodyType = p.gender == Gender.Female ? BodyTypeDefOf.Female : BodyTypeDefOf.Male;
                p.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(hairs[k]) ?? p.story.hairDef;
                if (p.style != null)
                {
                    p.style.beardDef = beards[k] != null ? (DefDatabase<BeardDef>.GetNamedSilentFail(beards[k]) ?? BeardDefOf.NoBeard) : BeardDefOf.NoBeard;
                }
                p.apparel.DestroyAll();
                foreach (string name in outfits[k])
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def == null)
                    {
                        Note("seamlines: not loaded: " + name);
                        continue;
                    }
                    p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                p.Drawer.renderer.SetAllGraphicsDirty();
                p.Rotation = Rot4.South;
                Hold(p);
                row.Add(p);
            }
            Check("screen-space outline available", SkinnedFigure.ScreenOutlinesAvailable, SkinnedFigure.ScreenOutlinesAvailable ? "yes" : "no");
            st.outlines = true;
            st.outlineMode = OutlineMode.ScreenSpace;
            oneView = true;
            try
            {
                yield return WaitReal(4f);   // hair built
                foreach (var (tag, on, hair) in new[] { ("off", false, false), ("on", true, true), ("nohair", true, false) })
                {
                    st.screenSeamLines = on;
                    st.screenHairLines = hair;
                    yield return Ticks(5, "seamlines_" + tag, row[0]);
                    lookAt = Centre(row.ToArray());
                    lookDistance = 7f;
                    lookHeight = 0.6f;
                    lookPitch = 20f;
                    lookYaw = 0f;
                    yield return Ticks(2, "seamlines_" + tag, row[0]);
                    yield return Shot("row_" + tag);
                    for (int k = 0; k < row.Count; k++)
                    {
                        lookDistance = 1.6f;
                        lookHeight = 0.8f;
                        lookPitch = 15f;
                        foreach (var (view, yaw) in new[] { ("front", 0f), ("three_quarter", 35f), ("side", 90f) })
                        {
                            Look(row[k], yaw);
                            yield return Shot("pawn" + k + "_" + view + "_" + tag);
                        }
                    }
                }
            }
            finally
            {
                st.outlineMode = modeWas;
                st.outlines = outlinesWas;
                st.screenSeamLines = seamWas;
                st.screenHairLines = hairWas;
                oneView = false;
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: on, a thin line on the skin where each garment ends (the tribal wear's edge over the chest, necklines, sleeves, hems) and round the fringe on the forehead; off, those edges unlined as before.");
        }
    }
}
#endif
