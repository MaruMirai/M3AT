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
    // a small shrink young children keep it until their proportions catch the grown pawn's up.
    public sealed partial class SkinnedFigure
    {
        private const float ChinShare = 0.5f;   // a body vertex with this share of its weight on the head bone counts as the head's, for its chin

        // The body's height (feet to crown) and the head's (chin to crown) at rest, in model units, at none and all of the
        // Babylimbs and Shrinkhead keys ([limbs, shrink]); the keys move the body almost evenly, so a mix of them is near
        // enough these taken bilinearly (within 0.003 heads). Null until measured, and with either key missing.
        private float[,] heightsAt, headsAt;
        private bool headsMeasured;
        private readonly object headsLock = new object();

        // How many heads tall the body stands at rest with this much of the Babylimbs and Shrinkhead keys; 0 if the body
        // lacks either key.
        public float HeadsTall(float limbs, float shrink)
        {
            if (!headsMeasured)
            {
                lock (headsLock)
                {
                    if (!headsMeasured)
                    {
                        headsMeasured = true;   // before measuring, as MeasureHeads logs what it found through HeadsTall
                        MeasureHeads();
                    }
                }
            }
            if (heightsAt == null)
            {
                return 0f;
            }
            float height = Mathf.Lerp(Mathf.Lerp(heightsAt[0, 0], heightsAt[0, 1], shrink), Mathf.Lerp(heightsAt[1, 0], heightsAt[1, 1], shrink), limbs);
            float head = Mathf.Lerp(Mathf.Lerp(headsAt[0, 0], headsAt[0, 1], shrink), Mathf.Lerp(headsAt[1, 0], headsAt[1, 1], shrink), limbs);
            return head > 0f ? height / head : 0f;
        }

        // The Shrinkhead amount (0 .. most) that makes a body with this much of the Babylimbs key stand as near this many
        // heads tall as it can; -1 if the body lacks the keys. More shrink is always more heads, so it halves its way there.
        public float ShrinkForHeadsTall(float limbs, float heads, float most)
        {
            if (HeadsTall(0f, 0f) <= 0f)
            {
                return -1f;
            }
            float low = 0f, high = most;
            if (HeadsTall(limbs, low) >= heads)
            {
                return low;
            }
            if (HeadsTall(limbs, high) <= heads)
            {
                return high;
            }
            for (int i = 0; i < 24; i++)
            {
                float mid = (low + high) * 0.5f;
                if (HeadsTall(limbs, mid) < heads)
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

        private void MeasureHeads()
        {
            Piece body = pieces != null && pieces.Length > 0 ? pieces[0] : null;
            Vector3[] limbsMoves, shrinkMoves;
            if (body == null || body.rest == null || !body.keys.TryGetValue(BabyLimbsKey, out limbsMoves) || !body.keys.TryGetValue(ShrinkKey, out shrinkMoves)
                || limbsMoves.Length != body.rest.Length || shrinkMoves.Length != body.rest.Length)
            {
                return;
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
                return;
            }
            float[,] heights = new float[2, 2], heads = new float[2, 2];
            for (int l = 0; l < 2; l++)
            {
                for (int s = 0; s < 2; s++)
                {
                    float low = float.MaxValue, high = float.MinValue, chin = float.MaxValue;
                    for (int i = 0; i < body.rest.Length; i++)
                    {
                        float y = body.rest[i].y + limbsMoves[i].y * l + shrinkMoves[i].y * s;
                        low = Mathf.Min(low, y);
                        high = Mathf.Max(high, y);
                    }
                    foreach (int i in head)
                    {
                        chin = Mathf.Min(chin, body.rest[i].y + limbsMoves[i].y * l + shrinkMoves[i].y * s);
                    }
                    heights[l, s] = high - low;
                    heads[l, s] = high - chin;
                }
            }
            heightsAt = heights;
            headsAt = heads;
            Log.Message(Tag + "the body stands " + HeadsTall(0f, 0f).ToString("0.00") + " heads tall, " + HeadsTall(0f, 1f).ToString("0.00")
                + " with the whole Shrinkhead key, " + HeadsTall(1f, 0f).ToString("0.00") + " with the whole Babylimbs key.");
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
        // (1 grown, or a race drawn by IsoRim's life stage sizes). Worked out once per step and options' shrink.
        private static float HeadShrinkOf(float limbs, float grownShare)
        {
            float most = HeadShrink;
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
            float shrink;
            lock (youngShrinks)
            {
                if (youngShrinksFor != most)
                {
                    youngShrinks.Clear();
                    youngShrinksFor = most;
                }
                if (youngShrinks.TryGetValue(key, out shrink))
                {
                    return shrink;
                }
            }
            float grownHeads = skin.HeadsTall(0f, most);
            shrink = grownHeads > 0f ? skin.ShrinkForHeadsTall(limbs, grownHeads * RealHeadsTall.Evaluate(step / GrownSteps), most) : -1f;
            if (shrink < 0f)
            {
                shrink = most * Mathf.Lerp(1f, BabyHeadShrink, limbs);   // a body without the keys to measure: the old ease by the limbs
            }
            lock (youngShrinks)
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
            float shrink = HeadShrinkOf(pawn, limbs);
            return "shrink " + shrink.ToString("0.00") + ", " + (skin != null ? skin.HeadsTall(limbs, shrink).ToString("0.00") : "?") + " heads tall";
        }
#endif
        private static readonly Dictionary<int, float> youngShrinks = new Dictionary<int, float>();
        private static float youngShrinksFor = -1f;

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
