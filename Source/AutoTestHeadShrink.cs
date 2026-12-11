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
        // Head shrink past the options' top (1, the whole Shrinkhead key), to judge whether the slider could go further: the
        // key is a straight-line move, so past 1 the head goes on shrinking about the same middle while the neck stays. A
        // row of five (a long-haired woman, a bearded man, a man in a cowboy hat, a woman in a recon helmet, a child) at
        // M3AT_SHRINKS (default 1, 1.2, 1.4, 1.6), front, side and three-quarter, close and at a play-like distance.
        // MostShrink is raised in the AUTOTEST build only, so the shapes take amounts past 1.1.
        private static IEnumerator HeadShrinkHighTest()
        {
            float was = SettingsMod.Settings.headShrink;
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
            Vector3 rowMiddle = (row[0].DrawPos + row[4].DrawPos) / 2f;
            oneView = true;
            try
            {
                foreach (float shrink in shrinks)
                {
                    SettingsMod.Settings.headShrink = shrink;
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
                SettingsMod.Settings.headShrink = was;
                oneView = false;
            }
            Note("Look: the neck's top hidden in the head, face art on the face, hair and beard fitted, hat and helmet on the head, the child's head, at each shrink.");
        }
    }
}
#endif
