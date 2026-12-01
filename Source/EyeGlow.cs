using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Eyes that glow while a hediff is on (FaceLayers.DrawEyeGlow): Maru Race's "Commence Hunt" (Hediff_MR_Readytohunt),
    // whose 2D art adds two pale cyan glints over the eyes (marulike/Heads/eyeblight, a head add-on the chibi can't lay
    // on its face as drawn); here the irises glow that colour instead.
    public static partial class WalkFigures
    {
        private sealed class EyeGlow
        {
            public string race, hediff;
            public Color colour;   // added on as light (alpha: how strongly)
        }

        private static readonly EyeGlow[] EyeGlows =
        {
            new EyeGlow { race = "Maru", hediff = "Hediff_MR_Readytohunt", colour = new Color(0.55f, 0.9f, 1f, 0.85f) },
        };

#if AUTOTEST
        internal static readonly HashSet<int> TestEyeGlow = new HashSet<int>();
#endif

        // The colour the pawn's eyes glow now, or null.
        internal static Color? EyeGlowOf(Pawn pawn)
        {
            if (pawn == null || pawn.health == null)
            {
                return null;
            }
            foreach (EyeGlow e in EyeGlows)
            {
                if (pawn.def.defName != e.race)
                {
                    continue;
                }
#if AUTOTEST
                if (TestEyeGlow.Contains(pawn.thingIDNumber))
                {
                    return e.colour;
                }
#endif
                foreach (Hediff h in pawn.health.hediffSet.hediffs)
                {
                    if (h.def.defName == e.hediff)
                    {
                        return e.colour;
                    }
                }
            }
            return null;
        }
    }
}
