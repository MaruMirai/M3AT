using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // A race whose pawns hold their own tail at times (Maru Race: a Maru low on recreation, MR_Joyless, or getting cold,
    // MR_tailbiting, bites its tail; its 2D art swaps the tail for one curled up to the mouth, MRTailbitU/D, which the
    // chibi leaves out as its own tail: AddonParts' isTail). Here the pawn hugs its chibi cat tail instead: the arms in
    // carry_tail (crossed over it in front of the chest; walk.py's CARRY['tail']), and the tail swung round the side and up to the
    // mouth (SkinnedFigure.HugTurns), eased in and out with the arms (the carry's ease, Ease.tailHug).
    public static partial class WalkFigures
    {
        // Each race's hediffs that make a pawn hold its tail.
        private static readonly Dictionary<string, string[]> TailHugHediffs = new Dictionary<string, string[]>
        {
            { "Maru", new[] { "MR_tailbiting", "MR_Joyless" } },
        };

#if AUTOTEST
        internal static readonly HashSet<int> TestTailHug = new HashSet<int>();   // pawns made to hold their tail

        // The tail's hug amount, the arms' carry ease and its clip, for the maruhug autotest.
        internal static string TailHugStateForTest(Pawn pawn)
        {
            Ease e;
            if (!eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                return "no ease";
            }
            return "tail hug " + TailHugOf(pawn).ToString("F2") + ", carry " + e.carry.ToString("F2") + " (" + (e.carryClip ?? "none") + (e.tailHug ? ", the tail's" : "") + ")";
        }

        internal static float TailHugForTest(Pawn pawn)
        {
            return TailHugOf(pawn);
        }
#endif

        // Whether the pawn holds its tail now: one of its race's hediffs, a cat tail drawn, grown (the art has the curl
        // only for teenagers and adults), awake and on its feet or seated, not drafted or out of its mind.
        internal static bool TailHugging(Pawn pawn)
        {
            string[] hediffs;
            if (pawn == null || pawn.health == null || !TailHugHediffs.TryGetValue(pawn.def.defName, out hediffs))
            {
                return false;
            }
            if (!pawn.DevelopmentalStage.Adult() || pawn.Downed || pawn.Dead || !pawn.Awake() || pawn.Drafted || pawn.InMentalState
                || pawn.GetPosture() != PawnPosture.Standing || !HasCatTail(pawn))
            {
                return false;
            }
#if AUTOTEST
            if (TestTailHug.Contains(pawn.thingIDNumber))
            {
                return true;
            }
#endif
            foreach (Hediff h in pawn.health.hediffSet.hediffs)
            {
                if (System.Array.IndexOf(hediffs, h.def.defName) >= 0)
                {
                    return true;
                }
            }
            return false;
        }

        // How far the pawn's tail is swung to its mouth, 0 .. 1: its carry ease while that carry is a tail hug.
        private static float TailHugOf(Pawn pawn)
        {
            Ease e;
            return eases.TryGetValue(pawn.thingIDNumber, out e) && e.tailHug ? e.carry : 0f;
        }
    }

    public sealed partial class SkinnedFigure
    {
        // Where the hugged tail goes, model units at the standard size (+Z the front, x the side it wraps round, by the
        // pawn's TailState.outSide), each reached by the joint that share of the way along the chain: out beside the hip
        // at the body's middle depth (HugSide*), so it passes round the side rather than through the trunk; close in
        // front of the belly under the crossed arms (HugFront*); its tip at the mouth (HugMouth*, from the head's middle,
        // moved with the head bone). The first two from the tail's root.
        private const float HugSideShare = 0.3f, HugSideOut = 0.17f, HugSideDown = -0.07f, HugSideFront = 0.06f;
        private const float HugFrontShare = 0.62f, HugFrontOut = 0.07f, HugFrontDown = -0.02f, HugFrontFront = 0.17f;
        private const float HugMouthSide = 0.03f, HugMouthDown = -0.1f, HugMouthFront = 0.15f;
        private const int HugIterations = 8;
        private const float HugStepMost = 25f;   // degrees one joint turns in one step of the solve

        // The tail's turns reached to the hug (CCD, cyclic coordinate descent): each stretch of the chain brings its end
        // joint toward its mark (beside the hip, in front of the belly, the tip at the mouth), each joint turned in turn
        // from the stretch's last back. Starts from the springs' turns, which it is blended with after (PoseTail).
        private void HugTurns(Posed p, Tail t, TailFit f, Matrix4x4 hips, Quaternion[] turns, float side)
        {
            int n = turns.Length;
            int a = Mathf.Clamp(Mathf.RoundToInt(n * HugSideShare), 1, n - 2);
            int b = Mathf.Clamp(Mathf.RoundToInt(n * HugFrontShare), a + 1, n - 1);
            Vector3 root = f.joints[0];
            Vector3 by = hips.MultiplyPoint3x4(root + new Vector3(side * HugSideOut, HugSideDown, HugSideFront));
            Vector3 front = hips.MultiplyPoint3x4(root + new Vector3(side * HugFrontOut, HugFrontDown, HugFrontFront));
            Vector3 mouth = p.bones[headBone].MultiplyPoint3x4(p.shape.faceCentre + new Vector3(side * HugMouthSide, HugMouthDown, HugMouthFront));
            for (int it = 0; it < HugIterations; it++)
            {
                Reach(f, hips, turns, 0, a, by);
                Reach(f, hips, turns, a, b, front);
                Reach(f, hips, turns, b, n, mouth);
            }
        }

        // Turns joints from .. to-1 (last first) so that joint to (the tip if to is the last) comes toward target.
        private static void Reach(TailFit f, Matrix4x4 hips, Quaternion[] turns, int from, int to, Vector3 target)
        {
            for (int j = to - 1; j >= from; j--)
            {
                Matrix4x4 before = hips;
                for (int k = 0; k < j; k++)
                {
                    before = before * TurnAbout(f.joints[k], turns[k]);
                }
                Vector3 pivot = before.MultiplyPoint3x4(f.joints[j]);
                Matrix4x4 after = before;
                for (int k = j; k < to; k++)
                {
                    after = after * TurnAbout(f.joints[k], turns[k]);
                }
                Vector3 end = after.MultiplyPoint3x4(f.joints[to]);
                Vector3 a = end - pivot, b = target - pivot;
                if (a.sqrMagnitude < 1e-10f || b.sqrMagnitude < 1e-10f)
                {
                    continue;
                }
                Quaternion r = Quaternion.FromToRotation(a, b);
                float angle;
                Vector3 axis;
                r.ToAngleAxis(out angle, out axis);
                if (angle > 180f)
                {
                    angle -= 360f;
                }
                r = Quaternion.AngleAxis(Mathf.Clamp(angle, -HugStepMost, HugStepMost), axis);
                // Into the joint's own frame (the chain before it), as TurnAbout turns in it.
                Quaternion frame = Quaternion.LookRotation(before.GetColumn(2), before.GetColumn(1));
                turns[j] = Quaternion.Inverse(frame) * r * frame * turns[j];
            }
        }
    }
}
