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
        // Hair under a helmet's glass (HairUnderGlass.cs; Heinrich, Discord, 2026-12-10: bald through the visor). A row of
        // four (long hair, an afro with a full beard, a ponytail, a mop with a short beard) in each helmet with glass, each
        // close from the front, three quarters round and the side, as before (hair left off), squashed under the glass with
        // flat beards, and with 3D beards. M3AT_HAIRGLASS_HELMETS: defNames, comma separated, in place of the five.
        private static IEnumerator HairGlassTest()
        {
            BeardMode beardWas = SettingsMod.Settings.beardMode;
            bool glassWas = SkinnedFigure.UnderGlass;
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            string[] helmets = { "Apparel_ArmorHelmetRecon", "Apparel_PowerArmorHelmet", "Apparel_ArmorHelmetMechCommander", "Apparel_VacsuitHelmet", "Apparel_ArmorHelmetReconPrestige" };
            string env = LaunchEnv.Get("M3AT_HAIRGLASS_HELMETS");
            if (!string.IsNullOrEmpty(env))
            {
                helmets = env.Split(',');
            }
            ClearPatch();
            string[] hairs = { "Long", "Afro", "Ponytails", "Mop" };
            string[] beards = { null, "Full", null, "Stubble" };
            List<Pawn> row = new List<Pawn>();
            for (int k = 0; k < hairs.Length; k++)
            {
                Pawn p;
                Rand.PushState(20261210 + k);
                try
                {
                    p = NewPawn(middle + new IntVec3(-3 + 2 * k, 0, 0), null);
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
                p.Rotation = Rot4.South;
                Hold(p);
                row.Add(p);
            }
            ThingDef shirt = DefDatabase<ThingDef>.GetNamed("Apparel_BasicShirt"), pants = DefDatabase<ThingDef>.GetNamed("Apparel_Pants");
            oneView = true;
            try
            {
                foreach (string name in helmets)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name.Trim());
                    if (def == null)
                    {
                        Note("hairglass: not loaded: " + name);
                        continue;
                    }
                    foreach (Pawn p in row)
                    {
                        p.apparel.DestroyAll();
                        foreach (ThingDef under in new[] { shirt, pants, def })
                        {
                            p.apparel.Wear((Apparel)ThingMaker.MakeThing(under, GenStuff.DefaultStuffFor(under)), false);
                        }
                        p.Drawer.renderer.SetAllGraphicsDirty();
                    }
                    foreach (var (tag, glass, beard) in new[] { ("before", false, BeardMode.Flat), ("squashed", true, BeardMode.Flat), ("squashed3d", true, BeardMode.ThreeD) })
                    {
                        SkinnedFigure.UnderGlass = glass;
                        SettingsMod.Settings.beardMode = beard;
                        yield return WaitReal(tag == "before" ? 4f : 1f);   // hair and beards built
                        yield return Ticks(5, "hairglass_" + name, row[0]);
                        for (int k = 0; k < row.Count; k++)
                        {
                            if (beard == BeardMode.ThreeD && beards[k] == null)
                            {
                                continue;   // nothing differs from the flat-beard pictures
                            }
                            lookDistance = 1.3f;
                            lookHeight = 1.0f;
                            lookPitch = 10f;
                            foreach (var (view, yaw) in new[] { ("front", 0f), ("three_quarter", 35f), ("side", 90f) })
                            {
                                Look(row[k], yaw);
                                yield return Shot(name + "_" + hairs[k] + "_" + tag + "_" + view);
                            }
                        }
                    }
                }
            }
            finally
            {
                SkinnedFigure.UnderGlass = glassWas;
                SettingsMod.Settings.beardMode = beardWas;
                oneView = false;
            }
            Note("Look: before, the head bald through the glass and no beard; squashed, the hair's colour and parts seen through the glass, nothing of it through the helmet's solid shell, long hair and the ponytail out under an open helmet; beards seen through a face glass, flat and 3D.");
        }
    }
}
#endif
