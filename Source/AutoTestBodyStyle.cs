#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // Body styles (BodyStyles.cs): wants an export with a style line (M3AT_MODELS, e.g. Models/unused/chibi_v2_curvy).
        // The style M3AT_STYLE names (else the export's first) against the chibi's own body: five pawns in a row (a woman, a
        // man, a Fat woman, a Hulk man and a child, who keeps the chibi's body) dressed, then bare, from the front and side;
        // then one walking east and back, and one sitting down to eat at a table. Checks the style goes to the grown pawns
        // only, that each stands about as tall as in the chibi's body (the kept height), and notes the sizes and stride.
        private static IEnumerator BodyStyleTest()
        {
            string was = SettingsMod.Settings.bodyStyle;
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
                Check("bodystyle", false, skin == null ? "the models didn't load" : "this export has no body style (run with M3AT_MODELS)");
                yield break;
            }
            string style = WalkFigures.RenamedStyle(LaunchEnv.Get("M3AT_STYLE"));
            if (string.IsNullOrEmpty(style) || !skin.HasStyle(style))
            {
                style = skin.BodyStyles[0];
            }
            Note("styles in this export: " + string.Join(", ", skin.BodyStyles) + "; testing " + style + " (head " + skin.StyleShrink(style).ToString("0.000")
                + " of ShrinkHead, hips x" + skin.StyleLegScale(style).ToString("0.000") + ")");
            try
            {
                ClearPatch();
                List<Pawn> row = new List<Pawn>();
                string[] what = { "woman", "man", "fat", "hulk", "child" };
                for (int k = 0; k < what.Length; k++)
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
                    if (k < 4 && p.story != null)
                    {
                        p.ageTracker.AgeBiologicalTicks = (25L + 4 * k) * GenDate.TicksPerYear;   // grown (a teenager keeps the chibi's body)
                        p.gender = k == 0 || k == 2 ? Gender.Female : Gender.Male;
                        p.story.bodyType = k == 0 ? BodyTypeDefOf.Female : k == 1 ? BodyTypeDefOf.Male : k == 2 ? BodyTypeDefOf.Fat : BodyTypeDefOf.Hulk;
                    }
                    // M3AT_STYLE_WEAR: apparel defNames put on the grown ones over what they came with (to look at garments made
                    // for one body, made_on and only_on: MadeOn.cs).
                    string wear = LaunchEnv.Get("M3AT_STYLE_WEAR");
                    if (k < 4 && !string.IsNullOrEmpty(wear) && p.apparel != null)
                    {
                        foreach (string name in wear.Split(new[] { ' ', ',' }, System.StringSplitOptions.RemoveEmptyEntries))
                        {
                            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                            if (def == null || !def.IsApparel)
                            {
                                Note("M3AT_STYLE_WEAR: no apparel " + name);
                                continue;
                            }
                            Apparel a = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                            p.apparel.Wear(a, false);
                        }
                    }
                    p.Rotation = Rot4.South;
                    p.Drawer.renderer.SetAllGraphicsDirty();
                    Hold(p);
                    row.Add(p);
                }
                lookAt = (row[0].DrawPos + row[4].DrawPos) / 2f;
                lookDistance = 11f;
                lookHeight = 0.7f;
                lookPitch = 8f;
                oneView = true;
                foreach (bool bare in new[] { false, true })
                {
                    if (bare)
                    {
                        foreach (Pawn p in row)
                        {
                            p.apparel?.DestroyAll();
                            p.Drawer.renderer.SetAllGraphicsDirty();
                        }
                    }
                    Dictionary<Pawn, float> chibiSize = new Dictionary<Pawn, float>();
                    foreach (string s in new[] { "", style })
                    {
                        SettingsMod.Settings.bodyStyle = s;
                        yield return WaitReal(s == "" && !bare ? 5f : 2f);   // hair built for each head
                        yield return Ticks(5, "bodystyle", row[0]);
                        string tag = (bare ? "bare_" : "dressed_") + (s == "" ? "chibi" : s);
                        foreach (Pawn p in row)
                        {
                            float size = WalkFigures.SizeForApi(p);
                            string got = WalkFigures.BodyStyleOf(p);
                            if (s == "")
                            {
                                chibiSize[p] = size;
                            }
                            else
                            {
                                bool grown = p.DevelopmentalStage.Adult();
                                Check("bodystyle " + tag + " " + p.LabelShort, grown ? got == style : got == null,
                                    (got ?? "no style") + (grown ? " (grown)" : " (child)") + ", size " + size.ToString("0.000") + " against " + chibiSize[p].ToString("0.000")
                                    + " in the chibi's body (x" + (size / chibiSize[p]).ToString("0.000") + ")");
                            }
                        }
                        lookYaw = 0f;
                        yield return Shot(tag + "_front");
                        lookYaw = 90f;
                        yield return Shot(tag + "_side");
                        lookYaw = 35f;
                        yield return Shot(tag + "_three_quarter");
                    }
                }
                oneView = false;
                foreach (Pawn p in row)
                {
                    p.Destroy();
                }
                // Walking, each body: the feet should keep to the ground (the stride by the style's hips).
                foreach (string s in new[] { "", style })
                {
                    SettingsMod.Settings.bodyStyle = s;
                    ClearPatch();
                    Pawn walker = NewPawn(middle + new IntVec3(-4, 0, 0), null);
                    walker.gender = Gender.Female;
                    if (walker.story != null)
                    {
                        walker.story.bodyType = BodyTypeDefOf.Female;
                    }
                    walker.Drawer.renderer.SetAllGraphicsDirty();
                    Look(walker, 0f);
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    lookPitch = 10f;
                    yield return WaitReal(2f);
                    Job walk = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(4, 0, 0));
                    walker.jobs.StartJob(walk, JobCondition.InterruptForced);
                    string tag = s == "" ? "chibi" : s;
                    for (int i = 0; i < 12; i++)
                    {
                        yield return Ticks(8, "bodystyle_walk_" + tag, walker);
                        lookAt = walker.DrawPos;
                        if (i % 3 == 2)
                        {
                            yield return Shot("walk_" + tag + "_" + i);
                        }
                    }
                    walker.Destroy();
                }
                // Sitting down to eat at a table, each body: on the chair, not sunk into it or floating over it (the clips' hip
                // moves scaled by the style's hips).
                foreach (string s in new[] { "", style })
                {
                    SettingsMod.Settings.bodyStyle = s;
                    ClearPatch();
                    IntVec3 chairAt = middle + new IntVec3(1, 0, 0);
                    Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                    c.SetFaction(Faction.OfPlayer);
                    Spawn(c, chairAt, Rot4.North);
                    Thing t = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("Table1x2c"), ThingDefOf.WoodLog);
                    t.SetFaction(Faction.OfPlayer);
                    Spawn(t, middle + new IntVec3(1, 0, 1), Rot4.North);
                    Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(-2, 0, -1));
                    Pawn eater = NewPawn(middle + new IntVec3(-1, 0, -2), null);
                    eater.gender = Gender.Female;
                    if (eater.story != null)
                    {
                        eater.story.bodyType = BodyTypeDefOf.Female;
                    }
                    if (eater.needs.food != null)
                    {
                        eater.needs.food.CurLevel = 0.1f;
                    }
                    eater.Drawer.renderer.SetAllGraphicsDirty();
                    Look(eater, 0f);
                    yield return WaitReal(2f);
                    Job job = JobMaker.MakeJob(JobDefOf.Ingest, meal);
                    job.count = 1;
                    job.playerForced = true;
                    eater.jobs.StartJob(job, JobCondition.InterruptForced);
                    string tag = s == "" ? "chibi" : s;
                    bool sat = false;
                    for (int i = 0; i < 120 && !sat; i++)
                    {
                        yield return Ticks(5, "bodystyle_sit_" + tag, eater);
                        sat = eater.Position == chairAt && (eater.pather == null || !eater.pather.Moving) && eater.CurJob != null && eater.CurJob.def == JobDefOf.Ingest;
                    }
                    yield return Ticks(60, "bodystyle_sit_" + tag, eater);
                    Check("bodystyle sat " + tag, sat, sat ? "at the table" : "never got to the chair");
                    Look(eater, 90f);
                    lookDistance = 3f;
                    lookHeight = 0.5f;
                    lookPitch = 5f;
                    yield return Shot("sit_" + tag);
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    lookPitch = LookPitch;
                    eater.Destroy();
                }
            }
            finally
            {
                SettingsMod.Settings.bodyStyle = was;
                oneView = false;
            }
        }
    }
}
#endif
