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
        // Five pawns in a row to judge heads by: a long-haired woman, a bearded man, a man in a cowboy hat, a woman in a
        // recon helmet and a child.
        private static List<Pawn> HeadRow()
        {
            ClearPatch();
            List<Pawn> row = new List<Pawn>();
            string[] hats = { null, null, "Apparel_CowboyHat", "Apparel_ArmorHelmetRecon", null };
            string[] hairs = { "Long", "Mop", "Bob", "Bob", "Bob" };
            for (int k = 0; k < 5; k++)
            {
                IntVec3 at = middle + new IntVec3(-4 + 2 * k, 0, 0);
                Pawn p;
                Rand.PushState(20261209 + k);
                try
                {
                    p = k == 4 ? NewChild(at) : NewPawn(at, null);
                }
                finally
                {
                    Rand.PopState();
                }
                p.equipment?.DestroyAllEquipment();
                p.apparel?.DestroyAll();
                if (k < 4 && p.story != null)
                {
                    p.ageTracker.AgeBiologicalTicks = (25L + 4 * k) * GenDate.TicksPerYear;
                    p.gender = k == 0 || k == 3 ? Gender.Female : Gender.Male;
                    p.story.bodyType = p.gender == Gender.Female ? BodyTypeDefOf.Female : BodyTypeDefOf.Male;
                }
                if (p.story != null)
                {
                    p.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(hairs[k]) ?? p.story.hairDef;
                }
                if (p.style != null)
                {
                    p.style.beardDef = k == 1 ? (DefDatabase<BeardDef>.GetNamedSilentFail("Full") ?? p.style.beardDef) : BeardDefOf.NoBeard;
                }
                foreach (string name in new[] { "Apparel_BasicShirt", "Apparel_Pants", hats[k] })
                {
                    ThingDef def = name == null ? null : DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def != null && p.apparel != null)
                    {
                        p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                    }
                }
                p.Rotation = Rot4.South;
                p.Drawer.renderer.SetAllGraphicsDirty();
                Hold(p);
                row.Add(p);
            }
            return row;
        }

        // The head size option (HeadRatio.cs) on each body at its slider's least, default and most: the heads tall drawn are
        // those chosen, one body's choice leaves the other alone, the table read from skin.txt is the loaded body's, and an
        // old head shrink is carried over to the same head. The row from the front and side, and each head close.
        private static IEnumerator HeadRatioTest()
        {
            Settings st = SettingsMod.Settings;
            Dictionary<string, float> ratiosWere = st.headRatios;
            string styleWas = st.bodyStyle;
            float oldWas = st.headShrink;
            st.headRatios = new Dictionary<string, float>();
            List<Pawn> row = HeadRow();
            Vector3 rowMiddle = (row[0].DrawPos + row[4].DrawPos) / 2f;
            lookAt = rowMiddle;
            for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
            {
                yield return WaitReal(1f);   // (the models load on the first figure drawn)
            }
            SkinnedFigure skin = WalkFigures.Skin;
            oneView = true;
            try
            {
                Check("headratio the chibi loaded", skin != null, "");
                if (skin == null)
                {
                    yield break;
                }
                foreach (float shrink in new[] { 0.05f, 0.35f, 0.5f, 1f })
                {
                    st.headRatios = new Dictionary<string, float>();
                    st.headShrink = shrink;
                    WalkFigures.ConvertHeadShrinkForTest();
                    Check("headratio old shrink " + shrink, Mathf.Abs(WalkFigures.HeadShrinkFor(null) - shrink) < 0.001f && st.headShrink == 0f,
                        st.HeadRatio(null).ToString("0.00") + " heads, drawn at " + WalkFigures.HeadShrinkFor(null).ToString("0.00") + " of the key");
                }
                st.headRatios = new Dictionary<string, float>();
                Dictionary<string, HeadTable> fromFile = WalkFigures.HeadTablesFromFileForTest();
                List<string> bodies = new List<string> { null };
                bodies.AddRange(skin.BodyStyles);
                foreach (string body in bodies)
                {
                    st.bodyStyle = body ?? "";
                    string name = body ?? "chibi";
                    HeadTable table = skin.HeadTableOf(body), read;
                    fromFile.TryGetValue(body ?? "", out read);
                    Check("headratio " + name + " read from the file", read != null && Mathf.Abs(read.Own - table.Own) < 0.005f && Mathf.Abs(read.Most - table.Most) < 0.005f,
                        table.Least.ToString("0.00") + " to " + table.Most.ToString("0.00") + ", default " + table.Own.ToString("0.00"));
                    foreach (float heads in new[] { table.Least, -1f, (table.Own + table.Most) * 0.5f, table.Most })
                    {
                        st.SetHeadRatio(body, heads);
                        float wanted = heads > 0f ? heads : table.Own;
                        float drawn = table.HeadsAt(WalkFigures.HeadShrinkFor(body));
                        string tag = name + "_" + wanted.ToString("0.0") + (heads > 0f ? "" : "_default");
                        Check("headratio " + tag, Mathf.Abs(drawn - wanted) < 0.03f, drawn.ToString("0.00") + " heads tall, "
                            + WalkFigures.HeadShrinkFor(body).ToString("0.00") + " of the key");
                        foreach (string other in bodies)
                        {
                            if (other != body)
                            {
                                Check("headratio " + tag + " leaves " + (other ?? "chibi"), Mathf.Abs(WalkFigures.HeadShrinkFor(other) - skin.StyleShrink(other)) < 0.001f, "");
                            }
                        }
                        yield return WaitReal(4f);   // hair built for each head
                        yield return Ticks(5, "headratio", row[2]);
                        Note(tag + ": size " + WalkFigures.SizeForApi(row[0]).ToString("0.000"));
                        lookAt = rowMiddle;
                        lookDistance = 11f;
                        lookHeight = 0.7f;
                        lookPitch = 8f;
                        lookYaw = 0f;
                        yield return Shot(tag + "_row_front");
                        for (int k = 0; k < row.Count - 1; k++)
                        {
                            lookAt = row[k].DrawPos;
                            lookDistance = 1.8f;
                            lookHeight = 1.0f;
                            lookPitch = 10f;
                            foreach (float yaw in new[] { 0f, 90f, 200f })
                            {
                                lookYaw = yaw;
                                yield return Shot(tag + "_close" + k + "_" + yaw.ToString("0"));
                            }
                        }
                    }
                    st.SetHeadRatio(body, -1f);
                }
            }
            finally
            {
                st.headRatios = ratiosWere;
                st.bodyStyle = styleWas;
                st.headShrink = oldWas;
                oneView = false;
            }
            Note("Look: the same height at every ratio, the neck's top hidden in the head, hair, beard, hat and helmet on the head, the child unchanged by the style's ratio.");
        }

        // Head shrink past the options' top (1, the whole Shrinkhead key), to judge whether the slider could go further: the
        // key is a straight-line move, so past 1 the head goes on shrinking about the same middle while the neck stays. A
        // row of five (a long-haired woman, a bearded man, a man in a cowboy hat, a woman in a recon helmet, a child) at
        // M3AT_SHRINKS (default 1, 1.2, 1.4, 1.6), front, side and three-quarter, close and at a play-like distance.
        // MostShrink is raised in the AUTOTEST build only, so the shapes take amounts past 1.1.
        private static IEnumerator HeadShrinkHighTest()
        {
            float was = WalkFigures.HeadShrinkForTest;
            float[] shrinks = { 1f, 1.2f, 1.4f, 1.6f };
            string env = LaunchEnv.Get("M3AT_SHRINKS");
            if (!string.IsNullOrEmpty(env))
            {
                List<float> got = new List<float>();
                foreach (string part in env.Split(','))
                {
                    float f;
                    if (float.TryParse(part, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out f))
                    {
                        got.Add(f);
                    }
                }
                if (got.Count > 0)
                {
                    shrinks = got.ToArray();
                }
            }
            Note("MostShrink in this build: " + SkinnedFigure.MostShrink + "; shrinks " + string.Join(", ", shrinks));
            List<Pawn> row = HeadRow();
            Vector3 rowMiddle = (row[0].DrawPos + row[4].DrawPos) / 2f;
            oneView = true;
            try
            {
                foreach (float shrink in shrinks)
                {
                    WalkFigures.HeadShrinkForTest = shrink;
                    yield return WaitReal(shrink == shrinks[0] ? 6f : 3f);   // hair built for each head
                    yield return Ticks(5, "headshrinkhigh", row[2]);
                    string tag = "s" + shrink.ToString("0.00");
                    foreach (Pawn p in row)
                    {
                        Note(tag + " " + p.LabelShort + ": size " + WalkFigures.SizeForApi(p).ToString("0.000")
                            + ", head " + SettingsMod.HeadSize(shrink).ToString("0.000") + " of the chibi's");
                    }
                    lookAt = rowMiddle;
                    lookDistance = 11f;
                    lookHeight = 0.7f;
                    lookPitch = 8f;
                    lookYaw = 0f;
                    yield return Shot(tag + "_row_front");
                    lookYaw = 90f;
                    yield return Shot(tag + "_row_side");
                    lookYaw = 35f;
                    yield return Shot(tag + "_row_three_quarter");
                    // Play-like: from above at a distance.
                    lookPitch = 50f;
                    lookDistance = 16f;
                    lookYaw = 20f;
                    yield return Shot(tag + "_row_play");
                    // Close on each head and shoulders.
                    for (int k = 0; k < row.Count; k++)
                    {
                        lookAt = row[k].DrawPos;
                        lookDistance = 1.8f;
                        lookHeight = 1.0f;
                        lookPitch = 10f;
                        lookYaw = 0f;
                        yield return Shot(tag + "_close" + k + "_front");
                        lookYaw = 90f;
                        yield return Shot(tag + "_close" + k + "_side");
                        lookYaw = 200f;
                        yield return Shot(tag + "_close" + k + "_back");
                    }
                }
            }
            finally
            {
                WalkFigures.HeadShrinkForTest = was;
                oneView = false;
            }
            Note("Look: the neck's top hidden in the head, face art on the face, hair and beard fitted, hat and helmet on the head, the child's head, at each shrink.");
        }
    }
}
#endif
