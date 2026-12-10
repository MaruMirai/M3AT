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
        // Faces that go with beauty (FaceQuirks.cs, Settings.beautyFaces): nine humans by the Beauty trait's degree (-2 five
        // times, so the quirks' variety shows, -1 twice, 0, +2), bare-headed with short hair, each alone at the patch's middle
        // in turn (a row ran into the patch's walls), close on each face with the option on and then off. Checks each ugly one has a quirk, the plain
        // one and the beautiful one none, none with the option off, and no drawing errors.
        private static IEnumerator BeautyFacesTest()
        {
            bool was = SettingsMod.Settings.beautyFaces;
            int[] degrees = { -2, -2, -2, -2, -2, -1, -1, 0, 2 };
            // M3AT_QUIRKS="1,2-": instead, a pawn at each of ugly and staggeringly ugly per quirk kind given (FaceQuirks'
            // AddQuirk kinds: 0 eyes up, 1 eyes across, 2 wide set, 3 small eyes, 4 brows down, 5 mouth across, 6 big mouth;
            // "-" the other way: left, close set), that quirk alone at its full amount.
            List<int> forced = new List<int>();
            string chosen = LaunchEnv.Get("M3AT_QUIRKS");
            if (chosen == "all")
            {
                chosen = "0,1,1-,2,2-,3,4,5,5-,6";   // eyes up, small eyes, brows down and a big mouth go one way only
            }
            if (!string.IsNullOrEmpty(chosen))
            {
                List<int> ds = new List<int>();
                foreach (string part in chosen.Split(','))
                {
                    int kind;
                    if (int.TryParse(part.Trim().TrimEnd('-'), out kind))
                    {
                        foreach (int degree in new[] { -1, -2 })
                        {
                            ds.Add(degree);
                            forced.Add(kind * 2 + (part.Trim().EndsWith("-") ? 1 : 0));
                        }
                    }
                }
                ds.Add(0);   // and a plain and a beautiful pawn to compare
                ds.Add(2);
                degrees = ds.ToArray();
            }
            // M3AT_FACE_VIEWS="yaw:pitch,...": the close views of each face (degrees round from the front, degrees down;
            // default "0:5"); M3AT_FACE_OFF=0: no shots with the option off.
            List<Vector2> views = new List<Vector2>();
            foreach (string v in (LaunchEnv.Get("M3AT_FACE_VIEWS") ?? "0:5").Split(','))
            {
                string[] yp = v.Split(':');
                float yaw, pitch;
                if (yp.Length == 2 && float.TryParse(yp[0], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out yaw)
                    && float.TryParse(yp[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out pitch))
                {
                    views.Add(new Vector2(yaw, pitch));
                }
            }
            if (views.Count == 0)
            {
                views.Add(new Vector2(0f, 5f));
            }
            bool offShots = LaunchEnv.Get("M3AT_FACE_OFF") != "0";
            TraitDef beauty = DefDatabase<TraitDef>.GetNamedSilentFail("Beauty");
            if (beauty == null)
            {
                Check("beautyfaces", false, "no Beauty trait");
                yield break;
            }
            ClearPatch();
            bool sameLook = forced.Count > 0;   // every variant on one person, so only the quirk differs
            // M3AT_DEVEYES="up,out,size": the dev window's eye numbers for the whole run (FaceDevTune.cs), to compare its moves
            // with the quirks' on faces with the option off.
            string dev = LaunchEnv.Get("M3AT_DEVEYES");
            if (!string.IsNullOrEmpty(dev))
            {
                string[] n = dev.Split(',');
                System.Globalization.CultureInfo inv = System.Globalization.CultureInfo.InvariantCulture;
                FaceLayers.DevEyes = new Vector3(float.Parse(n[0], inv), float.Parse(n[1], inv), float.Parse(n[2], inv));
                Note("dev eyes " + FaceLayers.DevEyes);
            }
            int failuresBefore = WalkFigures.DrawFailures;
            oneView = true;
            try
            {
                for (int k = 0; k < degrees.Length; k++)
                {
                    SettingsMod.Settings.beautyFaces = true;
                    Pawn pawn = BeautyPawn(k, degrees[k], k < forced.Count ? forced[k] : -1, sameLook, beauty);
                    yield return Ticks(3, "beautyfaces", pawn);
                    for (int wait = 0; wait < 30 && (wait < 2 || WalkFigures.HairBuilding > 0); wait++)
                    {
                        yield return WaitReal(0.5f);   // its hair built
                    }
                    // On and off back to back, so Facial Animation's expression (brows, lids) is the same in both.
                    for (int v = 0; v < views.Count; v++)
                    {
                        // As the face line-ups frame a face (RaceFacesTest): close and level, or from above as played.
                        bool above = views[v].y > 20f;
                        lookDistance = above ? 1.6f : 0.75f;
                        lookHeight = above ? 0.8f : 1.05f;
                        lookPitch = views[v].y;
                        Look(pawn, views[v].x);
                        yield return Ticks(3, "beautyfaces", pawn);   // settled on the new camera (the first frame after a move drew the brows differently)
                        string view = views.Count > 1 ? "_y" + views[v].x.ToString("0") + "p" + views[v].y.ToString("0") : "";
                        foreach (string tag in offShots ? new[] { "on", "off" } : new[] { "on" })
                        {
                            bool on = tag == "on";
                            SettingsMod.Settings.beautyFaces = on;
                            FaceLayers.Quirk q = FaceLayers.QuirkOf(pawn);
                            if (v == 0)
                            {
                                float b = pawn.GetStatValue(StatDefOf.PawnBeauty);
                                Note(tag + " " + k + " " + pawn.LabelShort + " (beauty " + b.ToString("0.0") + "): " + q);
                                bool want = on && degrees[k] < 0;
                                Check("beautyfaces_" + tag + "_" + k, (q.Eyes || q.Mouth) == want, "degree " + degrees[k] + ": " + q);
                            }
                            yield return Ticks(1, "beautyfaces", pawn);   // drawn with the option as set
                            yield return Shot("face" + k + view + "_" + tag);
                        }
                    }
                    FaceLayers.TestQuirks.Remove(pawn.thingIDNumber);
                    pawn.Destroy();   // the next stands in the same place
                }
            }
            finally
            {
                SettingsMod.Settings.beautyFaces = was;
                FaceLayers.DevEyes = new Vector3(0f, 0f, 1f);
                oneView = false;
            }
            Check("beautyfaces: no drawing errors", WalkFigures.DrawFailures == failuresBefore,
                (WalkFigures.DrawFailures - failuresBefore) + " errors, last " + (WalkFigures.LastDrawFailure ?? "none"));
            Note("Look: on, the ugly faces' eyes, brows or mouth a little off (each its own way), the plain and beautiful ones as off; off, all as usual.");
        }
        // One pawn of the beauty test, k-th, standing alone at the patch's middle: a grown human in a shirt and trousers with
        // short hair and no beard, the Beauty trait at degree (none at 0) and no beauty genes, forced the test quirk if given.
        private static Pawn BeautyPawn(int k, int degree, int forcedQuirk, bool sameLook, TraitDef beauty)
        {
            int look = sameLook ? 0 : k;
            Pawn p;
            Rand.PushState(20261210 + look);
            try
            {
                p = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            p.equipment?.DestroyAllEquipment();
            p.apparel?.DestroyAll();
            p.ageTracker.AgeBiologicalTicks = (24L + look) * GenDate.TicksPerYear;
            p.gender = look % 2 == 0 ? Gender.Female : Gender.Male;
            p.story.bodyType = p.gender == Gender.Female ? BodyTypeDefOf.Female : BodyTypeDefOf.Male;
            p.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(p.gender == Gender.Female ? "Bob" : "Mop") ?? p.story.hairDef;
            if (p.style != null)
            {
                p.style.beardDef = BeardDefOf.NoBeard;
            }
            Trait old = p.story.traits.GetTrait(beauty);
            if (old != null)
            {
                p.story.traits.RemoveTrait(old);
            }
            if (degree != 0)
            {
                p.story.traits.GainTrait(new Trait(beauty, degree, true));
            }
            if (p.genes != null)
            {
                foreach (Gene g in new List<Gene>(p.genes.GenesListForReading))
                {
                    if (g.def.defName.StartsWith("Beauty_"))
                    {
                        p.genes.RemoveGene(g);
                    }
                }
            }
            foreach (string name in new[] { "Apparel_BasicShirt", "Apparel_Pants" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def != null)
                {
                    p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                }
            }
            if (forcedQuirk >= 0)
            {
                FaceLayers.TestQuirks[p.thingIDNumber] = forcedQuirk;
            }
            p.Rotation = Rot4.South;
            p.Drawer.renderer.SetAllGraphicsDirty();
            Hold(p);
            return p;
        }
    }
}
#endif
