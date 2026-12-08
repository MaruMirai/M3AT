using System.Collections.Generic;
using IsoRim;
using UnityEngine;
using Verse;

namespace M3AT
{
    // The grip tool's picture of a weapon drawn as IsoRim's 3D model (Maru, 2026-12-08: the window showed the sprite, which
    // a model can differ from), drawn here on the CPU once per weapon: its faces laid into the art's square as the game
    // fits it (ArtTrisOf, the same 0..1 places on the art the spots are), seen from the art's front (the nearer face, the
    // smaller z, wins), each face its colour as the game draws it (FaceColours) lit from the upper left, with a dark
    // outline round it and thin lines where faces meet sharply; as the grip review page (anim_scripts/grip_review.py's
    // drawModel) draws it. A click on it is a place on the art, as on the sprite.
    public static partial class WalkFigures
    {
        private const int PictureSize = 512;   // pixels along the picture's longer side (drawn at about 312 in the window)
        private static readonly Vector3 PictureLight = new Vector3(-0.35f, 0.6f, 0.72f).normalized;   // the page's L

        private sealed class Picture
        {
            public Texture2D tex;
            public Color32 tint;
        }

        private static readonly Dictionary<WeaponFit.Hold, Picture> pictures = new Dictionary<WeaponFit.Hold, Picture>();

        // Whether the game draws this weapon as its 3D model now (so the grip tool shows the model by default).
        internal static bool DrawnAsModel(Thing weapon)
        {
            return weapon != null && !AsSlab(weapon);
        }

        // The picture of a weapon's model at the art's shape (its drawSize, x by y); null for one drawn as its sprite.
        internal static Texture2D ModelPicture(Thing weapon, Vector2 shape)
        {
            ThingModelInfo info;
            WeaponFit.Hold h;
            if (weapon == null || !HeldModel(weapon, out info, out h))
            {
                return null;
            }
            Color32 tint = weapon.DrawColor;
            Picture pic;
            if (pictures.TryGetValue(h, out pic) && pic.tint.r == tint.r && pic.tint.g == tint.g && pic.tint.b == tint.b)
            {
                return pic.tex;
            }
            Texture2D tex = null;
            try
            {
                tex = DrawPicture(ArtTrisOf(weapon), FaceColours(info.Model, weapon.DrawColor), shape);
            }
            catch (System.Exception e)
            {
                Log.WarningOnce(Tag + "drawing the grip tool's picture of " + weapon.def.defName + "'s model failed, its sprite is shown: " + e.Message,
                    weapon.def.shortHash ^ 0x3d71);
            }
            if (pic != null && pic.tex != null && pic.tex != tex)
            {
                Object.Destroy(pic.tex);
            }
            pictures[h] = new Picture { tex = tex, tint = tint };
            return tex;
        }

        private static Texture2D DrawPicture(Vector3[] P, List<Color32> cols, Vector2 shape, bool readable = false)
        {
            if (P == null || P.Length < 3)
            {
                return null;
            }
            float most = Mathf.Max(shape.x, shape.y, 1e-4f);
            int W = Mathf.Max(8, Mathf.RoundToInt(PictureSize * shape.x / most)), H = Mathf.Max(8, Mathf.RoundToInt(PictureSize * shape.y / most));
            int n = P.Length / 3;
            float[] depth = new float[W * H];
            int[] face = new int[W * H];
            for (int i = 0; i < depth.Length; i++)
            {
                depth[i] = float.MaxValue;
                face[i] = -1;
            }
            Vector3[] normal = new Vector3[n];
            Color32[] shade = new Color32[n];
            for (int f = 0; f < n; f++)
            {
                Vector3 a = P[3 * f], b = P[3 * f + 1], c = P[3 * f + 2];
                Vector3 nn = Vector3.Cross(b - a, c - a);
                nn = nn.sqrMagnitude > 1e-20f ? nn.normalized : Vector3.forward;
                normal[f] = nn;
                // (both sides lit: the soup's winding isn't trusted; turned toward the viewer, as the page does)
                Vector3 toward = nn.z < 0f ? -nn : nn;
                float lit = 0.55f + 0.45f * Mathf.Max(0f, Vector3.Dot(toward, PictureLight));
                Color32 col = f < cols.Count ? cols[f] : new Color32(190, 190, 196, 255);
                shade[f] = new Color32((byte)Mathf.Min(255, col.r * lit), (byte)Mathf.Min(255, col.g * lit), (byte)Mathf.Min(255, col.b * lit), 255);

                // into pixels: x, y -0.5..0.5 across the art (y up, as the texture's rows); each pixel's middle tested
                float ax = (a.x + 0.5f) * W, ay = (a.y + 0.5f) * H, bx = (b.x + 0.5f) * W, by = (b.y + 0.5f) * H, cx = (c.x + 0.5f) * W, cy = (c.y + 0.5f) * H;
                float area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
                if (Mathf.Abs(area) < 1e-6f)
                {
                    continue;
                }
                int x0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(ax, Mathf.Min(bx, cx)))), x1 = Mathf.Min(W - 1, Mathf.CeilToInt(Mathf.Max(ax, Mathf.Max(bx, cx))));
                int y0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(ay, Mathf.Min(by, cy)))), y1 = Mathf.Min(H - 1, Mathf.CeilToInt(Mathf.Max(ay, Mathf.Max(by, cy))));
                for (int y = y0; y <= y1; y++)
                {
                    float py = y + 0.5f;
                    for (int x = x0; x <= x1; x++)
                    {
                        float px = x + 0.5f;
                        float wa = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area;
                        float wb = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area;
                        float wc = 1f - wa - wb;
                        if (wa < -1e-4f || wb < -1e-4f || wc < -1e-4f)
                        {
                            continue;
                        }
                        float z = wa * a.z + wb * b.z + wc * c.z;
                        int k = y * W + x;
                        if (z < depth[k])
                        {
                            depth[k] = z;
                            face[k] = f;
                        }
                    }
                }
            }

            // Colours, then the lines: the outline just outside the model (a pixel not covered beside one that is) dark;
            // inside it, a step in depth (one part in front of another) dark too, and faces meeting sharply a thin line.
            float zSpan = 0f;
            for (int i = 0; i < P.Length; i++)
            {
                zSpan = Mathf.Max(zSpan, Mathf.Abs(P[i].z));
            }
            float step = Mathf.Max(0.04f * zSpan, 1e-4f);
            Color32 line = new Color32(12, 12, 14, 255);
            Color32[] px_ = new Color32[W * H];
            for (int y = 0; y < H; y++)
            {
                for (int x = 0; x < W; x++)
                {
                    int k = y * W + x;
                    int f = face[k];
                    if (f < 0)
                    {
                        bool beside = false;
                        for (int dy = -1; dy <= 1 && !beside; dy++)
                        {
                            for (int dx = -1; dx <= 1 && !beside; dx++)
                            {
                                int xx = x + dx, yy = y + dy;
                                beside = xx >= 0 && yy >= 0 && xx < W && yy < H && face[yy * W + xx] >= 0;
                            }
                        }
                        px_[k] = beside ? line : new Color32(0, 0, 0, 0);
                        continue;
                    }
                    Color32 c = shade[f];
                    float dark = 0f;
                    for (int d = 0; d < 2; d++)
                    {
                        int xx = d == 0 ? x + 1 : x, yy = d == 0 ? y : y + 1;
                        if (xx >= W || yy >= H)
                        {
                            continue;
                        }
                        int g = face[yy * W + xx];
                        if (g < 0 || g == f)
                        {
                            continue;
                        }
                        if (Mathf.Abs(depth[yy * W + xx] - depth[k]) > step)
                        {
                            dark = Mathf.Max(dark, 0.9f);
                        }
                        else if (Mathf.Abs(Vector3.Dot(normal[f], normal[g])) < 0.75f)
                        {
                            dark = Mathf.Max(dark, 0.5f);
                        }
                    }
                    px_[k] = dark > 0f ? Color32.Lerp(c, line, dark) : c;
                }
            }
            Texture2D t = new Texture2D(W, H, TextureFormat.RGBA32, false);
            t.name = "M3AT_GripModelPicture";
            t.wrapMode = TextureWrapMode.Clamp;
            t.filterMode = FilterMode.Bilinear;
            t.SetPixels32(px_);
            t.Apply(false, !readable);
            return t;
        }

#if AUTOTEST
        // The picture as a PNG, for the griptool autotest; null for a weapon drawn as its sprite.
        internal static byte[] AutoModelPicturePng(Thing weapon, Vector2 shape)
        {
            ThingModelInfo info;
            WeaponFit.Hold h;
            if (weapon == null || !HeldModel(weapon, out info, out h))
            {
                return null;
            }
            Texture2D t = DrawPicture(ArtTrisOf(weapon), FaceColours(info.Model, weapon.DrawColor), shape, true);
            if (t == null)
            {
                return null;
            }
            byte[] png = t.EncodeToPNG();
            Object.Destroy(t);
            return png;
        }
#endif

        // A model's faces' colours, in WeaponFit.SoupOf's order (its solid parts, three corners a face): the corners' own
        // colours times the material's, and the material's texture at the face's middle where it has one it can read. tintWith:
        // the colour IsoRim tints its stuff-coloured faces with (the weapon's own, as drawn); white if none. Also for the grip
        // review page's json (WeaponAnchors.cs, AUTOTEST).
        private static List<Color32> FaceColours(IsoRim.ModelHandle m, Color? tintWith = null)
        {
            List<Color32> out_ = new List<Color32>();
            List<IsoRim.FigureMeshPart> parts = new List<IsoRim.FigureMeshPart>();
            IsoRim.Api.ModelParts(m, tintWith ?? Color.white, null, parts);
            foreach (IsoRim.FigureMeshPart part in parts)
            {
                if (part.Outline || part.Mesh == null)
                {
                    continue;
                }
                Mesh mesh = part.Mesh;
                int[] tris = mesh.triangles;
                Color32[] corner = null;
                Vector2[] uv = null;
                try
                {
                    corner = mesh.colors32;
                    uv = mesh.uv;
                }
                catch (System.Exception)
                {
                }
                Color tint = part.Material != null ? part.Material.color : Color.white;
                Texture2D tex = part.Material != null ? part.Material.mainTexture as Texture2D : null;
                for (int k = 0; k + 2 < tris.Length; k += 3)
                {
                    Color c = Color.white;
                    if (corner != null && corner.Length == mesh.vertexCount)
                    {
                        c = ((Color)corner[tris[k]] + (Color)corner[tris[k + 1]] + (Color)corner[tris[k + 2]]) / 3f;
                    }
                    if (tex != null && uv != null && uv.Length == mesh.vertexCount)
                    {
                        try
                        {
                            Vector2 mid = (uv[tris[k]] + uv[tris[k + 1]] + uv[tris[k + 2]]) / 3f;
                            c *= tex.GetPixelBilinear(mid.x, mid.y);
                        }
                        catch (System.Exception)
                        {
                            tex = null;   // not readable: the colours alone
                        }
                    }
                    c *= tint;
                    out_.Add(new Color32((byte)Mathf.Clamp(Mathf.RoundToInt(c.r * 255f), 0, 255), (byte)Mathf.Clamp(Mathf.RoundToInt(c.g * 255f), 0, 255),
                        (byte)Mathf.Clamp(Mathf.RoundToInt(c.b * 255f), 0, 255), 255));
                }
            }
            return out_;
        }

    }
}
