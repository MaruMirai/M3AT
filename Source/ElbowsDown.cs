using UnityEngine;
using Verse;

namespace M3AT
{
    // Elbows kept down on a held gun. The aim clips shoulder a rifle with the trigger arm's elbow up at the shoulder and out
    // to the side (2026-12-06: the heavy SMG, assault rifle, LMG and charge rifle +0.025 to +0.036 model units above the
    // shoulder), which on a chibi, and most on a Hulk's or armoured broad shoulders, reads as a wing. Each arm's elbow higher
    // than ElbowBelow under its shoulder is swung down about the shoulder-to-wrist line (Reach's pole) just as far as
    // brings it there, at most ElbowDownMost: the hand, and the weapon riding it, stay where they are. Before ArmsOut and
    // ArmsClear, which still push an elbow out of a bigger trunk. Not for bows (a drawn bow's elbow is up at the shoulder),
    // anything thrown (the wind-up), nor through a blow, cast or reload (HeldWeight).
    public static partial class WalkFigures
    {
        internal static bool ElbowsDownOn = true;   // (AUTOTEST: <config>/M3AT/no_elbowsdown turns it off)

        private const float ElbowBelow = 0.03f;   // model units under the shoulder's height an elbow is kept at least
        private const float ElbowDownMost = 75f;  // degrees the elbow is swung down at most

        private static void ElbowsDown(Pawn pawn, Ease ease, SkinnedFigure.Posed fig, Matrix4x4 whole, float size)
        {
#if AUTOTEST
            if (NoElbowsDown)
            {
                return;
            }
#endif
            if (!ElbowsDownOn)
            {
                return;
            }
            ThingWithComps weapon;
            float w = HeldWeight(pawn, ease, size, out weapon);
#if AUTOTEST
            AutoElbowsDown[pawn.thingIDNumber] = "weight " + w.ToString("F2");
#endif
            if (w <= 0.001f || Thrown(weapon.def) || KindOf(weapon.def) == "bow")
            {
                return;
            }
            bool moved = skin.ElbowDown(fig, whole, "R", ElbowBelow, ElbowDownMost, w);
            moved |= skin.ElbowDown(fig, whole, "L", ElbowBelow, ElbowDownMost, w);
#if AUTOTEST
            AutoElbowsDown[pawn.thingIDNumber] += moved ? ", moved (R " + skin.elbowDownSeen + ")" : ", none above";
#endif
            if (moved)
            {
                skin.Reached(fig, whole);
            }
        }

#if AUTOTEST
        internal static readonly System.Collections.Generic.Dictionary<int, string> AutoElbowsDown = new System.Collections.Generic.Dictionary<int, string>();
        private static readonly bool NoElbowsDown = System.IO.File.Exists(System.IO.Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "no_elbowsdown"));
#endif
    }

    public sealed partial class SkinnedFigure
    {
        // The elbow of that arm swung down about its shoulder-to-wrist line until it is below under the shoulder (model
        // units; at most most degrees), w of the way, the hand kept where it is and as it is turned. False if nothing moved.
#if AUTOTEST
        public string elbowDownSeen;
#endif

        public bool ElbowDown(Posed p, Matrix4x4 whole, string side, float below, float most, float w)
        {
            int upper, fore, hand;
            if (w <= 0f || !boneIndex.TryGetValue("upper_arm." + side, out upper) || !boneIndex.TryGetValue("forearm." + side, out fore)
                || !boneIndex.TryGetValue("hand." + side, out hand))
            {
                return false;
            }
            Vector3 shoulder = p.pos[upper], elbow = p.pos[fore], wrist = p.pos[hand];
            float limit = shoulder.y - below;
            if (elbow.y <= limit)
            {
                return false;
            }
            Vector3 line = wrist - shoulder;
            if (line.sqrMagnitude < 1e-8f)
            {
                return false;
            }
            Vector3 along = line.normalized;
            Vector3 centre = shoulder + along * Vector3.Dot(elbow - shoulder, along);
            Vector3 bend = elbow - centre;
            float r = bend.magnitude;
            Vector3 down = Vector3.ProjectOnPlane(Vector3.down, along);
            if (r < 1e-5f || down.sqrMagnitude < 1e-8f)
            {
                return false;   // a straight arm, or one along the upright: no turn about its line lowers the elbow
            }
            Vector3 from = bend / r, to = down.normalized;
            float angle = Vector3.Angle(from, to);
            if (angle < 0.5f)
            {
                return false;
            }
            // The least turn toward straight down that brings the elbow to the limit (the elbow's height falls all the way
            // round to "to"), found by halving; all of it (at most most degrees) if even that doesn't.
            float lo = 0f, hi = Mathf.Min(1f, most / angle);
            if (centre.y + r * Vector3.Slerp(from, to, hi).y > limit)
            {
                lo = hi;
            }
            else
            {
                for (int i = 0; i < 16; i++)
                {
                    float mid = (lo + hi) * 0.5f;
                    if (centre.y + r * Vector3.Slerp(from, to, mid).y > limit)
                    {
                        lo = mid;
                    }
                    else
                    {
                        hi = mid;
                    }
                }
                lo = hi;
            }
            Vector3 dir = Vector3.Slerp(from, Vector3.Slerp(from, to, lo), Mathf.Clamp01(w));
#if AUTOTEST
            elbowDownSeen = side + " " + (elbow.y - shoulder.y).ToString("F3") + " to " + (centre.y + r * dir.y - shoulder.y).ToString("F3") + " by " + (lo * angle).ToString("F0") + " deg of " + angle.ToString("F0");
#endif
            Reach(p, whole, side, whole.MultiplyPoint3x4(wrist), 1f, centre + dir * r);
            return true;
        }
    }
}
