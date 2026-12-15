using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // A body style's arms (BodyStyles.cs) put where the clips meant the hands to be. The clips were made on the chibi; a
    // style's arms are longer (the humanoid body's 1.2 times) and its head far smaller, so the same bone turns carry its
    // hands past what they meet: the pill past the mouth to beside the ear, a hand on the belly into it, a hand to the
    // head waving above it. After Chain places the style's bones, each hand is aimed where the chibi's hand is in the same
    // pose, against the chest (spine.003) and scaled by the style's trunk, and the arm solved to it (Reach): the elbow bent
    // as it was, the hand keeping its turn. Worked out and tuned in Blender first (anim_scripts/stylized/arm_ik.py, kept in
    // step with this; dev_notes/body_v2.md, "Arm IK for a style"):
    //   - only a hand that meets the body is placed (whole within ContactNear cells of the chibi's trunk or legs, none past
    //     ContactFar): a free reach (a throw, a dive, a wave) keeps the style's longer arm, as solving it to the chibi's
    //     shorter reach bent the elbow and shoulder hard;
    //   - in the clips meant to bring a hand to the head (HeadClips: eating, smoking, a pill, holding or covering the head,
    //     dressing over it, blowing into cold hands), a hand at the chibi's head (within SurfNear of it, none past SurfFar, head heights) is placed
    //     against the head instead, scaled by the head's size: the chibi's mouth is far higher above its chest. Only those
    //     clips: the chibi's big head hangs so near its hands that stirring a pot, playing the piano and reloading bring a
    //     hand as close to it, and placed by the smaller head those hands went to the face.
    // The chibi's pose is worked out from the same turns down its own rest joints; its body near the hand is a capsule round
    // each trunk and leg bone (thick as the rest mesh round it), and its head the rest head's vertices.
    public sealed partial class SkinnedFigure
    {
        private static readonly string[] HeadClips = { "eat_sit", "eat_stand", "smoke", "pill", "hurt_head_", "duck_", "dress_head", "dress_over", "rub" };   // rub: blowing into cold hands (2026-12-09 night)
        // The clips whose hands work on a thing at a fixed place in the world (an instrument's keys, strings or drum head, a
        // bench's top, a desk): the pawn is drawn up to it for the chibi's reach (WalkFigures.InstrumentCloser, BenchCloser),
        // so there the style's hands are aimed at the world place the chibi's would be at, not at a place against its body
        // (StyleArms; 2026-12-09 night). By the name's start, so the seated variants count too.
        // The Rimbody gym clips too (2026-12-12, Maru): their bars, handles, rails, stones and mat are placed in the clip's
        // model space, the same for every body, so the style's hands go where the chibi's grip them. Not the spinning dummy
        // (FreeArmClips: its guard is the style's own arms, raised by their length, not lowered to the chibi's hands).
        private static readonly string[] ObjectClips = { "work_piano", "work_harp", "work_drum", "work_bench", "work_hammer_bench", "work_research", "gym_" };
        // The clips whose arms only swing or hang at the sides (walking, running, standing, limping, hopping, wading): the
        // chibi's swinging hand passes its hip, which read as a hand meeting the body, and the style's longer arm was
        // folded at the elbow to put its hand at the chibi's hip place (Maru, 2026-12-11: the walk's arms bent). In them the
        // style's arms keep the clip's own turns, the chibi's arm shape, unless an Over or Top clip has the arm.
        private static readonly string[] FreeArmClips = { "walk", "run", "idle", "limp_", "hop_", "wade", "gym_dummy" };
        private const float ContactNear = 0.06f, ContactFar = 0.2f;   // cells off the chibi's trunk or legs
        private const float SurfNear = 0.18f, SurfFar = 0.4f;         // head heights off the chibi's head
        private const float SideClear = 0.15f;    // of the chibi's shoulder-wrist line: its elbow off it at least this to be followed fully
        private const float EaseSeconds = 0.08f;   // how quickly each hand's move follows its target (StyleArms)
        private const string StyleChest = "spine.003", StyleHead = "spine.006";

        // M3AT_STYLE_IK=off: a style's arms as the clips turn them, to compare.
        private static readonly bool StyleArmsOff = LaunchEnv.Get("M3AT_STYLE_IK") == "off";
        // M3AT_STYLE_OBJECTS=off: ObjectClips placed against the body as any other clip, to compare.
        private static readonly bool StyleObjectsOff = LaunchEnv.Get("M3AT_STYLE_OBJECTS") == "off";

        private bool styleArmsReady;
        private int saChest = -1, saHead = -1, saSpine = -1, saNeck = -1, saShoulderL = -1;
        private int[] saHand, saUpper, saFore;
        private int[] saKnuckle;            // each hand's knuckles (hand.X.001's head), the point placed against the head; -1: the wrist
        private int[][] saCapsule;          // each capsule's two bones (its ends: their rest heads)
        private float[] saCapsuleRadius;    // and its thickness, cells
        private Vector3[] saHeadVerts;      // the chibi's head's vertices at rest, from the head's joint
        private int[] saHeadTris;           // and its triangles
        private Vector3 saHeadMiddle;       // its middle, from the joint
        private float saHeadHeight;
        private readonly Dictionary<Shape, Vector4> saStyleHead = new Dictionary<Shape, Vector4>();   // a styled shape's head middle (from the joint) and height
        private Vector3[] saChibiPos;
        private bool saToldOff;
        private readonly Vector3[] saShift = new Vector3[2];    // the rig's last move of each shoulder joint
        private readonly Vector3[] saPole = new Vector3[2];     // and the way each elbow bends, from its shoulder (model units)
        private readonly Vector3?[] saTarget = new Vector3?[2];   // where each wrist was aimed this pose (model units), null: not
        private readonly string[] saProbe = new string[2];
        private int saPassesUsed;   // AUTOTEST trace: the rig re-aims ReachThroughRig ran last pose
        private float saClearR;     // and how clear the chibi's right elbow side was (SideClear)
        internal static readonly float[] StyleArmsMostFace = new float[2];   // the strongest face weight since AutoTest cleared it, per hand (L, R)
        internal static readonly string[] StyleArmsMost = new string[2];
        internal static readonly float[] StyleArmsNearest = { 9f, 9f };   // the nearest a chibi hand came to its head since cleared, head heights
        internal static List<string> StyleArmsTrace;
        internal static int StyleArmsTraceId = -1;   // and the pawn (thingIDNumber) it traces   // AUTOTEST: each styled pose's right hand, while set
        internal static string StyleArmsProbe;   // the last styled pose's weights and how far each hand moved (AUTOTEST notes it)

        // A clip's hand lifted for the style alone (2026-12-14, Maru, the Humanoid's caress at lovin: "upwards, globally, not
        // on the body, to stop clipping with the head"): clip start, the left hand's and the right hand's lift (the style's
        // head heights along the figure's front, model +z, which is the room's up as WalkFigures lays a pawn at lovin), that
        // hand then always fitted. Kept in step with anim_scripts/stylized/arm_ik.py's HAND_LIFT.
        private static readonly (string clip, float left, float right)[] HandLifts = { ("lovin_R~2", 0.13f, 0f) };   // (0.13: the least that keeps it out of the partner's head; 0.095 leg lengths in without)

        private static float HandShift(string clip, int side)
        {
            for (int i = 0; i < HandLifts.Length; i++)
            {
                if (clip.StartsWith(HandLifts[i].clip, StringComparison.Ordinal))
                {
                    return side == 0 ? HandLifts[i].left : HandLifts[i].right;
                }
            }
            return 0f;
        }

        // A head clip's own outer face window (head heights), where wider than SurfFar: rubbing cold hands holds the knuckles
        // 0.27-0.33 head heights off the chibi's face (its hands cupped under its chin), which SurfFar placed only part way.
        private static float HeadClipFar(string clip)
        {
            return clip.StartsWith("rub", StringComparison.Ordinal) ? 0.55f : SurfFar;
        }

        // Whether a clip is one meant to bring a hand to the head (by the name's start: its variants and weapon copies too).
        private static bool HeadClip(string clip)
        {
            for (int i = 0; i < HeadClips.Length; i++)
            {
                if (clip.StartsWith(HeadClips[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }
            return false;
        }

        // Whether a clip's arms only swing or hang (FreeArmClips; exact for "walk", "run<n>", "idle", their _m copies).
        private static bool FreeArmClip(string clip)
        {
            if (clip.IndexOf('@') > 0)
            {
                return true;   // (a body style's own version of a clip, <clip>@<style>: its hands are where they belong already)
            }
            for (int i = 0; i < FreeArmClips.Length; i++)
            {
                if (clip.StartsWith(FreeArmClips[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }
            return false;
        }

        // How much of a bone's turn the Add blend still gives, after Over and Top.
        private static float BaseShare(Posed p, int b)
        {
            return (1f - Mathf.Clamp01(p.overWeight[b])) * (1f - Mathf.Clamp01(p.topWeight[b]));
        }

        // Whether a clip's hands work on a thing at a fixed place (ObjectClips).
        private static bool ObjectClip(string clip)
        {
            if (FreeArmClip(clip))
            {
                return false;   // (gym_dummy: a gym clip whose arms are free)
            }
            for (int i = 0; i < ObjectClips.Length; i++)
            {
                if (clip.StartsWith(ObjectClips[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }
            return false;
        }

        // How much smaller than the chibi a styled shape is drawn, model unit for model unit: the chibi's kept height at the
        // player's head shrink over the style's at its own (both are drawn as tall as the full-headed chibi; KeptHeight).
        private float StyleDrawnScale(Shape s)
        {
            float shrink = 0f;
            if (s.mix != null)
            {
                for (int i = 0; i < s.mix.Count; i++)
                {
                    if (s.mix[i].Key == ShrinkKey)
                    {
                        shrink = s.mix[i].Value;
                    }
                }
            }
            float chibi = KeptHeightScale(WalkFigures.HeadShrinkFor(null));
            float style = KeptHeightScale(shrink, s.style);
            return style > 1e-4f ? chibi / style : 1f;
        }

        private bool StyleArmsReady()
        {
            if (styleArmsReady)
            {
                return saHand != null;
            }
            styleArmsReady = true;
            int hl, hr, ul, ur;
            if (!boneIndex.TryGetValue(StyleChest, out saChest) || !boneIndex.TryGetValue(StyleHead, out saHead)
                || !boneIndex.TryGetValue("spine", out saSpine) || !boneIndex.TryGetValue("spine.004", out saNeck)
                || !boneIndex.TryGetValue("hand.L", out hl) || !boneIndex.TryGetValue("hand.R", out hr)
                || !boneIndex.TryGetValue("upper_arm.L", out ul) || !boneIndex.TryGetValue("upper_arm.R", out ur))
            {
                return false;
            }
            saShoulderL = ul;
            saHand = new[] { hl, hr };
            saUpper = new[] { ul, ur };
            int fl, fr;
            if (!boneIndex.TryGetValue("forearm.L", out fl) || !boneIndex.TryGetValue("forearm.R", out fr))
            {
                saHand = null;
                return false;
            }
            saFore = new[] { fl, fr };
            int kl, kr;
            saKnuckle = new[] { boneIndex.TryGetValue("hand.L.001", out kl) ? kl : -1, boneIndex.TryGetValue("hand.R.001", out kr) ? kr : -1 };
            // The capsules: the spine from the hips to the neck's foot, the hips out to each thigh, each thigh and shin.
            string[][] ends =
            {
                new[] { "spine", "spine.001" }, new[] { "spine.001", "spine.002" }, new[] { "spine.002", "spine.003" },
                new[] { "spine.003", "spine.004" }, new[] { "spine", "thigh.L" }, new[] { "spine", "thigh.R" },
                new[] { "thigh.L", "shin.L" }, new[] { "shin.L", "foot.L" }, new[] { "thigh.R", "shin.R" }, new[] { "shin.R", "foot.R" },
            };
            List<int[]> caps = new List<int[]>();
            foreach (string[] e in ends)
            {
                int a, b;
                if (boneIndex.TryGetValue(e[0], out a) && boneIndex.TryGetValue(e[1], out b))
                {
                    caps.Add(new[] { a, b });
                }
            }
            saCapsule = caps.ToArray();
            // Each body vertex's strongest bone, by name: the arms' and the head's left out of the capsules.
            string[] name = new string[boneHead.Length];
            foreach (KeyValuePair<string, int> pair in boneIndex)
            {
                name[pair.Value] = pair.Key;
            }
            Piece body = pieces[0];
            List<float>[] gaps = new List<float>[saCapsule.Length];
            for (int c = 0; c < gaps.Length; c++)
            {
                gaps[c] = new List<float>();
            }
            List<Vector3> head = new List<Vector3>();
            int[] headAt = new int[body.rest.Length];
            for (int v = 0; v < body.rest.Length; v++)
            {
                headAt[v] = -1;
                int strongest = -1;
                float most = 0f;
                for (int k = body.firstWeight[v]; k < body.firstWeight[v + 1]; k++)
                {
                    if (body.weight[k] > most)
                    {
                        most = body.weight[k];
                        strongest = body.weightBone[k];
                    }
                }
                if (strongest < 0)
                {
                    continue;
                }
                Vector3 r = body.rest[v];
                if (strongest == saHead)
                {
                    headAt[v] = head.Count;
                    head.Add(r - boneHead[saHead]);
                    continue;
                }
                string n = name[strongest] ?? "";
                if (armBone[strongest] || n.Contains("arm") || n.Contains("hand") || n.Contains("elbow") || n.Contains("wrist")
                    || n.Contains("thumb") || n.StartsWith("f_", StringComparison.Ordinal) || n.Contains("palm") || n.Contains("blade")
                    || n.Contains("shoulder") || n.StartsWith("spine.005", StringComparison.Ordinal))
                {
                    continue;
                }
                int best = -1;
                float bestGap = float.MaxValue;
                for (int c = 0; c < saCapsule.Length; c++)
                {
                    float g = SegmentGap(r, boneHead[saCapsule[c][0]], boneHead[saCapsule[c][1]]);
                    if (g < bestGap)
                    {
                        bestGap = g;
                        best = c;
                    }
                }
                if (best >= 0)
                {
                    gaps[best].Add(bestGap);
                }
            }
            saCapsuleRadius = new float[saCapsule.Length];
            for (int c = 0; c < gaps.Length; c++)
            {
                gaps[c].Sort();
                saCapsuleRadius[c] = gaps[c].Count > 0 ? gaps[c][gaps[c].Count / 2] : 0f;   // the median: the surface round it
            }
            saHeadVerts = head.ToArray();
            // Its triangles (all three corners on the head), for the distance to its surface: its vertices are far apart,
            // and a hand at the mouth measured to the nearest of them read as off the face.
            List<int> headTris = new List<int>();
            for (int t = 0; t + 2 < body.tris.Length; t += 3)
            {
                int a = headAt[body.tris[t]], b = headAt[body.tris[t + 1]], c = headAt[body.tris[t + 2]];
                if (a >= 0 && b >= 0 && c >= 0)
                {
                    headTris.Add(a);
                    headTris.Add(b);
                    headTris.Add(c);
                }
            }
            saHeadTris = headTris.ToArray();
            MiddleAndHeight(saHeadVerts, out saHeadMiddle, out saHeadHeight);
            saChibiPos = new Vector3[boneHead.Length];
            if (saHeadVerts.Length == 0 || saHeadHeight <= 0f)
            {
                saHand = null;
                return false;
            }
            Log.Message(Tag + "body style arms: " + saCapsule.Length + " capsules (thickness " + string.Join(", ", Array.ConvertAll(saCapsuleRadius, r => r.ToString("0.000")))
                        + " cells), the chibi's head " + saHeadVerts.Length + " vertices, " + saHeadHeight.ToString("0.000") + " cells high");
            return true;
        }

        private static void MiddleAndHeight(Vector3[] pts, out Vector3 middle, out float height)
        {
            Vector3 lo = Vector3.positiveInfinity, hi = Vector3.negativeInfinity;
            for (int i = 0; i < pts.Length; i++)
            {
                lo = Vector3.Min(lo, pts[i]);
                hi = Vector3.Max(hi, pts[i]);
            }
            middle = (lo + hi) * 0.5f;
            height = pts.Length > 0 ? hi.y - lo.y : 0f;
        }

        // The rig's helpers move the shoulder joint with the arm (the lift past 120 degrees, the blade), so a wrist Reach put
        // on its mark is drawn off it, up to 0.15 cells with the elbow raised to bring a hand to the mouth. The rig is run on
        // the pose and each arm solved again from where the rig put its shoulder (the target moved back by the shoulder's
        // own move, the elbow bent toward the chibi's side, as arm_ik.py re-aims from the moved shoulder). Corrected by the
        // wrist's whole miss instead, the fix fed back on itself (a lower aim raised the elbow, which lifted the shoulder
        // more) and each pose settled somewhere else: the elbow flicked up and down from frame to frame.
        private const float RigMissOk = 0.002f;   // cells
        private const float RigDamp = 0.7f;       // of each re-aim's change in the shoulder's move taken (the rest carried to the next pass or pose)
#if AUTOTEST
        private static readonly int RigPasses = int.TryParse(LaunchEnv.Get("M3AT_STYLE_RIGPASSES") ?? "", out int passes) ? passes : 3;
#else
        private const int RigPasses = 3;
#endif

        private void ReachThroughRig(Posed p, Matrix4x4 whole)
        {
            if (rig == null || p.shape.rigHead == null || p.rigFar)
            {
                return;
            }
            Vector3[] shapedHead = p.shape.boneHead;
            int n = boneOrder.Length;
            if (rigSkin == null || rigSkin.Length != n)
            {
                rigSkin = new Matrix4x4[n];
            }
            saPassesUsed = 0;
            for (int pass = 0; pass < RigPasses; pass++)
            {
                for (int b = 0; b < keyedBones; b++)
                {
                    Quaternion q = p.turn[b];
                    rigSkin[b] = Matrix4x4.TRS(p.pos[b] - q * shapedHead[b], q, Vector3.one);
                }
                rig.Run(p.shape.rigHead, rigSkin, true);
                bool again = false;
                for (int s = 0; s < 2; s++)
                {
                    if (saTarget[s] == null)
                    {
                        continue;
                    }
                    int upper = saUpper[s];
                    Vector3 shift = rigSkin[upper].MultiplyPoint3x4(shapedHead[upper]) - p.pos[upper];   // the shoulder's move by the rig
                    if ((shift - saShift[s]).magnitude < RigMissOk)
                    {
                        continue;
                    }
                    saShift[s] = Vector3.Lerp(saShift[s], shift, RigDamp);   // damped: across the shoulder lift's kink a whole step overshot
                    Reach(p, whole, s == 0 ? "L" : "R", whole.MultiplyPoint3x4(saTarget[s].Value - saShift[s]), 1f, p.pos[upper] + saPole[s]);
                    again = true;
                }
                if (!again)
                {
                    return;
                }
                saPassesUsed = pass + 1;
                Reached(p, whole);
            }
        }

#if AUTOTEST
        // The traced pawn's right wrist and hand tip as drawn (after the rig), above its head's joint in the model's own
        // space, cells (StyleArmsTrace).
        private void TraceDrawn(Posed p)
        {
            Posed traced;
            if (StyleArmsTrace == null || StyleArmsTraceId < 0 || !posed.TryGetValue(StyleArmsTraceId, out traced) || traced != p || !StyleArmsReady())
            {
                return;
            }
            Matrix4x4 back = p.placedWhole.inverse;
            int hand = saHand[1];
            Vector3 head = back.MultiplyPoint3x4(p.whole[saHead].MultiplyPoint3x4(p.shape.boneHead[saHead]));
            Vector3 wrist = back.MultiplyPoint3x4(p.whole[hand].MultiplyPoint3x4(p.shape.boneHead[hand]));
            int tip;
            Vector3 tipAt = boneIndex.TryGetValue("hand.R.002", out tip) ? back.MultiplyPoint3x4(p.whole[tip].MultiplyPoint3x4(p.shape.boneHead[tip])) : wrist;
            int fore = saFore[1];
            Vector3 elbow = back.MultiplyPoint3x4(p.whole[fore].MultiplyPoint3x4(p.shape.boneHead[fore]));
            StyleArmsTrace.Add("  rig passes " + saPassesUsed + " side clear " + saClearR.ToString("0.00"));
            StyleArmsTrace.Add("  drawn: elbow " + (elbow - head).ToString("F3") + " wristat " + (wrist - head).ToString("F3") + " wrist " + (wrist.y - head.y).ToString("0.000") + " (placed " + (p.pos[hand].y - p.pos[saHead].y).ToString("0.000")
                + "), finger bone " + (tipAt.y - head.y).ToString("0.000") + ", head joint at " + head.y.ToString("0.000"));
        }
#endif

        private static float SegmentGap(Vector3 p, Vector3 a, Vector3 b)
        {
            Vector3 ab = b - a;
            float t = ab.sqrMagnitude > 1e-12f ? Mathf.Clamp01(Vector3.Dot(p - a, ab) / ab.sqrMagnitude) : 0f;
            return (p - (a + ab * t)).magnitude;
        }

        private static float Smooth(float x)
        {
            x = Mathf.Clamp01(x);
            return x * x * (3f - 2f * x);
        }

        // The styled shape's head: its middle (from the head's joint) and height, from its own rest mesh.
        private Vector4 StyleHeadOf(Shape s)
        {
            Vector4 got;
            if (saStyleHead.TryGetValue(s, out got))
            {
                return got;
            }
            Piece body = pieces[0];
            Vector3[] rest = ShapedPiece(s, 0).rest;
            List<Vector3> head = new List<Vector3>();
            for (int v = 0; v < rest.Length; v++)
            {
                for (int k = body.firstWeight[v]; k < body.firstWeight[v + 1]; k++)
                {
                    if (body.weightBone[k] == saHead && body.weight[k] > 0.99f)
                    {
                        head.Add(rest[v] - s.boneHead[saHead]);
                    }
                }
            }
            Vector3 middle;
            float height;
            MiddleAndHeight(head.ToArray(), out middle, out height);
            got = new Vector4(middle.x, middle.y, middle.z, height);
            saStyleHead[s] = got;
            return got;
        }

        // At the end of Chain, for a styled shape: each hand placed as the chibi's (above), then the bones placed again.
        // The men's standing arms on a body style (Maru, 2026-12-12: on Humanoid the male stance looked unnatural). The idle
        // was posed on the chibi, whose arms hang out round its wide trunk with the hands turned in at the wrist toward the
        // thighs; the style keeps those turns (FreeArmClips), so its longer arms stood splayed with the hands hooked in. Here
        // the whole arm is turned in at the shoulder by StyleIdleArmIn and the hand out at the wrist by StyleIdleHandOut
        // (degrees, in the chest's front plane), by the men's idle's share of the pose and as much as no Over or Top took
        // the arm, before the rig is placed. M3AT_STYLE_IDLE_ARMS="in,out" sets both, to tune.
        private static readonly float[] StyleIdleTurns = IdleTurnsFromEnv();
        private int[][] saBelowUpper, saBelowHand;   // each side's bones from the upper arm down, and from the hand down

        private static float[] IdleTurnsFromEnv()
        {
            float[] t = { 5f, 10f };   // StyleIdleArmIn, StyleIdleHandOut (Maru picked 5, 10 over 8, 18)
            string env = LaunchEnv.Get("M3AT_STYLE_IDLE_ARMS");
            if (!string.IsNullOrEmpty(env))
            {
                string[] parts = env.Split(',');
                for (int i = 0; i < parts.Length && i < 2; i++)
                {
                    float v;
                    if (float.TryParse(parts[i], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v))
                    {
                        t[i] = v;
                    }
                }
            }
            return t;
        }

        // The bones at or below top (by their parents), in the rig's order.
        private int[] BonesBelow(int top)
        {
            List<int> below = new List<int>();
            for (int i = 0; i < boneOrder.Length; i++)
            {
                for (int b = boneOrder[i]; b >= 0; b = boneParent[b])
                {
                    if (b == top)
                    {
                        below.Add(boneOrder[i]);
                        break;
                    }
                }
            }
            return below.ToArray();
        }

        // Turns every bone in bones by angle degrees about axis (model space) put before its own turn: the limb swung about
        // its top joint, its own bends kept.
        private static void TurnBones(Posed p, int[] bones, Vector3 axis, float angle)
        {
            Quaternion q = Quaternion.AngleAxis(angle, axis);
            for (int i = 0; i < bones.Length; i++)
            {
                p.turn[bones[i]] = q * p.turn[bones[i]];
            }
        }

        private void StyleIdleArms(Posed p)
        {
            if (p.shape.style == null || p.maleIdleAdd <= 0f || p.total <= 0f || !StyleArmsReady())
            {
                return;
            }
            if (saBelowUpper == null)
            {
                saBelowUpper = new[] { BonesBelow(saUpper[0]), BonesBelow(saUpper[1]) };
                saBelowHand = new[] { BonesBelow(saHand[0]), BonesBelow(saHand[1]) };
            }
            float share = Mathf.Clamp01(p.maleIdleAdd / p.total);
            Vector3[] rest = p.shape.boneHead;
            Vector3 front = p.turn[saChest] * Vector3.forward;
            for (int s = 0; s < 2; s++)
            {
                float w = share * BaseShare(p, saUpper[s]) * BaseShare(p, saFore[s]) * BaseShare(p, saHand[s]);
                if (w <= 0f)
                {
                    continue;
                }
                // Out from the body on this side, and which way about the front turns the arm toward it.
                Vector3 outward = p.turn[saChest] * new Vector3(Mathf.Sign(rest[saUpper[s]].x), 0f, 0f);
                Vector3 arm = p.turn[saUpper[s]] * (rest[saFore[s]] - rest[saUpper[s]]);
                float toOut = Vector3.Dot(Vector3.Cross(front, arm), outward) >= 0f ? 1f : -1f;   // + angle about front moves it out
                TurnBones(p, saBelowUpper[s], front, -toOut * StyleIdleTurns[0] * w);
                TurnBones(p, saBelowHand[s], front, toOut * StyleIdleTurns[1] * w);
            }
        }

        private void StyleArms(Posed p, Matrix4x4 whole)
        {
            if (StyleArmsOff || p.shape.style == null)
            {
                return;
            }
            if (!StyleArmsReady())
            {
                if (!saToldOff)
                {
                    saToldOff = true;
                    Log.Warning(Tag + "body style arms off: the export lacks a bone or the head's vertices (hands " + (saHand != null) + ", head vertices "
                                + (saHeadVerts != null ? saHeadVerts.Length : -1) + ")");
                }
                return;
            }
            Vector3[] restC = p.shape.chibiBoneHead ?? boneHead, restS = p.shape.boneHead;   // (a child against a chibi child of its limbs)
            // The chibi in this pose: the same turns down its own joints, from the same root.
            int root = boneOrder[0];
            saChibiPos[root] = p.pos[root];
            for (int i = 1; i < boneOrder.Length; i++)
            {
                int b = boneOrder[i], parent = boneParent[b];
                saChibiPos[b] = saChibiPos[parent] + p.turn[parent] * (restC[b] - restC[parent]);
            }
            float across = Mathf.Abs(restC[saShoulderL].x) > 1e-5f ? Mathf.Abs(restS[saShoulderL].x / restC[saShoulderL].x) : 1f;
            float trunkC = restC[saNeck].y - restC[saSpine].y;
            float up = trunkC > 1e-5f ? (restS[saNeck].y - restS[saSpine].y) / trunkC : 1f;
            Quaternion chest = p.turn[saChest], headTurn = p.turn[saHead];
            Quaternion chestBack = Quaternion.Inverse(chest), headBack = Quaternion.Inverse(headTurn);
            float headShare = Mathf.Clamp01((p.total > 0f ? p.headClipAdd / p.total : 0f) + p.headClipOver);
            Vector4 styleHead = headShare > 0f ? StyleHeadOf(p.shape) : Vector4.zero;
            float objectShare = StyleObjectsOff ? 0f : Mathf.Clamp01((p.total > 0f ? p.objectClipAdd / p.total : 0f) + p.objectClipOver);
            // For ObjectClips: the chibi's root where its own clip puts it (its hip move not scaled by the style's legs), and
            // the scale from its model units to the style's, so a chibi hand's world place can be found in the style's model.
            Vector3 chibiRootShift = Vector3.zero;
            float drawn = 1f;
            if (objectShare > 0f)
            {
                Vector3 hipMove = p.pos[root] - p.shape.boneMove[root] - restC[root];
                chibiRootShift = (p.shape.legScale > 1e-4f ? hipMove / p.shape.legScale : hipMove) + restC[root] - p.pos[root];
                drawn = StyleDrawnScale(p.shape);
            }
            float freeShare = p.total > 0f ? Mathf.Clamp01(p.freeClipAdd / p.total) : 0f;
            bool moved = false;
            // The easing's step: by the frame's time, from scratch after a gap (a pawn not drawn a while, a new pose).
            // (A gap by frames, not real time: the autotest holds time still while it takes each picture.)
            int frame = Time.frameCount;
            bool fresh = p.styleFrame < 0 || frame - p.styleFrame > 30;
            float ease = fresh ? 1f : 1f - Mathf.Exp(-Mathf.Max(Time.deltaTime, 0f) / EaseSeconds);
            if (frame == p.styleFrame)
            {
                ease = 0f;   // posed again in the same frame (a second draw): no time has passed
            }
            p.styleFrame = frame;
            for (int s = 0; s < 2; s++)
            {
                saTarget[s] = null;
                int hand = saHand[s];
                Vector3 chibiHand = saChibiPos[hand];
                Vector3 local = chestBack * (chibiHand - saChibiPos[saChest]);
                Vector3 target = p.pos[saChest] + chest * new Vector3(local.x * across, local.y * up, local.z * up);
                // (HandLifts: the hand lifted by its clip's share of the style's head heights, the clip's weight over all)
                float shiftShare = p.total > 0f ? Mathf.Clamp01(p.handShiftW[s] / p.total) : 0f;
                if (p.handShiftW[s] > 0f)
                {
                    target.z += p.handShiftAdd[s] / p.handShiftW[s] * shiftShare * StyleHeadOf(p.shape).w;
                }
                float face = 0f;
                if (headShare > 0f && styleHead.w > 0f)
                {
                    Vector3 atHead = headBack * (chibiHand - saChibiPos[saHead]);   // from the head's joint, its rest frame
                    // The knuckles' place too, which is what meets the head and what is placed (below): measured from the
                    // wrist, a hand held under the chin with its fingers to the mouth (rub, blowing into the hands) read as
                    // a hand's length off the face (2026-12-09 night).
                    int knuckle = saKnuckle[s];
                    Vector3 atHeadK = knuckle >= 0 ? headBack * (saChibiPos[knuckle] - saChibiPos[saHead]) : atHead;
                    float near = float.MaxValue;
                    for (int t = 0; t + 2 < saHeadTris.Length; t += 3)
                    {
                        float d = (atHeadK - ClosestOnTriangle(atHeadK, saHeadVerts[saHeadTris[t]], saHeadVerts[saHeadTris[t + 1]],
                                                              saHeadVerts[saHeadTris[t + 2]])).sqrMagnitude;
                        if (d < near)   // (a triangle with no area gives NaN, which this leaves out: Mathf.Min would carry it)
                        {
                            near = d;
                        }
                    }
                    float far = Mathf.Max(SurfFar, p.headClipFar);
                    face = headShare * Smooth((far - Mathf.Sqrt(near) / saHeadHeight) / (far - SurfNear));
#if AUTOTEST
                    StyleArmsNearest[s] = Mathf.Min(StyleArmsNearest[s], Mathf.Sqrt(near) / saHeadHeight);
#endif
                    if (face > 0f)
                    {
                        // The knuckles placed against the head, scaled by its size, and the wrist set back from them by the
                        // style's own hand (Reach keeps the hand's turn): the style's head is 0.41 of the chibi's height but
                        // its hand isn't smaller, so a wrist put where the chibi's is (scaled) laid the hand over the face, the
                        // hands meant to hold the sides of the head in dress_head on the eyes and cheeks (2026-12-09 night).
                        Vector3 styleMiddle = new Vector3(styleHead.x, styleHead.y, styleHead.z);
                        Vector3 onStyle = p.pos[saHead] + headTurn * (styleMiddle + (atHeadK - saHeadMiddle) * (styleHead.w / saHeadHeight));
                        if (knuckle >= 0)
                        {
                            onStyle -= p.pos[knuckle] - p.pos[hand];
                        }
                        target = Vector3.Lerp(target, onStyle, face);
                    }
                }
                if (objectShare > 0f)
                {
                    target = Vector3.Lerp(target, (chibiHand + chibiRootShift) * drawn, objectShare);
                }
                float gap = float.MaxValue;
                for (int c = 0; c < saCapsule.Length; c++)
                {
                    gap = Mathf.Min(gap, SegmentGap(chibiHand, saChibiPos[saCapsule[c][0]], saChibiPos[saCapsule[c][1]]) - saCapsuleRadius[c]);
                }
                // A swinging or hanging arm (FreeArmClips) by as much of it as the blend gave them and no Over or Top took.
                float free = freeShare * BaseShare(p, saUpper[s]) * BaseShare(p, saFore[s]) * BaseShare(p, hand);
                float contact = Smooth((ContactFar - gap) / (ContactFar - ContactNear)) * (1f - free);
                float weight = Mathf.Max(Mathf.Max(Mathf.Max(contact, face), objectShare), shiftShare);
#if AUTOTEST
                if (StyleArmsTrace != null && s == 1 && StyleArmsTraceId >= 0 && posed.TryGetValue(StyleArmsTraceId, out Posed traced) && traced == p)
                {
                    Vector3 cAt = headBack * (chibiHand - saChibiPos[saHead]);
                    Vector3 fAt = headBack * (p.pos[hand] - p.pos[saHead]);
                    Vector3 tAt = headBack * (Vector3.Lerp(p.pos[hand], target, weight) - p.pos[saHead]);
                    StyleArmsTrace.Add("R face " + face.ToString("0.00") + " gap " + gap.ToString("0.000") + " w " + weight.ToString("0.00")
                        + " | y above head joint, cells: chibi " + cAt.y.ToString("0.000") + " style " + fAt.y.ToString("0.000") + " aimed " + tAt.y.ToString("0.000"));
                }
                if (face >= StyleArmsMostFace[s])
                {
                    StyleArmsMostFace[s] = face;
                    Vector3 chibiAt = headBack * (chibiHand - saChibiPos[saHead]) - saHeadMiddle;
                    Vector3 fkAt = headBack * (p.pos[hand] - p.pos[saHead]) - new Vector3(styleHead.x, styleHead.y, styleHead.z);
                    Vector3 toAt = headBack * (target - p.pos[saHead]) - new Vector3(styleHead.x, styleHead.y, styleHead.z);
                    StyleArmsMost[s] = "face " + face.ToString("0.00") + " moved " + (Vector3.Lerp(p.pos[hand], target, weight) - p.pos[hand]).magnitude.ToString("0.000")
                        + " (from the head's middle, head heights: chibi hand " + (chibiAt / saHeadHeight).ToString("F2") + ", style hand " + (fkAt / styleHead.w).ToString("F2")
                        + ", target " + (toAt / Mathf.Max(styleHead.w, 1e-4f)).ToString("F2") + "; heads " + saHeadHeight.ToString("0.000") + " / " + styleHead.w.ToString("0.000") + ")";
                }
                saProbe[s] = "gap " + gap.ToString("0.000") + " face " + face.ToString("0.00") + " weight " + weight.ToString("0.00")
                             + " moved " + (Vector3.Lerp(p.pos[hand], target, weight) - p.pos[hand]).magnitude.ToString("0.000");
#endif
                // The wrist's move off where the clip put it, in the chest's frame, eased over time (EaseSeconds): the target
                // switches between the chest's place and the head's in a frame or two as the chibi's hand leaves its head,
                // and those are far apart on the smaller head; unsmoothed the wrist and elbow snapped across.
                Vector3 want = weight > 1e-3f ? chestBack * ((target - p.pos[hand]) * weight) : Vector3.zero;
                // The elbow bent to the side the chibi's is off its shoulder-to-wrist line (the turns are the same, so that side
                // is the same in model space), in the chest's frame and eased too: steady where the style's own elbow, near
                // the line, flips.
                Vector3 cs = saChibiPos[saUpper[s]], line = chibiHand - cs, off = saChibiPos[saFore[s]] - cs;
                Vector3 side = line.sqrMagnitude > 1e-10f ? off - line * (Vector3.Dot(off, line) / line.sqrMagnitude) : off;
                if (side.sqrMagnitude < 1e-8f)
                {
                    side = p.pos[saFore[s]] - p.pos[saUpper[s]];
                }
                Vector3 wantSide = (chestBack * side).normalized;
                if (fresh)
                {
                    p.styleOffset[s] = want;
                    p.styleSide[s] = wantSide;
                }
                else
                {
                    p.styleOffset[s] = Vector3.Lerp(p.styleOffset[s], want, ease);
                    // Followed only as fast as the chibi's side is clear: with its arm nearly straight its elbow's offset
                    // from the shoulder-wrist line is small and turns over in a frame or two, and eased between the two
                    // unit vectors the style's elbow swung through and back (dress_head, 0.05 cells in a frame; 2026-12-09
                    // night). Below SideClear of the line's length the last bend is kept.
                    float clear = Mathf.Clamp01(side.magnitude / (SideClear * Mathf.Max(line.magnitude, 1e-4f)));
                    if (s == 1)
                    {
                        saClearR = clear;
                    }
                    Vector3 eased = Vector3.Lerp(p.styleSide[s], wantSide, ease * clear);
                    p.styleSide[s] = eased.sqrMagnitude > 1e-8f ? eased.normalized : wantSide;
                }
                if (p.styleOffset[s].sqrMagnitude > 1e-8f)
                {
                    saTarget[s] = p.pos[hand] + chest * p.styleOffset[s];
                    saPole[s] = chest * p.styleSide[s];
                    // Each pose's re-aim starts from no shoulder move. Started from the last pose's (a warm start, tried
                    // 2026-12-09 night) it needed fewer rig runs, but with the arms raised overhead (work_play lifting a
                    // baby) the carried move flipped the aim and the arm swung between over the head and under the chin
                    // every frame. (p.styleShift keeps the move for the AUTOTEST trace.)
                    saShift[s] = Vector3.zero;
                    Reach(p, whole, s == 0 ? "L" : "R", whole.MultiplyPoint3x4(saTarget[s].Value), 1f, p.pos[saUpper[s]] + saPole[s]);
                    moved = true;
                }
            }
            if (moved)
            {
                Reached(p, whole);
                ReachThroughRig(p, whole);
            }
            for (int s = 0; s < 2; s++)
            {
                p.styleShift[s] = saTarget[s] != null ? saShift[s] : Vector3.zero;
            }
#if AUTOTEST
            StyleArmsProbe = "head clips " + headShare.ToString("0.00") + "; L " + saProbe[0] + "; R " + saProbe[1];
#endif
        }
    }
}
