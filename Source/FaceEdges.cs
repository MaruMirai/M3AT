using System;
using System.Collections.Generic;
using IsoRim;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Face lines as distance fields (with the sharpFaceArt option, "Sharper face art"). The chibi's face spans three head
    // heights of Facial Animation's 512 texture, so an eye is some 40 texels across and a close-up magnifies it ten times
    // or more: filtered, the lashes' and brows' edges came out blurred and stair-stepped (Maru, 2026-12-09), and the bolder
    // lines' grown edge, inked a whole pixel at a time, made the steps worse. The lines' textures (the lids' and brows'
    // art, the lid cover's mask, which carries the upper lashes: the textures Thicker is asked for) are copied once with
    // their edges stored as distances: each texel holds how far it is from the edge (EdgeSpread texels either way, 0.5 on
    // it), found on a copy magnified EdgeUp times, smoothed by EdgeBlur texels and cut at a half, so the aliased art's steps
    // round off. The face shaders (FaceArt, FaceMask) read a copy's edge back as about a screen pixel wide at any size,
    // crisp close up, and bolder lines are the edge moved out EdgeGrow texels (no longer a pixel's colour at a time).
    //   - Art (lids, brows): its alpha is the distance; colour as it was, carried out past the edge so the grown and
    //     filtered edge takes the art's colour.
    //   - A grey mask (the lid cover's, nearly all of them: the skin's tint, the lashes black): red is the distance to the
    //     ink (dark strokes, MaskInk*), green its brightness with the ink taken out (faint and fine strokes, a fold line, stay in it
    //     as drawn), blue the ink's brightness, alpha (the cover's shape) a distance too unless the cover is soft.
    //   - A coloured mask (some races' covers): its alpha alone.
    // Art mostly faint (an airbrushed brow) is left as it was. Which kind a copy is goes in its corner texels (red 1,
    // green 0, alpha 0, blue the kind: EdgeArt, EdgeGreyMask, EdgeGreyMaskSoft, EdgeColourMask), as the stacked face
    // shader's uniforms are full; alpha 0 there draws nothing. Keep EdgeSpread and the kinds in step with both face
    // shaders' EdgeSpread and EdgeKind.
    public static partial class FaceLayers
    {
        private const int EdgeSize = 512;          // texels the copy is made at
        private const int EdgeUp = 4;              // the edge is found on a copy this many times larger
        private const float EdgeSpread = 4f;       // texels of distance either side of the edge stored (0..1)
        private const float EdgeBlur = 0.45f;      // texels: the smoothing that rounds the art's stair steps (more lost fine strokes)
        private const float EdgeGrow = 0.5f;       // texels the edge moves out with bolder lines
        private const float InkBand = 1.2f;        // texels outside the ink's edge where a mask's own dark is cleared
        private const float MaskInkLight = 0.6f;   // a mask's ink: none at this brightness,
        private const float MaskInkDark = 0.15f;   // whole at this
        private const int MaskInkLeast = 10;       // texels: smaller pieces of ink (a fold line's dark tip) stay as drawn
        private const float FaintShare = 0.35f;    // art whose alpha is more than this share faint is left as it was
        private const float SoftShare = 0.2f;      // a mask whose alpha is more than this share part-clear keeps its alpha
        private const byte EdgeArt = 255, EdgeGreyMask = 128, EdgeGreyMaskSoft = 64, EdgeColourMask = 192;

        private static readonly Dictionary<(Texture, bool, bool), Texture> edgeFields = new Dictionary<(Texture, bool, bool), Texture>();

        // Development: M3AT_NO_EDGE_FIELDS leaves the lines as before (bolder lines grown a pixel at a time), to compare.
        private static readonly bool NoEdgeFields = LaunchEnv.Get("M3AT_NO_EDGE_FIELDS") != null;

        // The texture's lines as a distance field (mask: the lid cover's mask; bold: grown for bolder lines), or null where
        // it isn't made (the option off, unreadable, nothing to sharpen): the caller then uses the old copy.
        internal static Texture EdgeField(Texture tex, bool mask, bool bold)
        {
            if (tex == null || !SharpFaceArt || NoEdgeFields || tex.width < 16)
            {
                return null;
            }
            Texture made;
            if (edgeFields.TryGetValue((tex, mask, bold), out made))
            {
                return made;
            }
            made = null;
            System.Diagnostics.Stopwatch watch = System.Diagnostics.Stopwatch.StartNew();
            long readMs = 0;
            try
            {
                int n = EdgeSize;
                Color32[] px = Api.ReadSpritePixels(tex, n);
                readMs = watch.ElapsedMilliseconds;
                if (px != null && px.Length >= n * n)
                {
                    made = mask ? MaskField(px, n, bold, tex.name) : ArtField(px, n, bold, tex.name);
                }
            }
            catch (Exception e)
            {
                Log.WarningOnce(Tag + "couldn't make the face lines of " + tex.name + " sharp: " + e.Message, 73190547);
            }
#if AUTOTEST
            Log.Message(Tag + "edge field of " + tex.name + (mask ? " (mask)" : "") + ": " + (made != null ? made.name : "none") + ", " + watch.ElapsedMilliseconds + " ms (" + readMs + " reading)");
#endif
            edgeFields[(tex, mask, bold)] = made;
            return made;
        }

        private static Texture ArtField(Color32[] px, int n, bool bold, string name)
        {
            float[] a = new float[n * n];
            float faint = 0f, all = 0f, dark = 0f, solid = 0f;
            for (int i = 0; i < a.Length; i++)
            {
                a[i] = px[i].a / 255f;
                if (a[i] > 0.05f)
                {
                    all += a[i];
                    faint += a[i] < 0.6f ? a[i] : 0f;
                }
                if (a[i] > 0.9f)
                {
                    solid++;
                    dark += (0.3f * px[i].r + 0.59f * px[i].g + 0.11f * px[i].b) / 255f < InkLum ? 1f : 0f;
                }
            }
            if (all < 1f || faint > FaintShare * all)
            {
                return null;
            }
            float[] d = Distances(a, n);
            if (d == null)
            {
                return null;
            }
            Color32[] outPx = CarryColour(px, n);
            float grow = bold && dark > 0.5f * solid ? EdgeGrow : 0f;   // only lines grow, not light art (the whites)
            for (int i = 0; i < outPx.Length; i++)
            {
                outPx[i].a = Encode(d[i] + grow);
            }
            return EdgeTexture(outPx, n, EdgeArt, "Marus_edges_" + name);
        }

        private static Texture MaskField(Color32[] px, int n, bool bold, string name)
        {
            float[] a = new float[n * n];
            float[] lum = new float[n * n];
            float[] ink = new float[n * n];
            float chroma = 0f, partial = 0f, solidA = 0f;
            int opaque = 0;
            for (int i = 0; i < a.Length; i++)
            {
                Color32 p = px[i];
                a[i] = p.a / 255f;
                lum[i] = (0.3f * p.r + 0.59f * p.g + 0.11f * p.b) / 255f;
                if (p.a > 128)
                {
                    chroma += Math.Max(p.r, Math.Max(p.g, p.b)) - Math.Min(p.r, Math.Min(p.g, p.b));
                    opaque++;
                }
                if (a[i] > 0.1f && a[i] < 0.9f)
                {
                    partial++;
                }
                if (a[i] >= 0.9f)
                {
                    solidA++;
                }
                ink[i] = a[i] > 0.02f ? Mathf.Clamp01((MaskInkLight - lum[i]) / (MaskInkLight - MaskInkDark)) : 0f;
            }
            if (opaque == 0)
            {
                return null;
            }
            bool soft = partial > SoftShare * Math.Max(1f, solidA);
            bool grey = chroma / opaque < 6f;
            float[] dA = soft ? null : Distances(a, n);
            Color32[] outPx = (Color32[])px.Clone();
            if (!grey)
            {
                if (dA == null)
                {
                    return null;
                }
                outPx = CarryColour(px, n);
                for (int i = 0; i < outPx.Length; i++)
                {
                    outPx[i].a = Encode(dA[i]);
                }
                return EdgeTexture(outPx, n, EdgeColourMask, "Marus_edges_" + name);
            }
            DropSpecks(ink, n);
            float[] dInk = Distances(ink, n);
            if (dInk == null)
            {
                return dA == null ? null : MaskAlphaOnly(px, n, dA, name);
            }
            // The brightness with the ink taken out: within InkBand of the ink's edge (its own blurred rim), the brightest
            // within four texels outside that. Thin dark strokes the edge left out (lashes' fine tips) stay as drawn.
            bool[] near = new bool[n * n];
            for (int i = 0; i < near.Length; i++)
            {
                near[i] = dInk[i] > -InkBand;
            }
            List<float> inkLums = new List<float>();
            for (int i = 0; i < ink.Length; i++)
            {
                if (ink[i] > 0.9f)
                {
                    inkLums.Add(lum[i]);
                }
            }
            inkLums.Sort();
            byte inkLum = (byte)Mathf.RoundToInt(255f * (inkLums.Count > 0 ? inkLums[inkLums.Count / 2] : 0f));
            float grow = bold ? EdgeGrow : 0f;
            for (int y = 0; y < n; y++)
            {
                for (int x = 0; x < n; x++)
                {
                    int i = y * n + x;
                    float g = lum[i];
                    if (near[i])
                    {
                        g = 0f;
                        for (int dy = -4; dy <= 4; dy++)
                        {
                            for (int dx = -4; dx <= 4; dx++)
                            {
                                int xx = x + dx, yy = y + dy;
                                if (xx >= 0 && yy >= 0 && xx < n && yy < n && !near[yy * n + xx])
                                {
                                    g = Math.Max(g, lum[yy * n + xx]);
                                }
                            }
                        }
                    }
                    byte alpha = dA != null ? Encode(dA[i]) : px[i].a;
                    outPx[i] = new Color32(Encode(dInk[i] + grow), (byte)Mathf.RoundToInt(255f * g), inkLum, alpha);
                }
            }
            return EdgeTexture(outPx, n, soft ? EdgeGreyMaskSoft : EdgeGreyMask, "Marus_edges_" + name);
        }

        private static Texture MaskAlphaOnly(Color32[] px, int n, float[] dA, string name)
        {
            Color32[] outPx = CarryColour(px, n);
            for (int i = 0; i < outPx.Length; i++)
            {
                outPx[i].a = Encode(dA[i]);
            }
            return EdgeTexture(outPx, n, EdgeColourMask, "Marus_edges_" + name);
        }

        // Pieces of ink (smoothed past a half) smaller than MaskInkLeast texels taken out of the ink, so they stay in the
        // mask's brightness as drawn rather than turning into dots.
        private static void DropSpecks(float[] ink, int n)
        {
            float[] smooth = Blur(ink, n, n, EdgeBlur);
            int[] piece = new int[n * n];
            Stack<int> todo = new Stack<int>();
            List<int> members = new List<int>();
            int id = 0;
            for (int i = 0; i < piece.Length; i++)
            {
                if (piece[i] != 0 || smooth[i] < 0.5f)
                {
                    continue;
                }
                id++;
                members.Clear();
                piece[i] = id;
                todo.Push(i);
                while (todo.Count > 0)
                {
                    int at = todo.Pop();
                    members.Add(at);
                    int x = at % n, y = at / n;
                    for (int k = 0; k < 4; k++)
                    {
                        int xx = x + (k == 0 ? 1 : k == 1 ? -1 : 0), yy = y + (k == 2 ? 1 : k == 3 ? -1 : 0);
                        if (xx < 0 || yy < 0 || xx >= n || yy >= n)
                        {
                            continue;
                        }
                        int j = yy * n + xx;
                        if (piece[j] == 0 && smooth[j] >= 0.5f)
                        {
                            piece[j] = id;
                            todo.Push(j);
                        }
                    }
                }
                if (members.Count >= MaskInkLeast)
                {
                    continue;
                }
                // The speck and the texels round it that fed it.
                foreach (int at in members)
                {
                    int x = at % n, y = at / n;
                    for (int dy = -2; dy <= 2; dy++)
                    {
                        for (int dx = -2; dx <= 2; dx++)
                        {
                            int xx = x + dx, yy = y + dy;
                            if (xx >= 0 && yy >= 0 && xx < n && yy < n)
                            {
                                ink[yy * n + xx] = 0f;
                            }
                        }
                    }
                }
            }
        }

        // Each texel's signed distance (texels, + inside) to the edge of the field v (0..1, cut at a half), from a copy
        // EdgeUp times larger (bicubic), smoothed by EdgeBlur texels, measured exactly; only round the field's box. Null
        // for an empty field.
        private static float[] Distances(float[] v, int n)
        {
            int x0 = n, y0 = n, x1 = -1, y1 = -1;
            for (int y = 0; y < n; y++)
            {
                for (int x = 0; x < n; x++)
                {
                    if (v[y * n + x] > 0.02f)
                    {
                        x0 = Math.Min(x0, x);
                        x1 = Math.Max(x1, x);
                        y0 = Math.Min(y0, y);
                        y1 = Math.Max(y1, y);
                    }
                }
            }
            float[] d = new float[n * n];
            for (int i = 0; i < d.Length; i++)
            {
                d[i] = -EdgeSpread;
            }
            if (x1 < 0)
            {
                return null;
            }
            int margin = (int)EdgeSpread + 3;
            x0 = Math.Max(0, x0 - margin);
            y0 = Math.Max(0, y0 - margin);
            x1 = Math.Min(n - 1, x1 + margin);
            y1 = Math.Min(n - 1, y1 + margin);
            int w = x1 - x0 + 1, h = y1 - y0 + 1;
            int fw = w * EdgeUp, fh = h * EdgeUp;
            float[] fine = Upsample(v, n, x0, y0, w, h);
            fine = Blur(fine, fw, fh, EdgeBlur * EdgeUp);
            bool[] inside = new bool[fw * fh];
            for (int i = 0; i < inside.Length; i++)
            {
                inside[i] = fine[i] >= 0.5f;
            }
            float[] toOut = SquaredDistances(inside, fw, fh, true);    // inside pixels: to the nearest outside one
            float[] toIn = SquaredDistances(inside, fw, fh, false);    // outside pixels: to the nearest inside one
            // Back at the texel middles: the four fine pixels round each.
            int c = EdgeUp / 2;
            for (int ty = 0; ty < h; ty++)
            {
                for (int tx = 0; tx < w; tx++)
                {
                    float sum = 0f;
                    for (int k = 0; k < 4; k++)
                    {
                        int fx = tx * EdgeUp + c - 1 + (k & 1), fy = ty * EdgeUp + c - 1 + (k >> 1);
                        int f = fy * fw + fx;
                        sum += inside[f] ? Mathf.Sqrt(toOut[f]) - 0.5f : -(Mathf.Sqrt(toIn[f]) - 0.5f);
                    }
                    d[(y0 + ty) * n + x0 + tx] = Mathf.Clamp(sum / 4f / EdgeUp, -EdgeSpread, EdgeSpread);
                }
            }
            return d;
        }

        // The box (x0, y0, w, h) of an n-wide field, EdgeUp times larger, Catmull-Rom (rows then columns).
        private static float[] Upsample(float[] v, int n, int x0, int y0, int w, int h)
        {
            int fw = w * EdgeUp, fh = h * EdgeUp;
            // Each fine column's four source columns and weights are the same on every row (and so for rows).
            int[] idx = new int[fw * 4];
            float[] wt = new float[fw * 4];
            Taps(fw, idx, wt);
            float[] rows = new float[fw * h];
            for (int y = 0; y < h; y++)
            {
                int src = (y0 + y) * n;
                for (int fx = 0; fx < fw; fx++)
                {
                    float sum = 0f;
                    for (int k = 0; k < 4; k++)
                    {
                        sum += wt[fx * 4 + k] * v[src + Mathf.Clamp(x0 + idx[fx * 4 + k], 0, n - 1)];
                    }
                    rows[y * fw + fx] = sum;
                }
            }
            int[] idy = new int[fh * 4];
            float[] wty = new float[fh * 4];
            Taps(fh, idy, wty);
            float[] fine = new float[fw * fh];
            for (int fy = 0; fy < fh; fy++)
            {
                for (int k = 0; k < 4; k++)
                {
                    int row = Mathf.Clamp(idy[fy * 4 + k], 0, h - 1) * fw;
                    float wk = wty[fy * 4 + k];
                    for (int fx = 0; fx < fw; fx++)
                    {
                        fine[fy * fw + fx] += wk * rows[row + fx];
                    }
                }
            }
            return fine;
        }

        // Catmull-Rom taps for each of m fine samples (EdgeUp to a texel): the four texels and their weights.
        private static void Taps(int m, int[] idx, float[] wt)
        {
            for (int f = 0; f < m; f++)
            {
                float s = (f + 0.5f) / EdgeUp - 0.5f;
                int i = Mathf.FloorToInt(s);
                float t = s - i, t2 = t * t, t3 = t2 * t;
                wt[f * 4] = 0.5f * (-t + 2f * t2 - t3);
                wt[f * 4 + 1] = 0.5f * (2f - 5f * t2 + 3f * t3);
                wt[f * 4 + 2] = 0.5f * (t + 4f * t2 - 3f * t3);
                wt[f * 4 + 3] = 0.5f * (-t2 + t3);
                for (int k = 0; k < 4; k++)
                {
                    idx[f * 4 + k] = i - 1 + k;
                }
            }
        }

        // A Gaussian blur of sigma pixels, rows then columns, edges held.
        private static float[] Blur(float[] v, int w, int h, float sigma)
        {
            int r = Mathf.CeilToInt(sigma * 3f);
            float[] k = new float[2 * r + 1];
            float sum = 0f;
            for (int i = -r; i <= r; i++)
            {
                k[i + r] = Mathf.Exp(-0.5f * (i / sigma) * (i / sigma));
                sum += k[i + r];
            }
            for (int i = 0; i < k.Length; i++)
            {
                k[i] /= sum;
            }
            float[] tmp = new float[v.Length], outV = new float[v.Length];
            for (int y = 0; y < h; y++)
            {
                for (int x = 0; x < w; x++)
                {
                    float s = 0f;
                    for (int i = -r; i <= r; i++)
                    {
                        s += k[i + r] * v[y * w + Mathf.Clamp(x + i, 0, w - 1)];
                    }
                    tmp[y * w + x] = s;
                }
            }
            for (int y = 0; y < h; y++)
            {
                for (int x = 0; x < w; x++)
                {
                    float s = 0f;
                    for (int i = -r; i <= r; i++)
                    {
                        s += k[i + r] * tmp[Mathf.Clamp(y + i, 0, h - 1) * w + x];
                    }
                    outV[y * w + x] = s;
                }
            }
            return outV;
        }

        // Squared distance from each pixel of the given side (fromInside: the inside ones) to the nearest pixel of the
        // other, exact (Felzenszwalb and Huttenlocher's two passes); the other side's own pixels get 0.
        private static float[] SquaredDistances(bool[] inside, int w, int h, bool fromInside)
        {
            const float Far = 1e12f;
            float[] f = new float[w * h];
            for (int i = 0; i < f.Length; i++)
            {
                f[i] = inside[i] == fromInside ? Far : 0f;
            }
            int most = Math.Max(w, h);
            float[] line = new float[most], outLine = new float[most], z = new float[most + 1];
            int[] vIdx = new int[most];
            for (int x = 0; x < w; x++)
            {
                for (int y = 0; y < h; y++)
                {
                    line[y] = f[y * w + x];
                }
                Dt1(line, h, outLine, vIdx, z);
                for (int y = 0; y < h; y++)
                {
                    f[y * w + x] = outLine[y];
                }
            }
            for (int y = 0; y < h; y++)
            {
                Array.Copy(f, y * w, line, 0, w);
                Dt1(line, w, outLine, vIdx, z);
                Array.Copy(outLine, 0, f, y * w, w);
            }
            return f;
        }

        private static void Dt1(float[] f, int n, float[] d, int[] v, float[] z)
        {
            int k = 0;
            v[0] = 0;
            z[0] = float.NegativeInfinity;
            z[1] = float.PositiveInfinity;
            for (int q = 1; q < n; q++)
            {
                float s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2f * q - 2f * v[k]);
                while (s <= z[k])
                {
                    k--;
                    s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2f * q - 2f * v[k]);
                }
                k++;
                v[k] = q;
                z[k] = s;
                z[k + 1] = float.PositiveInfinity;
            }
            k = 0;
            for (int q = 0; q < n; q++)
            {
                while (z[k + 1] < q)
                {
                    k++;
                }
                d[q] = (q - v[k]) * (q - v[k]) + f[v[k]];
            }
        }

        private static byte Encode(float distance)
        {
            return (byte)Mathf.RoundToInt(255f * Mathf.Clamp01(0.5f + distance / (2f * EdgeSpread)));
        }

        // The art's colour carried out from its solid texels over the clear ones round them (four texels), so an edge
        // moved out or filtered takes the art's colour, not a clear texel's.
        private static Color32[] CarryColour(Color32[] px, int n)
        {
            Color32[] outPx = (Color32[])px.Clone();
            bool[] has = new bool[n * n];
            for (int i = 0; i < has.Length; i++)
            {
                has[i] = px[i].a >= 128;
            }
            int x0 = n, y0 = n, x1 = -1, y1 = -1;
            for (int i = 0; i < has.Length; i++)
            {
                if (has[i])
                {
                    x0 = Math.Min(x0, i % n);
                    x1 = Math.Max(x1, i % n);
                    y0 = Math.Min(y0, i / n);
                    y1 = Math.Max(y1, i / n);
                }
            }
            if (x1 < 0)
            {
                return outPx;
            }
            x0 = Math.Max(0, x0 - 4);
            y0 = Math.Max(0, y0 - 4);
            x1 = Math.Min(n - 1, x1 + 4);
            y1 = Math.Min(n - 1, y1 + 4);
            for (int pass = 0; pass < 4; pass++)
            {
                bool[] next = (bool[])has.Clone();
                for (int y = y0; y <= y1; y++)
                {
                    for (int x = x0; x <= x1; x++)
                    {
                        int i = y * n + x;
                        if (has[i])
                        {
                            continue;
                        }
                        int r = 0, g = 0, b = 0, count = 0;
                        for (int k = 0; k < 4; k++)
                        {
                            int xx = x + (k == 0 ? 1 : k == 1 ? -1 : 0), yy = y + (k == 2 ? 1 : k == 3 ? -1 : 0);
                            if (xx < 0 || yy < 0 || xx >= n || yy >= n || !has[yy * n + xx])
                            {
                                continue;
                            }
                            Color32 c = outPx[yy * n + xx];
                            r += c.r;
                            g += c.g;
                            b += c.b;
                            count++;
                        }
                        if (count > 0)
                        {
                            outPx[i] = new Color32((byte)(r / count), (byte)(g / count), (byte)(b / count), px[i].a);
                            next[i] = true;
                        }
                    }
                }
                has = next;
            }
            return outPx;
        }

        // A grey mask's copy's texels (the lid cover's), kept for CoverMask to lay a furred pawn's coat into.
        private static readonly Dictionary<Texture, Color32[]> greyMaskTexels = new Dictionary<Texture, Color32[]>();

        private static Texture EdgeTexture(Color32[] px, int n, byte kind, string name, bool keep = true)
        {
            Color32 mark = new Color32(255, 0, kind, 0);
            px[0] = mark;
            px[n - 1] = mark;
            px[(n - 1) * n] = mark;
            px[n * n - 1] = mark;
            Texture2D t = new Texture2D(n, n, TextureFormat.RGBA32, true);
            t.name = name;
            t.wrapMode = TextureWrapMode.Clamp;
            t.filterMode = FilterMode.Trilinear;
            t.SetPixels32(px);
            t.Apply(true, true);
            if (keep && (kind == EdgeGreyMask || kind == EdgeGreyMaskSoft))
            {
                greyMaskTexels[t] = px;
            }
            return t;
        }
    }
}
