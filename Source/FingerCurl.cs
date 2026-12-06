using System.Collections.Generic;
using UnityEngine;

namespace M3AT
{
    // A hand's fingers curled round a held model as far as they go before going into it (Maru, 2026-12-06; preview.py's
    // curl_fingers, change the two together): a part narrower than the fingers are long gets them wrapped round it, a wide
    // one leaves them flat. The rig's fingers move as one (hand.X.001 and .002), curled toward the palm by twentieths of
    // walk.FIST's knuckle and middle joint angles; the thumb is left as the clip opens it. Worked out every CurlEvery
    // frames per hand and kept between, as each try places the fingers and tests points on them against the model.
    public sealed partial class SkinnedFigure
    {
        private const float CurlKnuckle = 85f, CurlMiddle = 95f;   // walk.FIST's first two, degrees
        private const int CurlSteps = 20;
        private const int CurlEvery = 10;   // frames

        private sealed class CurlKept
        {
            public float amount;
            public int frame = -1000;
        }

        private readonly Dictionary<Posed, CurlKept[]> curls = new Dictionary<Posed, CurlKept[]>();

        // A bone's head at rest on this figure's shape (model units, before any move); false without the bone.
        public bool RestHeadOf(Posed p, string bone, out Vector3 head)
        {
            int b;
            head = Vector3.zero;
            if (!boneIndex.TryGetValue(bone, out b))
            {
                return false;
            }
            head = p.shape.boneHead[b];
            return true;
        }

        // After Reach or HoldSupport and before Reached (Posed.turn in model space, the hand's pos set): curls side's
        // fingers round what inside says is solid (a point, model units with the whole move in), w of the way. palmRest:
        // the way the palm faces at rest (WeaponAnchors.PalmFacing); half: a finger's palm side from its bone line; tip:
        // the finger's last bone against its first's length. Returns the curl (shares of walk.FIST).
        public float CurlFingers(Posed p, Matrix4x4 whole, string side, Vector3 palmRest, float half, float tip,
            System.Func<Vector3, bool> inside, float w)
        {
            int hand, f1, f2;
            if (w <= 0f || !boneIndex.TryGetValue("hand." + side, out hand) || !boneIndex.TryGetValue("hand." + side + ".001", out f1)
                || !boneIndex.TryGetValue("hand." + side + ".002", out f2) || boneParent[f1] != hand || boneParent[f2] != f1)
            {
                return 0f;
            }
            CurlKept[] kept;
            if (!curls.TryGetValue(p, out kept))
            {
                curls[p] = kept = new[] { new CurlKept(), new CurlKept() };
            }
            CurlKept k = kept[side == "L" ? 0 : 1];
            int now = Time.frameCount;
            Vector3[] rest = p.shape.boneHead;
            Quaternion th = p.turn[hand], t1 = p.turn[f1], t2 = p.turn[f2];
            Vector3 knuckle = p.pos[hand] + th * (rest[f1] - rest[hand]);
            Vector3 seg1 = rest[f2] - rest[f1];
            Vector3 palm = (th * palmRest).normalized;
            if (now - k.frame >= CurlEvery || now < k.frame)
            {
                k.frame = now;
                float best = 0f;
                for (int i = 1; i <= CurlSteps; i++)
                {
                    Quaternion r1, r2;
                    Vector3 mid, end;
                    Pose(i / (float)CurlSteps, knuckle, seg1, t1, t2, palm, tip, out r1, out r2, out mid, out end);
                    if (Touches(whole, knuckle, mid, end, r1, r2, palm, half, inside))
                    {
                        break;
                    }
                    best = i / (float)CurlSteps;
                }
                k.amount = best;
            }
            float c = k.amount * Mathf.Clamp01(w);
            if (c > 0f)
            {
                Quaternion r1, r2;
                Vector3 mid, end;
                Pose(c, knuckle, seg1, t1, t2, palm, tip, out r1, out r2, out mid, out end);
                p.turn[f1] = r1 * t1;
                p.turn[f2] = r2 * r1 * t2;
                for (int b = 0; b < boneParent.Length; b++)
                {
                    if (b != f2 && boneParent[b] == f2)
                    {
                        p.turn[b] = r2 * r1 * p.turn[b];   // (none on this rig: anything riding the fingertips goes with them)
                    }
                }
            }
            return k.amount;
        }

        // The fingers curled c of the way: each joint's turn (r1 at the knuckle, r2 on top of it at the middle joint, model
        // space), and the middle joint's and fingertip's places.
        private static void Pose(float c, Vector3 knuckle, Vector3 seg1, Quaternion t1, Quaternion t2, Vector3 palm, float tip,
            out Quaternion r1, out Quaternion r2, out Vector3 mid, out Vector3 end)
        {
            Vector3 d1 = t1 * seg1;
            r1 = TowardPalm(d1, palm, CurlKnuckle * c);
            mid = knuckle + r1 * d1;
            Vector3 d2 = r1 * (t2 * seg1) * tip;
            r2 = TowardPalm(d2, r1 * palm, CurlMiddle * c);
            end = mid + r2 * d2;
        }

        // A turn of deg about the line across a finger (square to it and the palm's facing), the way that takes it toward
        // the palm's side.
        private static Quaternion TowardPalm(Vector3 along, Vector3 palm, float deg)
        {
            Vector3 axis = Vector3.Cross(along, palm);
            if (axis.sqrMagnitude < 1e-12f)
            {
                return Quaternion.identity;
            }
            Quaternion q = Quaternion.AngleAxis(deg, axis.normalized);
            Quaternion back = Quaternion.AngleAxis(-deg, axis.normalized);
            return Vector3.Dot(q * along, palm) >= Vector3.Dot(back * along, palm) ? q : back;
        }

        private static bool Touches(Matrix4x4 whole, Vector3 knuckle, Vector3 mid, Vector3 end, Quaternion r1, Quaternion r2, Vector3 palm,
            float half, System.Func<Vector3, bool> inside)
        {
            Vector3 side1 = r1 * palm * half, side2 = r2 * r1 * palm * half;
            return inside(whole.MultiplyPoint3x4(Vector3.Lerp(knuckle, mid, 0.5f) + side1))
                || inside(whole.MultiplyPoint3x4(mid + side1))
                || inside(whole.MultiplyPoint3x4(Vector3.Lerp(mid, end, 0.33f) + side2))
                || inside(whole.MultiplyPoint3x4(Vector3.Lerp(mid, end, 0.66f) + side2))
                || inside(whole.MultiplyPoint3x4(end + side2));
        }
    }
}
