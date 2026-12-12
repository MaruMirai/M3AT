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
        // The skin's shade against the face's (SkinnedFigure.ShadeLowSkin, the face's FaceShadowDepth): six people in a
        // row with much skin showing, the men bare from the waist up, the women in a short-sleeved shirt, all in trousers;
        // thin, average, hulking and fat, pale to dark. The row from four sides, then each close from the front and the back
        // quarter, so the sun's side and the shade's both show. Run with M3AT_SKIN_SHADE_LOW to compare skin depths
        // (M3AT_FACE_SHADOW the face's shadow depth, M3AT_FACET_SKIN the skin's faceting).
        // M3AT_SKINSHADE_HOURS (default 11): the hours of the day to shoot it at, comma separated (23: night, by the moon),
        // each set the same way every run, under a clear sky, so runs can be set side by side.
        private static IEnumerator SkinShadeTest()
        {
            ClearPatch();
            List<int> hours = new List<int>();
            foreach (string h in (LaunchEnv.Get("M3AT_SKINSHADE_HOURS") ?? "11").Split(','))
            {
                if (int.TryParse(h.Trim(), out int hour) && hour >= 0 && hour < 24)
                {
                    hours.Add(hour);
                }
            }
            if (hours.Count == 0)
            {
                hours.Add(11);
            }
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Gender[] genders = { Gender.Male, Gender.Female, Gender.Male, Gender.Female, Gender.Male, Gender.Male };
            BodyTypeDef[] bodies = { BodyTypeDefOf.Thin, BodyTypeDefOf.Female, BodyTypeDefOf.Hulk, BodyTypeDefOf.Thin, BodyTypeDefOf.Fat, BodyTypeDefOf.Male };
            Color[] skins =
            {
                new Color(0.98f, 0.86f, 0.74f), new Color(0.95f, 0.80f, 0.66f), new Color(0.62f, 0.45f, 0.33f),
                new Color(0.86f, 0.68f, 0.52f), new Color(0.40f, 0.28f, 0.20f), new Color(0.90f, 0.74f, 0.60f),
            };
            string[] hairs = { "Mop", "Bob", "Recruit", "Ponytails", "Bowlcut", "Decent" };
            Color[] hairColours =
            {
                new Color(0.32f, 0.20f, 0.13f), new Color(0.75f, 0.30f, 0.16f), new Color(0.12f, 0.10f, 0.10f),
                new Color(0.90f, 0.78f, 0.52f), new Color(0.15f, 0.12f, 0.10f), new Color(0.40f, 0.26f, 0.15f),
            };
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261209);
            try
            {
                for (int k = 0; k < genders.Length; k++)
                {
                    Pawn pawn = NewPawn(middle + new IntVec3(k - 2, 0, 0), null);
                    pawn.gender = genders[k];
                    pawn.story.bodyType = bodies[k];
                    pawn.ageTracker.AgeBiologicalTicks = (24L + 3 * k) * GenDate.TicksPerYear;
                    pawn.health.RemoveAllHediffs();
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(hairs[k]) ?? pawn.story.hairDef;
                    pawn.story.HairColor = hairColours[k];
                    pawn.story.skinColorOverride = skins[k];
                    if (pawn.style != null)
                    {
                        pawn.style.beardDef = BeardDefOf.NoBeard;
                        pawn.style.FaceTattoo = TattooDefOf.NoTattoo_Face;
                        pawn.style.BodyTattoo = TattooDefOf.NoTattoo_Body;
                    }
                    pawn.equipment.DestroyAllEquipment();
                    pawn.apparel.DestroyAll();
                    List<string> wear = new List<string> { "Apparel_Pants" };
                    if (genders[k] == Gender.Female)
                    {
                        wear.Add("Apparel_BasicShirt");
                    }
                    foreach (string name in wear)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        }
                    }
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    pawn.Rotation = Rot4.South;
                    pawns.Add(pawn);
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns.ToArray());
            foreach (Pawn p in pawns)
            {
                Hold(p);
                p.Rotation = Rot4.South;
            }
            bool oneWas = oneView;
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            try
            {
                oneView = true;
                Note("skin shade low " + SkinnedFigure.ShadeLowSkin.ToString("0.00") + ", clothes " + SkinnedFigure.ShadeLowClothes.ToString("0.00"));
                yield return Ticks(30, "skinshade", pawns[0]);
                for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
                {
                    yield return Ticks(5, "skinshade", pawns[0]);
                }
                yield return Ticks(30, "skinshade", pawns[0]);
                foreach (int hour in hours)
                {
                    int now = GenLocalDate.HourOfDay(map);
                    Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((hour - now + 24) % 24) * GenDate.TicksPerHour);
                    yield return Ticks(10, "skinshade", pawns[0]);
                    Note("hour " + GenLocalDate.HourOfDay(map));
                    // The row: its middle, from the front, each side and behind.
                    Vector3 mid = (pawns[2].DrawPos + pawns[3].DrawPos) / 2f;
                    lookHeight = 0.6f;
                    lookDistance = 5.5f;
                    lookPitch = 18f;
                    foreach (float yaw in new[] { 0f, 90f, 180f, 270f })
                    {
                        lookAt = mid;
                        lookYaw = yaw;
                        yield return Ticks(2, "skinshade", pawns[0]);
                        yield return Shot("h" + hour.ToString("00") + "_row_yaw" + yaw.ToString("0"));
                    }
                    // Each close, from the front quarter and the back quarter.
                    lookHeight = 0.75f;
                    lookDistance = 1.7f;
                    lookPitch = 12f;
                    for (int k = 0; k < pawns.Count; k++)
                    {
                        foreach (float yaw in new[] { -35f, 145f })
                        {
                            lookAt = pawns[k].DrawPos;
                            lookYaw = yaw;
                            yield return Ticks(2, "skinshade", pawns[k]);
                            yield return Shot("h" + hour.ToString("00") + "_pawn" + k + "_yaw" + yaw.ToString("0"));
                        }
                    }
                }
                Check("skinshade", true, "Look: the face's shadow against the skin's beside it (ears, neck, arms, chest), on the sun's side and the shade's.");
            }
            finally
            {
                oneView = oneWas;
                lookPitch = pitchWas;
                lookDistance = distanceWas;
                lookHeight = heightWas;
            }
        }
    }
}
#endif
