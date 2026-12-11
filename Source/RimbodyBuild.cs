using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Rimbody (Maux36.Rimbody, Workshop 3354086860) gives every grown pawn a body fat and a muscle mass (0 .. 50 each,
    // CompPhysique.BodyFat and MuscleMass) that training, eating and idleness move, and switches the game's body type
    // when one crosses its thresholds (RimbodySettings: Fat over fatThresholdFat, Hulk over muscleThresholdHulk, Thin under
    // both thin ones). The chibi's body keys blend, so with the rimbodyShapes option the build follows the two values
    // themselves (Maru, 2026-12-09: the body morphing): a pawn slims, fills out or bulks up a little at a time instead of
    // jumping between bodies. Read by reflection: no build dependency on Rimbody.
    public static partial class WalkFigures
    {
        private const float RimbodyMost = 50f;          // Rimbody's fat and muscle both run 0 .. 50
        private const float RimbodySteps = 16f;         // each key's amount in sixteenths, so pawns share shapes and a
                                                        // pawn's shape is rebuilt only every so often as it trains
        private const int RimbodyReadEvery = 250;       // ticks a pawn's values are kept before they are read again

        private static bool rimbodyLooked;
        private static Type physiqueType;
        private static FieldInfo bodyFatField, muscleField;
        private static FieldInfo fatThinField, fatFatField, muscleThinField, muscleHulkField;

        private struct RimbodyValues
        {
            public int tick;
            public float fat, muscle;
            public bool has;
        }
        private static readonly Dictionary<int, RimbodyValues> rimbodyValues = new Dictionary<int, RimbodyValues>();

        // Rimbody's physique type and fields, looked up once; false without the mod.
        private static bool RimbodyLoaded()
        {
            if (!rimbodyLooked)
            {
                rimbodyLooked = true;
                physiqueType = AccessTools.TypeByName("Maux36.Rimbody.CompPhysique");
                if (physiqueType != null)
                {
                    bodyFatField = AccessTools.Field(physiqueType, "BodyFat");
                    muscleField = AccessTools.Field(physiqueType, "MuscleMass");
                    Type settings = AccessTools.TypeByName("Maux36.Rimbody.RimbodySettings");
                    if (settings != null)
                    {
                        fatThinField = AccessTools.Field(settings, "fatThresholdThin");
                        fatFatField = AccessTools.Field(settings, "fatThresholdFat");
                        muscleThinField = AccessTools.Field(settings, "muscleThresholdThin");
                        muscleHulkField = AccessTools.Field(settings, "muscleThresholdHulk");
                    }
                    if (bodyFatField == null || muscleField == null)
                    {
                        Log.Warning(Tag + "Rimbody is loaded but its CompPhysique has no BodyFat or MuscleMass; bodies won't follow it.");
                        physiqueType = null;
                    }
                    else
                    {
                        Log.Message(Tag + "Rimbody found: grown bodies follow its fat and muscle.");
                    }
                }
            }
            return physiqueType != null;
        }

        private static float RimbodySetting(FieldInfo field, float fallback)
        {
            if (field == null)
            {
                return fallback;
            }
            try
            {
                return (float)field.GetValue(null);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        // The pawn's fat and muscle, read at most every RimbodyReadEvery ticks; false if it has none yet (Rimbody sets
        // them up a little after a pawn is made, and leaves them at -1 until then).
        private static bool RimbodyValuesOf(Pawn pawn, out float fat, out float muscle)
        {
            fat = muscle = 0f;
            int now = Find.TickManager != null ? Find.TickManager.TicksGame : 0;
            RimbodyValues v;
            if (!rimbodyValues.TryGetValue(pawn.thingIDNumber, out v) || now - v.tick >= RimbodyReadEvery || now < v.tick)
            {
                v = new RimbodyValues { tick = now };
                ThingComp comp = null;
                List<ThingComp> comps = pawn.AllComps;
                for (int i = 0; comps != null && i < comps.Count; i++)
                {
                    if (physiqueType.IsInstanceOfType(comps[i]))
                    {
                        comp = comps[i];
                        break;
                    }
                }
                if (comp != null)
                {
                    v.fat = (float)bodyFatField.GetValue(comp);
                    v.muscle = (float)muscleField.GetValue(comp);
                    v.has = v.fat >= 0f && v.muscle >= 0f;
                }
                if (rimbodyValues.Count > 4000)
                {
                    rimbodyValues.Clear();   // pawns come and go; the cache only saves reading the comp each draw
                }
                rimbodyValues[pawn.thingIDNumber] = v;
            }
            fat = v.fat;
            muscle = v.muscle;
            return v.has;
        }

        // The grown pawn's build from its Rimbody fat and muscle, as VariedBuild's amounts of the Thin, Fat and Hulk keys
        // (before the options' strength); null when the option is off, Rimbody isn't loaded, the body type isn't one of the
        // grown human ones or the pawn has no values. Weight: the middle of Rimbody's thin and fat thresholds (25 at its
        // defaults) is the plain body, all the way down (0) is the whole Thin key, all the way up (50) the whole Fat key,
        // straight lines between, so a pawn that has just turned Fat (35) is 0.4 of the way. Muscle: from the middle of the
        // thin and hulk thresholds (25) none, up to the whole Hulk key at 50 (0.4 at the Hulk threshold, 35).
        private static List<KeyValuePair<string, float>> RimbodyBuild(Pawn pawn, string bodyType)
        {
            if (SettingsMod.Settings == null || !SettingsMod.Settings.rimbodyShapes || !RimbodyLoaded())
            {
                return null;
            }
            if (bodyType != "Male" && bodyType != "Female" && bodyType != "Thin" && bodyType != "Fat" && bodyType != "Hulk")
            {
                return null;   // a child (Rimbody keeps a child's body type), or a race's own body type
            }
            float fat, muscle;
            if (!RimbodyValuesOf(pawn, out fat, out muscle))
            {
                return null;
            }
            float fatMid = (RimbodySetting(fatThinField, 15f) + RimbodySetting(fatFatField, 35f)) / 2f;
            float muscleMid = (RimbodySetting(muscleThinField, 15f) + RimbodySetting(muscleHulkField, 35f)) / 2f;
            fatMid = Mathf.Clamp(fatMid, 1f, RimbodyMost - 1f);
            muscleMid = Mathf.Clamp(muscleMid, 0f, RimbodyMost - 1f);
            float weight = fat < fatMid ? (fat - fatMid) / fatMid : (fat - fatMid) / (RimbodyMost - fatMid);
            float bulk = Mathf.Max(0f, (muscle - muscleMid) / (RimbodyMost - muscleMid));
            weight = Mathf.Round(Mathf.Clamp(weight, -1f, 1f) * RimbodySteps) / RimbodySteps;
            bulk = Mathf.Round(Mathf.Clamp01(bulk) * RimbodySteps) / RimbodySteps;
            return new List<KeyValuePair<string, float>>
            {
                new KeyValuePair<string, float>("Thin", -weight),   // ShapeOf leaves out keys at 0 or less
                new KeyValuePair<string, float>("Fat", weight),
                new KeyValuePair<string, float>("Hulk", bulk),
            };
        }

        // For the autotest and the info card: the pawn's Rimbody values, if it has them.
        internal static bool RimbodyValuesForTest(Pawn pawn, out float fat, out float muscle)
        {
            fat = muscle = 0f;
            return RimbodyLoaded() && RimbodyValuesOf(pawn, out fat, out muscle);
        }

        internal static List<KeyValuePair<string, float>> RimbodyBuildForTest(Pawn pawn)
        {
            return pawn.story != null && pawn.story.bodyType != null ? RimbodyBuild(pawn, BodyKeyOf(pawn.story.bodyType, pawn.gender)) : null;
        }

        // For the autotest: the keys and amounts of the shape the pawn is drawn in, and the options' body shape strength.
        internal static List<KeyValuePair<string, float>> ShapeMixForTest(Pawn pawn)
        {
            return skin != null ? ShapeFor(pawn).mix : null;
        }

        internal static float BodyShapeStrengthForTest => BodyShapeStrength;

        // For the autotest: forget the cached values, so values set on the comp show at once.
        internal static void ForgetRimbodyValues()
        {
            rimbodyValues.Clear();
        }
    }
}
