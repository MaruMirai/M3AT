using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Hats and helmets built from their sprites: the fallback for headgear with no garment of its own and no stand-in
    // close enough, as race parts are built from theirs (AddonBuilder.cs). A prototype (2026-12-09), run outside the game
    // by anim_scripts/hatbuild/; not yet drawn in the game.
    //
    // The sprites are placed on the chibi's head by the hair builder's frame (HairBuilder.SpritePlace), so a hat sits on
    // the built hair as the sprites draw it over the 2D hair. The solid is carved out of a box of voxels with the body as
    // an occluder: a voxel is left out by a view only if that view's sprite is clear there and the body isn't in front of
    // it from that side, so the back of a hood stays though the front sprite is clear at the face, and the face itself is
    // left open. Then the body, eroded by HatInset voxels, is taken out, so the hat is a shell whose inside lies under the
    // skin (no flicker against the scalp, and a hood can be seen into). Three side-on views alone carve boxes (a square
    // brim), so each level is cut to the rounded square (HatRound) its extent fits. Meshed by surface nets, cut down while
    // welded, textured per triangle from the sprite facing it most, riding the head bone whole.
    public sealed partial class SkinnedFigure
    {
        internal static int HatGrid = 64;            // voxels along the hat's longest side
        internal static int HatInset = 2;            // voxels the body is eroded by before it is taken out of the hat
        internal static float HatRound = 2.6f;       // the power of each level's rounded square (2 an ellipse; higher squarer; 0 none)
        internal static int HatTriangles = 700;      // cut down to about this many triangles (500 until 2026-12-10: 700 rounds the domes a little more)
        private const float HatInkReach = 6f;        // pixels in from a sprite's edge its outline ink may be (Bled; the sprites are read at 256, twice the race parts' size)
        internal static float HatCrownClear = 0.02f; // cells a brimmed hat's crown stands off the head at its foot
        internal static float HatClear = 0.012f;     // cells every hat place is kept off the head's skin (ClearOfHead)
        internal static int HatCapGrow = 2;          // voxels a brimmed hat's skull cap stands off the skin
        internal static float HatBrimThick = 0.02f;  // cells: a brim's thickness (HatBrim)
        internal static bool HatOuterOnly = true;    // only the shell's outside kept (OuterOnly); harness: M3AT_HAT_OUTER=0
        internal static float HatInnerReach = 0.12f; // cells: a triangle facing the body this near is the shell's inside
        internal static int HatSmooth = 5;           // Taubin passes over the cut-down hat (SmoothHat); harness M3AT_HAT_SMOOTH (0 off)
        internal static float HatFaceRows = 6f;      // sprite rows above the eye line the side sprites' say in front of the face starts (FaceFront)
        internal static float HatFaceFront = 0.7f;   // a voxel's way round from the head's middle this much toward the front is in front of the face (FaceFront)
        internal static float HatInnerFacing = 0.15f; // a triangle whose normal points back toward the head's middle by more than this is too
        internal static Action<string> HatSay;       // the harness's ear for why a brim was or wasn't found
        internal static bool LastBrim;               // whether the last hat built had a brim (for messages)
        internal static bool HatBrims = true;        // brims found and built flat (harness: M3AT_HAT_NO_BRIMS)
        internal static float HatGap = 3f;           // sprite pixels the chibi's head outline is taken as wider (HeadFit), so a helmet drawn an ink line off the 2D head stays clear of the skin
        private const byte HatSolid = 128;           // alpha counted as hat (the game's cut-out)
        internal static Action<string, bool[], bool[], int, int, int> HatDebug;   // the harness's look at the voxels (carved, the body's core)

        // Each sprite's way toward its viewer in model space, in the hair builder's view order (south, east, north, west).
        private static readonly Vector3[] HatViewWay = { new Vector3(0, 0, 1), new Vector3(1, 0, 0), new Vector3(0, 0, -1), new Vector3(-1, 0, 0) };

        // The built hat, or null if the sprites carve nothing. atlas is its image (the four sprites side by side, south,
        // east, north, west; 4 Size by Size, rows bottom first), as the piece's texture has it.
        internal Piece BuildHat(string name, HairBuilder.Sprites sp, HairBuilder hair, out Color32[] atlas)
        {
            string cached = HatCachePath(name, sp);   // HatCache.cs
            atlas = null;
            Piece hat = cached != null ? HatFromCache(cached, out atlas) : null;
            if (hat != null)
            {
                return hat;
            }
            hat = BuildHatFresh(name, sp, hair, out atlas);
            if (hat != null && cached != null)
            {
                HatToCache(cached, hat, atlas);
            }
            return hat;
        }

        private Piece BuildHatFresh(string name, HairBuilder.Sprites sp, HairBuilder hair, out Color32[] atlas)
        {
            HatFrame frame = new HatFrame(hair, CoversFace(sp, hair) ? 0f : HairBuilder.HatEyeLift);
            atlas = null;
            AddonBoxes();
            const int S = HairBuilder.Size;
            HeadFit fit = HeadFitOf(frame);
            if (fit == null)
            {
                return null;
            }
            HairBuilder.Sprites all = sp;
            HatBrim brim = HatBrims ? BrimOf(sp, frame, fit) : null;
            LastBrim = brim != null;
            if (brim != null)
            {
                sp = brim.crownSprites;   // the crown carved alone; the brim is laid in flat below
            }
            // Its extent: the opaque pixels taken to the model, across from the south and north sprites, front to back
            // from the sides, up from all.
            Vector3 lo = Vector3.positiveInfinity, hi = Vector3.negativeInfinity;
            if (brim != null)
            {
                float down = Mathf.Min(0f, Mathf.Min(Mathf.Min(brim.liftXp, brim.liftXn), Mathf.Min(brim.liftZp, brim.liftZn)));
                float up = Mathf.Max(0f, Mathf.Max(Mathf.Max(brim.liftXp, brim.liftXn), Mathf.Max(brim.liftZp, brim.liftZn)));
                lo = new Vector3(brim.centre.x - brim.reachXn, brim.centre.y - brim.thick + down, brim.centre.z - brim.reachZn);
                hi = new Vector3(brim.centre.x + brim.reachXp, Mathf.Max(brim.centre.y + brim.thick + up, brim.centre.y + brim.crownHeight), brim.centre.z + brim.reachZp);
            }
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = sp.px[v];
                if (px == null)
                {
                    continue;
                }
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        if (px[r * S + c].a < HatSolid)
                        {
                            continue;
                        }
                        float col = (v == 2 ? S - 1 - c : c) + 0.5f, row = r + 0.5f;   // the north sprite mirrored to the south's columns (a west one is laid out as the east, HairBuilder.Sprites)
                        fit.FromSprite(v, ref col, ref row);
                        Vector3 g = v == 0 || v == 2 ? frame.GamePlace(col, row, 0f) : frame.GamePlace(0f, row, col);
                        lo.y = Mathf.Min(lo.y, g.y);
                        hi.y = Mathf.Max(hi.y, g.y);
                        if (v == 0 || v == 2)
                        {
                            lo.x = Mathf.Min(lo.x, g.x);
                            hi.x = Mathf.Max(hi.x, g.x);
                        }
                        else
                        {
                            lo.z = Mathf.Min(lo.z, g.z);
                            hi.z = Mathf.Max(hi.z, g.z);
                        }
                    }
                }
            }
            if (!(lo.x < hi.x && lo.y < hi.y && lo.z < hi.z))
            {
                return null;
            }
            Vector3 size = hi - lo;
            float cell = Mathf.Max(size.x, Mathf.Max(size.y, size.z)) / HatGrid;
            Vector3 origin = lo - 3f * cell * Vector3.one;
            int nx = Mathf.CeilToInt(size.x / cell) + 6, ny = Mathf.CeilToInt(size.y / cell) + 6, nz = Mathf.CeilToInt(size.z / cell) + 6;
            Func<int, int, int, int> At = (i, j, k) => (k * ny + j) * nx + i;

            // Each voxel's place in the sprites, axis by axis (the row goes by height alone; across by row and x).
            float[] rowOf = new float[ny];
            float[,] colX = new float[ny, nx];
            float[] colZ = new float[nz];
            for (int j = 0; j < ny; j++)
            {
                float y = origin.y + (j + 0.5f) * cell;
                for (int i = 0; i < nx; i++)
                {
                    float X, Y, Z;
                    frame.SpritePlace(new Vector3(origin.x + (i + 0.5f) * cell, y, 0f), out X, out Y, out Z);
                    colX[j, i] = X;
                    rowOf[j] = Y;
                }
            }
            for (int k = 0; k < nz; k++)
            {
                float X, Y, Z;
                frame.SpritePlace(new Vector3(0f, 0f, origin.z + (k + 0.5f) * cell), out X, out Y, out Z);
                colZ[k] = Z;
            }
            Func<int, float, float, bool> Opaque = (v, col, row) =>
            {
                fit.ToSprite(v, ref col, ref row);
                Color32[] px = sp.px[v];
                int c = Mathf.FloorToInt(v == 2 ? S - col : col), r = Mathf.FloorToInt(row);
                return px != null && c >= 0 && r >= 0 && c < S && r < S && px[r * S + c].a >= HatSolid;
            };

            // The body along each line of voxels front to back and side to side: where it is inside (its surface crossings
            // paired), and so whether it is in front of a voxel from each side by more than the margin (a voxel just under
            // the skin is not hidden by the skin over it).
            bool[] inside = new bool[nx * ny * nz];
            bool[] hidden = new bool[4 * nx * ny * nz];   // per view
            int margin = 2 * HatInset + 1;
            Piece body = pieces[0];
            Columns(body, origin, cell, nx, ny, nz, true, inside, hidden, margin);
            bool[] insideX = new bool[inside.Length];
            Columns(body, origin, cell, nx, ny, nz, false, insideX, hidden, margin);
            for (int q = 0; q < inside.Length; q++)
            {
                inside[q] = inside[q] && insideX[q];   // inside by both, as an edge grazed can make a line's pairing wrong
            }
            bool[] core = inside;
            for (int pass = 0; pass < HatInset; pass++)
            {
                bool[] next = new bool[core.Length];
                for (int k = 1; k < nz - 1; k++)
                {
                    for (int j = 1; j < ny - 1; j++)
                    {
                        for (int i = 1; i < nx - 1; i++)
                        {
                            int q = At(i, j, k);
                            next[q] = core[q] && core[q - 1] && core[q + 1] && core[q - nx] && core[q + nx] && core[q - nx * ny] && core[q + nx * ny];
                        }
                    }
                }
                core = next;
            }

            // In front of the face, the side sprites say how far down the hat comes (2026-12-10, Maru: War Dogs' field cap
            // grew a second peak down over the eyes). The front sprite draws a cap's peak seen from a little above, low
            // over the eyes, and the side view couldn't carve there, as the face's own curve (brow, cheek) lies in front
            // of a voxel against it; so a voxel ahead of the head's middle (by FaceFront of its way round) is kept only if
            // a side sprite is solid at it too. A helmet drawn over the face is solid there from the side, so keeps it.
            Vector3 faceMid = 0.5f * (addonHeadLow + addonHeadHigh);
            Func<int, int, int, bool> FaceFront = (i, j, k) =>
            {
                Vector3 w = origin + new Vector3((i + 0.5f) * cell, (j + 0.5f) * cell, (k + 0.5f) * cell) - faceMid;
                float flat = Mathf.Sqrt(w.x * w.x + w.z * w.z);
                return flat > 1e-4f && w.z / flat > HatFaceFront && flat > 0.3f * w.magnitude;
            };
            // Only from the eyes down (HatFaceRows sprite rows above the eye line), where a false peak hangs: a trooper
            // helmet's front sprite covers the forehead that its side sprite draws bare, and its forehead is the helmet.
            // And not on a hat drawn over the face (CoversFace: the riot helmet's visor).
            Func<int, int, bool> SideSays = (j, k) =>
                rowOf[j] < HairBuilder.HatEyeRow - HatFaceRows
                || (sp.px[1] != null && Opaque(1, colZ[k], rowOf[j])) || (sp.px[3] != null && Opaque(3, colZ[k], rowOf[j]));
            bool sides = (sp.px[1] != null || sp.px[3] != null) && !CoversFace(sp, hair);

            bool[] occ = new bool[nx * ny * nz];
            int filled = 0;
            for (int k = 2; k < nz - 2; k++)
            {
                for (int j = 2; j < ny - 2; j++)
                {
                    for (int i = 2; i < nx - 2; i++)
                    {
                        int q = At(i, j, k);
                        if (core[q])
                        {
                            continue;
                        }
                        float row = rowOf[j];
                        bool kept = true;
                        for (int v = 0; v < 4 && kept; v++)
                        {
                            if (sp.px[v] == null)
                            {
                                continue;
                            }
                            float col = v == 0 || v == 2 ? colX[j, i] : colZ[k];
                            kept = Opaque(v, col, row) || hidden[v * occ.Length + q];
                        }
                        if (kept && sides && FaceFront(i, j, k) && !SideSays(j, k))
                        {
                            kept = false;
                        }
                        if (kept)
                        {
                            occ[q] = true;
                            filled++;
                        }
                    }
                }
            }
            if (HatRound > 0f)
            {
                RoundLevels(occ, nx, ny, nz);
            }
            {
                // The band just outside the skin goes by the one view that faces it most, not by every view: views
                // disagree near the head (VAE's trooper helmets cover the forehead in the front sprite while the side
                // sprite shows the 2D forehead bare, so it was carved away and the forehead showed through).
                Vector3 headMid = 0.5f * (addonHeadLow + addonHeadHigh);
                bool[] band = inside;
                for (int pass = 0; pass < HatCapGrow; pass++)
                {
                    bool[] next = (bool[])band.Clone();
                    for (int k = 1; k < nz - 1; k++)
                    {
                        for (int j = 1; j < ny - 1; j++)
                        {
                            for (int i = 1; i < nx - 1; i++)
                            {
                                int q = At(i, j, k);
                                next[q] |= band[q - 1] || band[q + 1] || band[q - nx] || band[q + nx] || band[q - nx * ny] || band[q + nx * ny];
                            }
                        }
                    }
                    band = next;
                }
                for (int k = 2; k < nz - 2; k++)
                {
                    for (int j = 2; j < ny - 2; j++)
                    {
                        for (int i = 2; i < nx - 2; i++)
                        {
                            int q = At(i, j, k);
                            if (occ[q] || core[q] || !band[q])
                            {
                                continue;
                            }
                            Vector3 way = origin + new Vector3((i + 0.5f) * cell, (j + 0.5f) * cell, (k + 0.5f) * cell) - headMid;
                            float flat = Mathf.Sqrt(way.x * way.x + way.z * way.z);
                            bool keep;
                            if (flat < 0.3f * way.magnitude)
                            {
                                keep = Opaque(0, colX[j, i], rowOf[j]) && Opaque(1, colZ[k], rowOf[j]);   // the crown of the head: both
                            }
                            else
                            {
                                int best = 0;
                                float most = float.MinValue;
                                for (int v = 0; v < 4; v++)
                                {
                                    float d = (way.x * HatViewWay[v].x + way.z * HatViewWay[v].z) / flat;
                                    if (sp.px[v] != null && d > most)
                                    {
                                        most = d;
                                        best = v;
                                    }
                                }
                                keep = Opaque(best, best == 0 || best == 2 ? colX[j, i] : colZ[k], rowOf[j]);
                            }
                            if (keep && sides && FaceFront(i, j, k) && !SideSays(j, k))
                            {
                                keep = false;   // in front of the face, the side sprites say how far down the hat comes (above)
                            }
                            if (keep)
                            {
                                occ[q] = true;
                            }
                        }
                    }
                }
            }
            if (brim != null)
            {
                // Built, not carved: the crown round the head and the brim (the carving above, from the drawn crown, set aside).
                Array.Clear(occ, 0, occ.Length);
                for (int k = 0; k < nz; k++)
                {
                    for (int j = 0; j < ny; j++)
                    {
                        float y = origin.y + (j + 0.5f) * cell;
                        for (int i = 0; i < nx; i++)
                        {
                            int q = At(i, j, k);
                            if (!core[q] && brim.InCrown(origin.x + (i + 0.5f) * cell, y, origin.z + (k + 0.5f) * cell))
                            {
                                occ[q] = true;
                            }
                        }
                    }
                }
                {
                // The brim: a flat ring of its ellipse, HatBrimThick thick (at least a voxel), round the crown.
                float half = Mathf.Max(0.5f * brim.thick, 0.6f * cell);
                for (int k = 0; k < nz; k++)
                {
                    for (int j = 0; j < ny; j++)
                    {
                        float y = origin.y + (j + 0.5f) * cell;
                        for (int i = 0; i < nx; i++)
                        {
                            float x = origin.x + (i + 0.5f) * cell, z = origin.z + (k + 0.5f) * cell;
                            float ex = brim.Ex(x), ez = brim.Ez(z);
                            int q = At(i, j, k);
                            if (ex * ex + ez * ez <= 1f && Mathf.Abs(y - brim.HeightAt(x, z)) <= half && !core[q])
                            {
                                occ[q] = true;
                                filled++;
                            }
                        }
                    }
                }
                }
                // A skull cap under the crown: a brimmed hat's crown is drawn narrower than the 2D head whose top it hides,
                // so carved alone it let the chibi's skull through. Everything within HatCapGrow voxels outside the body
                // above the brim is hat.
                bool[] grown = inside;
                for (int pass = 0; pass < HatCapGrow; pass++)
                {
                    bool[] next = (bool[])grown.Clone();
                    for (int k = 1; k < nz - 1; k++)
                    {
                        for (int j = 1; j < ny - 1; j++)
                        {
                            for (int i = 1; i < nx - 1; i++)
                            {
                                int q = At(i, j, k);
                                next[q] |= grown[q - 1] || grown[q + 1] || grown[q - nx] || grown[q + nx] || grown[q - nx * ny] || grown[q + nx * ny];
                            }
                        }
                    }
                    grown = next;
                }
                for (int k = 0; k < nz; k++)
                {
                    for (int j = 0; j < ny; j++)
                    {
                        float y = origin.y + (j + 0.5f) * cell;
                        for (int i = 0; i < nx; i++)
                        {
                            int q = At(i, j, k);
                            if (grown[q] && !core[q] && y >= brim.HeightAt(origin.x + (i + 0.5f) * cell, origin.z + (k + 0.5f) * cell))
                            {
                                occ[q] = true;
                            }
                        }
                    }
                }
            }
            HatDebug?.Invoke(name, occ, core, nx, ny, nz);
            if (filled < 8)
            {
                return null;
            }
            List<Vector3> verts;
            List<int> tris;
            SurfaceNets(occ, nx, ny, nz, origin, cell, out verts, out tris);
            // The inside of the shell, under the skin, is never seen: left out, so cutting down can't fold the outside
            // onto it (a hood, two or three voxels thick over the head, sank into the head when cut to a few hundred).
            List<int> seen = new List<int>(tris.Count);
            for (int t = 0; t < tris.Count; t += 3)
            {
                int under = 0;
                for (int e = 0; e < 3; e++)
                {
                    Vector3 c = (verts[tris[t + e]] - origin) / cell;
                    int i = Mathf.Clamp(Mathf.FloorToInt(c.x), 0, nx - 1), j = Mathf.Clamp(Mathf.FloorToInt(c.y), 0, ny - 1), k = Mathf.Clamp(Mathf.FloorToInt(c.z), 0, nz - 1);
                    under += inside[At(i, j, k)] ? 1 : 0;
                }
                if (under < 3)
                {
                    seen.Add(tris[t]);
                    seen.Add(tris[t + 1]);
                    seen.Add(tris[t + 2]);
                }
            }
            tris = seen;
            WithoutIslands(verts, tris);
            Compact(verts, tris);
            if (tris.Count < 12)
            {
                return null;
            }
            if (tris.Count / 3 > HatTriangles)
            {
                int[] keptVerts, cut;
                Decimate.Run(verts.ToArray(), tris.ToArray(), null, HatTriangles, out keptVerts, out cut);
                if (cut.Length >= 12)
                {
                    List<Vector3> left = new List<Vector3>(keptVerts.Length);
                    foreach (int k in keptVerts)
                    {
                        left.Add(verts[k]);
                    }
                    verts = left;
                    tris = new List<int>(cut);
                }
            }
            if (brim != null)
            {
                UnderBrim(verts, tris, brim, cell);
                WithoutIslands(verts, tris);
                Compact(verts, tris);
            }
            if (HatSmooth > 0)
            {
                SmoothHat(verts, tris, brim, cell);
            }
            if (HatOuterOnly)
            {
                OuterOnly(verts, tris, brim, cell);
                WithoutIslands(verts, tris);
                Compact(verts, tris);
                if (tris.Count < 12)
                {
                    return null;
                }
            }
            ClearOfHead(verts, tris);
            Piece hat = TexturedHat(name, all, frame, fit, brim, cell, verts, tris, out atlas);
            if (hat != null && PaintsHats && (brim != null || HatPaintAll))
            {
                hat = PaintedHat(name, hat, brim != null ? 8 : 4, all, brim != null, ref atlas);   // HatPaint.cs
            }
            return hat;
        }

        // The sprites fitted to the chibi's head view by view: the drawn-over head's outline (the hair builder's head)
        // and the chibi's head seen from that side (without its own ears, as a hat goes over where they'd be) differ in
        // shape though their boxes are matched, so a hood or helmet drawn hugging the 2D head let the chibi's skull
        // through. Round the 2D head's middle, each way out is stretched so the 2D head's outline lands on the chibi's
        // (inside it, scaled; outside it, moved out by the difference, so a brim keeps its own width past the head).
        // Places here are in the hair frame's sprite space: across (X for the south and north views, Z for the sides),
        // and the row.
        internal sealed class HeadFit
        {
            internal const int Bins = 120;
            public readonly float[] midA = new float[4], midR = new float[4];
            public readonly float[][] sprite = new float[4][], chibi = new float[4][];   // the outline's distance from the middle by way out

            private static float Along(float[] r, float angle)
            {
                float t = (angle / (2f * Mathf.PI) + 1f) % 1f * Bins;
                int a = (int)t % Bins, b = (a + 1) % Bins;
                return Mathf.Lerp(r[a], r[b], t - (int)t);
            }

            // A place on the chibi to the sprite's place.
            public void ToSprite(int v, ref float across, ref float row)
            {
                float dx = across - midA[v], dy = row - midR[v], r = Mathf.Sqrt(dx * dx + dy * dy);
                if (r < 1e-4f)
                {
                    return;
                }
                float ang = Mathf.Atan2(dy, dx), rc = Along(chibi[v], ang), rs = Along(sprite[v], ang);
                float to = r <= rc ? r * rs / rc : r - (rc - rs);
                across = midA[v] + dx / r * to;
                row = midR[v] + dy / r * to;
            }

            // A sprite's place to the chibi's.
            public void FromSprite(int v, ref float across, ref float row)
            {
                float dx = across - midA[v], dy = row - midR[v], r = Mathf.Sqrt(dx * dx + dy * dy);
                if (r < 1e-4f)
                {
                    return;
                }
                float ang = Mathf.Atan2(dy, dx), rc = Along(chibi[v], ang), rs = Along(sprite[v], ang);
                float to = r <= rs ? r * rc / rs : r + (rc - rs);
                across = midA[v] + dx / r * to;
                row = midR[v] + dy / r * to;
            }
        }

        private HeadFit HeadFitOf(HatFrame frame)
        {
            const int S = HairBuilder.Size, Bins = HeadFit.Bins;
            HeadFit fit = new HeadFit();
            Piece body = pieces[0];
            bool[] head = OnHead();
            Vector3[] noEars;
            body.keys.TryGetValue("No_Human_Ears", out noEars);   // (WalkFigures.NoHumanEarsKey)
            // The chibi's head in the sprites' space, sampled over its triangles.
            List<Vector3> seen = new List<Vector3>();
            int[] t = body.tris;
            Func<int, Vector3> P = i => noEars != null ? body.rest[i] + noEars[i] : body.rest[i];
            for (int k = 0; k < t.Length; k += 3)
            {
                if (!head[t[k]] || !head[t[k + 1]] || !head[t[k + 2]])
                {
                    continue;
                }
                Vector3 a = P(t[k]), b = P(t[k + 1]), c = P(t[k + 2]);
                foreach (Vector3 q in new[] { a, b, c, (a + b) * 0.5f, (b + c) * 0.5f, (c + a) * 0.5f, (a + b + c) / 3f })
                {
                    float X, Y, Z;
                    frame.SpritePlace(q, out X, out Y, out Z);
                    seen.Add(new Vector3(X, Y, Z));
                }
            }
            for (int v = 0; v < 4; v++)
            {
                bool[] mask = frame.HeadMask(v);
                if (mask == null || seen.Count == 0)
                {
                    return null;
                }
                float a0 = float.MaxValue, a1 = float.MinValue, r0 = float.MaxValue, r1 = float.MinValue;
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        if (mask[r * S + c])
                        {
                            float a = (v == 2 ? S - 1 - c : c) + 0.5f;
                            a0 = Mathf.Min(a0, a);
                            a1 = Mathf.Max(a1, a);
                            r0 = Mathf.Min(r0, r + 0.5f);
                            r1 = Mathf.Max(r1, r + 0.5f);
                        }
                    }
                }
                if (a1 < a0)
                {
                    return null;
                }
                fit.midA[v] = 0.5f * (a0 + a1);
                fit.midR[v] = 0.5f * (r0 + r1);
                float[] rs = new float[Bins], rc = new float[Bins];
                Action<float[], float, float> Reach = (into, a, r) =>
                {
                    float dx = a - fit.midA[v], dy = r - fit.midR[v];
                    int bin = ((int)((Mathf.Atan2(dy, dx) / (2f * Mathf.PI) + 1f) % 1f * Bins)) % Bins;
                    into[bin] = Mathf.Max(into[bin], Mathf.Sqrt(dx * dx + dy * dy));
                };
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        if (mask[r * S + c])
                        {
                            Reach(rs, (v == 2 ? S - 1 - c : c) + 0.5f, r + 0.5f);
                        }
                    }
                }
                foreach (Vector3 q in seen)
                {
                    Reach(rc, v == 0 || v == 2 ? q.x : q.z, q.y);
                }
                fit.sprite[v] = SmoothedReach(rs);
                fit.chibi[v] = SmoothedReach(rc);
                for (int b = 0; b < Bins; b++)
                {
                    fit.chibi[v][b] += HatGap;
                }
            }
            return fit;
        }

        // A way-out profile with its empty ways filled from their nearest neighbours and eased over a few either side.
        private static float[] SmoothedReach(float[] r)
        {
            int n = r.Length;
            float[] filled = new float[n];
            for (int i = 0; i < n; i++)
            {
                filled[i] = r[i];
                for (int d = 1; filled[i] <= 0f && d < n / 2; d++)
                {
                    filled[i] = Mathf.Max(r[(i + d) % n], r[(i - d + n) % n]);
                }
                filled[i] = Mathf.Max(filled[i], 1f);
            }
            float[] o = new float[n];
            for (int i = 0; i < n; i++)
            {
                float sum = 0f;
                for (int d = -2; d <= 2; d++)
                {
                    sum += filled[(i + d + n) % n];
                }
                o[i] = sum / 5f;
            }
            return o;
        }

        // A brim found in the sprites (BrimOf). Drawn from above at a slant, a round brim is a wide ellipse in every
        // sprite with the crown standing out of it; carved from the sprites as it is, that ellipse's height came out a
        // thick lump with the brim's art painted round its sides ("drawn on", Maru). So the brim is found, taken out of
        // the sprites the crown is carved from, laid in as a flat ring, and its top textured by mapping the sprite's
        // ellipse straight onto it. Per view in the sprite's own pixels (rows top first; the north and west as they are).
        internal sealed class HatBrim
        {
            public readonly bool[] found = new bool[4];
            public readonly float[] col = new float[4], row = new float[4], a = new float[4], b = new float[4];   // the ellipse: middle, half width and the half height below its middle
            public HairBuilder.Sprites crownSprites;
            public Vector3 centre;     // model space, its height the brim's
            // How far it reaches each way from its middle (cells: +x the figure's right, +z its front), and how much its tip
            // that way is turned up (down if less than nothing), from the sprites' tips (BrimOf).
            public float reachXp, reachXn, reachZp, reachZn, liftXp, liftXn, liftZp, liftZn;
            public float ax => 0.5f * (reachXp + reachXn);
            public float dz => 0.5f * (reachZp + reachZn);

            public float Ex(float x)
            {
                return (x - centre.x) / (x >= centre.x ? reachXp : reachXn);
            }

            public float Ez(float z)
            {
                return (z - centre.z) / (z >= centre.z ? reachZp : reachZn);
            }
            public float thick, crownShare;   // and the crown's share of its width
            public readonly float[] widestRow = new float[4];
            public readonly float[][] crownLeft = new float[4][], crownRight = new float[4][];   // the crown sprite's columns per row (filled past its ends)
            public readonly int[] crownFirst = new int[4];
            // The crown in the model (TexturedHat): its top, and its half widths across and front to back by height.
            public float crownTopY;
            public float crownRx, crownRz, crownHeight;   // the crown's foot's half sizes and its height (cells), round the head
            public readonly float[] crownWx = new float[CrownBands], crownWz = new float[CrownBands];   // its width up it, of its foot's

            // Whether a place is inside the crown.
            public bool InCrown(float x, float y, float z)
            {
                float t = (y - centre.y) / crownHeight;
                if (t < 0f || t > 1f)
                {
                    return false;
                }
                float f = t * (CrownBands - 1);
                int a = Mathf.Min((int)f, CrownBands - 2);
                float wx = Mathf.Lerp(crownWx[a], crownWx[a + 1], f - a), wz = Mathf.Lerp(crownWz[a], crownWz[a + 1], f - a);
                float ex = (x - centre.x) / (crownRx * wx), ez = (z - centre.z) / (crownRz * wz);
                return ex * ex + ez * ez <= 1f;
            }
            public float[] crownX, crownZ;
            internal const int CrownBands = 12;

            private float Band(float[] w, float y)
            {
                float t = Mathf.Clamp01((y - centre.y) / Mathf.Max(1e-4f, crownTopY - centre.y)) * (CrownBands - 1);
                int a = Mathf.Min((int)t, CrownBands - 2);
                return Mathf.Max(1e-3f, Mathf.Lerp(w[a], w[a + 1], t - a));
            }

            // A crown place's texture place in view v's crown sprite: the sprite's crown laid over the model's crown, its
            // top on the crown's top and the ellipse's middle row on the brim, each row across the crown's width there.
            public Vector2 CrownUv(int v, Vector3 p)
            {
                const int S = HairBuilder.Size;
                float t = Mathf.Clamp01((p.y - centre.y) / Mathf.Max(1e-4f, crownTopY - centre.y));
                float at = row[v] - t * (row[v] - crownFirst[v]);
                int r = Mathf.Clamp(Mathf.RoundToInt(at), 0, S - 1);
                float across;
                switch (v)
                {
                    case 0: across = -(p.x - centre.x) / Band(crownX, p.y); break;
                    case 2: across = (p.x - centre.x) / Band(crownX, p.y); break;
                    default: across = (p.z - centre.z) / Band(crownZ, p.y); break;
                }
                float l = crownLeft[v][r], rr = crownRight[v][r];
                float c = 0.5f * (l + rr) + Mathf.Clamp(across, -1f, 1f) * 0.5f * (rr - l);
                return new Vector2(Mathf.Clamp(c / S, 0.002f, 0.998f), Mathf.Clamp(1f - at / S, 0.002f, 0.998f));
            }

            // The brim's height at a place over it: turned up toward the tips.
            public float HeightAt(float x, float z)
            {
                float ex = Ex(x), ez = Ez(z);
                return centre.y + (ex >= 0f ? liftXp : liftXn) * ex * ex + (ez >= 0f ? liftZp : liftZn) * ez * ez;
            }

            // Whether a triangle (its middle and its outward normal) is on the brim rather than the crown: at the brim's
            // height and lying flat, or at its rim. (By width alone, the crown's foot, widened by the skull cap, came out
            // brim and took the brim's art.)
            public bool Holds(Vector3 p, float cell, Vector3 n)
            {
                if (Mathf.Abs(p.y - HeightAt(p.x, p.z)) > thick + 1.5f * cell)
                {
                    return false;
                }
                float ex = Ex(p.x), ez = Ez(p.z);
                float r2 = ex * ex + ez * ez;
                return r2 >= 0.81f * crownShare * crownShare && (Mathf.Abs(n.y) > 0.6f || r2 > 0.8f);
            }

            public bool Holds(Vector3 p, float cell)
            {
                return Holds(p, cell, Vector3.up);
            }

            // A brim place's texture place in view v's sprite: the flat ring onto the sprite's ellipse.
            public Vector2 Uv(int v, Vector3 p)
            {
                const int S = HairBuilder.Size;
                float ux = Ex(p.x), uz = Ez(p.z);
                float across, toward;   // along the sprite's columns, and toward its viewer
                switch (v)
                {
                    case 0: across = -ux; toward = uz; break;     // south: columns run to the figure's left
                    case 2: across = ux; toward = -uz; break;     // north, as it is: to its right
                    case 1: across = uz; toward = ux; break;      // east: toward the face
                    default: across = uz; toward = -ux; break;    // west, laid out as the east
                }
                float c = col[v] + across * a[v], r = row[v] + toward * b[v];
                return new Vector2(Mathf.Clamp(c / S, 0.002f, 0.998f), Mathf.Clamp(1f - r / S, 0.002f, 0.998f));
            }
        }

        internal static float BrimFlat = 0.47f;     // a brim's ellipse at most this tall for its half width (BrimOf; 2026-12-10)
        internal static float BrimOverHead = 1.1f;   // a brim's ellipse at least this many times the drawn-over head's width
        private const float BrimJump = 0.12f;        // a brim's top: widening by this share of the widest row over three (or six) rows
        private const float BrimSteeper = 2.5f;      // and this many times as fast as over the rows before
        // A tip's lift at most this share of its reach up (down): the side sprites draw brims tipped (the straw hat's front
        // 0.104 cells up, 20 degrees), and taken whole the front brim hid the crown in front, where the south sprite has it lowest.
        internal static float BrimTipUp = 0.2f, BrimTipDown = 0.25f;
        private const float BrimSolid = 0.92f;       // share of its lower half's pixels that must be opaque
        private const float BrimFit = 0.15f;         // the ellipse's rows off its widths by at most this share of its half width, on average
        private const float BrimCrown = 0.8f;        // and the crown at most this share of its width

        // The brim if the south and east sprites both draw one (the north and west found where they can be), else null.
        private HatBrim BrimOf(HairBuilder.Sprites sp, HatFrame frame, HeadFit fit)
        {
            const int S = HairBuilder.Size;
            HatBrim brim = new HatBrim();
            float[] crownHalf = new float[4], crownCol = new float[4];
            int[] crownTop = new int[4];
            int[] jumpOf = { -1, -1, -1, -1 };
            bool[] detected = new bool[4];   // found by the tests, not put there from the south sprite   // each view's own crown-to-brim widening, where it has one
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = sp.px[v];
                bool[] head = frame.HeadMask(v);
                if (px == null || head == null)
                {
                    continue;
                }
                float headHalf = 0f;
                int[] left = new int[S], right = new int[S];
                int top = -1, bottom = -1;
                for (int r = 0; r < S; r++)
                {
                    left[r] = S;
                    right[r] = -1;
                    int hl = S, hr = -1;
                    for (int c = 0; c < S; c++)
                    {
                        if (px[r * S + c].a >= HatSolid)
                        {
                            left[r] = Math.Min(left[r], c);
                            right[r] = Math.Max(right[r], c);
                        }
                        if (head[r * S + c])
                        {
                            hl = Math.Min(hl, c);
                            hr = Math.Max(hr, c);
                        }
                    }
                    if (hr >= hl)
                    {
                        headHalf = Mathf.Max(headHalf, 0.5f * (hr - hl + 1));
                    }
                    if (right[r] >= left[r])
                    {
                        top = top < 0 ? r : top;
                        bottom = r;
                    }
                }
                if (top < 0)
                {
                    continue;
                }
                // Down from the top, the crown, then the brim's ellipse where the width jumps out; its middle halfway from
                // there to the bottom (the widest row lies higher, as the crown hides the back of the brim, or the brim
                // turns up at the sides).
                Func<int, float> W = r => right[r] >= left[r] ? 0.5f * (right[r] - left[r] + 1) : 0f;
                float widest = 0f;
                for (int r = top; r <= bottom; r++)
                {
                    widest = Mathf.Max(widest, W(r));
                }
                // The brim's top: the steepest widening over three rows that is at least BrimJump of the widest and
                // BrimSteeper times the widening over the three rows before it (a dome's widening only slows down).
                int jump = -1;
                float steepest = 0f;
                foreach (int k in new[] { 3, 6 })   // over three rows, or six for a brim drawn curving out (VAE's fedora)
                {
                    for (int r = top + 2 * k; r <= bottom; r++)
                    {
                        float climb = W(r) - W(r - k), before = W(r - k) - W(r - 2 * k);
                        float steep = climb / Mathf.Max(before, 1f);
                        if (climb >= BrimJump * widest && steep >= BrimSteeper && steep > steepest)
                        {
                            steepest = steep;
                            jump = r - k + 1;
                        }
                    }
                }
                jumpOf[v] = jump - top >= 3 ? jump : -1;
                if (jump < 0 || jump - top < 3)
                {
                    HatSay?.Invoke("view " + v + ": no widening (top " + top + ", jump " + jump + ")");
                    continue;
                }
                float crown = 0f, half = 0f;
                int widestAt = jump;
                for (int r = top; r <= bottom; r++)
                {
                    if (r < jump)
                    {
                        crown = Mathf.Max(crown, W(r));
                    }
                    else if (W(r) > half)
                    {
                        half = W(r);
                        widestAt = r;
                    }
                }
                float low = 0.5f * (bottom - jump) + 0.5f;
                int mid = (jump + bottom) / 2;
                float centre = 0.5f * (left[mid] + right[mid]);
                // A brim drawn from a little above is a flat ellipse: 0.20-0.44 of its half width tall on the cowboy hat, both
                // fedoras, the straw hat and Kiiro's sun hat. GrimWorld's marine helmets' cheek guards (0.50-0.53) and a
                // beanie's turned-up cuff (Miho's, 0.67) widen at the foot of the sprite as a brim does, and built as
                // bowler hats under the old limit (0.8).
                if (half < BrimOverHead * headHalf || low < 2f || low > BrimFlat * half || crown > BrimCrown * half)
                {
                    HatSay?.Invoke("view " + v + ": half " + half + " head " + headHalf + " low " + low + " crown " + crown + " jump " + jump);
                    continue;
                }
                // Its lower half is in front of everything: its widths must follow an ellipse's.
                float off = 0f;
                int n = 0;
                for (int r = mid; r <= bottom; r++)
                {
                    float t = (r + 0.5f - mid) / low, want = half * Mathf.Sqrt(Mathf.Max(0f, 1f - t * t));
                    off += Mathf.Abs(W(r) - want) + 0.25f * Mathf.Abs(0.5f * (left[r] + right[r]) - centre);
                    n++;
                }
                // And solid: horns or ear flaps out to the sides leave gaps in it.
                int inEllipse = 0, solidIn = 0;
                for (int r = mid; r <= bottom; r++)
                {
                    float t = (r + 0.5f - mid) / low, reach = half * Mathf.Sqrt(Mathf.Max(0f, 1f - t * t));
                    for (int c = Mathf.CeilToInt(centre - reach); c <= Mathf.FloorToInt(centre + reach); c++)
                    {
                        if (c >= 0 && c < S)
                        {
                            inEllipse++;
                            solidIn += px[r * S + c].a >= HatSolid ? 1 : 0;
                        }
                    }
                }
                if (solidIn < BrimSolid * inEllipse)
                {
                    HatSay?.Invoke("view " + v + ": not solid, " + ((float)solidIn / Math.Max(1, inEllipse)).ToString("F2"));
                    continue;
                }
                if (off / n > BrimFit * half)
                {
                    HatSay?.Invoke("view " + v + ": not an ellipse, off " + (off / n / half).ToString("F2"));
                    continue;
                }
                int ellipseTop = jump;
                HatSay?.Invoke("view " + v + ": brim found, half " + half + " head " + headHalf + " low " + low + " crown " + crown + " (over head " + (half / headHalf).ToString("F2") + ", flat " + (low / half).ToString("F2") + ", crown share " + (crown / half).ToString("F2") + ")");
                brim.found[v] = true;
                detected[v] = true;
                brim.widestRow[v] = widestAt + 0.5f;
                brim.col[v] = centre;
                brim.row[v] = mid + 0.5f;
                brim.a[v] = half;
                brim.b[v] = low;
                crownHalf[v] = crown;
                crownCol[v] = centre;
                crownTop[v] = ellipseTop;
            }
            if (!brim.found[0])
            {
                return null;
            }
            // A brim seen from the side is lopsided (the crown off its middle, the front and back drawn apart), so where
            // the side sprites don't show a clean ellipse it is put there from the south one: the same rows, its width the
            // side sprite's widest from the brim's top down, and the slant the south ellipse's (a disc's ellipse is as
            // tall as its depth times the slant, so b = a_south * b_south / a_side).
            foreach (int v in new[] { 1, 2, 3 })
            {
                Color32[] px = sp.px[v];
                if (brim.found[v] || px == null)
                {
                    continue;
                }
                float most = 0f, at = brim.col[0], atRow = brim.row[0];
                for (int r = crownTop[0]; r < S; r++)
                {
                    int l = S, rr = -1;
                    for (int c = 0; c < S; c++)
                    {
                        if (px[r * S + c].a >= HatSolid)
                        {
                            l = Math.Min(l, c);
                            rr = Math.Max(rr, c);
                        }
                    }
                    if (rr >= l && 0.5f * (rr - l + 1) > most)
                    {
                        most = 0.5f * (rr - l + 1);
                        at = 0.5f * (l + rr);
                        atRow = r + 0.5f;
                    }
                }
                if (most <= 0f)
                {
                    continue;
                }
                bool side = v != 2;
                brim.found[v] = true;
                brim.col[v] = at;
                brim.row[v] = brim.row[0];
                brim.widestRow[v] = atRow;
                brim.a[v] = most;
                brim.b[v] = side ? brim.a[0] * brim.b[0] / most : brim.b[0];
                crownTop[v] = jumpOf[v] >= 0 ? jumpOf[v] : crownTop[0];
                // Its crown: the run of pixels down from its top through the rows above the brim, each row's run the one
                // over the last row's middle (a side sprite's brim tip, standing up behind, is left out).
                float seed = -1f, cl = S, cr = -1f;
                int lastWidth = 0, rows = 0;
                for (int r = 0; r < crownTop[v]; r++)
                {
                    int l = -1, rr = -1;
                    if (seed < 0f)
                    {
                        for (int c = 0; c < S && l < 0; c++)
                        {
                            if (px[r * S + c].a >= HatSolid)
                            {
                                l = c;
                            }
                        }
                        if (l < 0)
                        {
                            continue;
                        }
                        rr = l;
                        while (rr + 1 < S && px[r * S + rr + 1].a >= HatSolid)
                        {
                            rr++;
                        }
                    }
                    else
                    {
                        int at0 = Mathf.Clamp(Mathf.RoundToInt(seed), 0, S - 1);
                        if (px[r * S + at0].a < HatSolid)
                        {
                            continue;
                        }
                        l = rr = at0;
                        while (l - 1 >= 0 && px[r * S + l - 1].a >= HatSolid)
                        {
                            l--;
                        }
                        while (rr + 1 < S && px[r * S + rr + 1].a >= HatSolid)
                        {
                            rr++;
                        }
                    }
                    if (cr >= cl && rows >= 4 && rr - l > lastWidth + 8)
                    {
                        break;   // run into the brim behind
                    }
                    lastWidth = rr - l;
                    rows++;
                    seed = 0.5f * (l + rr);
                    cl = Mathf.Min(cl, l);
                    cr = Mathf.Max(cr, rr);
                }
                if (cr >= cl)
                {
                    crownCol[v] = 0.5f * (cl + cr + 1f);
                    crownHalf[v] = 0.5f * (cr - cl + 1f);
                }
                else
                {
                    crownCol[v] = at;
                    crownHalf[v] = side ? crownHalf[0] * most / brim.a[0] : crownHalf[0];
                }
            }
            if (!brim.found[1])
            {
                return null;
            }
            // The crown's sprites: what is above the ellipse's middle and, below its top, within the crown's width.
            Color32[][] crownPx = new Color32[4][];
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = sp.px[v];
                if (px == null)
                {
                    continue;
                }
                if (v == 3 && px == sp.px[1])
                {
                    crownPx[3] = null;
                    continue;
                }
                Color32[] o = (Color32[])px.Clone();
                if (brim.found[v])
                {
                    for (int r = 0; r < S; r++)
                    {
                        for (int c = 0; c < S; c++)
                        {
                            if (r + 0.5f > brim.row[v] || Mathf.Abs(c + 0.5f - crownCol[v]) > crownHalf[v] + 0.5f)
                            {
                                o[r * S + c] = new Color32(0, 0, 0, 0);
                            }
                        }
                    }
                }
                crownPx[v] = o;
            }
            brim.crownSprites = HairBuilder.From(crownPx[0], crownPx[1], crownPx[2], false, crownPx[3]);
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = brim.crownSprites.px[v];
                float[] l = new float[S], rr = new float[S];
                int first = -1, last = -1;
                for (int r = 0; r < S; r++)
                {
                    l[r] = -1f;
                    for (int c = 0; px != null && c < S; c++)
                    {
                        if (px[r * S + c].a >= HatSolid)
                        {
                            if (l[r] < 0f)
                            {
                                l[r] = c + 0.5f;
                            }
                            rr[r] = c + 0.5f;
                        }
                    }
                    if (l[r] >= 0f)
                    {
                        first = first < 0 ? r : first;
                        last = r;
                    }
                }
                if (first < 0)
                {
                    return null;
                }
                for (int r = 0; r < S; r++)
                {
                    int from = r < first ? first : r > last ? last : r;
                    while (l[from] < 0f)
                    {
                        from--;   // a gap inside: the row above
                    }
                    if (from != r)
                    {
                        l[r] = l[from];
                        rr[r] = rr[from];
                    }
                }
                brim.crownLeft[v] = l;
                brim.crownRight[v] = rr;
                brim.crownFirst[v] = first;
            }
            if (sp.px[3] == sp.px[1])
            {
                brim.found[3] = true;
                brim.col[3] = brim.col[1];
                brim.row[3] = brim.row[1];
                brim.widestRow[3] = brim.widestRow[1];
                brim.a[3] = brim.a[1];
                brim.b[3] = brim.b[1];
            }
            // In the model: its middle and half sizes from the south (across, height) and east (front to back) sprites,
            // through the head fit, so it sits as the rest of the hat does.
            Func<int, float, float, Vector3> Place = (v, c, r) =>
            {
                fit.FromSprite(v, ref c, ref r);
                return v == 0 ? frame.GamePlace(c, r, 0f) : frame.GamePlace(0f, r, c);
            };
            Vector3 s0 = Place(0, brim.col[0] - brim.a[0], brim.row[0]), s1 = Place(0, brim.col[0] + brim.a[0], brim.row[0]);
            Vector3 e0 = Place(1, brim.col[1] - brim.a[1], brim.row[1]), e1 = Place(1, brim.col[1] + brim.a[1], brim.row[1]);
            // Front to back, its middle is the crown's: a side sprite's widest row is lopsided (the back of the brim drawn
            // longer), and the straw hat's brim stood short of its face.
            Vector3 crownMid = Place(1, crownCol[1], brim.row[1]);
            brim.centre = new Vector3(0.5f * (s0.x + s1.x), 0.5f * (s0.y + e0.y), crownMid.z);
            brim.thick = HatBrimThick;
            // Its tips, each way, from the south sprite (left and right) and the east one (front and back): the column
            // furthest out among the brim's rows, and its row. Sprites draw a brim tipped (the straw hat's front up above
            // the forehead and its back down), and laid flat at its middle's height with one reach the front of it was
            // buried in the chibi's face.
            Vector3 Tip(int v, bool right, out float column)
            {
                Color32[] px = sp.px[v];
                int best = right ? -1 : S, rowSum = 0, rowCount = 0;
                for (int r = crownTop[v]; r < S; r++)
                {
                    for (int k = 0; k < S; k++)
                    {
                        int c = right ? S - 1 - k : k;
                        if (px[r * S + c].a < HatSolid)
                        {
                            continue;
                        }
                        if (right ? c > best : c < best)
                        {
                            best = c;
                            rowSum = r;
                            rowCount = 1;
                        }
                        else if (c == best)
                        {
                            rowSum += r;
                            rowCount++;
                        }
                        break;
                    }
                }
                column = best + (right ? 1f : 0f);
                return Place(v, column, rowSum / (float)Math.Max(1, rowCount) + 0.5f);
            }
            float cxn, cxp, czp, czn;
            Vector3 placedMid = brim.centre;   // the middle as the sprites place it, which the tips are measured from
            Vector3 xn = Tip(0, true, out cxn), xp = Tip(0, false, out cxp), zp = Tip(1, true, out czp), zn = Tip(1, false, out czn);   // the south sprite's right is the figure's left
            // The crown as a real one sits: round the head, however much narrower it is drawn (Maru, 2026-12-09: the straw
            // hat's crown, carved from its small drawn one and the skull cap, came out a strange shape, and its brim short).
            // Its foot is an oval round the head's widest above the brim (without the ears), HatCrownClear off it; the
            // whole hat is scaled by how much wider that is than the drawn crown, so each brim tip stands as far past the
            // crown, in proportion, as it is drawn, and the crown is as tall, in proportion, as drawn (at least over the
            // head), narrowing up it as the drawn crown does.
            {
                Piece body = pieces[0];
                bool[] onHead = OnHead();
                Vector3[] noEars;
                body.keys.TryGetValue("No_Human_Ears", out noEars);
                float x0 = float.MaxValue, x1 = float.MinValue, z0 = float.MaxValue, z1 = float.MinValue, headTop = float.MinValue;
                for (int i = 0; i < body.rest.Length; i++)
                {
                    if (!onHead[i])
                    {
                        continue;
                    }
                    Vector3 q = noEars != null ? body.rest[i] + noEars[i] : body.rest[i];
                    headTop = Mathf.Max(headTop, q.y);
                    if (q.y >= brim.centre.y - 0.01f)
                    {
                        x0 = Mathf.Min(x0, q.x);
                        x1 = Mathf.Max(x1, q.x);
                        z0 = Mathf.Min(z0, q.z);
                        z1 = Mathf.Max(z1, q.z);
                    }
                }
                if (x1 < x0)
                {
                    return null;
                }
                brim.centre = new Vector3(0.5f * (x0 + x1), brim.centre.y, 0.5f * (z0 + z1));
                brim.crownRx = 0.5f * (x1 - x0) + HatCrownClear;
                brim.crownRz = 0.5f * (z1 - z0) + HatCrownClear;
                // Cells a pixel, by the south sprite's crown, for every way: the sprites share one scale, and a side sprite's
                // crown is drawn short and narrow (its top foreshortened), which made the straw hat's brim 0.68 cells deep.
                float sx = brim.crownRx / Mathf.Max(1f, crownHalf[0]), sz = sx;
                brim.reachXn = Mathf.Max(brim.crownRx + 0.03f, (cxn - crownCol[0]) * sx);
                brim.reachXp = Mathf.Max(brim.crownRx + 0.03f, (crownCol[0] - cxp) * sx);
                brim.reachZp = Mathf.Max(brim.crownRz + 0.03f, (czp - crownCol[1]) * sz);
                brim.reachZn = Mathf.Max(brim.crownRz + 0.03f, (crownCol[1] - czn) * sz);
                // Its top where the south sprite draws it against the head (through the head fit, so as far over the head's
                // top as drawn over the 2D head's), not its drawn height at the widening's scale: VAE's fedora, widened about
                // 1.6 times, came out a stovepipe in the game.
                float drawnTop = Place(0, crownCol[0], brim.crownFirst[0] + 0.5f).y;
                brim.crownHeight = Mathf.Max(drawnTop - brim.centre.y, headTop - brim.centre.y + 1.5f * HatCrownClear);
                for (int b = 0; b < HatBrim.CrownBands; b++)
                {
                    float t = b / (HatBrim.CrownBands - 1f);
                    for (int v = 0; v < 2; v++)
                    {
                        int r = Mathf.Clamp(Mathf.RoundToInt(brim.row[v] - 0.5f - t * (brim.row[v] - 0.5f - brim.crownFirst[v])), 0, S - 1);
                        float w = 0.5f * (brim.crownRight[v][r] - brim.crownLeft[v][r]) / Mathf.Max(1f, crownHalf[v]);
                        (v == 0 ? brim.crownWx : brim.crownWz)[b] = Mathf.Clamp(w, 0.2f, 1f);
                    }
                }
            }
            // Each tip's lift as a slope (its rise over its reach where the sprites put it), carried to the new reach.
            Func<Vector3, float, float, float> Lift = (tip, was, reach) => Mathf.Clamp((tip.y - brim.centre.y) / Mathf.Max(0.02f, was), -BrimTipDown, BrimTipUp) * reach;
            brim.liftXp = Lift(xp, Mathf.Abs(xp.x - placedMid.x), brim.reachXp);
            brim.liftXn = Lift(xn, Mathf.Abs(xn.x - placedMid.x), brim.reachXn);
            brim.liftZp = Lift(zp, Mathf.Abs(zp.z - placedMid.z), brim.reachZp);
            brim.liftZn = Lift(zn, Mathf.Abs(zn.z - placedMid.z), brim.reachZn);
            float headFront = float.MinValue;
            foreach (Vector3 q in pieces[0].rest)
            {
                if (Mathf.Abs(q.y - brim.centre.y) < 0.02f && Mathf.Abs(q.x - brim.centre.x) < 0.05f)
                {
                    headFront = Mathf.Max(headFront, q.z);
                }
            }
            HatSay?.Invoke("brim: centre " + brim.centre.ToString("F3") + ", head front at its height " + headFront.ToString("F3"));
            HatSay?.Invoke("brim: reaches x " + brim.reachXp.ToString("F3") + "/" + brim.reachXn.ToString("F3") + " z " + brim.reachZp.ToString("F3") + "/" + brim.reachZn.ToString("F3")
                + ", lifts x " + brim.liftXp.ToString("F3") + "/" + brim.liftXn.ToString("F3") + " z " + brim.liftZp.ToString("F3") + "/" + brim.liftZn.ToString("F3"));
            brim.crownShare = brim.crownRx / brim.ax;
            return brim;
        }

        // ---- in the game (WalkFigures.BuiltHats)

        // What a hat build reads of the figure made ready on the main thread, so the build itself can run on another: the
        // head and body boxes, the head's vertices and the hair builder's head (which reads the game's sprites). The hair
        // builder (the frame) or null if there is none.
        internal HairBuilder PrepareHatBuilds()
        {
            AddonBoxes();
            OnHead();
            HairBuilder frame = Builder(false);
            return frame != null && frame.HeadMask(0) != null ? frame : null;
        }

#if AUTOTEST
        internal Posed PosedFor(int id)
        {
            Posed p;
            return posed.TryGetValue(id, out p) ? p : null;
        }

        // Whether the hair it last drew was a style cut under a built hat (UnderBuiltHat).
        internal bool HairCut(Posed p)
        {
            return p.hairShownPiece != null && tuckedBuilt.ContainsValue(p.hairShownPiece);
        }
#endif

        // A built hat given its image (on the main thread, as textures are made there).
        internal static void HatTexture(Piece hat, Color32[] atlas, string name)
        {
            int w, h;
            AtlasSize(atlas, out w, out h);   // the sprites side by side, or a painted hat's square (HatPaint.cs)
            Texture2D t = new Texture2D(w, h, TextureFormat.RGBA32, true);
            t.SetPixels32(atlas);
            t.Apply(true);
            t.wrapMode = TextureWrapMode.Clamp;
            t.filterMode = FilterMode.Bilinear;
            t.name = "Marus_Hat_" + name;
            hat.texture = t;
        }

        // The built hat on the head, in the apparel's colour, its outline in that times the hat's own mean colour.
        internal void DrawBuiltHat(Posed p, Piece hat, Vector3 position, float yaw, float size, Color tint)
        {
            DrawAddon(p, hat, true, position, yaw, size, tint, EdgeClothes + ClothesKinds - 1);   // outermost
        }

        // The hair builder's frame with this hat's eye lift (HairBuilder.SpritePlace).
        internal sealed class HatFrame
        {
            private readonly HairBuilder hair;
            public readonly float lift;

            public HatFrame(HairBuilder hair, float lift)
            {
                this.hair = hair;
                this.lift = lift;
            }

            public bool SpritePlace(Vector3 p, out float X, out float Y, out float Z)
            {
                return hair.SpritePlace(p, lift, out X, out Y, out Z);
            }

            public Vector3 GamePlace(float X, float Y, float Z)
            {
                return hair.GamePlace(X, Y, Z, lift);
            }

            public bool[] HeadMask(int v)
            {
                return hair.HeadMask(v);
            }
        }

        internal static float FaceCover = 0.5f;    // share of the 2D face below the eyes a helmet's south sprite covers to count as over the face

        // Whether the hat is drawn over the face (a plate helmet's T slit, a visor): its openings are on the 2D eyes and
        // must stay on the chibi's, so it takes no eye lift. The 2D head's face is its outline from a little above the eye
        // line to two fifths of the way down to its chin.
        private static bool CoversFace(HairBuilder.Sprites sp, HairBuilder hair)
        {
            return FaceCoverShare(sp, hair) >= FaceCover;
        }

        // The share of the 2D face below the eyes (CoversFace's rows) the south sprite covers; 0 without a head or sprite.
        // Also read by BuiltHats' stand-in rules (face-only headgear).
        internal static float FaceCoverShare(HairBuilder.Sprites sp, HairBuilder hair)
        {
            const int S = HairBuilder.Size;
            bool[] head = hair.HeadMask(0);
            if (head == null || sp.px[0] == null)
            {
                return 0f;
            }
            int chin = 0;
            for (int i = 0; i < head.Length; i++)
            {
                if (head[i])
                {
                    chin = Math.Max(chin, i / S);
                }
            }
            int from = Mathf.RoundToInt(HairBuilder.HatEyeRow) - 4, to = from + Mathf.RoundToInt(0.4f * (chin - from));
            int face = 0, covered = 0;
            for (int r = Math.Max(0, from); r <= to && r < S; r++)
            {
                for (int c = 0; c < S; c++)
                {
                    if (head[r * S + c])
                    {
                        face++;
                        covered += sp.px[0][r * S + c].a >= HatSolid ? 1 : 0;
                    }
                }
            }
            HatSay?.Invoke("face covered " + ((float)covered / Math.Max(1, face)).ToString("F2"));
            return face > 0 ? (float)covered / face : 0f;
        }

        // Only the shell's outside (2026-12-10, Maru: a hood "should just be an outer shell"): the carved shell is two or
        // three voxels thick, and where its inside isn't under the skin (round a hood's face opening, the insides of
        // its flaps over the neck, a helmet's lower rim) it showed as a skirt turned in toward the head. A triangle is
        // the inside if the line out along its normal meets the body within HatInnerReach, or it faces the head's
        // middle from that near the skin. The brim is kept whole (its underside faces the shoulders but is the brim).
        // The figure's materials draw both sides (cullMode None), so the outside alone reads from within too.
        private void OuterOnly(List<Vector3> verts, List<int> tris, HatBrim brim, float cell)
        {
            Piece body = pieces[0];
            int[] bt = body.tris;
            Vector3 lo = verts[0], hi = verts[0];
            foreach (Vector3 v in verts)
            {
                lo = Vector3.Min(lo, v);
                hi = Vector3.Max(hi, v);
            }
            Vector3 grow = Vector3.one * (HatInnerReach + 0.02f);
            lo -= grow;
            hi += grow;
            List<int> near = new List<int>();
            Vector3 headMid = Vector3.zero;
            int headCount = 0;
            bool[] head = OnHead();
            for (int k = 0; k < bt.Length; k += 3)
            {
                Vector3 a = body.rest[bt[k]], b = body.rest[bt[k + 1]], c = body.rest[bt[k + 2]];
                Vector3 m = (a + b + c) / 3f;
                if (m.x >= lo.x && m.y >= lo.y && m.z >= lo.z && m.x <= hi.x && m.y <= hi.y && m.z <= hi.z)
                {
                    near.Add(k);
                }
                if (head[bt[k]])
                {
                    headMid += a;
                    headCount++;
                }
            }
            headMid /= Mathf.Max(1, headCount);
            List<int> kept = new List<int>(tris.Count);
            int dropped = 0;
            for (int t = 0; t < tris.Count; t += 3)
            {
                Vector3 a = verts[tris[t]], b = verts[tris[t + 1]], c = verts[tris[t + 2]];
                Vector3 n = Vector3.Cross(b - a, c - a).normalized * windingSign;
                Vector3 mid = (a + b + c) / 3f;
                bool inner = false;
                if (brim == null || !brim.Holds(mid, cell, n))
                {
                    float nearest = float.MaxValue;
                    foreach (int k in near)
                    {
                        Vector3 p = body.rest[bt[k]], q = body.rest[bt[k + 1]], r = body.rest[bt[k + 2]];
                        float hit = RayHit(mid, n, p, q, r);
                        if (hit >= 0f && hit < HatInnerReach)
                        {
                            inner = true;
                            break;
                        }
                        nearest = Mathf.Min(nearest, (mid - ClosestOnTriangle(mid, p, q, r)).sqrMagnitude);
                    }
                    if (!inner)
                    {
                        // Facing back toward the head's middle (against the way out from it): the shell's inside, as
                        // a hood's rim turned in round the face, which looks past the cheeks rather than at them.
                        Vector3 outward = (mid - headMid).normalized;
                        inner = Vector3.Dot(n, outward) < -HatInnerFacing
                            || (Vector3.Dot(n, -outward) > 0.5f && nearest < HatInnerReach * HatInnerReach);
                    }
                }
                if (inner)
                {
                    dropped++;
                    continue;
                }
                kept.Add(tris[t]);
                kept.Add(tris[t + 1]);
                kept.Add(tris[t + 2]);
            }
            HatSay?.Invoke("outer only: " + dropped + " of " + tris.Count / 3 + " triangles were the shell's inside");
            tris.Clear();
            tris.AddRange(kept);
        }

        // A hat's sprites placed as the game draws them: its apparel's drawData moves (and scales) the sprite on the head
        // (2026-12-10: GrimWorld's winged helmets, Imperial Warden, Lion, Castellan, draw the helmet low on a tall canvas
        // to leave room for the wings and lift it 0.25 cells, so built from the sprite as it lies the helmet sat low and
        // the face showed above it among the wings). Head apparel is drawn on the head's plane, HatPlane cells across.
        internal const float HatPlane = 1.5f;

        internal static HairBuilder.Sprites HatSpritesPlaced(HairBuilder.Sprites sp, Vector3[] offset, float scale)
        {
            const int S = HairBuilder.Size;
            if (sp == null)
            {
                return null;
            }
            bool any = Mathf.Abs(scale - 1f) > 1e-3f;
            foreach (Vector3 o in offset)
            {
                any |= Mathf.Abs(o.x) > 1e-4f || Mathf.Abs(o.z) > 1e-4f;
            }
            if (!any)
            {
                return sp;
            }
            Color32[][] moved = new Color32[4][];
            for (int v = 0; v < 4; v++)
            {
                Color32[] px = sp.px[v];
                if (px == null)
                {
                    continue;
                }
                float dx = offset[v].x / HatPlane * S, dy = -offset[v].z / HatPlane * S;   // pixels: right, and down the rows
                Color32[] o = new Color32[S * S];
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        float x = (c + 0.5f - dx - 0.5f * S) / scale + 0.5f * S - 0.5f;
                        float y = (r + 0.5f - dy - 0.5f * S) / scale + 0.5f * S - 0.5f;
                        o[r * S + c] = x < -1f || y < -1f || x > S || y > S ? new Color32(0, 0, 0, 0) : HairBuilder.Sample(px, x, y);
                    }
                }
                moved[v] = o;
            }
            return HairBuilder.From(moved[0], moved[1], moved[2], false, sp.west ? moved[3] : null);
        }

        // Each view's offset (south, east, north, west) and the scale of an apparel's drawData, for HatSpritesPlaced.
        internal static Vector3[] HatOffsets(ThingDef def, out float scale)
        {
            Vector3[] o = new Vector3[4];
            scale = 1f;
            DrawData d = def?.apparel?.drawData;
            if (d == null)
            {
                return o;
            }
            Rot4[] rots = { Rot4.South, Rot4.East, Rot4.North, Rot4.West };
            for (int v = 0; v < 4; v++)
            {
                o[v] = d.OffsetForRot(rots[v]);
            }
            scale = d.scale > 0f ? d.scale : 1f;
            return o;
        }

        // A brimmed hat's bits outside the crown at the brim's height dropped (2026-12-10): the skull cap round the forehead
        // and the cut-down join of crown and brim left a few crown triangles out past the crown's foot lying on the brim,
        // drawn in the band's colour as dark flaps on the cowboy hat's and War Dogs' fedora's front brim. Out there and
        // no higher than the brim's top, a crown triangle is under the brim or through it, so it goes.
        private void UnderBrim(List<Vector3> verts, List<int> tris, HatBrim brim, float cell)
        {
            List<int> kept = new List<int>(tris.Count);
            int dropped = 0;
            for (int t = 0; t < tris.Count; t += 3)
            {
                Vector3 a = verts[tris[t]], b = verts[tris[t + 1]], c = verts[tris[t + 2]];
                Vector3 mid = (a + b + c) / 3f;
                Vector3 n = Vector3.Cross(b - a, c - a).normalized * windingSign;
                bool onBrim = brim.Holds(mid, cell, n);
                float ex = (mid.x - brim.centre.x) / brim.crownRx, ez = (mid.z - brim.centre.z) / brim.crownRz;
                bool outside = ex * ex + ez * ez > 1.1f * 1.1f;
                if (!onBrim && outside && mid.y <= brim.HeightAt(mid.x, mid.z) + brim.thick + cell)
                {
                    dropped++;
                    continue;
                }
                kept.Add(tris[t]);
                kept.Add(tris[t + 1]);
                kept.Add(tris[t + 2]);
            }
            HatSay?.Invoke("under the brim: " + dropped + " crown triangles past its foot dropped");
            tris.Clear();
            tris.AddRange(kept);
            // And the crown's foot drawn in to its oval: the cut-down crown's lowest ring flared out over the brim in
            // tabs (the band's colour on the brim). Crown vertices (on no brim triangle) at the brim's height and past
            // the foot's oval are moved straight in to it.
            bool[] onBrimVert = new bool[verts.Count];
            for (int t = 0; t < tris.Count; t += 3)
            {
                Vector3 a = verts[tris[t]], b = verts[tris[t + 1]], c = verts[tris[t + 2]];
                Vector3 n = Vector3.Cross(b - a, c - a).normalized * windingSign;
                if (brim.Holds((a + b + c) / 3f, cell, n))
                {
                    onBrimVert[tris[t]] = onBrimVert[tris[t + 1]] = onBrimVert[tris[t + 2]] = true;
                }
            }
            int moved = 0;
            for (int i = 0; i < verts.Count; i++)
            {
                Vector3 p = verts[i];
                if (onBrimVert[i] || p.y > brim.HeightAt(p.x, p.z) + 3f * brim.thick + cell)
                {
                    continue;
                }
                float ex = (p.x - brim.centre.x) / brim.crownRx, ez = (p.z - brim.centre.z) / brim.crownRz;
                float r = Mathf.Sqrt(ex * ex + ez * ez);
                if (r > 1f)
                {
                    verts[i] = new Vector3(brim.centre.x + (p.x - brim.centre.x) / r, p.y, brim.centre.z + (p.z - brim.centre.z) / r);
                    moved++;
                }
            }
            HatSay?.Invoke("under the brim: " + moved + " crown foot vertices drawn in to its oval");
        }

        // The cut-down hat smoothed (2026-12-10, Maru: would smoothing help?): the surface nets are smoothed on the voxels,
        // but lumps several voxels across outlive the cut to a few hundred triangles. Taubin's way (a pass toward the
        // neighbours' mean, then one as far back out, a touch further), so it rounds without shrinking. The open edges
        // (where the inside under the skin was dropped) and the brim (built flat) stay put.
        private void SmoothHat(List<Vector3> verts, List<int> tris, HatBrim brim, float cell)
        {
            int n = verts.Count;
            List<int>[] near = new List<int>[n];
            Dictionary<long, int> edgeUse = new Dictionary<long, int>();
            for (int t = 0; t < tris.Count; t += 3)
            {
                for (int e = 0; e < 3; e++)
                {
                    int a = tris[t + e], b = tris[t + (e + 1) % 3];
                    (near[a] = near[a] ?? new List<int>()).Add(b);
                    long key = (long)Math.Min(a, b) * n + Math.Max(a, b);
                    int c;
                    edgeUse.TryGetValue(key, out c);
                    edgeUse[key] = c + 1;
                }
            }
            bool[] pinned = new bool[n];
            foreach (KeyValuePair<long, int> kv in edgeUse)
            {
                if (kv.Value == 1)
                {
                    pinned[kv.Key / n] = true;
                    pinned[kv.Key % n] = true;
                }
            }
            if (brim != null)
            {
                for (int t = 0; t < tris.Count; t += 3)
                {
                    Vector3 a = verts[tris[t]], b = verts[tris[t + 1]], c = verts[tris[t + 2]];
                    Vector3 nrm = Vector3.Cross(b - a, c - a).normalized * windingSign;
                    if (brim.Holds((a + b + c) / 3f, cell, nrm))
                    {
                        pinned[tris[t]] = pinned[tris[t + 1]] = pinned[tris[t + 2]] = true;
                    }
                }
            }
            Vector3[] pos = verts.ToArray();
            for (int pass = 0; pass < 2 * HatSmooth; pass++)
            {
                float k = (pass & 1) == 0 ? 0.5f : -0.53f;
                Vector3[] next = (Vector3[])pos.Clone();
                for (int v = 0; v < n; v++)
                {
                    if (pinned[v] || near[v] == null)
                    {
                        continue;
                    }
                    Vector3 mean = Vector3.zero;
                    foreach (int w in near[v])
                    {
                        mean += pos[w];
                    }
                    next[v] = pos[v] + k * (mean / near[v].Count - pos[v]);
                }
                pos = next;
            }
            for (int v = 0; v < n; v++)
            {
                verts[v] = pos[v];
            }
        }

        // Distance along the ray from o in way d to triangle abc (either side), or -1 if it misses.
        private static float RayHit(Vector3 o, Vector3 d, Vector3 a, Vector3 b, Vector3 c)
        {
            Vector3 e1 = b - a, e2 = c - a;
            Vector3 pv = Vector3.Cross(d, e2);
            float det = Vector3.Dot(e1, pv);
            if (Mathf.Abs(det) < 1e-9f)
            {
                return -1f;
            }
            float inv = 1f / det;
            Vector3 tv = o - a;
            float u = Vector3.Dot(tv, pv) * inv;
            if (u < 0f || u > 1f)
            {
                return -1f;
            }
            Vector3 qv = Vector3.Cross(tv, e1);
            float v = Vector3.Dot(d, qv) * inv;
            if (v < 0f || u + v > 1f)
            {
                return -1f;
            }
            float t = Vector3.Dot(e2, qv) * inv;
            return t > 0f ? t : -1f;
        }

        // Each place of the hat nearer the head's skin than HatClear, or under it, moved out along the skin's normal to
        // HatClear: the fitted outline stands only a pixel or two off the 2D head, and smoothing and cutting down pull a
        // shell in by about a voxel, so close helmets (VAE's troopers) and the chef's toque's band showed skin through.
        private void ClearOfHead(List<Vector3> verts, List<int> tris)
        {
            // 2026-12-10 (Maru: smoothing tends to make a hat smaller, so it may need anti-clipping after): measured,
            // smoothing didn't add clipping, but two kinds were left. Corners alone were cleared, so a flat triangle
            // between two cleared corners still cut through the round skull; and only the head's skin was looked at, so
            // a hood's flaps sank up to 0.16 cells into the shoulders and chest (anim_scripts/hatbuild/clipcheck.py).
            // Now every body triangle near the hat counts, and points across each hat triangle too (its edges' middles,
            // its middle, its thirds): one under the clearance pushes the triangle's corners out along the skin's
            // normal by its shortfall. A few passes, as a push can bring a neighbour under.
            Piece body = pieces[0];
            int[] t = body.tris;
            Vector3 lo = verts[0], hi = verts[0];
            foreach (Vector3 p in verts)
            {
                lo = Vector3.Min(lo, p);
                hi = Vector3.Max(hi, p);
            }
            Vector3 grow = Vector3.one * 0.05f;
            lo -= grow;
            hi += grow;
            List<int> on = new List<int>();
            for (int k = 0; k < t.Length; k += 3)
            {
                Vector3 a = body.rest[t[k]], b = body.rest[t[k + 1]], c = body.rest[t[k + 2]];
                Vector3 mn = Vector3.Min(a, Vector3.Min(b, c)), mx = Vector3.Max(a, Vector3.Max(b, c));
                if (mx.x >= lo.x && mx.y >= lo.y && mx.z >= lo.z && mn.x <= hi.x && mn.y <= hi.y && mn.z <= hi.z)
                {
                    on.Add(k);
                }
            }
            // How far a place is short of the clearance (0 if clear), and the way out.
            Func<Vector3, Vector3> Shortfall = v =>
            {
                float best = float.MaxValue;
                Vector3 nearest = v, normal = Vector3.up;
                foreach (int k in on)
                {
                    Vector3 a = body.rest[t[k]], b = body.rest[t[k + 1]], c = body.rest[t[k + 2]];
                    Vector3 q = ClosestOnTriangle(v, a, b, c);
                    float d = (v - q).sqrMagnitude;
                    if (d < best)
                    {
                        best = d;
                        nearest = q;
                        normal = Vector3.Cross(b - a, c - a).normalized * windingSign;
                    }
                }
                float above = Vector3.Dot(v - nearest, normal);
                if (above < HatClear && best < 4f * HatClear * HatClear + above * above)
                {
                    return normal * (HatClear - above);
                }
                return Vector3.zero;
            };
            Vector3[] W = { new Vector3(0.5f, 0.5f, 0f), new Vector3(0f, 0.5f, 0.5f), new Vector3(0.5f, 0f, 0.5f), new Vector3(1f / 3f, 1f / 3f, 1f / 3f),
                new Vector3(0.5f, 0.25f, 0.25f), new Vector3(0.25f, 0.5f, 0.25f), new Vector3(0.25f, 0.25f, 0.5f) };
            for (int pass = 0; pass < 3; pass++)
            {
                Vector3[] push = new Vector3[verts.Count];
                bool any = false;
                for (int i = 0; i < verts.Count; i++)
                {
                    Vector3 s = Shortfall(verts[i]);
                    if (s.sqrMagnitude > 0f)
                    {
                        push[i] = s;
                        any = true;
                    }
                }
                for (int k = 0; k + 2 < tris.Count; k += 3)
                {
                    Vector3 a = verts[tris[k]], b = verts[tris[k + 1]], c = verts[tris[k + 2]];
                    Vector3 most = Vector3.zero;
                    foreach (Vector3 w in W)
                    {
                        Vector3 s = Shortfall(a * w.x + b * w.y + c * w.z);
                        if (s.sqrMagnitude > most.sqrMagnitude)
                        {
                            most = s;
                        }
                    }
                    if (most.sqrMagnitude == 0f)
                    {
                        continue;
                    }
                    any = true;
                    for (int e = 0; e < 3; e++)
                    {
                        if (most.sqrMagnitude > push[tris[k + e]].sqrMagnitude)
                        {
                            push[tris[k + e]] = most;
                        }
                    }
                }
                if (!any)
                {
                    break;
                }
                for (int i = 0; i < verts.Count; i++)
                {
                    verts[i] += push[i];
                }
            }
        }

        // Drops the vertices no triangle uses, renumbering the triangles.
        private static void Compact(List<Vector3> verts, List<int> tris)
        {
            int[] map = new int[verts.Count];
            for (int i = 0; i < map.Length; i++)
            {
                map[i] = -1;
            }
            List<Vector3> used = new List<Vector3>();
            for (int t = 0; t < tris.Count; t++)
            {
                int v = tris[t];
                if (map[v] < 0)
                {
                    map[v] = used.Count;
                    used.Add(verts[v]);
                }
                tris[t] = map[v];
            }
            verts.Clear();
            verts.AddRange(used);
        }

        // Fills inside (where the body is, by its surface crossings paired along each line) and hidden (per view, whether
        // the body is margin voxels or more nearer that view's viewer) for the lines front to back (alongZ) or side to side.
        private static void Columns(Piece body, Vector3 origin, float cell, int nx, int ny, int nz, bool alongZ, bool[] inside, bool[] hidden, int margin)
        {
            Vector3[] p = body.rest;
            int[] t = body.tris;
            int n = nx * ny * nz;
            int na = alongZ ? nx : nz, nl = alongZ ? nz : nx;   // across the lines, and along them
            List<float>[] hits = new List<float>[na * ny];
            for (int k = 0; k < t.Length; k += 3)
            {
                Vector3 a = p[t[k]], b = p[t[k + 1]], c = p[t[k + 2]];
                // The triangle in the plane across the lines: (u, y) with u = x for lines along z, z for lines along x.
                float au = alongZ ? a.x : a.z, bu = alongZ ? b.x : b.z, cu = alongZ ? c.x : c.z;
                float al = alongZ ? a.z : a.x, bl = alongZ ? b.z : b.x, cl = alongZ ? c.z : c.x;
                float uo = alongZ ? origin.x : origin.z;
                int u0 = Mathf.Max(0, Mathf.FloorToInt((Mathf.Min(au, Mathf.Min(bu, cu)) - uo) / cell - 0.5f));
                int u1 = Mathf.Min(na - 1, Mathf.CeilToInt((Mathf.Max(au, Mathf.Max(bu, cu)) - uo) / cell - 0.5f));
                int y0 = Mathf.Max(0, Mathf.FloorToInt((Mathf.Min(a.y, Mathf.Min(b.y, c.y)) - origin.y) / cell - 0.5f));
                int y1 = Mathf.Min(ny - 1, Mathf.CeilToInt((Mathf.Max(a.y, Mathf.Max(b.y, c.y)) - origin.y) / cell - 0.5f));
                float den = (bu - au) * (c.y - a.y) - (cu - au) * (b.y - a.y);
                if (Mathf.Abs(den) < 1e-12f)
                {
                    continue;
                }
                for (int jy = y0; jy <= y1; jy++)
                {
                    for (int iu = u0; iu <= u1; iu++)
                    {
                        float u = uo + (iu + 0.5f) * cell, y = origin.y + (jy + 0.5f) * cell;
                        float w1 = ((u - au) * (c.y - a.y) - (cu - au) * (y - a.y)) / den;
                        float w2 = ((bu - au) * (y - a.y) - (u - au) * (b.y - a.y)) / den;
                        if (w1 < 0f || w2 < 0f || w1 + w2 > 1f)
                        {
                            continue;
                        }
                        int line = jy * na + iu;
                        if (hits[line] == null)
                        {
                            hits[line] = new List<float>();
                        }
                        hits[line].Add(al + w1 * (bl - al) + w2 * (cl - al));
                    }
                }
            }
            float lo0 = alongZ ? origin.z : origin.x;
            int far = alongZ ? 0 : 1;   // the view whose viewer is toward + along the lines (south along z, east along x)
            int nearV = alongZ ? 2 : 3;  // and toward - (north, west)
            for (int jy = 0; jy < ny; jy++)
            {
                for (int iu = 0; iu < na; iu++)
                {
                    List<float> h = hits[jy * na + iu];
                    if (h == null || h.Count < 2)
                    {
                        continue;
                    }
                    h.Sort();
                    bool[] inLine = new bool[nl];
                    for (int m = 0; m + 1 < h.Count; m += 2)
                    {
                        int from = Mathf.Max(0, Mathf.CeilToInt((h[m] - lo0) / cell - 0.5f));
                        int to = Mathf.Min(nl - 1, Mathf.FloorToInt((h[m + 1] - lo0) / cell - 0.5f));
                        for (int s = from; s <= to; s++)
                        {
                            inLine[s] = true;
                        }
                    }
                    // Hidden from + if there is body at margin or more further along; from - if at margin or more back.
                    int lastIn = -1, firstIn = nl;
                    for (int s = 0; s < nl; s++)
                    {
                        if (inLine[s])
                        {
                            lastIn = s;
                            firstIn = Mathf.Min(firstIn, s);
                        }
                    }
                    for (int s = 0; s < nl; s++)
                    {
                        int q = alongZ ? (s * ny + jy) * nx + iu : (iu * ny + jy) * nx + s;
                        inside[q] = inLine[s];
                        if (lastIn >= s + margin)
                        {
                            hidden[far * n + q] = true;
                        }
                        if (firstIn <= s - margin)
                        {
                            hidden[nearV * n + q] = true;
                        }
                    }
                }
            }
        }

        // Each level cut to the rounded square its voxels' extent fits (|dx/rx|^HatRound + |dz/rz|^HatRound <= 1 about
        // the extent's middle): views from four sides can't tell a round brim from a square one.
        private static void RoundLevels(bool[] occ, int nx, int ny, int nz)
        {
            for (int j = 0; j < ny; j++)
            {
                int i0 = nx, i1 = -1, k0 = nz, k1 = -1;
                for (int k = 0; k < nz; k++)
                {
                    for (int i = 0; i < nx; i++)
                    {
                        if (occ[(k * ny + j) * nx + i])
                        {
                            i0 = Math.Min(i0, i);
                            i1 = Math.Max(i1, i);
                            k0 = Math.Min(k0, k);
                            k1 = Math.Max(k1, k);
                        }
                    }
                }
                if (i1 < 0)
                {
                    continue;
                }
                float mi = 0.5f * (i0 + i1), mk = 0.5f * (k0 + k1);
                float ri = 0.5f * (i1 - i0) + 0.75f, rk = 0.5f * (k1 - k0) + 0.75f;
                for (int k = k0; k <= k1; k++)
                {
                    for (int i = i0; i <= i1; i++)
                    {
                        float d = Mathf.Pow(Mathf.Abs(i - mi) / ri, HatRound) + Mathf.Pow(Mathf.Abs(k - mk) / rk, HatRound);
                        if (d > 1f)
                        {
                            occ[(k * ny + j) * nx + i] = false;
                        }
                    }
                }
            }
        }

        // The mesh textured from the sprites, each triangle from the one facing it most that shows it (the inside of a
        // shell from the side it faces into), split where neighbours take different ones, riding the head bone.
        private Piece TexturedHat(string name, HairBuilder.Sprites sp, HatFrame frame, HeadFit fit, HatBrim brim, float cell, List<Vector3> verts, List<int> tris, out Color32[] atlas)
        {
            const int S = HairBuilder.Size;
            Vector3[] smooth = Normals(verts.ToArray(), tris.ToArray());
            List<Vector3> rest = new List<Vector3>();
            List<Vector3> normal = new List<Vector3>();
            List<Vector2> uvs = new List<Vector2>();
            List<int> outTris = new List<int>();
            Dictionary<long, int> copies = new Dictionary<long, int>();
            // With a brim, four more panels: the crown's sprites alone, which the crown (and the skull cap under it, past
            // the crown's art) is textured from, so it takes no brim art or ink.
            int panels = brim != null ? 8 : 4;
            if (brim != null)
            {
                // The crown's extent, band by band up from the brim (every place over the brim's height not on it).
                brim.crownTopY = brim.centre.y + 1e-3f;
                foreach (Vector3 p in verts)
                {
                    brim.crownTopY = Mathf.Max(brim.crownTopY, p.y);
                }
                brim.crownX = new float[HatBrim.CrownBands];
                brim.crownZ = new float[HatBrim.CrownBands];
                foreach (Vector3 p in verts)
                {
                    if (p.y < brim.centre.y || brim.Holds(p, cell))
                    {
                        continue;
                    }
                    int band = Mathf.Clamp(Mathf.RoundToInt((p.y - brim.centre.y) / (brim.crownTopY - brim.centre.y) * (HatBrim.CrownBands - 1)), 0, HatBrim.CrownBands - 1);
                    brim.crownX[band] = Mathf.Max(brim.crownX[band], Mathf.Abs(p.x - brim.centre.x));
                    brim.crownZ[band] = Mathf.Max(brim.crownZ[band], Mathf.Abs(p.z - brim.centre.z));
                }
                HatSay?.Invoke("crown: brim at " + brim.centre.y.ToString("F3") + ", top " + brim.crownTopY.ToString("F3") + ", widths " + string.Join(" ", Array.ConvertAll(brim.crownX, w => w.ToString("F2"))));
                for (int band = HatBrim.CrownBands - 2; band >= 0; band--)
                {
                    brim.crownX[band] = Mathf.Max(brim.crownX[band], brim.crownX[band + 1]);   // no narrower lower down
                    brim.crownZ[band] = Mathf.Max(brim.crownZ[band], brim.crownZ[band + 1]);
                }
            }
            Func<int, Vector3, Vector2> SpriteUv = (v, at) =>
            {
                float X, Y, Z;
                frame.SpritePlace(at, out X, out Y, out Z);
                float col = v == 0 || v == 2 ? X : Z;
                fit.ToSprite(v, ref col, ref Y);
                if (v == 2)
                {
                    col = S - col;
                }
                return new Vector2(Mathf.Clamp(col / S, 0.002f, 0.998f), Mathf.Clamp(1f - Y / S, 0.002f, 0.998f));
            };
            for (int t = 0; t < tris.Count; t += 3)
            {
                Vector3 a = verts[tris[t]], b = verts[tris[t + 1]], c = verts[tris[t + 2]];
                Vector3 n = Vector3.Cross(b - a, c - a).normalized * windingSign;
                Vector3 mid = (a + b + c) / 3f;
                int best = -1;
                float bestScore = float.MinValue;
                bool onBrim = brim != null && brim.Holds(mid, cell, n);
                for (int v = 0; v < 4; v++)
                {
                    if (sp.px[v] == null)
                    {
                        continue;
                    }
                    if (onBrim)
                    {
                        // The brim's top as the sprite draws it: the side of it nearest that sprite's viewer.
                        Vector3 way = mid - brim.centre;
                        float score2 = brim.found[v] ? brim.Ex(mid.x) * HatViewWay[v].x + brim.Ez(mid.z) * HatViewWay[v].z : float.MinValue;
                        if (score2 > bestScore)
                        {
                            bestScore = score2;
                            best = v;
                        }
                        continue;
                    }
                    if (brim != null)
                    {
                        float byWay = Vector3.Dot(n, HatViewWay[v]);
                        if (byWay > bestScore)
                        {
                            bestScore = byWay;
                            best = v;
                        }
                        continue;
                    }
                    Vector2 uv = SpriteUv(v, mid);
                    int pc = Mathf.Clamp((int)(uv.x * S), 0, S - 1), pr = Mathf.Clamp((int)((1f - uv.y) * S), 0, S - 1);
                    bool shows = sp.px[v][pr * S + pc].a >= HatSolid;
                    float score = Vector3.Dot(n, HatViewWay[v]) + (shows ? 1f : 0f);
                    if (score > bestScore)
                    {
                        bestScore = score;
                        best = v;
                    }
                }
                for (int e = 0; e < 3; e++)
                {
                    int vi = tris[t + e];
                    long key = (long)vi * 8 + best + (onBrim ? 4 : 0);
                    int copy;
                    if (!copies.TryGetValue(key, out copy))
                    {
                        copy = rest.Count;
                        copies[key] = copy;
                        rest.Add(verts[vi]);
                        normal.Add(smooth[vi]);
                        Vector2 uv = onBrim ? brim.Uv(best, verts[vi]) : brim != null ? brim.CrownUv(best, verts[vi]) : SpriteUv(best, verts[vi]);
                        uvs.Add(new Vector2((best + (brim != null && !onBrim ? 4 : 0) + uv.x) / panels, uv.y));
                    }
                    outTris.Add(copy);
                }
            }
            int count = rest.Count;
            Piece piece = new Piece
            {
                name = "hat:" + name,
                defs = new string[0],
                groups = new string[0],
                rest = rest.ToArray(),
                tris = outTris.ToArray(),
                uvs = uvs.ToArray(),
                normal = normal.ToArray(),
                firstWeight = new int[count + 1],
                weightBone = new int[count],
                weight = new float[count],
            };
            for (int i = 0; i < count; i++)
            {
                piece.firstWeight[i + 1] = i + 1;
                piece.weightBone[i] = headBone;
                piece.weight[i] = 1f;
            }
            // The atlas: each sprite bled past its edge and made opaque, its rows turned bottom first.
            atlas = new Color32[panels * S * S];
            Vector4 sum = Vector4.zero;
            for (int v = 0; v < panels; v++)
            {
                Color32[] from = v < 4 ? sp.px[v] : brim.crownSprites.px[v - 4];
                Vector4 crownSum = Vector4.zero;
                Color32[] px = from != null ? Bled(from, S, ref (v < 4 ? ref sum : ref crownSum), HatInkReach) : null;
                for (int r = 0; r < S; r++)
                {
                    for (int c = 0; c < S; c++)
                    {
                        atlas[(S - 1 - r) * panels * S + v * S + c] = px != null ? px[r * S + c] : new Color32(128, 128, 128, 255);
                    }
                }
            }
            piece.mean = sum.w > 0f ? new Color(sum.x / sum.w, sum.y / sum.w, sum.z / sum.w, 1f) : Color.white;
            return piece;
        }
    }
}
