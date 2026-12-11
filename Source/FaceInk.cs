using System;
using System.Collections.Generic;
using IsoRim;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Bolder face lines (the boldFaceLines mod option): the chibi's outline is several pixels wide, and next to it Facial
    // Animation's lashes and brows, drawn for a small 2D head, looked faint and thin, the face plain beside the
    // body. Each such texture (the lids' and brows' art, and the lid cover's mask, which
    // carries the upper lashes) is copied once with its dark strokes grown by LineGrow of its width: every pixel within
    // that of a dark one (luminance under InkLum, solid from InkSolidA) takes its colour, eased over the last pixel so the
    // edge stays smooth; a colour texture's alpha grows with it, a mask keeps its own (its alpha is the eye's shape). Light
    // art (the whites, highlights, irises' colour) is left alone. Drawing only; the mods' own textures are untouched.
    public static partial class FaceLayers
    {
        private const float LineGrow = 0.0025f;   // of the texture's width (about 1.3 pixels at the 512 it is read at)
        private const float InkLum = 0.3f;
        private const float InkSolidA = 0.4f;
        private const int InkReadMost = 512;

        private static readonly Dictionary<(Texture, bool), Texture> thickened = new Dictionary<(Texture, bool), Texture>();

        internal static bool BoldFaceLines { get { return SettingsMod.Settings == null || SettingsMod.Settings.boldFaceLines; } }

        // Whether a layer's art is lines to thicken: the lids' (Basic, Bottom) and the brows', not covers. Not the mouths
        // (Maru, 2026-12-08: thickened, a small mouth turned into a blob).
        internal static bool HasLines(string kind, string layer)
        {
            if (layer != null && layer.Contains("Cover"))
            {
                return false;
            }
            return kind == "LidControllerComp" || kind == "BrowControllerComp";
        }

        // The texture with its dark strokes grown (mask: a mask whose alpha is kept); as it is with the option off, or if
        // it can't be read.
        internal static Texture Thicker(Texture tex, bool mask = false)
        {
            Texture edges = EdgeField(tex, mask, BoldFaceLines);   // with sharper face art: the lines as a distance field (FaceEdges.cs)
            if (edges != null)
            {
                return edges;
            }
            if (tex == null || !BoldFaceLines || tex.width < 16)
            {
                return tex;
            }
            Texture made;
            if (thickened.TryGetValue((tex, mask), out made))
            {
                return made ?? tex;
            }
            made = null;
            try
            {
                // Always read at 512: grown at a 128-pixel texture's own size, the lines came out blocky blobs.
                int n = InkReadMost;
                Color32[] px = Api.ReadSpritePixels(tex, n);
                if (px != null && px.Length >= n * n)
                {
                    made = Grown(px, n, mask, tex.name);
                }
            }
            catch (Exception e)
            {
                Log.WarningOnce(Tag + "couldn't draw the face lines of " + tex.name + " bolder: " + e.Message, 73190545);
            }
            thickened[(tex, mask)] = made;
            return made ?? tex;
        }

        private static Texture Grown(Color32[] px, int n, bool mask, string name)
        {
            float reach = LineGrow * n;
            int r = Mathf.CeilToInt(reach);
            bool[] ink = new bool[n * n];
            bool any = false;
            for (int i = 0; i < ink.Length; i++)
            {
                Color32 p = px[i];
                float lum = (0.3f * p.r + 0.59f * p.g + 0.11f * p.b) / 255f;
                ink[i] = p.a >= InkSolidA * 255f && lum < InkLum;
                any |= ink[i];
            }
            if (!any)
            {
                return null;
            }
            Color32[] outPx = (Color32[])px.Clone();
            for (int y = 0; y < n; y++)
            {
                for (int x = 0; x < n; x++)
                {
                    int at = y * n + x;
                    if (ink[at] || (mask && px[at].a == 0))
                    {
                        continue;
                    }
                    // The nearest ink within reach.
                    float best = float.MaxValue;
                    int from = -1;
                    for (int dy = -r; dy <= r; dy++)
                    {
                        int yy = y + dy;
                        if (yy < 0 || yy >= n)
                        {
                            continue;
                        }
                        for (int dx = -r; dx <= r; dx++)
                        {
                            int xx = x + dx;
                            if (xx < 0 || xx >= n || !ink[yy * n + xx])
                            {
                                continue;
                            }
                            float d = dx * dx + dy * dy;
                            if (d < best)
                            {
                                best = d;
                                from = yy * n + xx;
                            }
                        }
                    }
                    if (from < 0)
                    {
                        continue;
                    }
                    float w = Mathf.Clamp01(reach + 0.5f - Mathf.Sqrt(best));
                    if (w <= 0f)
                    {
                        continue;
                    }
                    Color32 own = px[at], dark = px[from];
                    // A clear pixel's colour is meaningless: it takes the ink's outright, only its alpha eases.
                    float mixw = mask || own.a > 8 ? w : 1f;
                    outPx[at] = new Color32(
                        (byte)Mathf.RoundToInt(Mathf.Lerp(own.r, dark.r, mixw)),
                        (byte)Mathf.RoundToInt(Mathf.Lerp(own.g, dark.g, mixw)),
                        (byte)Mathf.RoundToInt(Mathf.Lerp(own.b, dark.b, mixw)),
                        mask ? own.a : (byte)Mathf.Max(own.a, Mathf.RoundToInt(dark.a * w)));
                }
            }
            Texture2D t = new Texture2D(n, n, TextureFormat.RGBA32, true);
            t.name = "Marus_bold_" + name;
            t.wrapMode = TextureWrapMode.Clamp;
            t.filterMode = FilterMode.Trilinear;
            t.SetPixels32(outPx);   // rows bottom first, as read
            t.Apply(true, true);
            return t;
        }

        // ---- The lid's shadow on the iris (the irisShadow option, "Iris shadow"): anime eyes are drawn with the top of
        // the iris darker, in the upper lid's shade, which made Facial Animation's look flat on the chibi. Each eyeball's
        // art (the iris, moved as the eye looks) is copied once with every iris (a piece of solid art) darkened across its
        // top IrisShadeShare of its height, IrisShadeMost at its top edge, easing to none.
        private const float IrisShadeShare = 0.45f;
        private const float IrisShadeMost = 0.5f;
        private static readonly Dictionary<Texture, Texture> irisShaded = new Dictionary<Texture, Texture>();

        // Development: M3AT_NO_IRIS_SHADE leaves the irises as drawn, for before and after pictures.
        private static readonly bool NoIrisShade = LaunchEnv.Get("M3AT_NO_IRIS_SHADE") != null;

        // The irisShadow option ("Iris shadow").
        internal static bool IrisShadowOn { get { return SettingsMod.Settings == null || SettingsMod.Settings.irisShadow; } }

        internal static bool IsIris(string kind, string layer)
        {
            return kind == "EyeballControllerComp" && layer != null && layer.EndsWith("Basic", StringComparison.Ordinal) && layer != "Basic";
        }

        internal static Texture IrisShaded(Texture tex)
        {
            if (tex == null || !IrisShadowOn || tex.width < 16 || NoIrisShade)
            {
                return tex;
            }
            Texture made;
            if (irisShaded.TryGetValue(tex, out made))
            {
                return made ?? tex;
            }
            made = null;
            try
            {
                int n = InkReadMost;
                Color32[] px = Api.ReadSpritePixels(tex, n);
                if (px != null && px.Length >= n * n)
                {
                    made = ShadeIrises(px, n, tex.name);
                }
            }
            catch (Exception e)
            {
                Log.WarningOnce(Tag + "couldn't shade the irises of " + tex.name + ": " + e.Message, 73190546);
            }
            irisShaded[tex] = made;
            return made ?? tex;
        }

        private static Texture ShadeIrises(Color32[] px, int n, string name)
        {
            // The pieces of solid art, each with its rows' range (rows bottom first, so its top is its highest row).
            int[] piece = new int[n * n];
            List<int> top = new List<int>(), bottom = new List<int>();
            Stack<int> todo = new Stack<int>();
            for (int i = 0; i < piece.Length; i++)
            {
                if (piece[i] != 0 || px[i].a < 128)
                {
                    continue;
                }
                int id = top.Count + 1;
                int hi = i / n, lo = i / n;
                piece[i] = id;
                todo.Push(i);
                while (todo.Count > 0)
                {
                    int at = todo.Pop(), x = at % n, y = at / n;
                    hi = Math.Max(hi, y);
                    lo = Math.Min(lo, y);
                    for (int k = 0; k < 4; k++)
                    {
                        int xx = x + (k == 0 ? 1 : k == 1 ? -1 : 0), yy = y + (k == 2 ? 1 : k == 3 ? -1 : 0);
                        if (xx < 0 || yy < 0 || xx >= n || yy >= n)
                        {
                            continue;
                        }
                        int j = yy * n + xx;
                        if (piece[j] == 0 && px[j].a >= 128)
                        {
                            piece[j] = id;
                            todo.Push(j);
                        }
                    }
                }
                top.Add(hi);
                bottom.Add(lo);
            }
            if (top.Count == 0)
            {
                return null;
            }
            Color32[] outPx = (Color32[])px.Clone();
            for (int i = 0; i < px.Length; i++)
            {
                int id = piece[i];
                if (id == 0)
                {
                    continue;
                }
                float height = Mathf.Max(1f, top[id - 1] - bottom[id - 1]);
                float fromTop = (top[id - 1] - i / n) / height;   // 0 at the iris's top, 1 at its bottom
                float shade = IrisShadeMost * (1f - Mathf.SmoothStep(0f, 1f, fromTop / IrisShadeShare));
                if (shade <= 0f)
                {
                    continue;
                }
                Color32 p = px[i];
                outPx[i] = new Color32((byte)(p.r * (1f - shade)), (byte)(p.g * (1f - shade)), (byte)(p.b * (1f - shade)), p.a);
            }
            Texture2D t = new Texture2D(n, n, TextureFormat.RGBA32, true);
            t.name = "Marus_iris_" + name;
            t.wrapMode = TextureWrapMode.Clamp;
            t.filterMode = FilterMode.Trilinear;
            t.SetPixels32(outPx);
            t.Apply(true, true);
            return t;
        }
    }
}
