// A hat built from its sprites, painted the tailor's way rather than with its sprites projected onto it (2026-12-10,
// Maru: could the tailor's procedural painting beat the projected sprites? Prototyped in anim_scripts/hatbuild/
// tailored.py, which this follows step by step; dev_notes/apparel.md, "Painted the tailor's way").
//
// The sprites are read for what they mean rather than as drawn: each is cut into the art's own regions (pixels joined
// where the colour steps gently, so the drawn light and shade stay one region and a band's crisp edge parts it), the
// regions of all the views grouped by colour into a few labels with one flat colour each (the game lights the model,
// so the sprite's drawn light is left out), and the lines drawn inside the outline kept. The hat gets an unwrap of its
// own (charts by the way its faces face, packed on shelves) and every texel its place on the model; the labels come
// through the sprite place each triangle was textured from, smoothed in 3D, and the painting is the tailor's: flat
// colour with a material's grain, ink where colours meet, the sprite's lines redrawn crisp at the texel's size, ink
// round the open edges, the brim's rim and its join with the crown. A brimmed hat is painted by its parts: the brim one
// colour, the crown in level bands read down the sprites' middle.
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using UnityEngine;
using Verse;
using RimWorld;

namespace M3AT
{
    public sealed partial class SkinnedFigure
    {
        internal static bool HatPaint = true;          // brimmed hats painted the tailor's way (harness: M3AT_HAT_PAINT=0 off)
        internal static bool HatPaintAll = false;      // every built hat, not only brimmed ones (harness: M3AT_HAT_PAINT_ALL)
        internal static int HatPaintSize = 512;        // its image's side, texels (1024 looked the same close up, 2026-12-10)
        internal static string HatMaterial;

        // Whether brimmed hats are painted: the harness switch and the player's option (Settings.paintedHats).
        internal static bool PaintsHats => HatPaint && (SettingsMod.Settings == null || SettingsMod.Settings.paintedHats);            // harness: the material every hat is painted as (felt, cloth, straw, leather, metal)

        // Reading the sprites.
        private const float PaintJoin = 0.075f;        // a colour step under which two neighbouring pixels are one region
        private const int PaintSmall = 14;             // pixels: smaller regions merged into the neighbour nearest in colour
        private const float PaintSame = 0.10f;         // regions of all views this close in colour share a label
        private const float PaintInkAbs = 0.16f;       // value under which a pixel is ink whatever its neighbours
        private const int PaintOutlineReach = 4;       // pixels from the clear outside that count as the outline, not inner ink

        // Painting (cells).
        private const float PaintCell = 0.004f;        // the 3D grid the labels are smoothed on
        private const float PaintRimInk = 0.006f;      // half width of the ink round open edges and the brim's rim
        private const float PaintCrease = 55f;         // degrees: folds sharper than this inked lightly
        private const float PaintInkTone = 0.22f;      // ink: the colour under it times this
        private const float PaintToneChroma = 0.07f;   // labels this close in colour (not value) can be one material's tone steps
        private const float PaintToneRatio = 0.45f;    // and their values no further apart than this ratio
        private const float PaintFill = 0.62f;         // share of the image the charts are packed to fill (first try)
        private const float PaintBandMin = 0.035f;     // cells: a crown's band at its foot is at least this tall

        // Each painted hat's image size (atlases are otherwise the sprites side by side, Size high).
        private static readonly ConditionalWeakTable<Color32[], object> paintedSide = new ConditionalWeakTable<Color32[], object>();

        internal static void AtlasSize(Color32[] atlas, out int w, out int h)
        {
            object side;
            if (paintedSide.TryGetValue(atlas, out side))
            {
                w = h = (int)side;
                return;
            }
            h = HairBuilder.Size;
            w = atlas.Length / h;
        }

        // ------------------------------------------------------------------------------------------- the sprites' meaning
        private sealed class SpriteMeaning
        {
            public readonly int[][] label = new int[4][];     // per view, per pixel (rows top first): the label, -1 none
            public readonly float[][] ink = new float[4][];   // per view: the inner ink's strength 0..1
            public Vector3[] colours;                          // each label's flat colour (rgb 0..1)
            public float[] count;                              // and its pixels
            public int K => colours.Length;
        }

        private static Vector3 ColourKey(Color32 c)
        {
            float r = c.r / 255f, g = c.g / 255f, b = c.b / 255f;
            return new Vector3(0.299f * r + 0.587f * g + 0.114f * b, 1.6f * (r - g), 1.6f * ((r + g) * 0.5f - b));
        }

        private static Vector3 ColourKey(Vector3 c)
        {
            return new Vector3(0.299f * c.x + 0.587f * c.y + 0.114f * c.z, 1.6f * (c.x - c.y), 1.6f * ((c.x + c.y) * 0.5f - c.z));
        }

        private static int PaintRoot(int[] p, int i)
        {
            int r = i;
            while (p[r] != r)
            {
                r = p[r];
            }
            while (p[i] != r)
            {
                int n = p[i];
                p[i] = r;
                i = n;
            }
            return r;
        }

        private static void PaintJoinRoots(int[] p, int a, int b)
        {
            int ra = PaintRoot(p, a), rb = PaintRoot(p, b);
            if (ra != rb)
            {
                p[Math.Max(ra, rb)] = Math.Min(ra, rb);
            }
        }

        // The greatest over a (2r+1) square, the edges clamped.
        private static float[] BoxMax(float[] a, int S, int r, bool min)
        {
            float[] o = new float[a.Length];
            for (int y = 0; y < S; y++)
            {
                for (int x = 0; x < S; x++)
                {
                    float m = a[y * S + x];
                    for (int dy = -r; dy <= r; dy++)
                    {
                        int yy = Mathf.Clamp(y + dy, 0, S - 1);
                        for (int dx = -r; dx <= r; dx++)
                        {
                            float v = a[yy * S + Mathf.Clamp(x + dx, 0, S - 1)];
                            m = min ? Mathf.Min(m, v) : Mathf.Max(m, v);
                        }
                    }
                    o[y * S + x] = m;
                }
            }
            return o;
        }

        private static bool[] Grow(bool[] m, int S)
        {
            bool[] g = (bool[])m.Clone();
            for (int y = 0; y < S; y++)
            {
                for (int x = 0; x < S; x++)
                {
                    if (m[y * S + x])
                    {
                        continue;
                    }
                    g[y * S + x] = (y > 0 && m[(y - 1) * S + x]) || (y < S - 1 && m[(y + 1) * S + x]) || (x > 0 && m[y * S + x - 1]) || (x < S - 1 && m[y * S + x + 1]);
                }
            }
            return g;
        }

        private static float Median(List<float> v)
        {
            v.Sort();
            return v.Count == 0 ? 0f : v[v.Count / 2];
        }

        private static SpriteMeaning ReadMeaning(HairBuilder.Sprites sp)
        {
            const int S = HairBuilder.Size;
            SpriteMeaning m = new SpriteMeaning();
            List<int> rView = new List<int>(), rId = new List<int>(), rN = new List<int>();
            List<Vector3> rKey = new List<Vector3>(), rRgb = new List<Vector3>();
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = sp.px[v];
                if (px == null)
                {
                    continue;
                }
                int n = S * S;
                bool[] solid = new bool[n];
                Vector3[] key = new Vector3[n];
                float[] Ls = new float[n];
                for (int i = 0; i < n; i++)
                {
                    solid[i] = px[i].a >= 128;
                    key[i] = ColourKey(px[i]);
                    Ls[i] = solid[i] ? key[i].x : 1f;
                }
                // Ink: thin dark strokes (a black top-hat: the image closed by a 5 px square, minus the image, is large
                // only on dark lines narrower than the square, not on drawn shade), and anything nearly black.
                float[] closed = BoxMax(BoxMax(Ls, S, 2, false), S, 2, true);
                float[] strength = new float[n];
                bool[] ink = new bool[n];
                for (int i = 0; i < n; i++)
                {
                    if (!solid[i])
                    {
                        continue;
                    }
                    float s = Mathf.Clamp01((closed[i] - Ls[i] - 0.07f) / 0.18f);
                    s = Mathf.Max(s, Mathf.Clamp01((PaintInkAbs + 0.06f - key[i].x) / 0.12f));
                    strength[i] = s;
                    ink[i] = s > 0.35f;
                }
                // The outline: ink joined to the clear outside, grown through ink near it.
                int[] outD = new int[n];
                bool[] cur = new bool[n];
                for (int i = 0; i < n; i++)
                {
                    cur[i] = !solid[i];
                    outD[i] = solid[i] ? 99 : 0;
                }
                for (int k = 1; k < PaintOutlineReach + 3; k++)
                {
                    bool[] g = Grow(cur, S);
                    for (int i = 0; i < n; i++)
                    {
                        if (g[i] && outD[i] == 99)
                        {
                            outD[i] = k;
                        }
                    }
                    cur = g;
                }
                bool[] outline = new bool[n];
                for (int i = 0; i < n; i++)
                {
                    outline[i] = ink[i] && outD[i] <= 1;
                }
                for (int k = 0; k < PaintOutlineReach + 2; k++)
                {
                    bool[] g = Grow(outline, S);
                    for (int i = 0; i < n; i++)
                    {
                        outline[i] = g[i] && ink[i] && outD[i] <= PaintOutlineReach + 2;
                    }
                }
                float[] inner = new float[n];
                for (int i = 0; i < n; i++)
                {
                    inner[i] = outline[i] ? 0f : strength[i];
                }
                // Sampled at five or so texels a sprite pixel, a soft one-pixel line (its strength dipping along it) broke into
                // dots: so each pixel takes its strongest neighbour's strength, two pixels across, and lines stay whole.
                m.ink[v] = BoxMax(inner, S, 1, false);
                // Regions: neighbours joined where the colour step is small.
                int[] parent = new int[n];
                for (int i = 0; i < n; i++)
                {
                    parent[i] = i;
                }
                for (int y = 0; y < S; y++)
                {
                    for (int x = 0; x < S; x++)
                    {
                        int a = y * S + x;
                        if (!solid[a] || ink[a])
                        {
                            continue;
                        }
                        for (int d = 0; d < 4; d++)
                        {
                            int yy = y + (d == 0 ? 0 : 1), xx = x + (d == 0 ? 1 : d == 1 ? 0 : d == 2 ? 1 : -1);
                            if (yy >= S || xx < 0 || xx >= S)
                            {
                                continue;
                            }
                            int b = yy * S + xx;
                            if (solid[b] && !ink[b] && (key[a] - key[b]).magnitude < PaintJoin)
                            {
                                PaintJoinRoots(parent, a, b);
                            }
                        }
                    }
                }
                int[] lab = new int[n];
                for (int i = 0; i < n; i++)
                {
                    lab[i] = solid[i] && !ink[i] ? PaintRoot(parent, i) : -1;
                }
                // Small regions into the neighbour nearest in colour.
                for (int pass = 0; pass < 4; pass++)
                {
                    Dictionary<int, int> size = new Dictionary<int, int>();
                    Dictionary<int, Vector3> sum = new Dictionary<int, Vector3>();
                    for (int i = 0; i < n; i++)
                    {
                        if (lab[i] < 0)
                        {
                            continue;
                        }
                        int c;
                        size.TryGetValue(lab[i], out c);
                        size[lab[i]] = c + 1;
                        Vector3 s;
                        sum.TryGetValue(lab[i], out s);
                        sum[lab[i]] = s + key[i];
                    }
                    bool changed = false;
                    Dictionary<int, int> into = new Dictionary<int, int>();
                    foreach (KeyValuePair<int, int> kv in size)
                    {
                        if (kv.Value >= PaintSmall)
                        {
                            continue;
                        }
                        Vector3 mine = sum[kv.Key] / kv.Value;
                        int best = -1;
                        float bd = float.MaxValue;
                        // Neighbours within three pixels of any of its pixels.
                        for (int i = 0; i < n; i++)
                        {
                            if (lab[i] != kv.Key)
                            {
                                continue;
                            }
                            int y0 = i / S, x0 = i % S;
                            for (int dy = -3; dy <= 3; dy++)
                            {
                                for (int dx = -3; dx <= 3; dx++)
                                {
                                    if (Math.Abs(dx) + Math.Abs(dy) > 3)
                                    {
                                        continue;
                                    }
                                    int yy = y0 + dy, xx = x0 + dx;
                                    if (yy < 0 || yy >= S || xx < 0 || xx >= S)
                                    {
                                        continue;
                                    }
                                    int o = lab[yy * S + xx];
                                    if (o < 0 || o == kv.Key)
                                    {
                                        continue;
                                    }
                                    float d = (sum[o] / size[o] - mine).magnitude;
                                    if (d < bd)
                                    {
                                        bd = d;
                                        best = o;
                                    }
                                }
                            }
                        }
                        if (best >= 0)
                        {
                            into[kv.Key] = best;
                        }
                    }
                    foreach (KeyValuePair<int, int> kv in into)
                    {
                        int to = kv.Value;
                        int guard = 0;
                        while (into.ContainsKey(to) && guard++ < 8)
                        {
                            to = into[to];
                        }
                        if (to == kv.Key)
                        {
                            continue;
                        }
                        for (int i = 0; i < n; i++)
                        {
                            if (lab[i] == kv.Key)
                            {
                                lab[i] = to;
                                changed = true;
                            }
                        }
                    }
                    if (!changed)
                    {
                        break;
                    }
                }
                // The view's regions: medians of their key and colour.
                Dictionary<int, List<int>> members = new Dictionary<int, List<int>>();
                for (int i = 0; i < n; i++)
                {
                    if (lab[i] < 0)
                    {
                        continue;
                    }
                    List<int> l;
                    if (!members.TryGetValue(lab[i], out l))
                    {
                        members[lab[i]] = l = new List<int>();
                    }
                    l.Add(i);
                }
                foreach (KeyValuePair<int, List<int>> kv in members)
                {
                    List<float> kx = new List<float>(), ky = new List<float>(), kz = new List<float>(), cr = new List<float>(), cg = new List<float>(), cb = new List<float>();
                    foreach (int i in kv.Value)
                    {
                        kx.Add(key[i].x);
                        ky.Add(key[i].y);
                        kz.Add(key[i].z);
                        cr.Add(px[i].r / 255f);
                        cg.Add(px[i].g / 255f);
                        cb.Add(px[i].b / 255f);
                    }
                    rView.Add(v);
                    rId.Add(kv.Key);
                    rN.Add(kv.Value.Count);
                    rKey.Add(new Vector3(Median(kx), Median(ky), Median(kz)));
                    rRgb.Add(new Vector3(Median(cr), Median(cg), Median(cb)));
                }
                m.label[v] = lab;
            }
            // The regions of every view grouped by colour (biggest first), each group a label.
            int R = rView.Count;
            int[] order = new int[R];
            for (int i = 0; i < R; i++)
            {
                order[i] = i;
            }
            Array.Sort(order, (a, b) => rN[b].CompareTo(rN[a]));
            List<Vector3> centres = new List<Vector3>(), colours = new List<Vector3>();
            List<float> weights = new List<float>();
            int[] which = new int[R];
            foreach (int k in order)
            {
                int best = -1;
                float bd = PaintSame;
                for (int j = 0; j < centres.Count; j++)
                {
                    float d = (centres[j] - rKey[k]).magnitude;
                    if (d < bd)
                    {
                        best = j;
                        bd = d;
                    }
                }
                float nk = rN[k];
                if (best < 0)
                {
                    centres.Add(rKey[k]);
                    colours.Add(rRgb[k] * nk);
                    weights.Add(nk);
                    best = centres.Count - 1;
                }
                else
                {
                    colours[best] += rRgb[k] * nk;
                    weights[best] += nk;
                    centres[best] = (centres[best] * (weights[best] - nk) + rKey[k] * nk) / weights[best];
                }
                which[k] = best;
            }
            m.colours = new Vector3[centres.Count];
            m.count = new float[centres.Count];
            for (int j = 0; j < centres.Count; j++)
            {
                m.colours[j] = colours[j] / weights[j];
                m.count[j] = weights[j];
            }
            for (int v = 0; v < 4; v++)
            {
                int[] lab = m.label[v];
                if (lab == null)
                {
                    continue;
                }
                Dictionary<int, int> map = new Dictionary<int, int>();
                for (int k = 0; k < R; k++)
                {
                    if (rView[k] == v)
                    {
                        map[rId[k]] = which[k];
                    }
                }
                for (int i = 0; i < lab.Length; i++)
                {
                    if (lab[i] >= 0)
                    {
                        lab[i] = map[lab[i]];
                    }
                }
            }
            return m;
        }

        // A brimmed hat's crown read straight from its sprites: down the middle column from the top, each row's colour
        // group (ink rows skipped), cut into runs; the last run is the brim's front below the crown, so the crown is the
        // runs above it (a band the run just above). The views' profiles resampled to nb rows bottom up and added; null
        // if no view gives one.
        //
        // A band drawn by its shade alone (VAE's fedora: the crown a gradient, the band a flat grey a step off it at its
        // foot) is one region with the crown, so it is found by the step instead: going down the crown's middle, a row
        // whose colour steps PaintBandStep or more past the row above, at least PaintBandSharp times the crown's own
        // steps above it, in the crown's lower part, starts a band to the crown's foot. Such a band is the extra column
        // G, its colour band (the mean of the views that found one).
        internal static float PaintBandStep = 0.035f, PaintBandSharp = 3f;

        private static float[,] CrownProfile(SpriteMeaning m, HairBuilder.Sprites sp, int[] group, int G, int nb, out Vector3 band)
        {
            const int S = HairBuilder.Size;
            // Views showing a band by colour, and views of one colour from the crown's top down (which may just not
            // show the band: the cowboy hat's side, where the brim hides it, ran on into the brim). Only the first are
            // used when there are any.
            float[,] banded = new float[nb, G + 1], plain = new float[nb, G + 1];
            bool any = false, anyBanded = false;
            band = Vector3.zero;
            int bandViews = 0;
            for (int v = 0; v < 3; v++)
            {
                Color32[] px = sp.px[v];
                int[] lab = m.label[v];
                if (px == null || lab == null)
                {
                    continue;
                }
                int r0 = -1, r1 = -1;
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        if (px[r * S + c].a >= 128)
                        {
                            if (r0 < 0)
                            {
                                r0 = r;
                            }
                            r1 = r;
                            break;
                        }
                    }
                }
                if (r0 < 0)
                {
                    continue;
                }
                int c0 = S, c1 = -1;
                for (int r = r0; r < Math.Min(S, r0 + 6); r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        if (px[r * S + c].a >= 128)
                        {
                            c0 = Math.Min(c0, c);
                            c1 = Math.Max(c1, c);
                        }
                    }
                }
                int mid = Mathf.RoundToInt(0.5f * (c0 + c1));
                List<int[]> runs = new List<int[]>();   // group, first row, last row
                int[] counts = new int[G];
                for (int r = r0; r <= r1; r++)
                {
                    Array.Clear(counts, 0, G);
                    int seen = 0;
                    for (int c = Math.Max(0, mid - 2); c <= Math.Min(S - 1, mid + 2); c++)
                    {
                        int l = lab[r * S + c];
                        if (l >= 0)
                        {
                            counts[group[l]]++;
                            seen++;
                        }
                    }
                    if (seen == 0)
                    {
                        continue;
                    }
                    int g = 0;
                    for (int k = 1; k < G; k++)
                    {
                        if (counts[k] > counts[g])
                        {
                            g = k;
                        }
                    }
                    if (runs.Count > 0 && runs[runs.Count - 1][0] == g)
                    {
                        runs[runs.Count - 1][2] = r;
                    }
                    else
                    {
                        runs.Add(new[] { g, r, r });
                    }
                }
                List<int[]> kept = runs.FindAll(x => x[2] - x[1] >= 1);
                if (kept.Count == 0)
                {
                    kept = runs;
                }
                List<int[]> merged = new List<int[]>();
                foreach (int[] x in kept)
                {
                    if (merged.Count > 0 && merged[merged.Count - 1][0] == x[0])
                    {
                        merged[merged.Count - 1][2] = x[2];
                    }
                    else
                    {
                        merged.Add((int[])x.Clone());
                    }
                }
                if (merged.Count == 0)
                {
                    continue;
                }
                bool hadBand = merged.Count >= 3;
                if (merged.Count >= 2)
                {
                    merged.RemoveAt(merged.Count - 1);
                }
                int top = merged[0][1], bottom = merged[merged.Count - 1][2];
                int len = bottom - top + 1;
                int[] prof = new int[len];
                for (int i = 0; i < len; i++)
                {
                    prof[i] = merged[0][0];
                }
                foreach (int[] x in merged)
                {
                    for (int r = x[1]; r <= x[2]; r++)
                    {
                        prof[r - top] = x[0];
                    }
                }
                // A band by its shade alone: only where the crown is one run (no band found by colour).
                if (merged.Count == 1 && len >= 12)
                {
                    Vector3[] rowKey = new Vector3[len];
                    Vector3[] rowRgb = new Vector3[len];
                    bool[] rowOk = new bool[len];
                    for (int r = top; r <= bottom; r++)
                    {
                        Vector3 k = Vector3.zero, c = Vector3.zero;
                        int n = 0;
                        for (int col = Math.Max(0, mid - 2); col <= Math.Min(S - 1, mid + 2); col++)
                        {
                            int i = r * S + col;
                            if (px[i].a >= 128 && lab[i] >= 0)
                            {
                                k += ColourKey(px[i]);
                                c += new Vector3(px[i].r, px[i].g, px[i].b) / 255f;
                                n++;
                            }
                        }
                        rowOk[r - top] = n > 0;
                        rowKey[r - top] = n > 0 ? k / n : Vector3.zero;
                        rowRgb[r - top] = n > 0 ? c / n : Vector3.zero;
                    }
                    int start = -1;
                    List<float> steps = new List<float>();
                    for (int i = 1; i < len; i++)
                    {
                        if (!rowOk[i] || !rowOk[i - 1])
                        {
                            continue;
                        }
                        float step = (rowKey[i] - rowKey[i - 1]).magnitude;
                        if (i > len * 0.55f && steps.Count >= 4 && step >= PaintBandStep && step >= PaintBandSharp * Mathf.Max(Median(new List<float>(steps)), 0.004f))
                        {
                            start = i;
                            break;
                        }
                        steps.Add(step);
                    }
                    if (start > 0 && len - start >= 2)
                    {
                        Vector3 c = Vector3.zero;
                        int n = 0;
                        for (int i = start; i < len; i++)
                        {
                            if (rowOk[i])
                            {
                                c += rowRgb[i];
                                n++;
                            }
                            prof[i] = G;
                        }
                        band += c / Mathf.Max(1, n);
                        bandViews++;
                        HatSay?.Invoke("crown band by shade in view " + v + ": rows " + (top + start) + "-" + bottom);
                    }
                }
                HatSay?.Invoke("crown profile view " + v + ": rows " + top + "-" + bottom + ", runs " + string.Join(" ", merged.ConvertAll(x => x[0] + ":" + x[1] + "-" + x[2]).ToArray()));
                float[,] mine = hadBand ? banded : plain;
                for (int i = 0; i < nb; i++)
                {
                    int row = Math.Min(len - 1, (int)((i + 0.5f) / nb * len));
                    mine[i, prof[len - 1 - row]] += 1f;   // bottom up
                }
                any = true;
                anyBanded |= hadBand;
            }
            if (bandViews > 0)
            {
                band /= bandViews;
            }
            return any ? (anyBanded ? banded : plain) : null;
        }

        // -------------------------------------------------------------------------------------------- 3D smoothing
        // Values per texel splatted on a sparse grid split six ways by the way each texel faces (so a brim's top and the
        // crown's wall just above it don't bleed into each other), blurred along the axes, read back.
        private sealed class PaintGrid
        {
            private readonly int[] cellOf;
            private readonly int cells;
            private readonly int[,] nb;   // each cell's neighbours along -x, +x, -y, +y, -z, +z (-1 none)

            public PaintGrid(Vector3[] P, int[] way, float cell)
            {
                Vector3 lo = P[0];
                foreach (Vector3 p in P)
                {
                    lo = Vector3.Min(lo, p);
                }
                lo -= Vector3.one * 3f * cell;
                Dictionary<long, int> index = new Dictionary<long, int>();
                List<long> keys = new List<long>();
                cellOf = new int[P.Length];
                for (int t = 0; t < P.Length; t++)
                {
                    long key = Key(way[t], Mathf.FloorToInt((P[t].x - lo.x) / cell), Mathf.FloorToInt((P[t].y - lo.y) / cell), Mathf.FloorToInt((P[t].z - lo.z) / cell));
                    int c;
                    if (!index.TryGetValue(key, out c))
                    {
                        c = keys.Count;
                        index[key] = c;
                        keys.Add(key);
                    }
                    cellOf[t] = c;
                }
                cells = keys.Count;
                nb = new int[cells, 6];
                for (int c = 0; c < cells; c++)
                {
                    long k = keys[c];
                    for (int d = 0; d < 6; d++)
                    {
                        long step = d < 2 ? 1L << 40 : d < 4 ? 1L << 20 : 1L;
                        long o = (d & 1) == 0 ? k - step : k + step;
                        int j;
                        nb[c, d] = index.TryGetValue(o, out j) ? j : -1;
                    }
                }
            }

            private static long Key(int way, int i, int j, int k)
            {
                return ((long)way << 60) | ((long)(i & 0xFFFFF) << 40) | ((long)(j & 0xFFFFF) << 20) | (long)(k & 0xFFFFF);
            }

            // values: n texels by k, row major. Returns the same shape, smoothed.
            public float[] Smooth(float[] values, int k, int passes)
            {
                int n = cellOf.Length;
                float[] g = new float[cells * k];
                float[] cnt = new float[cells];
                for (int t = 0; t < n; t++)
                {
                    int c = cellOf[t];
                    cnt[c] += 1f;
                    for (int l = 0; l < k; l++)
                    {
                        g[c * k + l] += values[t * k + l];
                    }
                }
                float[] g2 = new float[g.Length], c2 = new float[cells];
                for (int pass = 0; pass < passes; pass++)
                {
                    for (int axis = 0; axis < 3; axis++)
                    {
                        for (int c = 0; c < cells; c++)
                        {
                            int a = nb[c, 2 * axis], b = nb[c, 2 * axis + 1];
                            c2[c] = (cnt[c] + (a >= 0 ? cnt[a] : 0f) + (b >= 0 ? cnt[b] : 0f)) / 3f;
                            for (int l = 0; l < k; l++)
                            {
                                g2[c * k + l] = (g[c * k + l] + (a >= 0 ? g[a * k + l] : 0f) + (b >= 0 ? g[b * k + l] : 0f)) / 3f;
                            }
                        }
                        float[] sw = g;
                        g = g2;
                        g2 = sw;
                        sw = cnt;
                        cnt = c2;
                        c2 = sw;
                    }
                }
                float[] o = new float[n * k];
                for (int t = 0; t < n; t++)
                {
                    int c = cellOf[t];
                    float w = Mathf.Max(cnt[c], 1e-9f);
                    for (int l = 0; l < k; l++)
                    {
                        o[t * k + l] = g[c * k + l] / w;
                    }
                }
                return o;
            }
        }

        // ----------------------------------------------------------------------------------------------- materials
        private static float PaintHash(int x, int y, int z)
        {
            uint h = (uint)(x * 73856093) ^ (uint)(y * 19349663) ^ (uint)(z * 83492791);
            h ^= h >> 13;
            h *= 0x5bd1e995;
            h ^= h >> 15;
            return (h & 0xFFFFFF) / (float)0xFFFFFF;
        }

        // Smooth value noise in 0..1, features scale cells across.
        private static float Noise3(Vector3 p, float scale)
        {
            Vector3 q = p / scale;
            int x0 = Mathf.FloorToInt(q.x), y0 = Mathf.FloorToInt(q.y), z0 = Mathf.FloorToInt(q.z);
            float fx = q.x - x0, fy = q.y - y0, fz = q.z - z0;
            fx = fx * fx * (3 - 2 * fx);
            fy = fy * fy * (3 - 2 * fy);
            fz = fz * fz * (3 - 2 * fz);
            float o = 0f;
            for (int dx = 0; dx < 2; dx++)
            {
                for (int dy = 0; dy < 2; dy++)
                {
                    for (int dz = 0; dz < 2; dz++)
                    {
                        float w = (dx == 1 ? fx : 1 - fx) * (dy == 1 ? fy : 1 - fy) * (dz == 1 ? fz : 1 - fz);
                        o += w * PaintHash(x0 + dx, y0 + dy, z0 + dz);
                    }
                }
            }
            return o;
        }

        private static float PaintSmoothstep(float x)
        {
            x = Mathf.Clamp01(x);
            return x * x * (3 - 2 * x);
        }

        private static float Grain(string kind, Vector3 p, Vector3 n)
        {
            switch (kind)
            {
                case "metal":
                    return 1f + 0.10f * Mathf.Exp(-Mathf.Pow((n.y - 0.5f) / 0.25f, 2f)) + 0.04f * (Noise3(p, 0.08f) - 0.5f)
                        - 0.05f * Mathf.Clamp01(Noise3(p + Vector3.one * 3f, 0.05f) - 0.75f) / 0.25f;
                case "straw":
                {
                    // Plaited rows round the crown and the brim: rows by height on walls, by radius on the brim.
                    float r = Mathf.Sqrt(p.x * p.x + p.z * p.z);
                    float az = Mathf.Atan2(p.x, p.z);
                    float s = Mathf.Abs(n.y) > 0.7f ? r : p.y;
                    float t = az * Mathf.Max(r, 0.05f);
                    const float row = 0.018f;
                    float k = s / row - Mathf.Floor(s / row);
                    float rowN = Mathf.Floor(s / row);
                    float side = rowN - 2f * Mathf.Floor(rowN / 2f) < 1f ? -1f : 1f;
                    float ph = t / 0.012f + Mathf.Abs(k - 0.5f) * 1.4f * side;
                    float phase = ph - Mathf.Floor(ph);
                    float strand = Mathf.Abs(phase - 0.5f) * 2f;
                    return 1.09f - 0.16f * Mathf.Clamp01((strand - 0.7f) / 0.15f) - 0.18f * Mathf.Exp(-Mathf.Pow(Mathf.Min(k, 1 - k) / 0.08f, 2f))
                        + 0.05f * (Noise3(p, 0.03f) - 0.5f);
                }
                case "leather":
                    return 1f + 0.06f * (Noise3(p, 0.05f) - 0.5f) - 0.06f * Mathf.Clamp01(Noise3(p + Vector3.one * 7f, 0.012f) - 0.7f) / 0.3f;
                case "cloth":
                {
                    float az = Mathf.Atan2(p.x, p.z) * 0.25f;
                    float tw = 0.5f + 0.5f * Mathf.Cos((p.y + az) / 0.009f * 2f * Mathf.PI);
                    return 1f - 0.035f * tw + 0.05f * (Noise3(p, 0.04f) - 0.5f);
                }
                default:   // felt
                    return 1f + 0.06f * (Noise3(p, 0.06f) - 0.5f) + 0.03f * (Noise3(p + Vector3.one * 11f, 0.012f) - 0.5f);
            }
        }

        // The hat's material: by its name first (straw), then the stuff it is made of or from, then guessed by its name.
        internal static string HatMaterialOf(string name)
        {
            if (!string.IsNullOrEmpty(HatMaterial))
            {
                return HatMaterial;
            }
            string n = name.ToLowerInvariant();
            if (n.Contains("straw") || n.Contains("sunhat"))
            {
                return "straw";
            }
            ThingDef def = null;
            try
            {
                def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
            }
            catch (Exception)
            {
                def = null;   // no defs (the harness)
            }
            if (def != null)
            {
                if (def.stuffCategories != null && def.stuffCategories.Count > 0)
                {
                    bool fabric = false, leather = false, metal = false;
                    foreach (StuffCategoryDef c in def.stuffCategories)
                    {
                        fabric |= c.defName == "Fabric";
                        leather |= c.defName == "Leathery";
                        metal |= c.defName == "Metallic";
                    }
                    if (metal && !fabric && !leather)
                    {
                        return "metal";
                    }
                    if (fabric)
                    {
                        return n.Contains("cowboy") || n.Contains("fedora") || n.Contains("beret") || n.Contains("bowler") ? "felt" : "cloth";
                    }
                    if (leather)
                    {
                        return "leather";
                    }
                }
                if (def.costList != null)
                {
                    foreach (ThingDefCountClass c in def.costList)
                    {
                        string t = c.thingDef?.defName ?? "";
                        if (t == "Steel" || t == "Plasteel" || t == "ComponentIndustrial" || t == "ComponentSpacer")
                        {
                            return "metal";
                        }
                        if (t == "Cloth" || t == "DevilstrandCloth" || t == "Synthread" || t == "Hyperweave")
                        {
                            return "cloth";
                        }
                        if (t.StartsWith("Leather"))
                        {
                            return "leather";
                        }
                    }
                }
            }
            if (n.Contains("helmet") || n.Contains("hardhat") || n.Contains("helm"))
            {
                return "metal";
            }
            if (n.Contains("cowboy") || n.Contains("fedora") || n.Contains("beret") || n.Contains("ushanka") || n.Contains("bowler"))
            {
                return "felt";
            }
            return "cloth";
        }

        // ---------------------------------------------------------------------------------------- distances to lines
        // Each point's distance to the nearest of the segments a[i]-b[i], or infinity past reach: the points bucketed on
        // a grid reach across, each segment looking only at the cells its box (grown by reach) covers.
        private static float[] SegmentDistance(Vector3[] P, List<Vector3> A, List<Vector3> B, float reach)
        {
            float[] d = new float[P.Length];
            for (int i = 0; i < d.Length; i++)
            {
                d[i] = float.PositiveInfinity;
            }
            if (A.Count == 0)
            {
                return d;
            }
            Vector3 lo = P[0];
            foreach (Vector3 p in P)
            {
                lo = Vector3.Min(lo, p);
            }
            lo -= Vector3.one * reach;
            Dictionary<long, List<int>> buckets = new Dictionary<long, List<int>>();
            for (int i = 0; i < P.Length; i++)
            {
                long key = BucketKey(Mathf.FloorToInt((P[i].x - lo.x) / reach), Mathf.FloorToInt((P[i].y - lo.y) / reach), Mathf.FloorToInt((P[i].z - lo.z) / reach));
                List<int> l;
                if (!buckets.TryGetValue(key, out l))
                {
                    buckets[key] = l = new List<int>();
                }
                l.Add(i);
            }
            for (int s = 0; s < A.Count; s++)
            {
                Vector3 a = A[s], b = B[s];
                Vector3 mn = Vector3.Min(a, b) - Vector3.one * reach - lo, mx = Vector3.Max(a, b) + Vector3.one * reach - lo;
                Vector3 ab = b - a;
                float L2 = Mathf.Max(Vector3.Dot(ab, ab), 1e-12f);
                for (int i = Math.Max(0, Mathf.FloorToInt(mn.x / reach)); i <= Mathf.FloorToInt(mx.x / reach); i++)
                {
                    for (int j = Math.Max(0, Mathf.FloorToInt(mn.y / reach)); j <= Mathf.FloorToInt(mx.y / reach); j++)
                    {
                        for (int k = Math.Max(0, Mathf.FloorToInt(mn.z / reach)); k <= Mathf.FloorToInt(mx.z / reach); k++)
                        {
                            List<int> l;
                            if (!buckets.TryGetValue(BucketKey(i, j, k), out l))
                            {
                                continue;
                            }
                            foreach (int q in l)
                            {
                                float t = Mathf.Clamp01(Vector3.Dot(P[q] - a, ab) / L2);
                                float dd = (P[q] - (a + ab * t)).magnitude;
                                if (dd < d[q])
                                {
                                    d[q] = dd;
                                }
                            }
                        }
                    }
                }
            }
            for (int i = 0; i < d.Length; i++)
            {
                if (d[i] > reach)
                {
                    d[i] = float.PositiveInfinity;
                }
            }
            return d;
        }

        private static long BucketKey(int i, int j, int k)
        {
            return ((long)(i & 0xFFFFF) << 40) | ((long)(j & 0xFFFFF) << 20) | (long)(k & 0xFFFFF);
        }

        // ------------------------------------------------------------------------------------------------- painting
        // The hat painted: a new piece (each triangle's corners its own, on the new unwrap) and its image (side by side
        // texels, rows bottom first). hat and its atlas as TexturedHat made them: panels sprite panels side by side,
        // brimmed with eight (the brim's triangles on the first four).
        private Piece PaintedHat(string name, Piece hat, int panels, HairBuilder.Sprites sp, bool brimmed, ref Color32[] atlas)
        {
            const int S = HairBuilder.Size;
            int size = HatPaintSize;
            int F = hat.tris.Length / 3;
            string material = HatMaterialOf(name);
            SpriteMeaning meaning = ReadMeaning(sp);
            int K = meaning.K;
            if (K == 0)
            {
                return hat;
            }
            // Each triangle's sprite view and part, from its old UVs.
            int[] view = new int[F];
            bool[] onBrim = new bool[F];
            Vector3[] fn = new Vector3[F];
            float area = 0f;
            for (int f = 0; f < F; f++)
            {
                float u = (hat.uvs[hat.tris[3 * f]].x + hat.uvs[hat.tris[3 * f + 1]].x + hat.uvs[hat.tris[3 * f + 2]].x) / 3f;
                int panel = Mathf.Clamp(Mathf.FloorToInt(u * panels), 0, panels - 1);
                view[f] = panel % 4;
                onBrim[f] = brimmed && panel < 4;
                Vector3 a = hat.rest[hat.tris[3 * f]], b = hat.rest[hat.tris[3 * f + 1]], c = hat.rest[hat.tris[3 * f + 2]];
                Vector3 cr = Vector3.Cross(b - a, c - a);
                area += 0.5f * cr.magnitude;
                fn[f] = cr.normalized * windingSign;
            }
            // Welded vertices (TexturedHat copies a vertex per view) and the edges between triangles.
            int[] weld = new int[hat.rest.Length];
            Dictionary<long, int> at = new Dictionary<long, int>();
            List<Vector3> wpos = new List<Vector3>();
            for (int i = 0; i < hat.rest.Length; i++)
            {
                Vector3 p = hat.rest[i];
                long key = BucketKey(Mathf.RoundToInt(p.x * 1e5f) + 500000, Mathf.RoundToInt(p.y * 1e5f) + 500000, Mathf.RoundToInt(p.z * 1e5f) + 500000);
                int w;
                if (!at.TryGetValue(key, out w))
                {
                    w = wpos.Count;
                    at[key] = w;
                    wpos.Add(p);
                }
                weld[i] = w;
            }
            Dictionary<long, List<int>> edges = new Dictionary<long, List<int>>();
            for (int f = 0; f < F; f++)
            {
                for (int e = 0; e < 3; e++)
                {
                    int a = weld[hat.tris[3 * f + e]], b = weld[hat.tris[3 * f + (e + 1) % 3]];
                    long key = (long)Math.Min(a, b) * 1000003L + Math.Max(a, b);
                    List<int> l;
                    if (!edges.TryGetValue(key, out l))
                    {
                        edges[key] = l = new List<int>();
                    }
                    l.Add(f);
                }
            }
            List<int>[] nbF = new List<int>[F];
            for (int f = 0; f < F; f++)
            {
                nbF[f] = new List<int>();
            }
            foreach (List<int> fs in edges.Values)
            {
                foreach (int i in fs)
                {
                    foreach (int j in fs)
                    {
                        if (i != j)
                        {
                            nbF[i].Add(j);
                        }
                    }
                }
            }
            // Charts: triangles grouped by the axis their neighbour-smoothed normal is nearest, in joined pieces.
            Vector3[] sn = (Vector3[])fn.Clone();
            for (int it = 0; it < 2; it++)
            {
                Vector3[] nx = new Vector3[F];
                for (int f = 0; f < F; f++)
                {
                    Vector3 s = sn[f];
                    foreach (int j in nbF[f])
                    {
                        s += sn[j] * 0.5f;
                    }
                    nx[f] = s.normalized;
                }
                sn = nx;
            }
            int[] ax = new int[F];
            for (int f = 0; f < F; f++)
            {
                Vector3 n = sn[f];
                float[] dots = { n.x, -n.x, n.y, -n.y, n.z, -n.z };
                int best = 0;
                for (int d = 1; d < 6; d++)
                {
                    if (dots[d] > dots[best])
                    {
                        best = d;
                    }
                }
                ax[f] = best;
            }
            int[] parent = new int[F];
            for (int f = 0; f < F; f++)
            {
                parent[f] = f;
            }
            foreach (List<int> fs in edges.Values)
            {
                for (int i = 0; i < fs.Count; i++)
                {
                    for (int j = i + 1; j < fs.Count; j++)
                    {
                        if (ax[fs[i]] == ax[fs[j]])
                        {
                            PaintJoinRoots(parent, fs[i], fs[j]);
                        }
                    }
                }
            }
            Dictionary<int, List<int>> charts = new Dictionary<int, List<int>>();
            for (int f = 0; f < F; f++)
            {
                int r = PaintRoot(parent, f);
                List<int> l;
                if (!charts.TryGetValue(r, out l))
                {
                    charts[r] = l = new List<int>();
                }
                l.Add(f);
            }
            List<List<int>> chartList = new List<List<int>>(charts.Values);
            Vector2[] flat = new Vector2[3 * F];   // each corner flat on its chart's plane, the chart's corner at 0
            Vector2[] extent = new Vector2[chartList.Count];
            for (int ci = 0; ci < chartList.Count; ci++)
            {
                int k = ax[chartList[ci][0]] / 2;
                Vector2 lo = new Vector2(float.MaxValue, float.MaxValue), hi = new Vector2(-float.MaxValue, -float.MaxValue);
                foreach (int f in chartList[ci])
                {
                    for (int e = 0; e < 3; e++)
                    {
                        Vector3 p = hat.rest[hat.tris[3 * f + e]];
                        Vector2 q = k == 0 ? new Vector2(p.z, p.y) : k == 1 ? new Vector2(p.x, p.z) : new Vector2(p.x, p.y);
                        flat[3 * f + e] = q;
                        lo = Vector2.Min(lo, q);
                        hi = Vector2.Max(hi, q);
                    }
                }
                foreach (int f in chartList[ci])
                {
                    for (int e = 0; e < 3; e++)
                    {
                        flat[3 * f + e] -= lo;
                    }
                }
                extent[ci] = hi - lo;
            }
            // Packed on shelves, tallest first, shrinking until they fit.
            int[] byHeight = new int[chartList.Count];
            for (int i = 0; i < byHeight.Length; i++)
            {
                byHeight[i] = i;
            }
            Array.Sort(byHeight, (a, b) => extent[b].y.CompareTo(extent[a].y));
            float scale = Mathf.Sqrt(PaintFill * size * size / Mathf.Max(area, 1e-6f));
            const int pad = 4;
            Vector2[] place = new Vector2[chartList.Count];
            for (int tries = 0; tries < 200; tries++)
            {
                int x = 0, y = 0, rowH = 0;
                bool ok = true;
                foreach (int ci in byHeight)
                {
                    int w = (int)(extent[ci].x * scale) + 1 + 2 * pad, h = (int)(extent[ci].y * scale) + 1 + 2 * pad;
                    if (x + w > size)
                    {
                        x = 0;
                        y += rowH;
                        rowH = 0;
                    }
                    if (y + h > size || w > size)
                    {
                        ok = false;
                        break;
                    }
                    place[ci] = new Vector2(x + pad, y + pad);
                    x += w;
                    rowH = Math.Max(rowH, h);
                }
                if (ok)
                {
                    break;
                }
                scale *= 0.95f;
            }
            Vector2[] uvPx = new Vector2[3 * F];   // texels
            for (int ci = 0; ci < chartList.Count; ci++)
            {
                foreach (int f in chartList[ci])
                {
                    for (int e = 0; e < 3; e++)
                    {
                        uvPx[3 * f + e] = flat[3 * f + e] * scale + place[ci];
                    }
                }
            }
            // Every texel in (or just past) a triangle: its triangle and weights.
            int NT = size * size;
            int[] tri = new int[NT];
            float[] bestOut = new float[NT];
            Vector3[] bary = new Vector3[NT];
            for (int i = 0; i < NT; i++)
            {
                tri[i] = -1;
                bestOut[i] = float.PositiveInfinity;
            }
            for (int f = 0; f < F; f++)
            {
                Vector2 a = uvPx[3 * f], b = uvPx[3 * f + 1], c = uvPx[3 * f + 2];
                float d = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y);
                if (Mathf.Abs(d) < 1e-9f)
                {
                    continue;
                }
                float sq = Mathf.Sqrt(Mathf.Abs(d));
                int x0 = Mathf.Clamp(Mathf.FloorToInt(Mathf.Min(a.x, Mathf.Min(b.x, c.x)) - 2), 0, size - 1);
                int x1 = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max(a.x, Mathf.Max(b.x, c.x)) + 2), 0, size - 1);
                int y0 = Mathf.Clamp(Mathf.FloorToInt(Mathf.Min(a.y, Mathf.Min(b.y, c.y)) - 2), 0, size - 1);
                int y1 = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max(a.y, Mathf.Max(b.y, c.y)) + 2), 0, size - 1);
                for (int y = y0; y <= y1; y++)
                {
                    for (int x = x0; x <= x1; x++)
                    {
                        float qx = x + 0.5f, qy = y + 0.5f;
                        float w0 = ((b.y - c.y) * (qx - c.x) + (c.x - b.x) * (qy - c.y)) / d;
                        float w1 = ((c.y - a.y) * (qx - c.x) + (a.x - c.x) * (qy - c.y)) / d;
                        float w2 = 1f - w0 - w1;
                        float outside = Mathf.Max(0f, -Mathf.Min(w0, Mathf.Min(w1, w2))) * sq;
                        int i = y * size + x;
                        if (outside < Mathf.Min(bestOut[i], 2.5f))
                        {
                            float k0 = Mathf.Max(w0, 0f), k1 = Mathf.Max(w1, 0f), k2 = Mathf.Max(w2, 0f);
                            float sum = Mathf.Max(k0 + k1 + k2, 1e-9f);
                            tri[i] = f;
                            bary[i] = new Vector3(k0 / sum, k1 / sum, k2 / sum);
                            bestOut[i] = outside;
                        }
                    }
                }
            }
            List<int> texels = new List<int>();
            for (int i = 0; i < NT; i++)
            {
                if (tri[i] >= 0)
                {
                    texels.Add(i);
                }
            }
            int N = texels.Count;
            Vector3[] P = new Vector3[N], SN = new Vector3[N];
            int[] T = new int[N], way = new int[N];
            float[] votes = new float[N * K], raw = new float[N];
            for (int t = 0; t < N; t++)
            {
                int i = texels[t];
                int f = tri[i];
                Vector3 w = bary[i];
                int i0 = hat.tris[3 * f], i1 = hat.tris[3 * f + 1], i2 = hat.tris[3 * f + 2];
                T[t] = f;
                P[t] = hat.rest[i0] * w.x + hat.rest[i1] * w.y + hat.rest[i2] * w.z;
                SN[t] = (hat.normal[i0] * w.x + hat.normal[i1] * w.y + hat.normal[i2] * w.z).normalized;
                Vector3 n = fn[f];
                float[] dots = { n.x, -n.x, n.y, -n.y, n.z, -n.z };
                int best = 0;
                for (int d = 1; d < 6; d++)
                {
                    if (dots[d] > dots[best])
                    {
                        best = d;
                    }
                }
                way[t] = best;
                // The old sprite place: the view's pixel this texel was textured from.
                Vector2 q = hat.uvs[i0] * w.x + hat.uvs[i1] * w.y + hat.uvs[i2] * w.z;
                int v = view[f];
                int panel = Mathf.Clamp(Mathf.FloorToInt((hat.uvs[i0].x + hat.uvs[i1].x + hat.uvs[i2].x) / 3f * panels), 0, panels - 1);
                float col = (q.x * panels - panel) * S, row = (1f - q.y) * S;
                int[] lab = meaning.label[v];
                if (lab == null)
                {
                    continue;
                }
                int ci = Mathf.Clamp((int)col, 0, S - 1), ri = Mathf.Clamp((int)row, 0, S - 1);
                int l = lab[ri * S + ci];
                if (l >= 0)
                {
                    votes[t * K + l] = 1f;
                }
                float[] ink = meaning.ink[v];
                float xx = col - 0.5f, yy = row - 0.5f;
                int bx = Mathf.Clamp(Mathf.FloorToInt(xx), 0, S - 2), by = Mathf.Clamp(Mathf.FloorToInt(yy), 0, S - 2);
                float fx = Mathf.Clamp01(xx - bx), fy = Mathf.Clamp01(yy - by);
                raw[t] = ink[by * S + bx] * (1 - fx) * (1 - fy) + ink[by * S + bx + 1] * fx * (1 - fy)
                    + ink[(by + 1) * S + bx] * (1 - fx) * fy + ink[(by + 1) * S + bx + 1] * fx * fy;
            }
            // Labels smoothed in 3D, filled from further out where no sprite pixel nearby says.
            PaintGrid grid = new PaintGrid(P, way, PaintCell);
            float[] sm = grid.Smooth(votes, K, 3);
            float cell = PaintCell;
            for (int it = 0; it < 6; it++)
            {
                bool empty = false;
                for (int t = 0; t < N && !empty; t++)
                {
                    float s = 0f;
                    for (int l = 0; l < K; l++)
                    {
                        s += sm[t * K + l];
                    }
                    empty = s < 0.05f;
                }
                if (!empty)
                {
                    break;
                }
                cell *= 2f;
                float[] wider = new PaintGrid(P, way, cell).Smooth(votes, K, 3);
                for (int t = 0; t < N; t++)
                {
                    float s = 0f;
                    for (int l = 0; l < K; l++)
                    {
                        s += sm[t * K + l];
                    }
                    if (s < 0.05f)
                    {
                        Array.Copy(wider, t * K, sm, t * K, K);
                    }
                }
            }
            int biggest = 0;
            for (int l = 1; l < K; l++)
            {
                if (meaning.count[l] > meaning.count[biggest])
                {
                    biggest = l;
                }
            }
            for (int t = 0; t < N; t++)
            {
                float s = 0f;
                for (int l = 0; l < K; l++)
                {
                    s += sm[t * K + l];
                }
                if (s < 1e-6f)
                {
                    sm[t * K + biggest] = 1f;
                    s = 1f;
                }
                for (int l = 0; l < K; l++)
                {
                    sm[t * K + l] /= s;
                }
            }
            float[] inner = grid.Smooth(raw, 1, 1);
            // Tone steps: labels of one colour meeting on the model without a drawn line between them are one material
            // shaded differently in the art (the cowboy hat's brim drawn darker in front than at the side): one group.
            int[] lab0 = ArgMax(sm, N, K);
            int[] tid = new int[NT];
            for (int i = 0; i < NT; i++)
            {
                tid[i] = -1;
            }
            for (int t = 0; t < N; t++)
            {
                tid[texels[t]] = t;
            }
            Dictionary<long, int[]> pairs = new Dictionary<long, int[]>();
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    int a = tid[y * size + x];
                    if (a < 0)
                    {
                        continue;
                    }
                    for (int d = 0; d < 2; d++)
                    {
                        int xx = x + (d == 0 ? 1 : 0), yy = y + (d == 0 ? 0 : 1);
                        if (xx >= size || yy >= size)
                        {
                            continue;
                        }
                        int b = tid[yy * size + xx];
                        if (b < 0 || lab0[a] == lab0[b])
                        {
                            continue;
                        }
                        long key = (long)Math.Min(lab0[a], lab0[b]) * 4096 + Math.Max(lab0[a], lab0[b]);
                        int[] c;
                        if (!pairs.TryGetValue(key, out c))
                        {
                            pairs[key] = c = new int[2];
                        }
                        c[0]++;
                        c[1] += Mathf.Max(inner[a], inner[b]) > 0.25f ? 1 : 0;
                    }
                }
            }
            int[] gp = new int[K];
            for (int l = 0; l < K; l++)
            {
                gp[l] = l;
            }
            Vector3[] keys = new Vector3[K];
            for (int l = 0; l < K; l++)
            {
                keys[l] = ColourKey(meaning.colours[l]);
            }
            foreach (KeyValuePair<long, int[]> kv in pairs)
            {
                int i = (int)(kv.Key / 4096), j = (int)(kv.Key % 4096);
                int n = kv.Value[0], k = kv.Value[1];
                float chroma = new Vector2(keys[i].y - keys[j].y, keys[i].z - keys[j].z).magnitude;
                float ratio = Mathf.Min(keys[i].x, keys[j].x) / Mathf.Max(Mathf.Max(keys[i].x, keys[j].x), 1e-6f);
                if (n >= 20 && (float)k / n < 0.35f && chroma < PaintToneChroma && ratio > PaintToneRatio)
                {
                    PaintJoinRoots(gp, i, j);
                }
            }
            int[] group = new int[K];
            Dictionary<int, int> groupOf = new Dictionary<int, int>();
            for (int l = 0; l < K; l++)
            {
                int r = PaintRoot(gp, l);
                int g;
                if (!groupOf.TryGetValue(r, out g))
                {
                    g = groupOf.Count;
                    groupOf[r] = g;
                }
                group[l] = g;
            }
            int G = groupOf.Count;
            float[] labArea = new float[K];
            for (int t = 0; t < N; t++)
            {
                labArea[lab0[t]] += 1f;
            }
            Vector3[] colours = new Vector3[G];
            float[] gw = new float[G];
            for (int l = 0; l < K; l++)
            {
                float w = labArea[l] + 1e-6f;
                colours[group[l]] += meaning.colours[l] * w;
                gw[group[l]] += w;
            }
            for (int g = 0; g < G; g++)
            {
                colours[g] /= gw[g];
            }
            float[] smg = new float[N * G];
            for (int t = 0; t < N; t++)
            {
                for (int l = 0; l < K; l++)
                {
                    smg[t * G + group[l]] += sm[t * K + l];
                }
            }
            sm = smg;
            bool[] bt = new bool[N];
            bool[] rawKeep = new bool[N];
            float brimLo = 0f;
            for (int t = 0; t < N; t++)
            {
                bt[t] = onBrim[T[t]];
                rawKeep[t] = true;
            }
            // A brimmed hat painted by its parts: the brim one colour (the sprites draw the crown and its band over the
            // brim's middle, so what lies under them there is a guess), the crown in level bands by height, its top as
            // the top of it. The crown is measured up from the brim (its skull cap below is out of sight).
            if (brimmed)
            {
                float[] onBrimSum = new float[G];
                List<float> brimY = new List<float>();
                float hi = float.NegativeInfinity;
                for (int t = 0; t < N; t++)
                {
                    if (bt[t])
                    {
                        brimY.Add(P[t].y);
                        for (int g = 0; g < G; g++)
                        {
                            onBrimSum[g] += sm[t * G + g];
                        }
                    }
                    else
                    {
                        hi = Mathf.Max(hi, P[t].y);
                    }
                }
                int brimLab = MaxAt(onBrimSum);
                brimLo = Median(brimY);
                const int NB = 48;
                Vector3 bandColour;
                float[,] prof = CrownProfile(meaning, sp, group, G, NB, out bandColour);
                bool shadeBand = false;
                if (prof != null)
                {
                    for (int i = 0; i < NB; i++)
                    {
                        shadeBand |= prof[i, G] > 0f;
                    }
                }
                if (shadeBand)
                {
                    // The band found by its shade: a colour of its own, the last group.
                    Vector3[] more = new Vector3[G + 1];
                    Array.Copy(colours, more, G);
                    more[G] = bandColour;
                    colours = more;
                    float[] wider = new float[N * (G + 1)];
                    for (int t = 0; t < N; t++)
                    {
                        Array.Copy(sm, t * G, wider, t * (G + 1), G);
                    }
                    sm = wider;
                    float[] sumMore = new float[G + 1];
                    Array.Copy(onBrimSum, sumMore, G);
                    onBrimSum = sumMore;
                    G++;
                }
                else if (prof != null)
                {
                    float[,] cut = new float[NB, G];
                    for (int i = 0; i < NB; i++)
                    {
                        for (int g = 0; g < G; g++)
                        {
                            cut[i, g] = prof[i, g];
                        }
                    }
                    prof = cut;
                }
                if (prof == null)
                {
                    prof = new float[NB, G];
                    for (int t = 0; t < N; t++)
                    {
                        if (!bt[t] && Mathf.Abs(SN[t].y) < 0.75f && P[t].y > brimLo)
                        {
                            int b = Mathf.Clamp((int)((P[t].y - brimLo) / Mathf.Max(hi - brimLo, 1e-6f) * NB), 0, NB - 1);
                            for (int g = 0; g < G; g++)
                            {
                                prof[b, g] += sm[t * G + g];
                            }
                        }
                    }
                }
                int[] bestRow = new int[NB];
                bool[] have = new bool[NB];
                for (int i = 0; i < NB; i++)
                {
                    float s = 0f;
                    for (int g = 0; g < G; g++)
                    {
                        s += prof[i, g];
                        if (prof[i, g] > prof[i, bestRow[i]])
                        {
                            bestRow[i] = g;
                        }
                    }
                    have[i] = s > 0f;
                }
                for (int i = 0; i < NB; i++)
                {
                    if (!have[i])
                    {
                        bestRow[i] = i > 0 ? bestRow[i - 1] : bestRow[Math.Max(0, Array.IndexOf(have, true))];
                    }
                }
                for (int i = 1; i < NB; i++)
                {
                    if (have[i] && prof[i, bestRow[i - 1]] >= prof[i, bestRow[i]])
                    {
                        bestRow[i] = bestRow[i - 1];   // a tie carries the row below up (two views reading a band's height differently)
                    }
                }
                for (int pass = 0; pass < 2; pass++)
                {
                    for (int i = 1; i < NB - 1; i++)
                    {
                        if (bestRow[i] != bestRow[i - 1] && bestRow[i] != bestRow[i + 1])
                        {
                            bestRow[i] = bestRow[i - 1];
                        }
                    }
                }
                // A band at the crown's foot at least PaintBandMin tall, so a thin drawn band still reads on the model.
                int minRows = Mathf.CeilToInt(PaintBandMin / Mathf.Max(hi - brimLo, 1e-6f) * NB);
                int foot = bestRow[0];
                int footRows = 0;
                while (footRows < NB && bestRow[footRows] == foot)
                {
                    footRows++;
                }
                if (footRows < NB && footRows < minRows)
                {
                    for (int i = footRows; i < Math.Min(NB - 1, minRows); i++)
                    {
                        bestRow[i] = foot;
                    }
                }
                HatSay?.Invoke("crown rows (bottom up, of " + NB + "): " + string.Join("", Array.ConvertAll(bestRow, x => x.ToString())) + (shadeBand ? " (band by shade " + (G - 1) + ")" : ""));
                float[] topSum = new float[G];
                bool anyTop = false;
                for (int t = 0; t < N; t++)
                {
                    if (!bt[t] && SN[t].y >= 0.75f)
                    {
                        anyTop = true;
                        for (int g = 0; g < G; g++)
                        {
                            topSum[g] += sm[t * G + g];
                        }
                    }
                }
                int topLab = anyTop ? MaxAt(topSum) : bestRow[NB - 1];
                for (int t = 0; t < N; t++)
                {
                    int put;
                    if (bt[t])
                    {
                        put = brimLab;
                    }
                    else if (SN[t].y >= 0.75f)
                    {
                        put = topLab;
                    }
                    else
                    {
                        put = bestRow[Mathf.Clamp((int)((P[t].y - brimLo) / Mathf.Max(hi - brimLo, 1e-6f) * NB), 0, NB - 1)];
                    }
                    for (int g = 0; g < G; g++)
                    {
                        sm[t * G + g] = g == put ? 1f : 0f;
                    }
                    rawKeep[t] = false;   // the sprite's lines on a brimmed hat land wherever the old crown mapping put them (the cowboy hat's pinches as a second band)
                    inner[t] = 0f;
                }
                sm = grid.Smooth(sm, G, 1);
            }
            int[] lab1 = ArgMax(sm, N, G);
            // Lines: open edges (a brim's ring may not be closed where it was laid in: its rim is inked by radius), the
            // join of brim and crown, sharp folds (not on the brim).
            List<Vector3> openA = new List<Vector3>(), openB = new List<Vector3>(), sharpA = new List<Vector3>(), sharpB = new List<Vector3>(), joinA = new List<Vector3>(), joinB = new List<Vector3>();
            foreach (KeyValuePair<long, List<int>> kv in edges)
            {
                int a = (int)(kv.Key / 1000003L), b = (int)(kv.Key % 1000003L);
                List<int> fs = kv.Value;
                if (fs.Count == 1)
                {
                    if (!onBrim[fs[0]])
                    {
                        openA.Add(wpos[a]);
                        openB.Add(wpos[b]);
                    }
                }
                else if (fs.Count == 2)
                {
                    if (onBrim[fs[0]] != onBrim[fs[1]])
                    {
                        joinA.Add(wpos[a]);
                        joinB.Add(wpos[b]);
                    }
                    else if (!onBrim[fs[0]] && Vector3.Angle(fn[fs[0]], fn[fs[1]]) > PaintCrease)
                    {
                        sharpA.Add(wpos[a]);
                        sharpB.Add(wpos[b]);
                    }
                }
            }
            float[] dOpen = SegmentDistance(P, openA, openB, 0.04f);
            float[] dSharp = SegmentDistance(P, sharpA, sharpB, 0.04f);
            float[] dJoin = SegmentDistance(P, joinA, joinB, 0.08f);
            // The brim's rim: the furthest the brim reaches at each angle round the crown.
            const int RB = 180;
            float[] rmax = new float[RB];
            Vector3 c0 = Vector3.zero;
            if (brimmed)
            {
                int cn = 0;
                for (int t = 0; t < N; t++)
                {
                    if (!bt[t])
                    {
                        c0 += P[t];
                        cn++;
                    }
                }
                c0 /= Mathf.Max(1, cn);
                for (int t = 0; t < N; t++)
                {
                    if (bt[t])
                    {
                        int b = AngleBin(P[t], c0, RB);
                        rmax[b] = Mathf.Max(rmax[b], new Vector2(P[t].x - c0.x, P[t].z - c0.z).magnitude);
                    }
                }
                float[] r2 = new float[RB];
                for (int i = 0; i < RB; i++)
                {
                    r2[i] = Mathf.Max(rmax[i], Mathf.Max(rmax[(i + 1) % RB], rmax[(i + RB - 1) % RB]) * 0.995f);
                }
                for (int i = 0; i < RB; i++)
                {
                    rmax[i] = (r2[(i + RB - 1) % RB] + 2f * r2[i] + r2[(i + 1) % RB]) / 4f;
                }
            }
            // The colours.
            Color32[] img = new Color32[NT];
            bool[] filled = new bool[NT];
            Vector3 meanSum = Vector3.zero;
            for (int t = 0; t < N; t++)
            {
                int g = lab1[t];
                float top = 0f, second = 0f;
                for (int l = 0; l < G; l++)
                {
                    float s = sm[t * G + l];
                    if (s > top)
                    {
                        second = top;
                        top = s;
                    }
                    else if (s > second)
                    {
                        second = s;
                    }
                }
                float margin = G > 1 ? top - second : 1f;
                Vector3 rgb = colours[g] * Grain(material, P[t], SN[t]);
                float shade = 1f;
                if (brimmed)
                {
                    if (bt[t] && SN[t].y > 0f)
                    {
                        shade *= 1f - 0.35f * Mathf.Exp(-Mathf.Pow(dJoin[t] / 0.03f, 2f));   // under the crown
                    }
                    if (bt[t] && SN[t].y < -0.3f)
                    {
                        shade *= 0.85f;
                    }
                }
                if (SN[t].y < -0.5f && !bt[t])
                {
                    shade *= 0.8f;
                }
                rgb *= shade;
                float ink = PaintSmoothstep((0.32f - margin) / 0.12f);
                if (rawKeep[t])
                {
                    ink = Mathf.Max(ink, 0.9f * PaintSmoothstep((raw[t] - 0.3f) / 0.12f + 0.5f));
                }
                ink = Mathf.Max(ink, PaintSmoothstep((PaintRimInk - dOpen[t]) / 0.002f + 0.5f));
                ink = Mathf.Max(ink, 0.5f * PaintSmoothstep((0.003f - dSharp[t]) / 0.002f + 0.5f));
                if (brimmed)
                {
                    ink = Mathf.Max(ink, PaintSmoothstep((0.004f - dJoin[t]) / 0.002f + 0.5f));
                    if (bt[t])
                    {
                        float rim = rmax[AngleBin(P[t], c0, RB)] - new Vector2(P[t].x - c0.x, P[t].z - c0.z).magnitude;
                        ink = Mathf.Max(ink, PaintSmoothstep((PaintRimInk - rim) / 0.002f + 0.5f));
                    }
                }
                rgb *= 1f - ink * (1f - PaintInkTone);
                meanSum += rgb;
                int i = texels[t];
                img[i] = new Color32((byte)Mathf.Clamp(rgb.x * 255f, 0f, 255f), (byte)Mathf.Clamp(rgb.y * 255f, 0f, 255f), (byte)Mathf.Clamp(rgb.z * 255f, 0f, 255f), 255);
                filled[i] = true;
            }
            // A gutter: painted texels grown outward, so filtering at the charts' edges reads painted colour.
            for (int pass = 0; pass < 6; pass++)
            {
                List<int> grow = new List<int>();
                List<Color32> with = new List<Color32>();
                for (int y = 0; y < size; y++)
                {
                    for (int x = 0; x < size; x++)
                    {
                        int i = y * size + x;
                        if (filled[i])
                        {
                            continue;
                        }
                        int r = 0, g = 0, b = 0, n = 0;
                        for (int d = 0; d < 4; d++)
                        {
                            int xx = x + (d == 0 ? 1 : d == 1 ? -1 : 0), yy = y + (d == 2 ? 1 : d == 3 ? -1 : 0);
                            if (xx < 0 || yy < 0 || xx >= size || yy >= size || !filled[yy * size + xx])
                            {
                                continue;
                            }
                            Color32 nc = img[yy * size + xx];
                            r += nc.r;
                            g += nc.g;
                            b += nc.b;
                            n++;
                        }
                        if (n > 0)
                        {
                            grow.Add(i);
                            with.Add(new Color32((byte)(r / n), (byte)(g / n), (byte)(b / n), 255));
                        }
                    }
                }
                for (int k = 0; k < grow.Count; k++)
                {
                    img[grow[k]] = with[k];
                    filled[grow[k]] = true;
                }
            }
            for (int i = 0; i < NT; i++)
            {
                if (!filled[i])
                {
                    img[i] = new Color32(128, 128, 128, 255);
                }
            }
            // The piece: each triangle's corners its own, on the new unwrap.
            int count = 3 * F;
            Piece painted = new Piece
            {
                name = hat.name,
                defs = hat.defs,
                groups = hat.groups,
                rest = new Vector3[count],
                tris = new int[count],
                uvs = new Vector2[count],
                normal = new Vector3[count],
                firstWeight = new int[count + 1],
                weightBone = new int[count],
                weight = new float[count],
            };
            for (int f = 0; f < F; f++)
            {
                for (int e = 0; e < 3; e++)
                {
                    int i = 3 * f + e, from = hat.tris[3 * f + e];
                    painted.rest[i] = hat.rest[from];
                    painted.normal[i] = hat.normal[from];
                    painted.uvs[i] = uvPx[i] / size;
                    painted.tris[i] = i;
                    painted.firstWeight[i + 1] = i + 1;
                    painted.weightBone[i] = hat.weightBone[hat.firstWeight[from]];
                    painted.weight[i] = 1f;
                }
            }
            painted.mean = N > 0 ? new Color(meanSum.x / N, meanSum.y / N, meanSum.z / N, 1f) : hat.mean;
            paintedSide.Add(img, size);
            atlas = img;
            HatSay?.Invoke("painted (" + material + "): " + K + " labels in " + G + " colours (" + string.Join(" ", Array.ConvertAll(colours, c => ((int)(c.x * 255)).ToString("x2") + ((int)(c.y * 255)).ToString("x2") + ((int)(c.z * 255)).ToString("x2"))) + "), " + chartList.Count + " charts, " + Mathf.RoundToInt(scale) + " texels a cell");
            return painted;
        }

        private static int AngleBin(Vector3 p, Vector3 c, int bins)
        {
            float az = Mathf.Atan2(p.x - c.x, p.z - c.z);
            return Mathf.Clamp((int)((az + Mathf.PI) / (2f * Mathf.PI) * bins), 0, bins - 1);
        }

        private static int MaxAt(float[] a)
        {
            int best = 0;
            for (int i = 1; i < a.Length; i++)
            {
                if (a[i] > a[best])
                {
                    best = i;
                }
            }
            return best;
        }

        private static int[] ArgMax(float[] sm, int n, int k)
        {
            int[] o = new int[n];
            for (int t = 0; t < n; t++)
            {
                int best = 0;
                for (int l = 1; l < k; l++)
                {
                    if (sm[t * k + l] > sm[t * k + best])
                    {
                        best = l;
                    }
                }
                o[t] = best;
            }
            return o;
        }
    }
}
