using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // How far a young pawn's head is shrunk. A player found children at a high head shrink looked like grown pawns made
    // smaller (2026-12-03): the shrink eased in with the Babylimbs key, so it was all there by 10, and from 10 to grown a
    // child was drawn in a grown pawn's proportions. Now a young pawn's head is shrunk only as far as it takes to be as
    // many heads tall, against a grown pawn at the options' shrink, as a real child of its age is against a grown person
    // (RealHeadsTall): a 10 year old about 0.81 of a grown pawn's heads, a 14 year old 0.91. Never past the options'
    // shrink and never bigger than the full chibi head, so at no shrink every age keeps the full head as before, and at
    // a small shrink young children keep it until their proportions catch the grown pawn's up. The same on a body style
    // (2026-12-13), against its own grown head and measured on it.
    public sealed partial class SkinnedFigure
    {
        private const float ChinShare = 0.5f;   // a body vertex with this share of its weight on the head bone counts as the head's, for its chin

        // A body's height (feet to crown) and its head's (chin to crown) at rest, in model units, at none and all of the
        // Babylimbs and Shrinkhead keys ([limbs, shrink]), the chibi's under "" and each body style's (whole) under its name;
        // the keys move the body almost evenly, so a mix of them is near enough these taken bilinearly (within 0.003
        // heads; past all of Shrinkhead, as a style's head may be, a straight line on). Null for a body lacking either key.
        private readonly Dictionary<string, float[][,]> corners = new Dictionary<string, float[][,]>();
        private readonly object headsLock = new object();

        private float[][,] CornersOf(string style)
        {
            style = HasStyle(style) ? style : "";
            lock (headsLock)
            {
                float[][,] c;
                if (!corners.TryGetValue(style, out c))
                {
                    c = MeasureHeads(style);
                    corners[style] = c;
                    if (c != null)
                    {
                        Log.Message(Tag + (style.Length > 0 ? "the body style " + style : "the body") + " stands " + Tall(c, 0f, 0f).ToString("0.00") + " heads tall, "
                            + Tall(c, 0f, 1f).ToString("0.00") + " with the whole Shrinkhead key, " + Tall(c, 1f, 0f).ToString("0.00") + " with the whole Babylimbs key.");
                    }
                }
                return c;
            }
        }

        private static float Bilinear(float[,] at, float limbs, float shrink)
        {
            return Mathf.Lerp(Mathf.LerpUnclamped(at[0, 0], at[0, 1], shrink), Mathf.LerpUnclamped(at[1, 0], at[1, 1], shrink), limbs);
        }

        private static float Tall(float[][,] c, float limbs, float shrink)
        {
            float head = Bilinear(c[1], limbs, shrink);
            return head > 0f ? Bilinear(c[0], limbs, shrink) / head : 0f;
        }

        // How many heads tall the body (style null: the chibi's) stands at rest with this much of the Babylimbs and
        // Shrinkhead keys; 0 if the body lacks either key.
        public float HeadsTall(float limbs, float shrink, string style = null)
        {
            float[][,] c = CornersOf(style);
            return c != null ? Tall(c, limbs, shrink) : 0f;
        }

        // Its height, feet to crown, model units; 0 likewise.
        internal float HeightAt(string style, float limbs, float shrink)
        {
            float[][,] c = CornersOf(style);
            return c != null ? Bilinear(c[0], limbs, shrink) : 0f;
        }

        // The Shrinkhead amount (0 .. most) that makes a body with this much of the Babylimbs key stand as near this many
        // heads tall as it can; -1 if the body lacks the keys. More shrink is always more heads, so it halves its way there.
        public float ShrinkForHeadsTall(float limbs, float heads, float most, string style = null)
        {
            if (HeadsTall(0f, 0f, style) <= 0f)
            {
                return -1f;
            }
            float low = 0f, high = most;
            if (HeadsTall(limbs, low, style) >= heads)
            {
                return low;
            }
            if (HeadsTall(limbs, high, style) <= heads)
            {
                return high;
            }
            for (int i = 0; i < 24; i++)
            {
                float mid = (low + high) * 0.5f;
                if (HeadsTall(limbs, mid, style) < heads)
                {
                    low = mid;
                }
                else
                {
                    high = mid;
                }
            }
            return (low + high) * 0.5f;
        }

        private float[][,] MeasureHeads(string style)
        {
            Piece body = pieces != null && pieces.Length > 0 ? pieces[0] : null;
            Vector3[] limbsMoves, shrinkMoves, styled = null;
            if (body == null || body.rest == null || !body.keys.TryGetValue(BabyLimbsKey, out limbsMoves) || !body.keys.TryGetValue(ShrinkKey, out shrinkMoves)
                || limbsMoves.Length != body.rest.Length || shrinkMoves.Length != body.rest.Length
                || style.Length > 0 && (!body.keys.TryGetValue(style, out styled) || styled.Length != body.rest.Length))
            {
                return null;
            }
            List<int> head = new List<int>();
            for (int i = 0; i < body.rest.Length; i++)
            {
                if (HeadShare(body, i) >= ChinShare)
                {
                    head.Add(i);
                }
            }
            if (head.Count < 8)
            {
                return null;
            }
            float[,] heights = new float[2, 2], heads = new float[2, 2];
            for (int l = 0; l < 2; l++)
            {
                for (int s = 0; s < 2; s++)
                {
                    float low = float.MaxValue, high = float.MinValue, chin = float.MaxValue;
                    for (int i = 0; i < body.rest.Length; i++)
                    {
                        float y = body.rest[i].y + (styled != null ? styled[i].y : 0f) + limbsMoves[i].y * l + shrinkMoves[i].y * s;
                        low = Mathf.Min(low, y);
                        high = Mathf.Max(high, y);
                    }
                    foreach (int i in head)
                    {
                        chin = Mathf.Min(chin, body.rest[i].y + (styled != null ? styled[i].y : 0f) + limbsMoves[i].y * l + shrinkMoves[i].y * s);
                    }
                    heights[l, s] = high - low;
                    heads[l, s] = high - chin;
                }
            }
            return new[] { heights, heads };
        }
    }

    public static partial class WalkFigures
    {
        // How many heads tall a real person is at an age, as a share of how many a grown one is (7.5), by the age as a
        // share of grown (18): from artists' and anthropometric proportion charts, about 4 heads at birth, 5 at 3,
        // 6 at 9 and 7 at 15.
        private static readonly SimpleCurve RealHeadsTall = new SimpleCurve
        {
            new CurvePoint(0f, 0.533f),      // birth: 4 heads
            new CurvePoint(0.056f, 0.573f),  // 1: 4.3
            new CurvePoint(0.111f, 0.613f),  // 2: 4.6
            new CurvePoint(0.167f, 0.653f),  // 3: 4.9
            new CurvePoint(0.278f, 0.707f),  // 5: 5.3
            new CurvePoint(0.444f, 0.773f),  // 8: 5.8
            new CurvePoint(0.556f, 0.813f),  // 10: 6.1
            new CurvePoint(0.667f, 0.853f),  // 12: 6.4
            new CurvePoint(0.778f, 0.907f),  // 14: 6.8
            new CurvePoint(0.889f, 0.96f),   // 16: 7.2
            new CurvePoint(1f, 1f),          // 18: 7.5
        };
        private const float GrownSteps = 36f;   // how many head shrinks a pawn grows through (half a year each for a human); the shrink is rounded to hundredths anyway

        // The head shrink for a pawn with limbs of the Babylimbs key, grown this share of the way to its race's grown age
        // (1 grown, or a race drawn by IsoRim's life stage sizes), on a body (style null: the chibi's), against the grown
        // head the options give that body. Worked out once per step, body and options' shrink.
        private static float HeadShrinkOf(float limbs, float grownShare, string style = null)
        {
            float most = HeadShrinkFor(style);
            if (most <= 0f || grownShare >= 1f || skin == null)
            {
                return most;
            }
#if AUTOTEST
            if (LegacyYoungHeads)
            {
                return most * Mathf.Lerp(1f, BabyHeadShrink, limbs);
            }
#endif
            int step = Mathf.RoundToInt(Mathf.Clamp01(grownShare) * GrownSteps);
            int key = step * 1000 + Mathf.RoundToInt(limbs * 100f);
            string body = (style ?? "") + "|" + most.ToString(System.Globalization.CultureInfo.InvariantCulture);
            float shrink;
            Dictionary<int, float> youngShrinks;
            lock (youngShrinksBy)
            {
                if (!youngShrinksBy.TryGetValue(body, out youngShrinks))
                {
                    youngShrinksBy[body] = youngShrinks = new Dictionary<int, float>();
                }
                if (youngShrinks.TryGetValue(key, out shrink))
                {
                    return shrink;
                }
            }
            float grownHeads = skin.HeadsTall(0f, most, style);
            shrink = grownHeads > 0f ? skin.ShrinkForHeadsTall(limbs, grownHeads * RealHeadsTall.Evaluate(step / GrownSteps), most, style) : -1f;
            if (shrink < 0f)
            {
                shrink = most * Mathf.Lerp(1f, BabyHeadShrink, limbs);   // a body without the keys to measure: the old ease by the limbs
            }
            lock (youngShrinksBy)
            {
                youngShrinks[key] = shrink;
            }
            return shrink;
        }
#if AUTOTEST
        internal static bool LegacyYoungHeads;   // the childheads test: the old ease of the head by the limbs alone, and the old straight-line limbs and baby fat, to compare

        // For the autotest: the pawn's head shrink and how many heads tall its shape stands at rest.
        internal static string YoungHeadsForTest(Pawn pawn)
        {
            float limbs = BabyLimbsOf(pawn);
            string style = BodyStyleOf(pawn);
            float shrink = StyledHeadShrinkOf(pawn, limbs, style);
            return (style ?? "chibi") + ", shrink " + shrink.ToString("0.00") + ", " + (skin != null ? skin.HeadsTall(limbs, shrink, style).ToString("0.00") : "?") + " heads tall";
        }
#endif
        private static readonly Dictionary<string, Dictionary<int, float>> youngShrinksBy = new Dictionary<string, Dictionary<int, float>>();   // by body and its grown shrink

        // The pawn's head shrink (HeadShrinkOf) by its age.
        private static float HeadShrinkOf(Pawn pawn, float limbs)
        {
            return HeadShrinkOf(limbs, GrownShareOf(pawn));
        }

        // How far the pawn is grown, 0 at birth to 1 at its race's grown age (GrowingAge, so a race's eternal child stays a
        // child); 1 for a race with no life stages of its own.
        private static float GrownShareOf(Pawn pawn)
        {
            if (pawn.ageTracker == null)
            {
                return 1f;
            }
            float grown = GrownAge(pawn);
            return grown > 0f ? Mathf.Clamp01(GrowingAge(pawn) / grown) : 1f;
        }
    }
}
