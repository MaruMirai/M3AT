using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Body styles (dev_notes/body_v2.md, "Body styles"): body keys that are a whole body of their own (a curvy body, a
    // realistic one...), listed in skin.txt by `style name shrink s` lines. One is chosen for every grown pawn in the
    // content window's body choice (Settings.bodyStyle). It goes first in the pawn's mix of keys, whole, with its own head
    // size (s of the ShrinkHead key, unless the player chose another for it, HeadRatio.cs), its own kept height (the height the game
    // keeps is the chibi's), its own stride (by its hip height) and the clips' hip moves scaled by that hip height, so a
    // seat or a kneel meets the ground at its leg length. A key named "<style>_<key>" is a correction added at the other
    // key's amount wherever the style is mixed with it (Curvy_Fat with Fat), as the pair keys of the body types are.
    // Children and babies take it too (2026-12-13, Maru: they shouldn't be on the chibi's body), with the Babylimbs key on
    // top as on the chibi, their heads by age against the style's grown head (ChildHeads.cs), and their legs and kept height
    // measured with their limbs. With no style lines in the export (the shipped body), nothing here does anything.
    public sealed partial class SkinnedFigure
    {
        private readonly Dictionary<string, float> styleShrink = new Dictionary<string, float>(StringComparer.OrdinalIgnoreCase);
        private readonly List<string> styleNames = new List<string>();
        private readonly Dictionary<string, float> styleLegs = new Dictionary<string, float>(StringComparer.OrdinalIgnoreCase);
        private readonly Dictionary<string, Dictionary<string, float>> styleRig = new Dictionary<string, Dictionary<string, float>>(StringComparer.OrdinalIgnoreCase);
        private readonly Dictionary<string, float[]> styleKeptHeights = new Dictionary<string, float[]>(StringComparer.OrdinalIgnoreCase);

        // The body styles the export has, in skin.txt's order.
        public IList<string> BodyStyles
        {
            get { return styleNames; }
        }

        public bool HasStyle(string style)
        {
            return !string.IsNullOrEmpty(style) && styleShrink.ContainsKey(style) && HasKey(style);
        }

        // The style's own head size, an amount of the ShrinkHead key.
        public float StyleShrink(string style)
        {
            float s;
            return style != null && styleShrink.TryGetValue(style, out s) ? s : 0f;
        }

        // The most of the Shrinkhead key a shape in this style takes: MostShrink, or the most the head size option gives
        // the style where that is more (the humanoid body's 1.2 against the normal build's 1.1; HeadRatio.cs).
        // A chibi shape (no style) is clamped as before.
        public float MostShrinkOf(string style)
        {
            return HasStyle(style) ? Mathf.Max(MostShrink, OptionMostShrink(true, StyleShrink(style))) : MostShrink;
        }

        private void ReadStyle(string[] p)
        {
            // style name shrink s [rig.<bone> f ...]: rig.<bone>, a factor on the pushes of the drivers on that bone (either
            // side) for this style's flesh there (RigProgram.StyleScales); an export without them drives the chibi's.
            float shrink = 0f;
            Dictionary<string, float> rigScales = new Dictionary<string, float>();
            for (int i = 2; i + 1 < p.Length; i += 2)
            {
                if (p[i] == "shrink")
                {
                    shrink = Num(p[i + 1]);
                }
                else if (p[i].StartsWith("rig.", StringComparison.Ordinal))
                {
                    rigScales[p[i].Substring(4)] = Num(p[i + 1]);
                }
            }
            styleRig[p[1]] = rigScales;
            if (!styleShrink.ContainsKey(p[1]))
            {
                styleNames.Add(p[1]);
            }
            styleShrink[p[1]] = shrink;
        }

        // The style's push sizes for the rig's drivers (empty for none).
        private IDictionary<string, float> StyleRigScales(string style)
        {
            Dictionary<string, float> d;
            return style != null && styleRig.TryGetValue(style, out d) ? d : null;
        }

        // The style's hip height over the base body's, each above its own lowest point, both with this much of the Babylimbs
        // key (a child's against a chibi child's of its age): its stride and the clips' hip moves go by it. 1 for no style.
        public float StyleLegScale(string style, float limbs = 0f)
        {
            if (!HasStyle(style))
            {
                return 1f;
            }
            int step = Mathf.RoundToInt(Mathf.Clamp01(limbs) * 100f);
            string id = style + "|" + step;
            lock (styleLegs)
            {
                float k;
                if (styleLegs.TryGetValue(id, out k))
                {
                    return k;
                }
                Piece body = pieces[0];
                Vector3[] moves = body.keys[style];
                Vector3[] joints, limbMoves, limbJoints;
                float l = step / 100f;
                if (!body.keys.TryGetValue(BabyLimbsKey, out limbMoves) || !boneKeys.TryGetValue(BabyLimbsKey, out limbJoints))
                {
                    limbMoves = limbJoints = null;
                    l = 0f;
                }
                int root = boneOrder[0];
                float low = float.MaxValue, styledLow = float.MaxValue;
                for (int i = 0; i < body.rest.Length; i++)
                {
                    float y = body.rest[i].y + (l > 0f ? limbMoves[i].y * l : 0f);
                    low = Mathf.Min(low, y);
                    styledLow = Mathf.Min(styledLow, y + moves[i].y);
                }
                float rootY = boneHead[root].y + (l > 0f ? limbJoints[root].y * l : 0f);
                float hip = rootY - low;
                float styledHip = rootY + (boneKeys.TryGetValue(style, out joints) ? joints[root].y : 0f) - styledLow;
                k = hip > 1e-5f ? styledHip / hip : 1f;
                styleLegs[id] = k;
                if (step == 0)
                {
                    Log.Message(Tag + "the body style " + style + " stands " + k.ToString("0.000") + " times the chibi's hip height.");
                }
                return k;
            }
        }

        // KeptHeightScale for a pawn in a body style: the chibi's full height (no keys) over the styled body's height at this
        // head shrink.
        // A child's: as tall as a chibi child of its age with the full head (the chibi's KeptHeight), so the style's adult
        // scale times how much less its limbs take off the style's height than the chibi's (ChildHeads.cs's heights).
        public float KeptHeightScale(float shrink, string style, float limbs)
        {
            float grown = KeptHeightScale(shrink, style);
            if (limbs <= 0f || !HasStyle(style))
            {
                return grown;
            }
            float chibiShare = HeightAt(null, limbs, 0f) / HeightAt(null, 0f, 0f), styleShare = HeightAt(style, limbs, shrink) / HeightAt(style, 0f, shrink);
            return chibiShare > 0f && styleShare > 0f && !float.IsNaN(chibiShare) && !float.IsNaN(styleShare) ? grown * chibiShare / styleShare : grown;
        }

        public float KeptHeightScale(float shrink, string style)
        {
            if (!HasStyle(style))
            {
                return KeptHeightScale(shrink);
            }
            float[] table;
            lock (styleKeptHeights)
            {
                if (!styleKeptHeights.TryGetValue(style, out table))
                {
                    table = StyleKeptHeights(style);
                    styleKeptHeights[style] = table;
                }
            }
            int at = Mathf.Clamp(Mathf.RoundToInt(shrink * 100f), 0, table.Length - 1);
            return table[at];
        }

        private float[] StyleKeptHeights(string style)
        {
            int steps = Mathf.RoundToInt(MostShrinkOf(style) * 100f) + 1;
            float[] scales = new float[steps];
            Piece body = pieces[0];
            Vector3[] styled = body.keys[style];
            Vector3[] shrinkMoves;
            bool hasShrink = body.keys.TryGetValue(ShrinkKey, out shrinkMoves) && shrinkMoves.Length == body.rest.Length;
            Vector3[] rest = new Vector3[body.rest.Length];
            for (int i = 0; i < rest.Length; i++)
            {
                rest[i] = body.rest[i] + styled[i];
            }
            float full = HeightOf(body.rest, null, 0f);
            for (int s = 0; s < steps; s++)
            {
                float height = HeightOf(rest, hasShrink ? shrinkMoves : null, s / 100f);
                scales[s] = height > 0f && full > 0f ? full / height : 1f;
            }
            int own = Mathf.Clamp(Mathf.RoundToInt(StyleShrink(style) * 100f), 0, steps - 1);
            Log.Message(Tag + "the body style " + style + " at its own head (" + StyleShrink(style).ToString("0.00") + " of ShrinkHead) is grown "
                + scales[own].ToString("0.000") + " times to keep the chibi's height.");
            return scales;
        }

        private static float HeightOf(Vector3[] rest, Vector3[] moves, float amount)
        {
            float low = float.MaxValue, high = float.MinValue;
            for (int i = 0; i < rest.Length; i++)
            {
                float y = rest[i].y + (moves != null ? moves[i].y * amount : 0f);
                low = Mathf.Min(low, y);
                high = Mathf.Max(high, y);
            }
            return high - low;
        }

        // A style as a frame (Frames.cs) for whatever has no key of the style's own: hair from a hair pack (its finished
        // files carry the keys of the body they were built on, not the style's), other mods' garments, anything loaded from
        // outside the export. Without it such hair stayed at the chibi's head, over the styled face (2026-12-09 night: the
        // AFU and Rusty's hair packs). Each bone's matrix is the best affine fit of the body's vertices it moves (weighted
        // by its weight on each) to where the style puts them, pulled a little toward the bone's own joint move so a bone
        // with few vertices doesn't tilt; a bone with none takes its joint move. Skinned by the piece's own weights, as a
        // garment's own frame is (AddFramed): a hat or hair riding the head bone moves and reshapes with the head.
#if AUTOTEST
        // M3AT_STYLE_FRAMETEST=1: every piece but the body loses the styles' keys as it loads, so all of them (garments, hair)
        // are drawn through the style's frame, as a hair pack's would be.
        internal static readonly bool StyleFrameTest = !string.IsNullOrEmpty(LaunchEnv.Get("M3AT_STYLE_FRAMETEST"));
#endif
        private const float StyleFrameLeast = 0.3f;   // a body vertex's weight on a bone for it to count in that bone's fit
        private const float StyleFramePull = 0.1f;    // the joint move's say, a share of the fitted vertices' weight

        private void BuildStyleFrames()
        {
            Piece body = pieces[0];
            foreach (string style in styleNames)
            {
                Vector3[] moved, joints;
                if (!body.keys.TryGetValue(style, out moved) || !boneKeys.TryGetValue(style, out joints) || body.firstWeight == null)
                {
                    continue;
                }
                int n = boneHead.Length;
                double[][] xtx = new double[n][], xty = new double[n][];
                double[] total = new double[n];
                for (int b = 0; b < n; b++)
                {
                    xtx[b] = new double[16];
                    xty[b] = new double[12];
                }
                for (int i = 0; i < body.rest.Length; i++)
                {
                    for (int k = body.firstWeight[i]; k < body.firstWeight[i + 1]; k++)
                    {
                        int b = body.weightBone[k];
                        float w = body.weight[k];
                        if (b >= 0 && b < n && w >= StyleFrameLeast)
                        {
                            AddFitPoint(xtx[b], xty[b], body.rest[i], body.rest[i] + moved[i], w);
                            total[b] += w;
                        }
                    }
                }
                Matrix4x4[] deform = new Matrix4x4[n];
                int fitted = 0;
                for (int b = 0; b < n; b++)
                {
                    Matrix4x4 m = Matrix4x4.Translate(joints[b]);
                    if (total[b] > 0)
                    {
                        // The joint move as six points a cell either side of the joint along each axis.
                        double pull = StyleFramePull * total[b] / 6.0;
                        foreach (Vector3 e in new[] { Vector3.right, Vector3.up, Vector3.forward, Vector3.left, Vector3.down, Vector3.back })
                        {
                            AddFitPoint(xtx[b], xty[b], boneHead[b] + e * 0.25f, boneHead[b] + e * 0.25f + joints[b], (float)pull);
                        }
                        Matrix4x4 fit;
                        if (SolveFit(xtx[b], xty[b], out fit))
                        {
                            m = fit;
                            fitted++;
                        }
                    }
                    deform[b] = m;
                }
                lock (frameDeforms)
                {
                    frameDeforms[style] = deform;
                }
                Log.Message(Tag + "the body style " + style + " as a frame for hair and garments without its key: " + fitted + " of " + n + " bones fitted.");
            }
        }

        private static void AddFitPoint(double[] xtx, double[] xty, Vector3 from, Vector3 to, float w)
        {
            double[] x = { from.x, from.y, from.z, 1.0 };
            double[] y = { to.x, to.y, to.z };
            for (int r = 0; r < 4; r++)
            {
                for (int c = 0; c < 4; c++)
                {
                    xtx[r * 4 + c] += w * x[r] * x[c];
                }
                for (int c = 0; c < 3; c++)
                {
                    xty[r * 3 + c] += w * x[r] * y[c];
                }
            }
        }

        // The affine map (x, 1) -> y best by least squares, from its normal equations (Gauss-Jordan on 4 x 4).
        private static bool SolveFit(double[] xtx, double[] xty, out Matrix4x4 m)
        {
            m = Matrix4x4.identity;
            double[,] a = new double[4, 7];
            for (int r = 0; r < 4; r++)
            {
                for (int c = 0; c < 4; c++)
                {
                    a[r, c] = xtx[r * 4 + c];
                }
                for (int c = 0; c < 3; c++)
                {
                    a[r, 4 + c] = xty[r * 3 + c];
                }
            }
            for (int col = 0; col < 4; col++)
            {
                int best = col;
                for (int r = col + 1; r < 4; r++)
                {
                    if (Math.Abs(a[r, col]) > Math.Abs(a[best, col]))
                    {
                        best = r;
                    }
                }
                if (Math.Abs(a[best, col]) < 1e-12)
                {
                    return false;
                }
                for (int c = 0; c < 7; c++)
                {
                    double t = a[col, c];
                    a[col, c] = a[best, c];
                    a[best, c] = t;
                }
                double piv = a[col, col];
                for (int c = 0; c < 7; c++)
                {
                    a[col, c] /= piv;
                }
                for (int r = 0; r < 4; r++)
                {
                    if (r != col && a[r, col] != 0)
                    {
                        double f = a[r, col];
                        for (int c = 0; c < 7; c++)
                        {
                            a[r, c] -= f * a[col, c];
                        }
                    }
                }
            }
            // Row r of the solution is the input's r-th term's share of each output: m's column r.
            for (int c = 0; c < 3; c++)
            {
                for (int r = 0; r < 4; r++)
                {
                    m[c, r] = (float)a[r, 4 + c];
                }
            }
            for (int r = 0; r < 4; r++)
            {
                for (int c = 0; c < 3; c++)
                {
                    if (double.IsNaN(a[r, 4 + c]) || double.IsInfinity(a[r, 4 + c]))
                    {
                        return false;
                    }
                }
            }
            return true;
        }

        // The mix with the style put first, whole, and its corrections for the keys it meets.
        private void AddStyle(List<KeyValuePair<string, float>> mix, string style)
        {
            int n = mix.Count;
            for (int i = 0; i < n; i++)
            {
                string pair = style + "_" + mix[i].Key;
                if (HasKey(pair))
                {
                    mix.Add(new KeyValuePair<string, float>(pair, mix[i].Value));
                }
            }
            mix.Insert(0, new KeyValuePair<string, float>(style, 1f));
        }
    }
}

namespace M3AT
{
    public static partial class WalkFigures
    {
        // The body style the pawn is drawn in (BodyStyles.cs): the one chosen (Settings.bodyStyle), at any age, if the
        // export has it; null for no choice or a body without it. Everything that goes by the pawn's body (ShapeFor,
        // KeptHeight, the stride) asks this one test, so they agree.
        // A body style's name as it is now: the humanoid body was called Stylized until 2026-12-11, and saved options
        // and test runs (M3AT_BODYSTYLE, M3AT_STYLE) may still give that.
        internal static string RenamedStyle(string name)
        {
            return name == "Stylized" ? "Humanoid" : name;
        }

        // Body styles still being worked on, labelled "experimental" where a player picks a body (Maru, 2026-12-13).
        static readonly HashSet<string> ExperimentalStyles = new HashSet<string> { "Humanoid" };

        // A body style's name as the body pickers show it (the Content tab's list and the Body box in the options).
        internal static string StyleLabel(string style)
        {
            return ExperimentalStyles.Contains(style) ? "M3AT_BodyStyleExperimental".Translate(style).ToString()
                : "M3AT_BodyStyle".Translate(style).ToString();
        }

        internal static string BodyStyleOf(Pawn pawn)
        {
            string style = SettingsMod.Settings != null ? SettingsMod.Settings.bodyStyle : null;
            if (string.IsNullOrEmpty(style) || skin == null || !skin.HasStyle(style) || pawn == null)
            {
                return null;
            }
            return style;
        }

        // The pawn's head shrink by its age, against the grown head the options give its body (ChildHeads.cs).
        private static float StyledHeadShrinkOf(Pawn pawn, float limbs, string style)
        {
            return HeadShrinkOf(limbs, GrownShareOf(pawn), style);
        }

        // The stride's length for the pawn's body style: by its hip height (1 for none).
        private static float StrideScaleOf(Pawn pawn)
        {
            string style = BodyStyleOf(pawn);
            return style != null ? skin.StyleLegScale(style, BabyLimbsOf(pawn)) : 1f;
        }
    }
}
