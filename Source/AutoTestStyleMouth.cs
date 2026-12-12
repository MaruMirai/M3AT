#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // A body style's face against the chibi's (FaceGaze.StyleMouthShift, 2026-12-12, Maru: the Humanoid's mouth sat
        // high for its longer jaw). Five grown pawns (two women, three men, two bearded), each close and level from the front
        // and three quarters round, the mouth shut and forced open, in the chibi's body and then in the style (M3AT_STYLE, else
        // the export's first) at each trial mouth move in M3AT_STYLE_MOUTH (texture widths, up; comma separated; default
        // "0,-0.0035,-0.005,-0.0075,-0.01", none being the style's own value).
        private static IEnumerator StyleMouthTest()
        {
            Settings st = SettingsMod.Settings;
            string styleWas = st.bodyStyle;
            Pawn first = NewPawn(middle + new IntVec3(-6, 0, -4), null);   // (the models load on the first figure drawn)
            Look(first, 0f);
            for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
            {
                yield return WaitReal(1f);
            }
            SkinnedFigure skin = WalkFigures.Skin;
            first.Destroy();
            if (skin == null || skin.BodyStyles.Count == 0)
            {
                Check("stylemouth", false, skin == null ? "the models didn't load" : "this export has no body style");
                yield break;
            }
            string style = WalkFigures.RenamedStyle(LaunchEnv.Get("M3AT_STYLE"));
            if (string.IsNullOrEmpty(style) || !skin.HasStyle(style))
            {
                style = skin.BodyStyles[0];
            }
            string trials = LaunchEnv.Get("M3AT_STYLE_MOUTH");
            if (string.IsNullOrEmpty(trials))
            {
                trials = "0,-0.0035,-0.005,-0.0075,-0.01";
            }
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            ClearPatch();
            string[] hairs = { "Bob", "Mop", "Afro", "Long", "Burgundy" };
            string[] beards = { null, null, "Full", null, "Circle" };
            Gender[] genders = { Gender.Female, Gender.Male, Gender.Male, Gender.Female, Gender.Male };
            List<Pawn> row = new List<Pawn>();
            for (int k = 0; k < hairs.Length; k++)
            {
                Pawn p;
                Rand.PushState(20261212 + 7 * k);
                try
                {
                    p = NewPawn(middle + new IntVec3(-6 + 3 * k, 0, 0), null);
                }
                finally
                {
                    Rand.PopState();
                }
                p.equipment?.DestroyAllEquipment();
                p.ageTracker.AgeBiologicalTicks = (24L + 5 * k) * GenDate.TicksPerYear;
                p.gender = genders[k];
                p.story.bodyType = p.gender == Gender.Female ? BodyTypeDefOf.Female : BodyTypeDefOf.Male;
                p.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(hairs[k]) ?? p.story.hairDef;
                if (p.style != null)
                {
                    p.style.beardDef = beards[k] != null ? (DefDatabase<BeardDef>.GetNamedSilentFail(beards[k]) ?? BeardDefOf.NoBeard) : BeardDefOf.NoBeard;
                }
                p.Drawer.renderer.SetAllGraphicsDirty();
                p.Rotation = Rot4.South;
                Hold(p);
                row.Add(p);
            }
            List<string> runs = new List<string> { "chibi" };
            runs.AddRange(trials.Split(','));
            oneView = true;
            try
            {
                foreach (string run in runs)
                {
                    string r = run.Trim();
                    st.bodyStyle = r == "chibi" ? "" : style;
                    float trial;
                    FaceLayers.TestStyleMouth = r != "chibi" && r != "none" && float.TryParse(r, NumberStyles.Float, CultureInfo.InvariantCulture, out trial) ? trial : (float?)null;
                    string tag = r == "chibi" ? "chibi" : style + "_" + (r == "none" ? "own" : r);
                    yield return WaitReal(3f);   // hair built for each head
                    float firstSize = WalkFigures.SizeForApi(row[0]);
                    for (int k = 0; k < row.Count; k++)
                    {
                        // The face's height by the pawn's size against the first's (the style's head stands higher).
                        float faceHeight = (r == "chibi" ? 1.05f : 1.13f) * WalkFigures.SizeForApi(row[k]) / firstSize;
                        if (r != "chibi")
                        {
                            Note(tag + " " + row[k].LabelShort + ": style " + (WalkFigures.BodyStyleOf(row[k]) ?? "none") + ", mouth move " + FaceLayers.StyleMouthShift(row[k]).ToString("0.000"));
                        }
                        foreach (var (view, yaw, pitch) in new[] { ("front", 0f, 4f), ("three_quarter", 35f, 4f) })
                        {
                            bool above = pitch > 20f;
                            lookDistance = above ? 1.6f : 0.75f;
                            lookHeight = above ? 0.8f : faceHeight;
                            lookPitch = pitch;
                            Look(row[k], yaw);
                            foreach (bool open in new[] { false, true })
                            {
                                FaceLayers.TestMouthOpen = open;   // its mouth shut, then its open shape
                                yield return Ticks(3, "stylemouth", row[k]);
                                yield return Shot("pawn" + k + "_" + view + (open ? "_open_" : "_shut_") + tag);
                            }
                        }
                    }
                }
            }
            finally
            {
                st.bodyStyle = styleWas;
                FaceLayers.TestStyleMouth = null;
                FaceLayers.TestMouthOpen = false;
                oneView = false;
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: the style's mouth at each trial move against the chibi's, how far down its jaw it sits.");
        }
    }
}
#endif
