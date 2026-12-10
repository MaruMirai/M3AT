using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Faces that go with a pawn's looks (Settings.beautyFaces; 2026-12-10, after a player asked about the Beauty and Ugly
    // mod, whose ugly head sprites the chibi never shows): an ugly pawn's eyes, brows or mouth are set a little off, a
    // different way on each pawn, further the uglier it is. A beautiful one is left as it is (Maru: the default is already
    // the best size; bigger eyes for beauty were tried and dropped, 2026-12-10). All through the
    // face's existing moves (FaceGaze's WithEyeFit and SpreadOf, FaceTuning's TuneOf), so no shader change: the eyes move
    // as a pair (one eye unlike the other would need the shaders' spread made per half).
    // Distances are in face texture widths (+ right and up seen from the front), sizes are times.
    public static partial class FaceLayers
    {
        internal struct Quirk
        {
            public float eyeUp, eyeAcross, eyeOut, eyeSize;   // the eyes (eye, lid, brow and lid option layers) moved and sized together
            public float browUp;                               // the brows alone moved on top
            public float mouthAcross, mouthUp, mouthSize;      // the mouth on top of its own tuning

            public bool Eyes
            {
                get { return eyeUp != 0f || eyeAcross != 0f || eyeOut != 0f || eyeSize != 1f || browUp != 0f; }
            }

            public bool Mouth
            {
                get { return mouthAcross != 0f || mouthUp != 0f || mouthSize != 1f; }
            }

            public override string ToString()
            {
                return "eyes up " + eyeUp.ToString("0.000") + ", across " + eyeAcross.ToString("0.000") + ", out " + eyeOut.ToString("0.000")
                    + ", size " + eyeSize.ToString("0.00") + "; brows up " + browUp.ToString("0.000") + "; mouth across " + mouthAcross.ToString("0.000")
                    + ", up " + mouthUp.ToString("0.000") + ", size " + mouthSize.ToString("0.00");
            }
        }

        private static readonly Quirk NoQuirk = new Quirk { eyeSize = 1f, mouthSize = 1f };
        private static Quirk drawQuirk = NoQuirk;   // the pawn being drawn's (Draw)

        // At ugliness 1 (the Ugly trait, or as much from genes): each kind of quirk's full amount. Staggeringly ugly is
        // twice these. Doubled after the first close-ups (2026-12-10), where the first amounts hardly showed; the dev
        // window's ranges for comparison: eyes up 0.05, out 0.03, size 0.6 to 1.4.
        private const float QuirkEyeUp = 0.012f;   // halved again: staggeringly ugly put the eyes under the fringe or on the cheeks
        private const float QuirkEyeAcross = 0.006f;   // Maru, 2026-12-10: both eyes to one side too strong at 0.02, then 0.01
        private const float QuirkEyeWide = 0.011f, QuirkEyeClose = 0.014f;   // Maru: wide less (from 0.018), close a little more
        private const float QuirkEyeSize = 0.22f;
        private const float QuirkBrowUp = 0.025f;
        private const float QuirkMouthAcross = 0.009f;   // Maru: from 0.03, then 0.015
        private const float QuirkMouthUp = 0.01f;   // the sideways mouth's up or down, either way at most half this
        private const float QuirkMouthSize = 0.2f;   // staggeringly ugly 1.4: at 1.8 the mouth art broke up (the nose mark blown into a band)
        private const float MostUgliness = 3f;      // the trait and genes together go no further
        private const float SecondShare = 0.7f;     // how much of the full amount the second quirk has (Maru: any random two, the second at 70%)
        private const float SecondChance = 1f;      // and how often there is one
        private const int QuirkKinds = 7;
        private const int BeautyStale = 2500;       // ticks the pawn's beauty is read again after (a day's tenth)

        // The pawn's beauty (PawnBeauty: the Beauty trait's degree plus Biotech's beauty genes and any mod's offsets).
        private static float BeautyOf(Pawn pawn)
        {
            if (pawn.story == null || !pawn.RaceProps.Humanlike)
            {
                return 0f;
            }
            return pawn.GetStatValue(StatDefOf.PawnBeauty, true, BeautyStale);
        }

        // The quirk for this pawn, the same every time for the same beauty (seeded by its id).
        internal static Quirk QuirkOf(Pawn pawn)
        {
            Settings s = SettingsMod.Settings;
            if (s == null || !s.beautyFaces || pawn == null)
            {
                return NoQuirk;
            }
            float beauty = BeautyOf(pawn);
            Quirk q = NoQuirk;
            float ugly = Mathf.Min(MostUgliness, -beauty);
            if (ugly < 0.5f)
            {
                return q;
            }
#if AUTOTEST
            int forced;
            if (TestQuirks.TryGetValue(pawn.thingIDNumber, out forced))
            {
                AddQuirk(ref q, forced / 2, ugly, 0, forced % 2 == 0 ? 1f : -1f);   // kind * 2, + 1 for the other way
                return q;
            }
#endif
            int seed = pawn.thingIDNumber * 7919 + 20261210;
            int first = Mathf.FloorToInt(Rand.ValueSeeded(seed) * QuirkKinds) % QuirkKinds;
            AddQuirk(ref q, first, ugly, seed + 1);
            if (Rand.ValueSeeded(seed + 2) < SecondChance)
            {
                int second = (first + 1 + Mathf.FloorToInt(Rand.ValueSeeded(seed + 3) * (QuirkKinds - 1))) % QuirkKinds;   // never the first again
                AddQuirk(ref q, second, ugly * SecondShare, seed + 4);
            }
            return q;
        }

#if AUTOTEST
        internal static readonly System.Collections.Generic.Dictionary<int, int> TestQuirks = new System.Collections.Generic.Dictionary<int, int>();   // thing id: kind * 2 (+ 1 the other way), the only quirk, at full amount
#endif

        // sign: 0 picked by the seed, else the way (+1: up, right, wide, big). A picked one is 0.8 to 1.1 of the amount.
        private static void AddQuirk(ref Quirk q, int kind, float amount, int seed, float sign = 0f)
        {
            float k = amount;
            if (sign == 0f)
            {
                sign = Rand.ValueSeeded(seed) < 0.5f ? -1f : 1f;
                k = amount * Mathf.Lerp(0.8f, 1.1f, Rand.ValueSeeded(seed + 11));   // not every pawn the same
            }
            switch (kind)
            {
                case 0:
                    q.eyeUp += QuirkEyeUp * k;   // up only (Maru, 2026-12-10: dropped eyes set low)
                    break;
                case 1:
                    q.eyeAcross += sign * QuirkEyeAcross * k;
                    break;
                case 2:
                    q.eyeOut += sign > 0f ? QuirkEyeWide * k : -QuirkEyeClose * k;
                    break;
                case 3:
                    q.eyeSize /= 1f + QuirkEyeSize * k;   // smaller only (Maru: dropped big eyes)
                    break;
                case 4:
                    q.browUp -= QuirkBrowUp * k;   // down only (Maru, 2026-12-10: raised brows are hidden behind the fringe)
                    break;
                case 5:
                    q.mouthAcross += sign * QuirkMouthAcross * k;
                    q.mouthUp += (Rand.ValueSeeded(seed + 5) - 0.5f) * QuirkMouthUp * k;   // a little lopsided up or down too
                    break;
                default:
                    q.mouthSize *= 1f + QuirkMouthSize * k;   // bigger only, in place (Maru: dropped the small mouth; the move
                    break;                                    // up it had put a staggeringly ugly one under the nose)
            }
        }

        // The pawn being drawn's quirk (Draw, before its layers).
        private static void TakeQuirk(Pawn pawn)
        {
            drawQuirk = QuirkOf(pawn);
        }

        // The eyes' move for one of the pawn being drawn's layers (WithEyeFit): the eye layers' and, for the brows, theirs on top.
        private static Vector2 QuirkMoveOf(string kind)
        {
            if (!drawQuirk.Eyes || !SpreadsWithEyes(kind))
            {
                return Vector2.zero;
            }
            return new Vector2(drawQuirk.eyeAcross, drawQuirk.eyeUp + (kind == "BrowControllerComp" ? drawQuirk.browUp : 0f));
        }

        // The eyes' size for one of its layers: the brows keep theirs, so small or big eyes stand out under them.
        private static float QuirkSizeOf(string kind)
        {
            return SpreadsWithEyes(kind) && kind != "BrowControllerComp" ? drawQuirk.eyeSize : 1f;
        }
    }
}
