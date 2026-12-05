using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using IsoRim;
using Verse;

namespace M3AT
{
    // Other mods' IsoRim figure drawers for people (Api.AddFigureDrawer), as a content pack's Humanlikes part. IsoRim asks
    // the drawers in the order they were added and the first that answers true draws the person, so a mod whose drawer
    // was added before ours takes every person it claims from the chibi, whether or not it was made with M3AT in mind:
    // ISORIM Imported Anomaly Models (hsk.importedmodels.anomaly, AnomalyMotion's MutantMotion) claims every standing ghoul
    // and shambler and draws IsoRim's own figure with its forelimbs (Api.DrawFigure inside a drawer is IsoRim's), so a
    // player saw IsoRim's figures for ghouls (Dec 2026). The RJW bridge (local.isorim.rjw.compat) has one for its
    // animations. The Miho pack's is for mechs only, so it isn't one.
    //
    // The player's choice (ContentSources.UsesPack, ContentPart.Humanlikes) is kept by reordering the drawers through the
    // public Remove and Add: a mod whose figures are the pack's has its drawer asked before ours, one set to M3AT's after
    // ours, so it still draws whatever M3AT leaves to IsoRim. Reading the order needs IsoRim's internal list
    // (FigureDrawers.drawers and kinds), read only; if those are renamed, the order is left as IsoRim has it and the part
    // isn't offered.
    internal static class FigureDrawerOrder
    {
        private static FieldInfo drawersField, kindsField;
        private static bool looked, warned;

        private static bool Find()
        {
            if (!looked)
            {
                looked = true;
                Type t = typeof(Api).Assembly.GetType("IsoRim.FigureDrawers");
                if (t != null)
                {
                    drawersField = t.GetField("drawers", BindingFlags.NonPublic | BindingFlags.Static);
                    kindsField = t.GetField("kinds", BindingFlags.NonPublic | BindingFlags.Static);
                }
                if ((drawersField == null || kindsField == null) && !warned)
                {
                    warned = true;
                    Log.Warning(WalkFigures.Tag + "IsoRim's list of figure drawers was not found; other mods' figure drawers keep IsoRim's order.");
                }
            }
            return drawersField != null && kindsField != null;
        }

        // The drawers as IsoRim asks them, with their kinds; empty if they can't be read.
        private static List<KeyValuePair<FigureDrawer, FigureKinds>> Registered()
        {
            List<KeyValuePair<FigureDrawer, FigureKinds>> found = new List<KeyValuePair<FigureDrawer, FigureKinds>>();
            if (!Find())
            {
                return found;
            }
            FigureDrawer[] drawers = drawersField.GetValue(null) as FigureDrawer[];
            FigureKinds[] kinds = kindsField.GetValue(null) as FigureKinds[];
            if (drawers == null || kinds == null || drawers.Length != kinds.Length)
            {
                return found;
            }
            for (int i = 0; i < drawers.Length; i++)
            {
                found.Add(new KeyValuePair<FigureDrawer, FigureKinds>(drawers[i], kinds[i]));
            }
            return found;
        }

        private static bool Ours(FigureDrawer d)
        {
            return d.Method.DeclaringType != null && d.Method.DeclaringType.Assembly == typeof(WalkFigures).Assembly;
        }

        // The mod another mod's people drawer comes from, or null (ours, or a mod not found).
        private static ModContentPack ModOf(FigureDrawer d, FigureKinds kinds)
        {
            if ((kinds & FigureKinds.People) == 0 || Ours(d) || d.Method.DeclaringType == null)
            {
                return null;
            }
            ModContentPack mod = AddOns.ModOf(d.Method.DeclaringType.Assembly);
            return mod != null && !AddOns.Own(mod) ? mod : null;
        }

        // The mods with a drawer of their own for people (AddOns.Find makes each a content pack with a Humanlikes part).
        internal static IEnumerable<ModContentPack> Mods()
        {
            return Registered().Select(r => ModOf(r.Key, r.Value)).Where(m => m != null).Distinct();
        }

        // Puts each other mod's people drawer before ours where the player has its figures (the default), after ours
        // where they chose M3AT's or the mod is off for a benchmark turn. Changes nothing when the order is right already.
        internal static void Apply()
        {
            List<KeyValuePair<FigureDrawer, FigureKinds>> now = Registered();
            int ours = now.FindIndex(r => Ours(r.Key) && (r.Value & FigureKinds.People) != 0);
            if (ours < 0)
            {
                return;
            }
            List<KeyValuePair<FigureDrawer, FigureKinds>> before = new List<KeyValuePair<FigureDrawer, FigureKinds>>();
            List<KeyValuePair<FigureDrawer, FigureKinds>> rest = new List<KeyValuePair<FigureDrawer, FigureKinds>>();
            List<KeyValuePair<FigureDrawer, FigureKinds>> after = new List<KeyValuePair<FigureDrawer, FigureKinds>>();
            foreach (KeyValuePair<FigureDrawer, FigureKinds> r in now)
            {
                ModContentPack mod = ModOf(r.Key, r.Value);
                if (mod == null)
                {
                    rest.Add(r);
                }
                else if (!AddOns.IsOff(mod.PackageId) && ContentSources.UsesPack(mod.PackageId, ContentPart.Humanlikes))
                {
                    before.Add(r);
                }
                else
                {
                    after.Add(r);
                }
            }
            // The order wanted: the pack's drawers first, then the rest as they were with the ones set to M3AT's
            // straight after ours.
            List<KeyValuePair<FigureDrawer, FigureKinds>> want = new List<KeyValuePair<FigureDrawer, FigureKinds>>(before);
            foreach (KeyValuePair<FigureDrawer, FigureKinds> r in rest)
            {
                want.Add(r);
                if (Ours(r.Key) && (r.Value & FigureKinds.People) != 0)
                {
                    want.AddRange(after);
                }
            }
            if (want.Select(r => r.Key).SequenceEqual(now.Select(r => r.Key)))
            {
                return;
            }
            foreach (KeyValuePair<FigureDrawer, FigureKinds> r in now)
            {
                Api.RemoveFigureDrawer(r.Key);
            }
            foreach (KeyValuePair<FigureDrawer, FigureKinds> r in want)
            {
                Api.AddFigureDrawer(r.Key, r.Value);
            }
            Log.Message(WalkFigures.Tag + "figure drawers for people, in the order IsoRim asks them: "
                + string.Join(", ", want.Where(r => (r.Value & FigureKinds.People) != 0).Select(r => Ours(r.Key) ? "M3AT" : NameOf(r.Key))) + ".");
        }

        private static string NameOf(FigureDrawer d)
        {
            ModContentPack mod = d.Method.DeclaringType != null ? AddOns.ModOf(d.Method.DeclaringType.Assembly) : null;
            return mod != null ? mod.Name : d.Method.DeclaringType != null ? d.Method.DeclaringType.FullName : "?";
        }
    }
}
