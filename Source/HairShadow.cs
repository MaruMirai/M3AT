using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // The hair's shadow on the face, as anime art draws it: a band of darker, rosier skin just under the fringe and beside
    // the locks as the camera sees them, so the hair sits on the head instead of looking stamped onto it.
    //
    // A light fixed to the head (a sun above, or straight in front) does not do it: the chibi's fringe stands some 0.07
    // cells off the forehead, so from a light above it the whole face was in shade, and the band a light in front gives
    // is seen from the game's high camera only as far as it peeks out under the fringe, which depends on the camera. So
    // the light is put just above the camera, wherever that is, as an artist draws it (ShadowLift): the band is always seen
    // under the hair's edge, about as deep as the hair stands off the skin.
    //
    // Worked out once per hair and body shape (the hair's PieceShape): a small depth picture in the face patch's own
    // layout (its texture places are a projection from the front), holding at each texel the face's depth and the front
    // and back of any hair in front of it (its triangles cut by its image's alpha, as the hair is drawn). The face shader
    // (MarusFace.frag.glsl, mode 8) steps from each point of the face toward the light through it and shades the point if
    // it passes through hair. Drawn on the patch as the flat beard is (FaceLayers.DrawShadow), over the face layers. Under
    // a hat that cuts the hair, the cut hair's own (WornHair).
    public sealed partial class SkinnedFigure
    {
        // Whether to draw it (the hairShadow option, "Hair shadow on the face").
        public static bool HairShadowOn { get { return SettingsMod.Settings == null || SettingsMod.Settings.hairShadow; } }
        // Texels across the depth picture, in the face's layout (Facial Animation's art is 128 across the head).
        private const int ShadowMapSize = 512;
        // Cells of depth past the face's front the hair has to be to count as in front of it (back hair is behind).
        private const float ShadowInFront = 0.005f;

        private readonly Dictionary<PieceShape, ShadowMap> hairShadows = new Dictionary<PieceShape, ShadowMap>();

        // A hair's depth picture and how its texels map to the figure's model space.
        internal sealed class ShadowMap
        {
            public Material material;
            public float uPerCell, vPerCell;   // texture places per cell along the model's x and y (from the face patch)
            public float zLow, zStep;          // the depth stored as 1 + (z - zLow) / zStep, 0 none
        }

        // Draws the hair's shadow on the face as DrawHair last drew the hair (nothing if it drew none this frame).
        public void DrawHairShadow(Posed p, Vector3 position, float yaw, float size, Color skin)
        {
            if (!HairShadowOn || p.face == null || p.hairShown == null || p.hairShownPiece == null)
            {
                return;
            }
            ShadowMap map;
            if (!hairShadows.TryGetValue(p.hairShown, out map))
            {
                map = null;
                try
                {
                    map = HairShadowMap(p.hairShownPiece, p.hairShown, p.shape);
                }
                catch (Exception e)
                {
                    Log.ErrorOnce(Tag + "couldn't work out the hair's shadow on the face, it is left off: " + e, 0x4d334853);
                }
                hairShadows[p.hairShown] = map;
            }
            if (map != null && map.material != null)
            {
                FaceLayers.DrawShadow(p.face, map.material, skin, position, yaw, size,
                    new Vector4(map.uPerCell, map.vPerCell, map.zLow, map.zStep));
            }
        }

        // The depth picture (null with no face patch): r 255 where there is hair in front of the face, g its depth nearest
        // the face, b its depth furthest out, a the face's depth (0 off the face). Rows bottom first, as a texture's pixels are.
        private ShadowMap HairShadowMap(Piece hair, PieceShape hairShape, Shape shape)
        {
            Vector3[] face = shape.faceRest;
            if (face == null || faceUvs == null || faceTris == null || hair.uvs == null || face.Length != faceUvs.Length)
            {
                return null;
            }
            List<Vector2> placed = FaceLayers.PatchPlaces(faceUvs);
            // The patch's texture places are a projection from the front: u = a x + b, v = c y + d. Fitted on this shape's
            // patch, so the body's keys come out right.
            float a, b, c, d;
            Fit(face, placed, 0, out a, out b);
            Fit(face, placed, 1, out c, out d);
            if (Mathf.Abs(a) < 1e-4f || Mathf.Abs(c) < 1e-4f)
            {
                return null;
            }
            Vector3[] hv = hairShape.rest;
            int n = ShadowMapSize;
            float[] faceZ = new float[n * n], hairIn = new float[n * n], hairOut = new float[n * n];
            for (int i = 0; i < faceZ.Length; i++)
            {
                faceZ[i] = float.NaN;
                hairIn[i] = float.MaxValue;
                hairOut[i] = float.MinValue;
            }
            // The face first: its front-most depth at each texel (the patch turns under at the chin and nose).
            for (int k = 0; k + 2 < faceTris.Length; k += 3)
            {
                int ia = faceTris[k], ib = faceTris[k + 1], ic = faceTris[k + 2];
                Vector3 pa = new Vector3(placed[ia].x * n, placed[ia].y * n, face[ia].z), pb = new Vector3(placed[ib].x * n, placed[ib].y * n, face[ib].z),
                    pc = new Vector3(placed[ic].x * n, placed[ic].y * n, face[ic].z);
                Raster(pa, pb, pc, n, 0.05f, (at, z, wa, wb, wc) =>
                {
                    if (float.IsNaN(faceZ[at]) || z > faceZ[at])
                    {
                        faceZ[at] = z;
                    }
                });
            }
            WallAtlas atlas = hair.wallAtlas;
            int[] tris = hair.tris;
            Vector2[] uvs = hair.uvs;
            for (int k = 0; k + 2 < tris.Length; k += 3)
            {
                int ia = tris[k], ib = tris[k + 1], ic = tris[k + 2];
                Vector3 pa = new Vector3((a * hv[ia].x + b) * n, (c * hv[ia].y + d) * n, hv[ia].z), pb = new Vector3((a * hv[ib].x + b) * n, (c * hv[ib].y + d) * n, hv[ib].z),
                    pc = new Vector3((a * hv[ic].x + b) * n, (c * hv[ic].y + d) * n, hv[ic].z);
                Raster(pa, pb, pc, n, 0f, (at, z, wa, wb, wc) =>
                {
                    if (!float.IsNaN(faceZ[at]) && z < faceZ[at] + ShadowInFront)
                    {
                        return;   // behind the face (the back hair) or at it
                    }
                    if (atlas != null && !atlas.Art(wa * uvs[ia] + wb * uvs[ib] + wc * uvs[ic]))
                    {
                        return;   // cut by the image's alpha, as the hair is drawn
                    }
                    hairIn[at] = Mathf.Min(hairIn[at], z);
                    hairOut[at] = Mathf.Max(hairOut[at], z);
                });
            }
            SmoothOutline(hairIn, hairOut, n);
            float zLow = float.MaxValue, zHigh = float.MinValue;
            for (int i = 0; i < faceZ.Length; i++)
            {
                if (!float.IsNaN(faceZ[i]))
                {
                    zLow = Mathf.Min(zLow, faceZ[i]);
                    zHigh = Mathf.Max(zHigh, faceZ[i]);
                }
                if (hairOut[i] > float.MinValue)
                {
                    zLow = Mathf.Min(zLow, hairIn[i]);
                    zHigh = Mathf.Max(zHigh, hairOut[i]);
                }
            }
            if (zLow > zHigh)
            {
                return null;
            }
            float zStep = Mathf.Max((zHigh - zLow) / 253f, 1e-5f);
            Color32[] px = new Color32[n * n];
            for (int i = 0; i < px.Length; i++)
            {
                bool hairHere = hairOut[i] > float.MinValue;
                px[i] = new Color32(hairHere ? (byte)255 : (byte)0, hairHere ? Code(hairIn[i], zLow, zStep) : (byte)0,
                    hairHere ? Code(hairOut[i], zLow, zStep) : (byte)0, float.IsNaN(faceZ[i]) ? (byte)0 : Code(faceZ[i], zLow, zStep));
            }
            if (LaunchEnv.Get("M3AT_SHADOW_DUMP") != null)
            {
                DumpMap(px, n, LaunchEnv.Get("M3AT_SHADOW_DUMP"), hair.name + "_" + hairShadows.Count);
            }
            Texture2D texture = new Texture2D(n, n, TextureFormat.RGBA32, false);
            texture.name = "Marus_hair_shadow_" + hair.name;
            texture.wrapMode = TextureWrapMode.Clamp;
            texture.filterMode = FilterMode.Point;   // depths: read as they are, never blended
            texture.SetPixels32(px);
            texture.Apply(false, true);
            return new ShadowMap { material = FaceLayers.ShadowMaterial(texture), uPerCell = a, vPerCell = c, zLow = zLow, zStep = zStep };
        }

        // Texels (of the 512 across) the hair's outline is smoothed over (SmoothOutline).
        private const int OutlineSmooth = 5;

        // The hair's outline as the depth picture holds it, smoothed: the hair is cut by its image's alpha, strand by strand,
        // and its shadow showed every gap and stray tip as a ragged, stepped edge, where a drawn shadow has a clean one. The
        // outline is blurred over OutlineSmooth texels and cut again at half (small holes fill, thin spikes and specks go,
        // corners round). A texel the smoothing adds takes the nearest hair's depths (the front and back of the hair within
        // that reach), so it shades as the hair beside it.
        private static void SmoothOutline(float[] hairIn, float[] hairOut, int n)
        {
            int r = OutlineSmooth;
            float[] there = new float[n * n];
            for (int i = 0; i < there.Length; i++)
            {
                there[i] = hairOut[i] > float.MinValue ? 1f : 0f;
            }
            float[] blurred = BoxBlur(BoxBlur(there, n, r), n, r);   // twice: about a Gaussian
            // The hair's depths spread over the reach: the nearest front and the furthest back round each texel.
            float[] nearIn = (float[])hairIn.Clone(), farOut = (float[])hairOut.Clone();
            for (int pass = 0; pass < 2; pass++)
            {
                float[] a = (float[])nearIn.Clone(), b = (float[])farOut.Clone();
                for (int y = 0; y < n; y++)
                {
                    for (int x = 0; x < n; x++)
                    {
                        float lo = float.MaxValue, hi = float.MinValue;
                        for (int d = -r; d <= r; d++)
                        {
                            int xx = pass == 0 ? x + d : x, yy = pass == 0 ? y : y + d;
                            if (xx < 0 || yy < 0 || xx >= n || yy >= n)
                            {
                                continue;
                            }
                            lo = Mathf.Min(lo, a[yy * n + xx]);
                            hi = Mathf.Max(hi, b[yy * n + xx]);
                        }
                        nearIn[y * n + x] = lo;
                        farOut[y * n + x] = hi;
                    }
                }
            }
            for (int i = 0; i < there.Length; i++)
            {
                bool keep = blurred[i] >= 0.5f;
                if (!keep)
                {
                    hairIn[i] = float.MaxValue;
                    hairOut[i] = float.MinValue;
                }
                else if (hairOut[i] == float.MinValue && farOut[i] > float.MinValue)
                {
                    hairIn[i] = nearIn[i];
                    hairOut[i] = farOut[i];
                }
            }
        }

        // A box blur of radius r across then down (an n square).
        private static float[] BoxBlur(float[] v, int n, int r)
        {
            float[] across = new float[v.Length], down = new float[v.Length];
            float w = 1f / (2 * r + 1);
            for (int y = 0; y < n; y++)
            {
                float sum = 0f;
                for (int x = -r; x <= r; x++)
                {
                    sum += v[y * n + Mathf.Clamp(x, 0, n - 1)];
                }
                for (int x = 0; x < n; x++)
                {
                    across[y * n + x] = sum * w;
                    sum += v[y * n + Mathf.Min(x + r + 1, n - 1)] - v[y * n + Mathf.Max(x - r, 0)];
                }
            }
            for (int x = 0; x < n; x++)
            {
                float sum = 0f;
                for (int y = -r; y <= r; y++)
                {
                    sum += across[Mathf.Clamp(y, 0, n - 1) * n + x];
                }
                for (int y = 0; y < n; y++)
                {
                    down[y * n + x] = sum * w;
                    sum += across[Mathf.Min(y + r + 1, n - 1) * n + x] - across[Mathf.Max(y - r, 0) * n + x];
                }
            }
            return down;
        }

        private static byte Code(float z, float zLow, float zStep)
        {
            return (byte)Mathf.Clamp(1 + Mathf.RoundToInt((z - zLow) / zStep), 1, 255);
        }

        // Least squares for one axis: placed[i][axis] = slope * face[i][axis] + offset.
        private static void Fit(Vector3[] face, List<Vector2> placed, int axis, out float slope, out float offset)
        {
            double sx = 0, sy = 0, sxx = 0, sxy = 0;
            int count = face.Length;
            for (int i = 0; i < count; i++)
            {
                double x = axis == 0 ? face[i].x : face[i].y, y = axis == 0 ? placed[i].x : placed[i].y;
                sx += x;
                sy += y;
                sxx += x * x;
                sxy += x * y;
            }
            double den = count * sxx - sx * sx;
            slope = den != 0 ? (float)((count * sxy - sx * sy) / den) : 0f;
            offset = count > 0 ? (float)((sy - slope * sx) / count) : 0f;
        }

        private delegate void TexelVisit(int at, float z, float wa, float wb, float wc);

        // Visits the texels of an n square whose middles a triangle (x, y in texels, z its depth) covers, grown by slack of
        // its barycentric weights.
        private static void Raster(Vector3 pa, Vector3 pb, Vector3 pc, int n, float slack, TexelVisit visit)
        {
            float area = (pb.x - pa.x) * (pc.y - pa.y) - (pc.x - pa.x) * (pb.y - pa.y);
            if (Mathf.Abs(area) < 1e-6f)
            {
                return;
            }
            int x0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(pa.x, Mathf.Min(pb.x, pc.x)) - 1f));
            int x1 = Mathf.Min(n - 1, Mathf.CeilToInt(Mathf.Max(pa.x, Mathf.Max(pb.x, pc.x)) + 1f));
            int y0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(pa.y, Mathf.Min(pb.y, pc.y)) - 1f));
            int y1 = Mathf.Min(n - 1, Mathf.CeilToInt(Mathf.Max(pa.y, Mathf.Max(pb.y, pc.y)) + 1f));
            for (int y = y0; y <= y1; y++)
            {
                for (int x = x0; x <= x1; x++)
                {
                    float px = x + 0.5f, py = y + 0.5f;
                    float wa = ((pb.x - px) * (pc.y - py) - (pc.x - px) * (pb.y - py)) / area;
                    float wb = ((pc.x - px) * (pa.y - py) - (pa.x - px) * (pc.y - py)) / area;
                    float wc = 1f - wa - wb;
                    if (wa < -slack || wb < -slack || wc < -slack)
                    {
                        continue;
                    }
                    visit(y * n + x, wa * pa.z + wb * pb.z + wc * pc.z, wa, wb, wc);
                }
            }
        }

        // Development (M3AT_SHADOW_DUMP=<folder>): the depth picture as a PPM (top row first): red the hair's near depth,
        // green the face's, blue where there is hair.
        private static void DumpMap(Color32[] px, int size, string folder, string name)
        {
            System.IO.Directory.CreateDirectory(folder);
            byte[] head = System.Text.Encoding.ASCII.GetBytes("P6\n" + size + " " + size + "\n255\n");
            byte[] body = new byte[size * size * 3];
            for (int r = 0; r < size; r++)
            {
                for (int i = 0; i < size; i++)
                {
                    Color32 c = px[r * size + i];
                    int o = ((size - 1 - r) * size + i) * 3;
                    body[o] = c.g;
                    body[o + 1] = c.a;
                    body[o + 2] = c.r;
                }
            }
            using (System.IO.FileStream f = System.IO.File.Create(System.IO.Path.Combine(folder, name.Replace('/', '_') + ".ppm")))
            {
                f.Write(head, 0, head.Length);
                f.Write(body, 0, body.Length);
            }
        }
    }
}
