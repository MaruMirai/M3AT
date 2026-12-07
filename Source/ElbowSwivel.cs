using UnityEngine;

namespace M3AT
{
    // Elbows that keep their swivel. Reach bends an arm in the plane it was bent in, which is right for a small move but
    // not for a hand taken far from where the clip put it: a hand on a 3D weapon model's spot (HandContact) can be 0.1
    // model units or more from the clip's wrist, and the aim clips' arms are nearly straight (the rifle's trigger arm bent
    // 2 degrees), where that plane has no steady way. Folded in it, the elbow pointed up into the chin or forward along
    // the gun (Maru, 2026-12-06, aiming with the preview's Auto spots). ReachKeepingSwivel keeps instead the elbow's way
    // round the shoulder-to-wrist line from the clips' natural way (walk.arm_to's: down, a little back, out by ElbowOut,
    // in the chest's frame), which is what the clips' elbow lifts are (a swivel from it), so it holds at any wrist. An arm
    // too straight to tell takes a lift of its own instead (straightLift). The preview does the same (preview.py's
    // bend_to, natural_pole, SWIVEL_STEADY, STRAIGHT_LIFT): keep them in step.
    public sealed partial class SkinnedFigure
    {
        private const float ElbowOut = 0.3f;              // walk.ELBOW_OUT
        private const float SwivelSteadyFrom = 5f;        // degrees of elbow bend under which the clip's swivel is not kept
        private const float SwivelSteadyFull = 20f;       // and from which all of it is

        // The clips' natural way for that side's elbow (model space, as Chain left the chest): walk.arm_to's
        // (sign * ELBOW_OUT, 0.25, -1) in the chest's frame, Blender's (x, y, z) being the model's (-x, z, -y).
        private Vector3 NaturalElbow(Posed p, string side)
        {
            int chest;
            Vector3 rest = new Vector3(side == "L" ? -ElbowOut : ElbowOut, -1f, -0.25f);
            return boneIndex.TryGetValue("spine.002", out chest) ? p.turn[chest] * rest : rest;
        }

        // The angle (degrees) from a to b about the unit u, both taken square to it.
        private static float SignedAbout(Vector3 u, Vector3 a, Vector3 b)
        {
            a = Vector3.ProjectOnPlane(a, u);
            b = Vector3.ProjectOnPlane(b, u);
            return Mathf.Atan2(Vector3.Dot(Vector3.Cross(a, b), u), Vector3.Dot(a, b)) * Mathf.Rad2Deg;
        }

        // The swivel (degrees, as SignedAbout from NaturalElbow about u) that swings the elbow out by lift degrees, the way
        // walk.arm_to's lift turns it: whichever way first takes it away from the chest.
        private float LiftSwivel(Posed p, string side, Vector3 u, float lift)
        {
            int chest;
            Vector3 perp = Vector3.ProjectOnPlane(NaturalElbow(p, side), u);
            Vector3 out_ = side == "L" ? Vector3.left : Vector3.right;
            if (boneIndex.TryGetValue("spine.002", out chest))
            {
                out_ = p.turn[chest] * out_;
            }
            return Vector3.Dot(Vector3.Cross(u, perp), out_) >= 0f ? lift : -lift;
        }

        // Reach (the same arguments), the elbow kept at its swivel from the natural way as the clip has it (weighted by how
        // bent the clip's arm is), else lifted out straightLift degrees from it.
        public void ReachKeepingSwivel(Posed p, Matrix4x4 whole, string side, Vector3 target, float w, float straightLift)
        {
            int upper, fore, hand;
            if (w <= 0f || !boneIndex.TryGetValue("upper_arm." + side, out upper) || !boneIndex.TryGetValue("forearm." + side, out fore)
                || !boneIndex.TryGetValue("hand." + side, out hand))
            {
                return;
            }
            Vector3 shoulder = p.pos[upper], elbow = p.pos[fore], wrist = p.pos[hand];
            Vector3 was = wrist - shoulder;
            Vector3 to = Vector3.Lerp(wrist, whole.inverse.MultiplyPoint3x4(target), Mathf.Clamp01(w)) - shoulder;
            if (was.sqrMagnitude < 1e-8f || to.sqrMagnitude < 1e-8f)
            {
                Reach(p, whole, side, target, w);
                return;
            }
            Vector3 u0 = was.normalized, u = to.normalized;
            float bent = Vector3.Angle(elbow - shoulder, wrist - elbow);
            float share = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(SwivelSteadyFrom, SwivelSteadyFull, bent));
            float swivel = SignedAbout(u0, NaturalElbow(p, side), elbow - shoulder) * share + LiftSwivel(p, side, u0, straightLift) * (1f - share);
            Vector3 natural = Vector3.ProjectOnPlane(NaturalElbow(p, side), u);
            if (natural.sqrMagnitude < 1e-8f)
            {
                Reach(p, whole, side, target, w);   // the wrist straight along the natural way: no swivel to keep
                return;
            }
            // natural turned swivel degrees about u, written out (as SignedAbout measures it) rather than by the engine's
            // AngleAxis, whose handedness would have to match
            natural.Normalize();
            float r = swivel * Mathf.Deg2Rad;
            Vector3 bend = natural * Mathf.Cos(r) + Vector3.Cross(u, natural) * Mathf.Sin(r);
            Reach(p, whole, side, target, w, shoulder + bend);
        }
    }
}
