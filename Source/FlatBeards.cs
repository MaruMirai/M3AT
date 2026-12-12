using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;
using IsoRim;

namespace M3AT
{
    // Flat beards painted in our own hand (2026-12-08). The beard's sprites give only its shape. It is painted as a toon
    // beard (strands along the way hair hangs, tufted ends with a rim in a darker tone of the hair, a soft edge where it
    // starts on the cheek, stubble as specks) on a patch of its own: the head's triangles from the jaw round to the
    // ears, laid out round the head. Before this, the sprite itself was laid on the face patch, which drew its black
    // outline as a dark band under the jaw, smeared its streaks sideways where the face turns, and ended short of the
    // ears, so sideburns were cut off there (anim_scripts/beard_paint/ is the prototype; dev_notes/hair.md, Beards).
    internal sealed partial class HairBuilder
    {
        // The patch a painted beard lies on, the same for every style: body vertices (from), triangles in the body's
        // winding, and their texture places; the texture's size, texels a cell (the same both ways), the face's middle
        // column and the mouth's row (from the top). Per texel (rows from the top): its place on the head and the
        // head's normal there, rest pose, base shape; inside false off the patch.
        internal sealed class BeardSurface
        {
            public int[] from;
            public int[] tris;
            public Vector2[] uvs;
            public int width, height;
            public float perCell, midCol, mouthRow;
            public float eyeRow, lowRow;     // the eye line's row and the patch's lowest (the chin), from the top
            public float rowsPerFaceWidth;   // texels down the patch for one width of the face texture (a mouth move's unit)
            public Vector3[] at, normal;
            public bool[] inside;
        }

        // The patch reaches this far above Facial Animation's eye line in front, in head heights (top to chin), and
        // SurfaceSideTop more toward the ears (from SurfaceSideFrom to SurfaceSideTo head heights off the middle),
        // where sideburns climb to the hair; nothing behind SurfaceBack head heights back from the head's middle depth.
        private const float SurfaceTop = 0.1f, SurfaceSideTop = 0.35f, SurfaceSideFrom = 0.19f, SurfaceSideTo = 0.32f;
        private const float SurfaceBack = 0.075f;
        private const float SurfacePerCell = 520f;   // texels a cell: about what the face's own art has (419)
        private const int SurfaceMargin = 4;          // texels round the patch's layout
        // The painter's sizes are written for the face art's texels (FaceTexelsPerCell), scaled to the patch's.
        private const float FaceTexelsPerCell = 418.7f;

        private BeardSurface surface;
        private bool surfaceTried;

        // The beard's patch, made once. Null if the head can't be read or nothing is left of it.
        internal BeardSurface Surface()
        {
            if (surfaceTried)
            {
                return surface;
            }
            surfaceTried = true;
            if (!HeadReady())
            {
                return null;
            }
            float height = top - chin;
            float axisZ = (front + back) / 2f;
            Vector3[] moves = null;
            if (keys != null && keys.TryGetValue(NoEarsKey, out Vector3[] m) && m != null && m.Length == body.Length)
            {
                moves = m;
            }
            Vector3[] normals = BodyNormals();
            List<int> kept = new List<int>();
            for (int k = 0; k + 2 < bodyTris.Length; k += 3)
            {
                int a = bodyTris[k], b = bodyTris[k + 1], c = bodyTris[k + 2];
                if (!onHead[a] || !onHead[b] || !onHead[c])
                {
                    continue;
                }
                // An ear's triangle (moved by No_Human_Ears at two corners or more, as ClearEars tells them) is left out.
                if (moves != null && (Moved(moves, a) ? 1 : 0) + (Moved(moves, b) ? 1 : 0) + (Moved(moves, c) ? 1 : 0) >= 2)
                {
                    continue;
                }
                bool ok = true;
                foreach (int i in new[] { a, b, c })
                {
                    Vector3 p = body[i];
                    float side = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(SurfaceSideFrom * height, SurfaceSideTo * height, Mathf.Abs(p.x - cx)));
                    if (p.y > eyes + (SurfaceTop + SurfaceSideTop * side) * height || p.z < axisZ - SurfaceBack * height)
                    {
                        ok = false;
                        break;
                    }
                }
                if (ok)
                {
                    kept.Add(a);
                    kept.Add(b);
                    kept.Add(c);
                }
            }
            if (kept.Count == 0)
            {
                Log.Warning(Tag + "no part of the head is left for a painted beard to lie on, so flat beards are drawn as before.");
                return null;
            }
            Dictionary<int, int> at = new Dictionary<int, int>();
            List<int> from = new List<int>();
            int[] tris = new int[kept.Count];
            for (int k = 0; k < kept.Count; k++)
            {
                if (!at.TryGetValue(kept[k], out int n))
                {
                    n = from.Count;
                    at[kept[k]] = n;
                    from.Add(kept[k]);
                }
                tris[k] = n;
            }
            // Laid out round the head: across by the angle about the upright line through the head's middle (0 at the
            // front) times the head's mean radius there, up by height, both texels at SurfacePerCell.
            float radius = 0f;
            foreach (int i in from)
            {
                radius += new Vector2(body[i].x - cx, body[i].z - axisZ).magnitude;
            }
            radius /= from.Count;
            float[] across = new float[from.Count];
            float widest = 0f, yTop = float.MinValue, yLow = float.MaxValue;
            for (int k = 0; k < from.Count; k++)
            {
                Vector3 p = body[from[k]];
                across[k] = Mathf.Atan2(-(p.x - cx), p.z - axisZ) * radius;
                widest = Mathf.Max(widest, Mathf.Abs(across[k]));
                yTop = Mathf.Max(yTop, p.y);
                yLow = Mathf.Min(yLow, p.y);
            }
            BeardSurface s = new BeardSurface { from = from.ToArray(), tris = tris, perCell = SurfacePerCell };
            s.width = Mathf.CeilToInt(2f * widest * s.perCell) + 2 * SurfaceMargin;
            s.height = Mathf.CeilToInt((yTop - yLow) * s.perCell) + 2 * SurfaceMargin;
            s.midCol = s.width / 2f;
            s.mouthRow = SurfaceMargin + (yTop - mouth) * s.perCell;
            s.eyeRow = SurfaceMargin + (yTop - eyes) * s.perCell;
            s.lowRow = SurfaceMargin + (yTop - yLow) * s.perCell;
            FaceFrame(out float faceLow, out float faceHigh);
            s.rowsPerFaceWidth = FaceSpan * (faceHigh - faceLow) * s.perCell;
            s.uvs = new Vector2[from.Count];
            Vector2[] texel = new Vector2[from.Count];   // column, row from the top
            for (int k = 0; k < from.Count; k++)
            {
                texel[k] = new Vector2(s.midCol + across[k] * s.perCell, SurfaceMargin + (yTop - body[from[k]].y) * s.perCell);
                s.uvs[k] = new Vector2(texel[k].x / s.width, 1f - texel[k].y / s.height);
            }
            // Each texel's place on the head: the triangles drawn in the layout, places and normals blended across them.
            int count = s.width * s.height;
            s.at = new Vector3[count];
            s.normal = new Vector3[count];
            s.inside = new bool[count];
            for (int k = 0; k + 2 < tris.Length; k += 3)
            {
                int ia = tris[k], ib = tris[k + 1], ic = tris[k + 2];
                Vector2 A = texel[ia], B = texel[ib], C = texel[ic];
                float area = (B.x - A.x) * (C.y - A.y) - (C.x - A.x) * (B.y - A.y);
                if (Mathf.Abs(area) < 1e-6f)
                {
                    continue;
                }
                int c0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(A.x, Mathf.Min(B.x, C.x))));
                int c1 = Mathf.Min(s.width - 1, Mathf.CeilToInt(Mathf.Max(A.x, Mathf.Max(B.x, C.x))));
                int r0 = Mathf.Max(0, Mathf.FloorToInt(Mathf.Min(A.y, Mathf.Min(B.y, C.y))));
                int r1 = Mathf.Min(s.height - 1, Mathf.CeilToInt(Mathf.Max(A.y, Mathf.Max(B.y, C.y))));
                for (int r = r0; r <= r1; r++)
                {
                    for (int c = c0; c <= c1; c++)
                    {
                        float x = c + 0.5f, y = r + 0.5f;
                        float wa = ((B.x - x) * (C.y - y) - (C.x - x) * (B.y - y)) / area;
                        float wb = ((C.x - x) * (A.y - y) - (A.x - x) * (C.y - y)) / area;
                        float wc = 1f - wa - wb;
                        if (wa < -1e-4f || wb < -1e-4f || wc < -1e-4f)
                        {
                            continue;
                        }
                        int t = r * s.width + c;
                        s.at[t] = wa * body[from[ia]] + wb * body[from[ib]] + wc * body[from[ic]];
                        s.normal[t] = (wa * normals[from[ia]] + wb * normals[from[ib]] + wc * normals[from[ic]]).normalized;
                        s.inside[t] = true;
                    }
                }
            }
            surface = s;
            return s;
        }

        private static bool Moved(Vector3[] moves, int i)
        {
            return moves[i].sqrMagnitude >= EarMove * EarMove;
        }

        // The body's vertex normals (rest pose), each the area-weighted mean of its triangles', facing out of the head.
        private Vector3[] BodyNormals()
        {
            Vector3[] n = new Vector3[body.Length];
            for (int k = 0; k + 2 < bodyTris.Length; k += 3)
            {
                int a = bodyTris[k], b = bodyTris[k + 1], c = bodyTris[k + 2];
                Vector3 f = Vector3.Cross(body[b] - body[a], body[c] - body[a]);
                n[a] += f;
                n[b] += f;
                n[c] += f;
            }
            // Whichever way the triangles are wound, the face's front points forward (+z).
            float facing = 0f;
            for (int i = 0; i < body.Length; i++)
            {
                if (onHead[i] && body[i].z > front - 0.2f * (front - back))
                {
                    facing += n[i].z;
                }
            }
            float sign = facing < 0f ? -1f : 1f;
            for (int i = 0; i < n.Length; i++)
            {
                n[i] = n[i].normalized * sign;
            }
            return n;
        }

        // ---- painting

        private const float PaintSmooth = 2.5f;     // face texels the silhouette is smoothed over
        private const float PaintTip = 0.55f;       // how far tufts reach where the strands end (of the smoothed field)
        private const float PaintFade = 3.5f;         // face texels the edge fades over where the beard starts on the skin
        // Face texels the beard's top edge fades over, whichever way its strands run there: under the nose the moustache's
        // run sideways, so the fade by the flow alone left its top as a hard straight line across the face. Short: at 7 the
        // tops of the beards came out as a light smudge (Maru, 2026-12-09: the old edge looked better).
        private const float PaintTopFade = 2.5f;
        // Tones (red: multiplied into the hair colour) and sheens (green: of the way to the shader's lighter tone of it).
        private const float ToneBase = 0.92f, ToneHalf = 0.8f, ToneShadow = 0.66f, ToneStroke = 0.74f, ToneRim = 0.5f, ToneStubble = 0.42f;
        private const float SheenStreak = 0.9f, SheenBand = 0.35f;
        // Along a strand (0 its root, 1 its tip): the sheen band, then the half shadow and the shadow from here; the
        // bands' edges jagged by this much of the clumps; a strand traced this many face texels at most each way.
        private const float SheenFrom = 0.14f, SheenTo = 0.42f, HalfFrom = 0.62f, ShadowFrom = 0.82f, AlongJag = 0.07f;
        private const float StrandLongest = 60f;
        private const float PaintSolid = 0.72f;     // art at least this opaque is the beard's body; fainter, over a broad stretch, stubble
        private const float PaintFaint = 0.15f;
        private const float StubbleShadow = 0.5f, StubbleTick = 0.85f;   // the stubble's even shadow and its ticks, alpha
        private const float TickSeeds = 0.02f;    // share of texels a stubble tick starts from
        private const float RimDepth = 0.38f;
        // Face texels: the mouth's opening's half width, its reach above and below the mouth's line (to the middle of
        // the lens), and how far that line sits below Facial Animation's mouth's middle.
        private const float LipHalfWidth = 13.5f, LipAbove = 3.4f, LipBelow = 4.6f, LipDrop = -2f;
        private const float LipTuft = 1.6f, LipTuftEvery = 3.2f;   // face texels: the moustache's points over the lip, how deep and how far apart
        private const float LipShadowDepth = 2.2f, LipShadowAlpha = 0.35f, ToneLipShadow = 0.3f;   // its shadow on the lip: how far down, how strong, its tone
        private const float MouthGapLeast = 12f;   // face texels square: the least a gap at the mouth is kept at
        private const float MouthHalfWidth = 17f, MouthHalfHeight = 6.5f;   // face texels: the mouth's reach round its middle       // how far in from the strands' ends the rim reaches (of `deep`)

        // A painted beard's texture on surface s: grey (the shader multiplies it by the hair colour) with alpha, rows
        // bottom first as Texture2D.SetPixels32 takes them. The art's alpha is read from the front sprite where the head
        // faces the front and from the side sprite where it faces the side, as the 3D beard's ViewOf picks them, blended
        // between. style seeds the strands, so a style is painted the same each time.
        internal Color32[] PaintedBeard(Sprites sp, BeardSurface s, string style)
        {
            int w = s.width, h = s.height, n = w * h;
            float k = s.perCell / FaceTexelsPerCell;
            float[] art = new float[n];
            float[] room = new float[n];
            float[] trimmed = new float[n];   // 1 where the cheek line took art away
            FaceFrame(out float lowest, out float highest);
            float span = FaceSpan * (highest - lowest);   // the face art's texture width, cells
            // Each column's top row on the patch: art that reaches it in front (a tall beard running on up the nose) was
            // cut there in a hard line, so it is cut a little short instead (PatchTopTrim) and fades in from there.
            int[] topRow = new int[w];
            for (int c = 0; c < w; c++)
            {
                topRow[c] = h;
                for (int r = 0; r < h; r++)
                {
                    if (s.inside[r * w + c])
                    {
                        topRow[c] = r;
                        break;
                    }
                }
            }
            float topTrim = PatchTopTrim * k;
            for (int t = 0; t < n; t++)
            {
                if (!s.inside[t])
                {
                    continue;
                }
                room[t] = 1f;
                Vector3 p = s.at[t], nm = s.normal[t];
                // Nothing above the cheek line (CheekDepth): the sprites' beards start at their eye line, and the
                // chibi's Facial Animation eyes reach well below it, so the beard was painted over the lower lids.
                float u = Mathf.Abs(p.x - cx) / span;
                bool aboveCheek = CheekLine && (eyes - p.y < CheekDepth(u) * span || u < CheekFree && t / w - topRow[t % w] < topTrim);
                // The front read across at one scale (not Widen, which spreads the 3D beard's upper rows out round the
                // sides): widened, the cheeks between the mouth and the eyes took the bare face beside the sprite's nose.
                float frontA = Alpha(sp.px[0], new Vector2(midX + (cx - p.x) / sx, RowOf(p.y)));
                int side = Side(p);
                float sideA = Alpha(sp.px[side], Where(null, side, false, p));
                // Each sprite where it sees the head well, whichever has art there: the side sprite draws less of a
                // cheek than the front one does (vanilla's Full: the jaw and a strip of sideburn), and each smears
                // where it sees the head edge-on. Gates, not a blend, so no half alpha in between passes for stubble.
                float turned = nm.z > 1e-3f ? Mathf.Abs(nm.x) / nm.z : 1e3f;
                float fromFront = turned < FrontSees ? frontA : 0f, fromSide = turned > SideSees ? sideA : 0f;
                art[t] = PaintView == 1 ? frontA : PaintView == 2 ? sideA : Mathf.Max(fromFront, fromSide);
                if (aboveCheek)
                {
                    // Trimmed: only here does the top get the soft edge (Painter.trimmed), so a beard the line doesn't
                    // reach is painted as it was (Maru, 2026-12-09: most styles looked better untouched).
                    trimmed[t] = art[t] > PaintFaint ? 1f : 0f;
                    art[t] = 0f;
                }
            }
            if (TrimLog)
            {
                int cut = 0;
                foreach (float v in trimmed)
                {
                    cut += v > 0f ? 1 : 0;
                }
                string line = Tag + "painted beard " + style + ": " + cut + " texels trimmed by the cheek line";
                Log.Message(line);
                Console.WriteLine(line);   // the hairbuild harness
            }
            Painter pt = new Painter(w, h, k, s.midCol, s.mouthRow, Seed(style)) { trimmed = trimmed };
            float[] tone, sheen, alpha;
            pt.Paint(art, room, out tone, out sheen, out alpha);
            Color32[] px = new Color32[n];
            for (int r = 0; r < h; r++)
            {
                for (int c = 0; c < w; c++)
                {
                    int t = r * w + c;
                    // Red the tone, green the sheen (the face shader's mode 11), blue the tone again.
                    byte g = (byte)Mathf.RoundToInt(Mathf.Clamp01(tone[t]) * 255f);
                    byte sh = (byte)Mathf.RoundToInt(Mathf.Clamp01(sheen[t]) * 255f);
                    byte a = alpha[t] < 0.01f ? (byte)0 : (byte)Mathf.RoundToInt(Mathf.Clamp01(alpha[t]) * 255f);
                    px[(h - 1 - r) * w + c] = new Color32(g, sh, g, a);
                }
            }
            return px;
        }

        // The cheek line: how far below Facial Animation's eye line the beard may start at u texture widths off the face's
        // middle. Facial Animation's eyes (both in one texture) reach 0.085 out and 0.025 below the line, so across them
        // (from CheekEyeFrom to CheekEyeTo) the beard may come right up to CheekUnder, just under the lids (Maru,
        // 2026-12-09: a beard that comes up to the eyes is fine, painted over them is not). Between the eyes, over the
        // nose, there is none: the line rises from the inner corners to CheekRise by CheekNoseIn, and a beard that
        // runs on up the nose is only cut short of the patch's top (PatchTopTrim). Past the eyes' outer corners it rises
        // to CheekRise by CheekFree, where sideburns climb toward the hair, and on up freely.
        private const float CheekUnder = 0.028f, CheekRise = -0.1f;
        private const float CheekNoseIn = 0.01f, CheekEyeFrom = 0.03f, CheekEyeTo = 0.1f, CheekFree = 0.13f;
        private const float PatchTopTrim = 3f;   // face texels

        // Development: false paints as before 2026-12-09, without the cheek line or the soft top (the paintedbeard
        // autotest's _was pictures).
        internal static bool CheekLine = LaunchEnv.Get("M3AT_CHEEK_LINE") != "0";
        internal static bool TrimLog = LaunchEnv.Get("M3AT_TRIM_LOG") == "1";   // development: how much each style is trimmed

        private static float CheekDepth(float u)
        {
            if (u >= CheekFree)
            {
                return float.NegativeInfinity;
            }
            if (u < CheekEyeFrom)
            {
                return Mathf.Lerp(CheekRise, CheekUnder, Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(CheekNoseIn, CheekEyeFrom, u)));
            }
            return u <= CheekEyeTo ? CheekUnder : Mathf.Lerp(CheekUnder, CheekRise, Mathf.SmoothStep(0f, 1f, (u - CheekEyeTo) / (CheekFree - CheekEyeTo)));
        }

        // How far round the head each sprite is read, as the surface's sideways share over its forward one: the front
        // up to FrontSees (1.6: about 58 degrees; further round, the front sprite's sideburn hugging the outline of the face came out as a second one beside the side sprite's), the side from SideSees (0.7: about 35 degrees).
        private const float FrontSees = 1.6f, SideSees = 0.7f;

        // Development: 1 paints from the front sprite alone, 2 from the side sprite alone (M3AT_PAINT_VIEW).
        internal static int PaintView = LaunchEnv.Get("M3AT_PAINT_VIEW") == "1" ? 1 : LaunchEnv.Get("M3AT_PAINT_VIEW") == "2" ? 2 : 0;

        // A stable seed from a style's name (string.GetHashCode differs from run to run).
        private static int Seed(string style)
        {
            uint hash = 2166136261;
            foreach (char ch in style ?? "")
            {
                hash = (hash ^ ch) * 16777619;
            }
            return (int)(hash & 0x7fffffff);
        }

        // The painting itself, on a w x h grid, rows from the top; sizes in the face art's texels times k.
        private sealed class Painter
        {
            private readonly int w, h, n;
            private readonly float k, mid, mouthRow;
            private readonly System.Random random;
            private float[] dx, dy;
            private bool[] mouthGap;   // the holes FillHoles kept for reaching the mouth (cut back in after smoothing)

            public Painter(int w, int h, float k, float mid, float mouthRow, int seed)
            {
                this.w = w;
                this.h = h;
                n = w * h;
                this.k = k;
                this.mid = mid;
                this.mouthRow = mouthRow;
                random = new System.Random(seed);
            }

            public float[] trimmed;   // 1 where the cheek line took art away: the top fades only near those

            public void Paint(float[] art, float[] room, out float[] tone, out float[] sheen, out float[] alpha)
            {
                // Solid where the art is; stubble where a broad stretch of it is only part see-through (the game's stubble
                // is a dark shadow at about half alpha), not the thin soft edge round solid art.
                float[] solid = new float[n], partial = new float[n];
                for (int t = 0; t < n; t++)
                {
                    solid[t] = art[t] > PaintSolid ? room[t] : 0f;
                    partial[t] = art[t] > PaintFaint && art[t] <= PaintSolid ? room[t] : 0f;
                }
                float[] partialB = Blur(partial, 3f * k), solidB = Blur(solid, 2f * k);
                float[] broad = new float[n];
                for (int t = 0; t < n; t++)
                {
                    broad[t] = Step(0.55f, 0.8f, partialB[t]) * (1f - Step(0.2f, 0.5f, solidB[t]));
                }
                float[] cover = FillHoles(solid, 9f * k);
                // The mouth's opening, one shape whatever the mouth does: a lens, wider than tall, flatter under the moustache
                // and rounder over the chin, its corners pointed where the lips meet. Cut before the silhouette is smoothed,
                // so its edges are painted as any other: the chin's strands start from its lower edge softly. Along its top
                // the moustache hangs over the lip in small points (LipTuft), and casts a soft shadow on the lip under it.
                float[] lipShadow = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        float off = (c + 0.5f - mid) / k;
                        float across = Mathf.Abs(off) / LipHalfWidth;
                        if (across >= 1f)
                        {
                            continue;
                        }
                        float below = (r + 0.5f - mouthRow) / k - LipDrop;
                        float spread = 1f - across * across;
                        // Points of hair hanging down into it, LipTuftEvery apart, smallest toward the corners.
                        float phase = off / LipTuftEvery + 0.5f;
                        float tooth = 1f - Mathf.Abs(phase - Mathf.Floor(phase) - 0.5f) * 2f;
                        float top = -LipAbove * spread + LipTuft * tooth * tooth * tooth * spread;
                        float bottom = LipBelow * Mathf.Pow(spread, 0.6f);
                        if (below > top && below < bottom)
                        {
                            cover[r * w + c] = 0f;
                            broad[r * w + c] = 0f;
                            lipShadow[r * w + c] = (1f - Step(0f, LipShadowDepth, below - top)) * spread;
                        }
                    }
                }
                float[] S = Blur(cover, PaintSmooth * k);
                Flow();
                float[] clump = Normalised(Lic(Blur(Noise(), 2f * k), Mathf.RoundToInt(12f * k)));
                float[] strokes = Normalised(Lic(Blur(Noise(), 0.8f * k), Mathf.RoundToInt(18f * k)));   // long thin strands
                // Where the strands run out through the edge (tips: tufts and the rim) or in from the skin (a soft start).
                float[] Sg = Blur(S, 2.5f * k);
                // Near where the cheek line cut the art (just above the edge it left).
                float[] near = trimmed != null ? Blur(trimmed, 3f * k) : new float[n];
                for (int t = 0; t < n; t++)
                {
                    near[t] = Step(0.05f, 0.25f, near[t]);
                }
                float[] tips = new float[n], enters = new float[n], tops = new float[n], hard = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        int t = r * w + c;
                        float gx = (Sg[r * w + Math.Min(c + 1, w - 1)] - Sg[r * w + Math.Max(c - 1, 0)]) / (c > 0 && c < w - 1 ? 2f : 1f);
                        float gy = (Sg[Math.Min(r + 1, h - 1) * w + c] - Sg[Math.Max(r - 1, 0) * w + c]) / (r > 0 && r < h - 1 ? 2f : 1f);
                        float gl = Mathf.Sqrt(gx * gx + gy * gy) + 1e-9f;
                        float exits = Mathf.Clamp(-(gx * dx[t] + gy * dy[t]) / gl, -1f, 1f);
                        tips[t] = Step(0.1f, 0.6f, exits);
                        enters[t] = Step(0.2f, 0.7f, -exits);
                        tops[t] = Step(0.3f, 0.8f, gy / gl) * near[t];   // the edge faces up where the cheek line cut it
                        hard[t] = Step(0.44f, 0.56f, S[t] + tips[t] * PaintTip * 0.22f * clump[t]);
                    }
                }
                // The mouth's gap cut back in, a little wider than the art drew it: the smoothing closed a thin one.
                float[] gap = new float[n];
                for (int t = 0; t < n; t++)
                {
                    gap[t] = mouthGap[t] ? 1f : 0f;
                }
                gap = Blur(gap, 1.2f * k);
                for (int t = 0; t < n; t++)
                {
                    hard[t] *= 1f - Step(0.12f, 0.3f, gap[t]);
                }
                float[] soft = Blur(S, PaintFade * k), topSoft = Blur(S, PaintTopFade * k);
                float[] deepB = Blur(hard, 3f * k);
                // How far along its strand each texel is: traced back up the flow to where the beard starts and on down
                // to where it ends, 0 at the root and 1 at the tip. Toon hair is lit by that: a band of sheen a little
                // below the roots, the hair's own colour through the middle, darkening to the ends.
                float[] up = Trace(hard, -1f, Mathf.CeilToInt(StrandLongest * k)), down = Trace(hard, 1f, Mathf.CeilToInt(StrandLongest * k));
                alpha = new float[n];
                tone = new float[n];
                sheen = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        int t = r * w + c;
                        float sf = Step(0.3f, 0.75f, soft[t]);
                        alpha[t] = hard[t] * (1f - enters[t]) + Mathf.Min(hard[t], sf) * enters[t];
                        if (CheekLine)
                        {
                            alpha[t] = Mathf.Min(alpha[t], Mathf.Lerp(1f, Step(0.25f, 0.9f, topSoft[t]), tops[t]));
                        }
                        float deep = Step(0.5f, 0.97f, deepB[t]);
                        float along = up[t] / Mathf.Max(1f, up[t] + down[t]);
                        // Jagged by the clumps, so the bands' edges break into locks rather than running as smooth curves.
                        float a = along + AlongJag * clump[t];
                        float underMoustache = 0.9f * Mathf.Exp(-Sq((r - (mouthRow + 5f * k)) / (5f * k))) * (1f - Step(28f * k, 44f * k, Mathf.Abs(c - mid)));
                        float g = a > ShadowFrom ? ToneShadow : a > HalfFrom ? ToneHalf : ToneBase;
                        if (underMoustache > 0.45f)
                        {
                            g = Mathf.Min(g, ToneHalf);
                        }
                        if (strokes[t] > 1.2f && a > 0.45f && deep > 0.3f)
                        {
                            g = Mathf.Min(g, ToneStroke);
                        }
                        if (deep < RimDepth && tips[t] > 0.25f)
                        {
                            g = ToneRim;
                        }
                        tone[t] = g;
                        // The sheen band: thin light strands along the flow within it, the rest of it a softer lift.
                        float sh = 0f;
                        if (a > SheenFrom && a < SheenTo && deep > 0.2f && underMoustache < 0.45f)
                        {
                            // Strongest at the band's middle, so it fades out at both edges in its strands rather than a line.
                            float mid = 1f - Mathf.Abs((a - SheenFrom) / (SheenTo - SheenFrom) * 2f - 1f);
                            sh = strokes[t] < -0.8f + 0.6f * (1f - mid) ? SheenStreak : strokes[t] < 0.1f && mid > 0.35f ? SheenBand : 0f;
                        }
                        sheen[t] = sh;
                    }
                }
                sheen = Blur(sheen, 0.35f * k);
                tone = Blur(tone, 0.6f * k);   // just enough to take the steps' pixels off
                // Stubble: fine dark specks, densest in the middle of its stretch, faded at its edges.
                bool any = false;
                for (int t = 0; t < n && !any; t++)
                {
                    any = broad[t] > 0f;
                }
                if (any)
                {
                    // A soft even shadow, as drawn stubble is, with short ticks along the way the hair grows: specks
                    // of noise read as dirt.
                    // Each tick one even stroke: a sparse seed drawn out along the flow (noise under a line broke it into dots).
                    float[] seeds = Noise();
                    for (int t = 0; t < n; t++)
                    {
                        seeds[t] = seeds[t] > 1f - TickSeeds ? 1f : 0f;
                    }
                    float[] ticks = Lic(Blur(seeds, 0.45f * k), Mathf.RoundToInt(5f * k));
                    float most = 1e-6f;
                    foreach (float v in ticks)
                    {
                        most = Mathf.Max(most, v);
                    }
                    float[] body = Blur(broad, 4f * k);
                    for (int t = 0; t < n; t++)
                    {
                        // Faded in from its edges over a few texels, rather than starting in a line.
                        float there = Step(0.05f, 0.85f, body[t]);
                        float st = there * (StubbleShadow + (StubbleTick - StubbleShadow) * Step(0.15f, 0.32f, ticks[t] / most));
                        if (alpha[t] <= st)
                        {
                            tone[t] = ToneStubble;
                            sheen[t] = 0f;
                            alpha[t] = st;
                        }
                    }
                }
                // The moustache's shadow on the lip (alpha only where the beard leaves it clear).
                float[] lipSoft = Blur(lipShadow, 0.7f * k);
                for (int t = 0; t < n; t++)
                {
                    float sh = LipShadowAlpha * lipSoft[t];
                    if (sh > alpha[t])
                    {
                        alpha[t] = sh;
                        tone[t] = ToneLipShadow;
                        sheen[t] = 0f;
                    }
                }
            }

            // The way the strands run at each texel (rows down): the moustache sweeps out and a little down from the
            // middle of the lip, the chin and jaw hang down and a little outward, sideburns straight down.
            private void Flow()
            {
                dx = new float[n];
                dy = new float[n];
                for (int r = 0; r < h; r++)
                {
                    float moustache = Mathf.Exp(-Sq((r - (mouthRow - 6f * k)) / (16f * k)));
                    for (int c = 0; c < w; c++)
                    {
                        float off = (c - mid) / (61.44f * k);
                        float x = (float)Math.Tanh(off * 2f) * (0.12f + 1.6f * moustache);
                        float y = 1f - 0.55f * moustache;
                        float l = Mathf.Sqrt(x * x + y * y);
                        dx[r * w + c] = x / l;
                        dy[r * w + c] = y / l;
                    }
                }
            }

            // Texels from each texel along the flow (way 1, down it) or against it (-1) to the edge of the beard (where
            // `inside` drops under a half), at most `most`.
            private float[] Trace(float[] inside, float way, int most)
            {
                float[] o = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        float x = c, y = r;
                        int s = 0;
                        for (; s < most; s++)
                        {
                            int at = Clamp((int)Math.Round(y), h) * w + Clamp((int)Math.Round(x), w);
                            x += way * dx[at];
                            y += way * dy[at];
                            if (x < 0f || y < 0f || x > w - 1 || y > h - 1 || inside[Clamp((int)Math.Round(y), h) * w + Clamp((int)Math.Round(x), w)] < 0.5f)
                            {
                                break;
                            }
                        }
                        o[r * w + c] = s;
                    }
                }
                return o;
            }

            // Line integral convolution: each texel the weighted mean of the noise along the flow through it, both ways.
            private float[] Lic(float[] noise, int steps)
            {
                float[] o = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        float acc = noise[r * w + c], weight = 1f;
                        for (int sgn = 1; sgn >= -1; sgn -= 2)
                        {
                            float x = c, y = r;
                            for (int s = 0; s < steps; s++)
                            {
                                int at = Clamp((int)Math.Round(y), h) * w + Clamp((int)Math.Round(x), w);
                                x += sgn * dx[at];
                                y += sgn * dy[at];
                                float wk = 1f - (float)s / steps;
                                acc += noise[Clamp((int)Math.Round(y), h) * w + Clamp((int)Math.Round(x), w)] * wk;
                                weight += wk;
                            }
                        }
                        o[r * w + c] = acc / weight;
                    }
                }
                return o;
            }

            private float[] Noise()
            {
                float[] a = new float[n];
                for (int t = 0; t < n; t++)
                {
                    a[t] = (float)random.NextDouble();
                }
                return a;
            }

            // Separable Gaussian blur, sigma in texels, edges clamped.
            private float[] Blur(float[] a, float sigma)
            {
                if (sigma <= 0.01f)
                {
                    return (float[])a.Clone();
                }
                int rad = Mathf.CeilToInt(sigma * 3f);
                float[] kern = new float[2 * rad + 1];
                float sum = 0f;
                for (int i = -rad; i <= rad; i++)
                {
                    kern[i + rad] = Mathf.Exp(-0.5f * Sq(i / sigma));
                    sum += kern[i + rad];
                }
                for (int i = 0; i < kern.Length; i++)
                {
                    kern[i] /= sum;
                }
                float[] across = new float[n], o = new float[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        float v = 0f;
                        for (int i = -rad; i <= rad; i++)
                        {
                            v += kern[i + rad] * a[r * w + Clamp(c + i, w)];
                        }
                        across[r * w + c] = v;
                    }
                }
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        float v = 0f;
                        for (int i = -rad; i <= rad; i++)
                        {
                            v += kern[i + rad] * across[Clamp(r + i, h) * w + c];
                        }
                        o[r * w + c] = v;
                    }
                }
                return o;
            }

            // Clear patches closed off from the grid's border (holes) filled, unless a square `most` texels across fits
            // in one (kept as far round as that square reaches): the art's inner gaps and specks go, a ring round the
            // mouth stays a ring.
            private float[] FillHoles(float[] cover, float most)
            {
                bool[] outside = new bool[n];
                Stack<int> todo = new Stack<int>();
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        if ((r == 0 || c == 0 || r == h - 1 || c == w - 1) && cover[r * w + c] < 0.5f)
                        {
                            outside[r * w + c] = true;
                            todo.Push(r * w + c);
                        }
                    }
                }
                while (todo.Count > 0)
                {
                    int t = todo.Pop(), r = t / w, c = t % w;
                    foreach (int u in new[] { r > 0 ? t - w : -1, r < h - 1 ? t + w : -1, c > 0 ? t - 1 : -1, c < w - 1 ? t + 1 : -1 })
                    {
                        if (u >= 0 && !outside[u] && cover[u] < 0.5f)
                        {
                            outside[u] = true;
                            todo.Push(u);
                        }
                    }
                }
                bool[] hole = new bool[n];
                for (int t = 0; t < n; t++)
                {
                    hole[t] = cover[t] < 0.5f && !outside[t];
                }
                int half = Math.Max(0, (int)most / 2);
                bool[] kept = Grow(Shrink(hole, half), half);
                // A hole that reaches the mouth is kept however thin: the gap round the mouth that makes Circle a ring,
                // through which the face's mouth shows.
                bool[] seen = new bool[n];
                mouthGap = new bool[n];
                for (int r = 0; r < h; r++)
                {
                    for (int c = 0; c < w; c++)
                    {
                        int t0 = r * w + c;
                        if (!hole[t0] || seen[t0] || Sq((c - mid) / (MouthHalfWidth * k)) + Sq((r - mouthRow) / (MouthHalfHeight * k)) > 1f)
                        {
                            continue;
                        }
                        seen[t0] = true;
                        todo.Push(t0);
                        List<int> part = new List<int>();
                        while (todo.Count > 0)
                        {
                            int t = todo.Pop(), rr = t / w, cc = t % w;
                            part.Add(t);
                            foreach (int u in new[] { rr > 0 ? t - w : -1, rr < h - 1 ? t + w : -1, cc > 0 ? t - 1 : -1, cc < w - 1 ? t + 1 : -1 })
                            {
                                if (u >= 0 && hole[u] && !seen[u])
                                {
                                    seen[u] = true;
                                    todo.Push(u);
                                }
                            }
                        }
                        // Crumbs (a few texels) are filled as any small hole is: they showed as pale specks by the mouth.
                        if (part.Count >= MouthGapLeast * k * k)
                        {
                            foreach (int t in part)
                            {
                                kept[t] = true;
                                mouthGap[t] = true;
                            }
                        }
                    }
                }
                float[] o = (float[])cover.Clone();
                for (int t = 0; t < n; t++)
                {
                    if (hole[t] && !kept[t])
                    {
                        o[t] = 1f;
                    }
                }
                return o;
            }

            // Square erosion and dilation by r texels (each way), each done across and then down.
            private bool[] Shrink(bool[] a, int r)
            {
                return Spread(Spread(a, r, true, true), r, false, true);
            }

            private bool[] Grow(bool[] a, int r)
            {
                return Spread(Spread(a, r, true, false), r, false, false);
            }

            private bool[] Spread(bool[] a, int r, bool across, bool all)
            {
                bool[] o = new bool[n];
                for (int y = 0; y < h; y++)
                {
                    for (int x = 0; x < w; x++)
                    {
                        bool v = all;
                        for (int i = -r; i <= r && v == all; i++)
                        {
                            int xx = across ? x + i : x, yy = across ? y : y + i;
                            bool b = xx >= 0 && xx < w && yy >= 0 && yy < h ? a[yy * w + xx] : !all;
                            v = all ? v && b : v || b;
                        }
                        o[y * w + x] = v;
                    }
                }
                return o;
            }

            private float[] Normalised(float[] a)
            {
                double mean = 0, sq = 0;
                foreach (float v in a)
                {
                    mean += v;
                }
                mean /= n;
                foreach (float v in a)
                {
                    sq += (v - mean) * (v - mean);
                }
                float sd = (float)Math.Sqrt(sq / n) + 1e-9f;
                float[] o = new float[n];
                for (int t = 0; t < n; t++)
                {
                    o[t] = (float)(a[t] - mean) / sd;
                }
                return o;
            }

            private static int Clamp(int i, int size)
            {
                return i < 0 ? 0 : i >= size ? size - 1 : i;
            }
        }

        private static float Step(float e0, float e1, float x)
        {
            float t = Mathf.Clamp01((x - e0) / (e1 - e0));
            return t * t * (3f - 2f * t);
        }

        private static float Sq(float x)
        {
            return x * x;
        }
    }

    public sealed partial class SkinnedFigure
    {
        // The beard's sprite laid on the face patch (HairBuilder.FlatFace) instead of painted: the Beards option's 2D sprite,
        // or M3AT_OLD_FLAT_BEARDS=1 whatever it is.
        internal static bool OldFlatBeards = LaunchEnv.Get("M3AT_OLD_FLAT_BEARDS") == "1";
        private static bool SpriteBeards
        {
            get { return OldFlatBeards || (SettingsMod.Settings != null && SettingsMod.Settings.beardMode == BeardMode.Sprite); }
        }
        // Cells a painted beard stands off the head along its normals: over the face patch (export_frames.py's
        // FACE_LIFT, 0.002) and the face's layers on it.
        private const float PaintedLift = 0.004f;
        private const int PaintedMode = 11;
        private static readonly int FaceModeId = Shader.PropertyToID("_FaceMode");

        private HairBuilder.BeardSurface beardSurface;
        private bool beardSurfaceTried;
        private Vector4[][] beardPacked;
        private readonly Dictionary<string, Material> paintedBeards = new Dictionary<string, Material>();   // by style; null if it couldn't be made

        // A pawn's painted beard patch: its mesh, posed as the face patch is (on the graphics card by the pawn's bones,
        // or here), and the shape and pose it was last set for.
        internal sealed class PaintedBeardPatch
        {
            public FaceLayers.Patch patch;
            public object shape;
            public int posedAt = -1;
            public bool onGpu;
            public Vector3[] verts, normals;
            public float mouthMove;   // texels its texture places are eased down round the mouth (StyledBeardUvs)
        }

        // Draws the beard painted on its own patch (HairBuilder.PaintedBeard). False if it can't be (no patch, no
        // texture), and the caller draws it as before.
        internal bool DrawPaintedBeard(Posed p, BeardDef style, Vector3 position, float yaw, float size, Color tint)
        {
            if (SpriteBeards || p.face == null)
            {
                return false;
            }
            HairBuilder.BeardSurface s = BeardSurfaceOf();
            Material mat = s != null ? PaintedBeardOf(style, s) : null;
            if (mat == null)
            {
                return false;
            }
            PaintedBeardPatch b = p.paintedBeard;
            if (b == null)
            {
                b = p.paintedBeard = NewPaintedBeard(s);
            }
            // A body style's mouth is moved down its longer jaw (FaceGaze.StyleMouthShift), so the mouth's gap with it.
            float move = -FaceLayers.StyleMouthShiftOf(p.shape != null ? p.shape.style : null) * s.rowsPerFaceWidth;
            if (move != b.mouthMove)
            {
                b.patch.face.SetUVs(0, new List<Vector2>(StyledBeardUvs(s, move)));
                b.mouthMove = move;
            }
            PosePaintedBeard(p, b, s);
            FaceLayers.DrawFlat(b.patch, mat, tint, position, yaw, size);
            return true;
        }

        private HairBuilder.BeardSurface BeardSurfaceOf()
        {
            if (!beardSurfaceTried)
            {
                beardSurfaceTried = true;
                HairBuilder builder = Builder(true);
                beardSurface = builder != null ? builder.Surface() : null;
            }
            return beardSurface;
        }

        // A style's painted texture, made the first time it is drawn. Null, and kept so, if its sprites can't be read.
        private Material PaintedBeardOf(BeardDef def, HairBuilder.BeardSurface s)
        {
            string name = BeardStyleOf(def);
            string key = HairBuilder.CheekLine ? name : name + "|was";
            if (paintedBeards.TryGetValue(key, out Material mat))
            {
                return mat;
            }
            mat = null;
            HairBuilder.Sprites sprites = HairBuilder.Read(def.texPath, true);
            HairBuilder builder = sprites != null ? Builder(true) : null;
            Color32[] pixels = builder != null ? builder.PaintedBeard(sprites, s, name) : null;
            if (pixels != null)
            {
                // Linear: its channels are a tone and a sheen, not colours. As an sRGB texture (the default) they reached the
                // shader decoded, a tone of 0.66 as 0.39, and every beard came out far darker than its hair.
                Texture2D texture = new Texture2D(s.width, s.height, TextureFormat.ARGB32, false, true);
                texture.name = "Marus_painted_" + name;
                texture.wrapMode = TextureWrapMode.Clamp;
                texture.filterMode = FilterMode.Bilinear;
                texture.SetPixels32(pixels);
                texture.Apply(false, true);
                mat = FaceLayers.FlatMaterial(texture);
                if (mat != null)
                {
                    mat.name = "MarusFace_painted_beard";
                    mat.SetFloat(FaceModeId, PaintedMode);   // tone and sheen (MarusFace.frag.glsl mode 11)
                }
            }
            paintedBeards[key] = mat;
            return mat;
        }

        // The beard's texture places with the mouth's row moved down move texels: the texture is read that much higher at
        // the mouth, easing to none at the eye line and at the chin, so the gap goes down with the mouth while the beard's
        // top and bottom edges stay where they are (the moustache drawn a little longer, the chin's beard shorter).
        private static Vector2[] StyledBeardUvs(HairBuilder.BeardSurface s, float move)
        {
            Vector2[] uvs = new Vector2[s.uvs.Length];
            for (int k = 0; k < uvs.Length; k++)
            {
                Vector2 uv = s.uvs[k];
                float row = (1f - uv.y) * s.height;
                float w = 0f;
                if (row > s.eyeRow && row <= s.mouthRow)
                {
                    w = (row - s.eyeRow) / Mathf.Max(1f, s.mouthRow - s.eyeRow);
                }
                else if (row > s.mouthRow && row < s.lowRow)
                {
                    w = (s.lowRow - row) / Mathf.Max(1f, s.lowRow - s.mouthRow);
                }
                uvs[k] = new Vector2(uv.x, 1f - (row - move * w) / s.height);
            }
            return uvs;
        }

        private PaintedBeardPatch NewPaintedBeard(HairBuilder.BeardSurface s)
        {
            int count = s.from.Length;
            List<Vector3> verts = new List<Vector3>(count);
            List<Color32> colours = new List<Color32>(count);
            List<Vector4> tags = new List<Vector4>(count);
            Vector3 tag = Api.MovingMeshTag;
            for (int i = 0; i < count; i++)
            {
                verts.Add(pieces[0].rest[s.from[i]]);
                colours.Add(new Color32(255, 255, 255, 255));
                // Clipped under the roof as the face patch is (xyz); it never turns under (w 0: the face shader's UnderFrom).
                tags.Add(new Vector4(tag.x, tag.y, tag.z, 0f));
            }
            Mesh m = new Mesh();
            m.SetVertices(verts);
            m.SetColors(colours);
            m.SetUVs(0, new List<Vector2>(s.uvs));
            m.SetUVs(1, tags);
            m.SetTriangles(new List<int>(s.tris), 0);
            m.MarkDynamic();
            m.bounds = FaceLayers.PatchBounds;
            return new PaintedBeardPatch
            {
                patch = new FaceLayers.Patch { face = m },
                verts = new Vector3[count],
                normals = new Vector3[count],
            };
        }

        // Poses the patch as the face patch was this frame: by the pawn's bones on the graphics card when the face is
        // posed there (FaceOnGpu), its rest places set only when the shape changes; else here, each new pose.
        private void PosePaintedBeard(Posed p, PaintedBeardPatch b, HairBuilder.BeardSurface s)
        {
            Mesh mesh = b.patch.face;
            bool gpu = p.face.bones != null;
            if (gpu)
            {
                if (!b.onGpu || b.shape != p.shape)
                {
                    if (!b.onGpu)
                    {
                        SetPacked(mesh, BeardPacked(s));
                    }
                    PieceShape shaped = ShapedPiece(p.shape, 0);
                    for (int i = 0; i < s.from.Length; i++)
                    {
                        Vector3 nm = shaped.normal[s.from[i]];
                        b.verts[i] = shaped.rest[s.from[i]] + nm * PaintedLift;
                        b.normals[i] = nm;
                    }
                    mesh.vertices = b.verts;
                    mesh.normals = b.normals;
                    mesh.bounds = FaceLayers.PatchBounds;
                    b.shape = p.shape;
                    b.onGpu = true;
                }
                b.patch.bones = p.face.bones;
                b.patch.bonesAt = p.face.bonesAt;
            }
            else
            {
                if (b.onGpu)
                {
                    Vector4[] none = new Vector4[s.from.Length];
                    SetPacked(mesh, new[] { none, none, none });
                    b.onGpu = false;
                    b.posedAt = -1;
                }
                b.patch.bones = null;
                if (b.posedAt != p.posedAt || b.shape != p.shape)
                {
                    Piece piece = pieces[0];
                    PieceShape shaped = ShapedPiece(p.shape, 0);
                    float[] f = p.boneRows;
                    for (int i = 0; i < s.from.Length; i++)
                    {
                        int from = s.from[i];
                        Vector3 d = shaped.normal[from];
                        Vector3 r = shaped.rest[from] + d * PaintedLift;
                        float x = 0f, y = 0f, z = 0f, nx = 0f, ny = 0f, nz = 0f;
                        for (int k = piece.firstWeight[from]; k < piece.firstWeight[from + 1]; k++)
                        {
                            int o = 12 * piece.weightBone[k];
                            float w = piece.weight[k];
                            x += (f[o] * r.x + f[o + 1] * r.y + f[o + 2] * r.z + f[o + 3]) * w;
                            y += (f[o + 4] * r.x + f[o + 5] * r.y + f[o + 6] * r.z + f[o + 7]) * w;
                            z += (f[o + 8] * r.x + f[o + 9] * r.y + f[o + 10] * r.z + f[o + 11]) * w;
                            nx += (f[o] * d.x + f[o + 1] * d.y + f[o + 2] * d.z) * w;
                            ny += (f[o + 4] * d.x + f[o + 5] * d.y + f[o + 6] * d.z) * w;
                            nz += (f[o + 8] * d.x + f[o + 9] * d.y + f[o + 10] * d.z) * w;
                        }
                        b.verts[i] = new Vector3(x, y, z);
                        b.normals[i] = new Vector3(nx, ny, nz);
                    }
                    mesh.vertices = b.verts;
                    mesh.normals = b.normals;
                    mesh.bounds = FaceLayers.PatchBounds;
                    b.posedAt = p.posedAt;
                    b.shape = p.shape;
                }
            }
            b.patch.centre = p.face.centre;
            b.patch.smooth = p.face.smooth;
        }

        // Each patch vertex's bones for the graphics card: those of the body vertex it is.
        private Vector4[][] BeardPacked(HairBuilder.BeardSurface s)
        {
            if (beardPacked != null)
            {
                return beardPacked;
            }
            Vector4[][] body = PackedOf(pieces[0]);
            beardPacked = new Vector4[3][];
            for (int c = 0; c < 3; c++)
            {
                beardPacked[c] = new Vector4[s.from.Length];
                for (int i = 0; i < s.from.Length; i++)
                {
                    beardPacked[c][i] = body[c][s.from[i]];
                }
            }
            return beardPacked;
        }

        private static void RetirePaintedBeard(Posed p)
        {
            if (p.paintedBeard != null)
            {
                Api.RetireMesh(p.paintedBeard.patch.face);
                p.paintedBeard = null;
            }
        }
    }
}
