using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Pinned hems. A garment cut from the body has points part way along the body's
    // edges, at its hems. With the edge's two ends' weights blended, as any other vertex is posed, such a point leaves the
    // posed edge, which the skin follows, by about t (1 - t) times how differently the ends' bones turn times the edge's
    // length, so a hem sinks in or stands off as a joint bends. Pinned, each end's place is posed by its own weights and the
    // two are blended, so the point stays on the edge in every pose: the usual skinning, each end's bones kept apart and
    // scaled by its share of the point, plus, for end A's bones, their turn of -t times the edge (A to B) and, for B's, of
    // (1 - t) times it. At rest these cancel. t is end B's bones' weights added up, so a vertex carries only, besides its
    // bones (B's marked by PinMark, PackedOf), the edge: packed into one number, in the one free place of texture
    // coordinate 1 (its first three are IsoRim's tag). anim_scripts/loop_garments/pinned_hems.py checks the maths.
    //
    // The hem points are found as the models load (FindPins, a port of anim_scripts/loop_garments/find_pins.py: keep the
    // two in step), from the body and each garment alone, so any garment cut from the body's faces is pinned, other mods'
    // too, with nothing from its maker. M3AT_PINS=off (an environment variable, or -M3AT_PINS=off) leaves them unpinned.
    public sealed partial class SkinnedFigure
    {
        private const float PinMark = 128f;      // added to a packed bone that is end B's (the rig has fewer bones than this)
        private const float PinStep = 0.0015f;   // cells: the steps the edge is packed in, so up to 0.19 cells either way, which
                                                 // holds a body edge in every shape. Only turns of it matter, so steps are no error at rest.

        internal static bool PinsOff;   // the autotest's (hempins): posed by blended weights, as without pins

        // A garment's hem points: the rows of firstWeight and so on are each point's, in the order of vertex.
        internal sealed class HemPins
        {
            public Piece body;          // the body piece, whose shape the edges are taken from
            public int[] vertex;        // the garment's vertices that are pinned
            public int[] a, b;          // the body vertices at their edges' ends
            public float[] share;       // how far from a to b each is
            public float[] gap;         // how far off the skin, cells
            public int[] first;         // pin k's bones are bone/weight/second[first[k] .. first[k + 1])
            public int[] bone;
            public float[] weight;      // each already times its end's share of the point
            public bool[] second;       // end b's
            public int[] of;            // each vertex's pin, -1 none
        }

#if AUTOTEST
        // Turns the pins on or off: each garment's bones are packed again, and reach its meshes when they are next posed on
        // the graphics card after a frame posed here.
        internal int AutoPins(bool on)
        {
            PinsOff = !on;
            int garments = 0;
            foreach (Piece piece in pieces)
            {
                if (piece.pins != null)
                {
                    piece.packed = null;
                    garments++;
                }
            }
            return garments;
        }
#endif

        // The finder's measures (anim_scripts/loop_garments/find_pins.py, kept in step): cells unless said.
        private const float PinNear = 0.0012f;       // how near a hem point must be to where its edge would put it
        private const float PinMostGap = 0.025f;     // the most a garment may stand off the skin
        private const float PinEndCells = 0.003f;    // a point this near an edge's end is that body vertex's own, not pinned
        private const float PinFaced = 0.25f;        // the share of a garment's places that must be body vertices pushed out by
                                                     // its one gap for it to be cut from the body's faces at all
        private const float PinGapUnder = 0.002f, PinGapOver = 0.0035f;   // how far under and over that gap a hem point's may be
        private const float PinWeights = 0.35f;      // the most a point's weights may differ from its edge's ends' blended
                                                     // (half the summed differences): more, and the garment has weights of its own
        private const float PinBodyReach = 0.15f;    // a point further than this from every body vertex is on no edge

        internal static int PinPoints, PinGarments;   // found at load, for messages and the autotest
        internal static double PinSeconds;

        // The body as the finder needs it: its vertices, normals (area weighted, outwards) and edges.
        internal sealed class PinBody
        {
            public Vector3[] v, n;
            public int[] ea, eb;
            public Dictionary<int, float>[] w;
            public Vector3[] mid;       // each edge's middle and half its length, for a quick test (made on first use)
            public float[] halfLength;
            public Dictionary<(int, int, int), List<int>> grid;
        }

        internal static PinBody PinBodyOf(Piece body)
        {
            Vector3[] v = body.rest, n = new Vector3[v.Length];
            int[] t = body.tris;
            float outward = 0f;
            Vector3 middle = Vector3.zero;
            foreach (Vector3 p in v)
            {
                middle += p;
            }
            middle /= Mathf.Max(1, v.Length);
            HashSet<long> seen = new HashSet<long>();
            List<int> ea = new List<int>(), eb = new List<int>();
            for (int i = 0; i + 2 < t.Length; i += 3)
            {
                Vector3 f = Vector3.Cross(v[t[i + 1]] - v[t[i]], v[t[i + 2]] - v[t[i]]);
                outward += Vector3.Dot(f, (v[t[i]] + v[t[i + 1]] + v[t[i + 2]]) / 3f - middle);
                for (int k = 0; k < 3; k++)
                {
                    n[t[i + k]] += f;
                    int a = t[i + k], b = t[i + (k + 1) % 3];
                    int lo = Math.Min(a, b), hi = Math.Max(a, b);
                    if (seen.Add(((long)lo << 32) | (uint)hi))
                    {
                        ea.Add(lo);
                        eb.Add(hi);
                    }
                }
            }
            for (int i = 0; i < n.Length; i++)
            {
                n[i] = n[i] / (n[i].magnitude + 1e-12f) * (outward < 0f ? -1f : 1f);
            }
            Dictionary<int, float>[] w = new Dictionary<int, float>[v.Length];
            for (int i = 0; i < v.Length; i++)
            {
                w[i] = new Dictionary<int, float>();
                for (int j = body.firstWeight[i]; j < body.firstWeight[i + 1]; j++)
                {
                    float x;
                    w[i].TryGetValue(body.weightBone[j], out x);
                    w[i][body.weightBone[j]] = x + body.weight[j];
                }
            }
            // Each grid cell's body vertices and those of the cells round it, so a place finds the vertices it could be
            // pushed out from (within the most gap) in its own cell.
            Dictionary<(int, int, int), List<int>> grid = new Dictionary<(int, int, int), List<int>>();
            for (int i = 0; i < v.Length; i++)
            {
                (int, int, int) c = PinCell(v[i]);
                for (int x = -1; x <= 1; x++)
                {
                    for (int y = -1; y <= 1; y++)
                    {
                        for (int z = -1; z <= 1; z++)
                        {
                            (int, int, int) k = (c.Item1 + x, c.Item2 + y, c.Item3 + z);
                            List<int> list;
                            if (!grid.TryGetValue(k, out list))
                            {
                                grid[k] = list = new List<int>();
                            }
                            list.Add(i);
                        }
                    }
                }
            }
            return new PinBody { v = v, n = n, ea = ea.ToArray(), eb = eb.ToArray(), w = w, grid = grid };
        }

        private const float PinCellSize = 0.03f;   // cells: over the most gap and its slack, so a cell and its neighbours hold all

        private static (int, int, int) PinCell(Vector3 p)
        {
            return (Mathf.FloorToInt(p.x / PinCellSize), Mathf.FloorToInt(p.y / PinCellSize), Mathf.FloorToInt(p.z / PinCellSize));
        }

        // Finds every garment's hem points (cut part way along a body edge) and pins them, unless M3AT_PINS=off. Runs once
        // the garments are read, other mods' included, so any garment cut from the body's faces is pinned with nothing
        // more from its maker. A garment the finder fails on is left unpinned, with a message.
        private void FindPins()
        {
            PinPoints = 0;
            PinGarments = 0;
            if (string.Equals(LaunchEnv.Get("M3AT_PINS"), "off", StringComparison.OrdinalIgnoreCase))
            {
                return;
            }
            System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew();
            PinBody body = PinBodyOf(pieces[0]);
            for (int g = 1; g < pieces.Length; g++)
            {
                Piece piece = pieces[g];
                if (piece.boneName != null || piece.rigid || piece.held || piece.genes != null)
                {
                    continue;   // moved whole or with a part of its own: nothing of it is cut from the body
                }
                try
                {
                    piece.pins = PinsOf(piece, pieces[0], body);
                }
                catch (Exception e)
                {
                    piece.pins = null;
                    Log.Warning(Tag + "could not find the hems of " + piece.name + " to pin them: " + e.Message);
                }
                if (piece.pins != null)
                {
                    PinGarments++;
                    PinPoints += piece.pins.vertex.Length;
                }
            }
            PinSeconds = clock.Elapsed.TotalSeconds;
        }

        // The garment's hem points and their edges (find_pins.py's pins_of), pinned; null when it has none.
        internal static HemPins PinsOf(Piece piece, Piece bodyPiece, PinBody body)
        {
            Vector3[] V = piece.rest;
            int n = V.Length;
            if (n == 0 || piece.tris == null || piece.tris.Length < 3)
            {
                return null;
            }
            // Its places: vertices at one spot (split for texture seams) are one.
            Dictionary<(int, int, int), int> index = new Dictionary<(int, int, int), int>();
            int[] place = new int[n];
            List<int> firstOf = new List<int>();
            for (int i = 0; i < n; i++)
            {
                (int, int, int) key = (Mathf.RoundToInt(V[i].x * 1e5f), Mathf.RoundToInt(V[i].y * 1e5f), Mathf.RoundToInt(V[i].z * 1e5f));
                int at;
                if (!index.TryGetValue(key, out at))
                {
                    at = index.Count;
                    index[key] = at;
                    firstOf.Add(i);
                }
                place[i] = at;
            }
            // The rim: places on an edge of one triangle only.
            Dictionary<long, int> count = new Dictionary<long, int>();
            int[] T = piece.tris;
            for (int i = 0; i + 2 < T.Length; i += 3)
            {
                for (int k = 0; k < 3; k++)
                {
                    int a = place[T[i + k]], b = place[T[i + (k + 1) % 3]];
                    long e = ((long)Math.Min(a, b) << 32) | (uint)Math.Max(a, b);
                    int c;
                    count.TryGetValue(e, out c);
                    count[e] = c + 1;
                }
            }
            bool[] rim = new bool[index.Count];
            foreach (KeyValuePair<long, int> e in count)
            {
                if (e.Value == 1)
                {
                    rim[(int)(e.Key >> 32)] = true;
                    rim[(int)(e.Key & 0xffffffff)] = true;
                }
            }
            // The gap it was pushed out by: the commonest among its places that are a body vertex pushed out.
            Vector3[] BV = body.v, BN = body.n;
            List<float> gaps = new List<float>();
            foreach (int i in firstOf)
            {
                float best = float.MaxValue;
                List<int> close;
                if (!body.grid.TryGetValue(PinCell(V[i]), out close))
                {
                    continue;
                }
                foreach (int j in close)
                {
                    Vector3 way = V[i] - BV[j];
                    if (way.sqrMagnitude >= (PinMostGap + PinNear) * (PinMostGap + PinNear))
                    {
                        continue;   // too far to be it pushed out (a quick test first: most are)
                    }
                    float d = Vector3.Dot(way, BN[j]);
                    if (d > 0.001f && d < PinMostGap && (way - BN[j] * d).magnitude < PinNear && d < best)
                    {
                        best = d;
                    }
                }
                if (best < float.MaxValue)
                {
                    gaps.Add(best);
                }
            }
            if (gaps.Count == 0)
            {
                return null;
            }
            Dictionary<int, int> bins = new Dictionary<int, int>();
            int bin = int.MaxValue, most = 0;
            foreach (float x in gaps)
            {
                int b = (int)(x / 0.0005f), c;
                bins.TryGetValue(b, out c);
                bins[b] = ++c;
            }
            foreach (KeyValuePair<int, int> b in bins)
            {
                if (b.Value > most || (b.Value == most && b.Key < bin))
                {
                    bin = b.Key;
                    most = b.Value;
                }
            }
            float usual = (bin + 0.5f) * 0.0005f;
            int near = 0;
            foreach (float x in gaps)
            {
                if (Mathf.Abs(x - usual) < 0.001f)
                {
                    near++;
                }
            }
            if (near < PinFaced * firstOf.Count)
            {
                return null;   // not cut from the body: a mask's or a helmet's edge lies over some edge of the head by chance
            }
            List<int> vertex = new List<int>(), ea = new List<int>(), eb = new List<int>();
            List<float> share = new List<float>(), gap = new List<float>();
            float reach = PinMostGap + PinNear + 0.001f;
            if (body.mid == null)
            {
                body.mid = new Vector3[body.ea.Length];
                body.halfLength = new float[body.ea.Length];
                for (int e = 0; e < body.ea.Length; e++)
                {
                    body.mid[e] = (BV[body.ea[e]] + BV[body.eb[e]]) * 0.5f;
                    body.halfLength[e] = (BV[body.eb[e]] - BV[body.ea[e]]).magnitude * 0.5f;
                }
            }
            for (int i = 0; i < n; i++)
            {
                // (low footwear's points within it too: it is creased where the trousers' cuff lies on it, at the same places on
                // the body's edges, and pinned as the cuff is or the two part as the ankle bends)
                if (!rim[place[i]] && !piece.underLegwear)
                {
                    continue;
                }
                Vector3 P = V[i];
                // The share and the gap, found in turn (each a line's nearest point), on every edge it could be on (one
                // further than the most gap from its edge's line is too far off on any).
                int bestEdge = -1;
                float bestMiss = float.MaxValue, bestT = 0f, bestG = 0f;
                for (int e = 0; e < body.ea.Length; e++)
                {
                    float around = body.halfLength[e] + reach;
                    if ((P - body.mid[e]).sqrMagnitude > around * around)
                    {
                        continue;   // (a quick test first)
                    }
                    Vector3 A = BV[body.ea[e]], B = BV[body.eb[e]], AB = B - A;
                    float along = Mathf.Clamp01(Vector3.Dot(P - A, AB) / (AB.sqrMagnitude + 1e-12f));
                    if ((P - A - AB * along).sqrMagnitude > reach * reach)
                    {
                        continue;
                    }
                    Vector3 NA = BN[body.ea[e]], NB = BN[body.eb[e]];
                    float g = 0.004f, t = 0f;
                    Vector3 basePoint = A, way = NA;
                    for (int round = 0; round < 12; round++)
                    {
                        Vector3 a = A + NA * g, d = B + NB * g - a;
                        t = Mathf.Clamp01(Vector3.Dot(P - a, d) / (d.sqrMagnitude + 1e-12f));
                        basePoint = A + AB * t;
                        way = NA + (NB - NA) * t;
                        g = Mathf.Clamp(Vector3.Dot(P - basePoint, way) / (way.sqrMagnitude + 1e-12f), 0f, PinMostGap);
                    }
                    float miss = (P - basePoint - way * g).magnitude;
                    if (miss < bestMiss)
                    {
                        bestMiss = miss;
                        bestEdge = e;
                        bestT = t;
                        bestG = g;
                    }
                }
                if (bestEdge < 0 || bestMiss > PinNear || !(bestG > usual - PinGapUnder && bestG < usual + PinGapOver))
                {
                    continue;
                }
                float nearest = float.MaxValue;
                for (int j = 0; j < BV.Length; j++)
                {
                    nearest = Mathf.Min(nearest, (P - BV[j]).sqrMagnitude);
                }
                if (nearest > PinBodyReach * PinBodyReach)
                {
                    continue;
                }
                int endA = body.ea[bestEdge], endB = body.eb[bestEdge];
                if (Mathf.Min(bestT, 1f - bestT) * (BV[endB] - BV[endA]).magnitude < PinEndCells)
                {
                    continue;   // a body vertex's own
                }
                // Its weights must be about the ends' blended: a garment with weights of its own is posed by them.
                Dictionary<int, float> blend = new Dictionary<int, float>();
                foreach (KeyValuePair<int, float> x in body.w[endA])
                {
                    blend[x.Key] = x.Value * (1f - bestT);
                }
                foreach (KeyValuePair<int, float> x in body.w[endB])
                {
                    float y;
                    blend.TryGetValue(x.Key, out y);
                    blend[x.Key] = y + x.Value * bestT;
                }
                for (int j = piece.firstWeight[i]; j < piece.firstWeight[i + 1]; j++)
                {
                    float y;
                    blend.TryGetValue(piece.weightBone[j], out y);
                    blend[piece.weightBone[j]] = y - piece.weight[j];
                }
                float differ = 0f;
                foreach (float x in blend.Values)
                {
                    differ += Mathf.Abs(x);
                }
                if (differ / 2f > PinWeights)
                {
                    continue;
                }
                vertex.Add(i);
                ea.Add(endA);
                eb.Add(endB);
                share.Add(bestT);
                gap.Add(bestG);
            }
            return vertex.Count == 0 ? null : Pinned(piece, bodyPiece, vertex, ea, eb, share, gap);
        }

        // Pins the given hem points and gives them their ends' weights exactly, so the garment is posed alike here and on
        // the graphics card.
        private static HemPins Pinned(Piece piece, Piece body, List<int> vertex, List<int> a, List<int> b, List<float> share, List<float> gap)
        {
            int n = piece.rest.Length;
            HemPins pins = new HemPins { body = body, vertex = vertex.ToArray(), a = a.ToArray(), b = b.ToArray(),
                share = share.ToArray(), gap = gap.ToArray(), of = new int[n], first = new int[vertex.Count + 1] };
            for (int i = 0; i < n; i++)
            {
                pins.of[i] = -1;
            }
            List<int> bone = new List<int>();
            List<float> weight = new List<float>();
            List<bool> second = new List<bool>();
            for (int k = 0; k < pins.vertex.Length; k++)
            {
                int v = pins.vertex[k];
                if (v < 0 || v >= n || pins.of[v] >= 0 || pins.a[k] < 0 || pins.a[k] >= body.rest.Length || pins.b[k] < 0
                    || pins.b[k] >= body.rest.Length || !(pins.share[k] > 0f && pins.share[k] < 1f))
                {
                    throw new InvalidDataException("pin " + k + " (vertex " + v + ") is out of range");
                }
                pins.of[v] = k;
                pins.first[k] = bone.Count;
                AddEnd(body, pins.a[k], 1f - pins.share[k], false, bone, weight, second);
                AddEnd(body, pins.b[k], pins.share[k], true, bone, weight, second);
            }
            pins.first[pins.vertex.Length] = bone.Count;
            pins.bone = bone.ToArray();
            pins.weight = weight.ToArray();
            pins.second = second.ToArray();
            // The garment's own weights, with each pinned vertex's the two ends' together (a bone of both twice does no harm).
            List<int> first = new List<int>(n + 1), allBones = new List<int>();
            List<float> allWeights = new List<float>();
            for (int i = 0; i < n; i++)
            {
                first.Add(allBones.Count);
                int k = pins.of[i];
                int from = k >= 0 ? pins.first[k] : piece.firstWeight[i], to = k >= 0 ? pins.first[k + 1] : piece.firstWeight[i + 1];
                for (int j = from; j < to; j++)
                {
                    allBones.Add(k >= 0 ? pins.bone[j] : piece.weightBone[j]);
                    allWeights.Add(k >= 0 ? pins.weight[j] : piece.weight[j]);
                }
            }
            first.Add(allBones.Count);
            piece.firstWeight = first.ToArray();
            piece.weightBone = allBones.ToArray();
            piece.weight = allWeights.ToArray();
            piece.packed = null;
            return pins;
        }

        // Body vertex v's bones, its biggest MostBones / 2 (so both ends always fit in a vertex's bones on the graphics card),
        // their weights adding up to share.
        private static void AddEnd(Piece body, int v, float share, bool isSecond, List<int> bone, List<float> weight, List<bool> second)
        {
            List<KeyValuePair<int, float>> mine = new List<KeyValuePair<int, float>>();
            for (int j = body.firstWeight[v]; j < body.firstWeight[v + 1]; j++)
            {
                if (body.weight[j] > 0f)
                {
                    mine.Add(new KeyValuePair<int, float>(body.weightBone[j], body.weight[j]));
                }
            }
            mine.Sort((x, y) => y.Value.CompareTo(x.Value));
            if (mine.Count > MostBones / 2)
            {
                mine.RemoveRange(MostBones / 2, mine.Count - MostBones / 2);
            }
            float total = 0f;
            foreach (KeyValuePair<int, float> w in mine)
            {
                total += w.Value;
            }
            foreach (KeyValuePair<int, float> w in mine)
            {
                bone.Add(w.Key);
                weight.Add(w.Value / total * share);
                second.Add(isSecond);
            }
        }

        // Each pin's edge (from its a to its b, both the pin's gap off the skin) in this body shape, cells; null without pins.
        // Kept with the shape, as a pawn posed on the CPU asks for them every time.
        private static Vector3[] PinEdges(Piece piece, Shape shape)
        {
            HemPins pins = piece.pins;
            if (pins == null || PinsOff)
            {
                return null;
            }
            Vector3[] edges;
            if (shape.pinEdges.TryGetValue(piece, out edges))
            {
                return edges;
            }
            PieceShape body = shape.pieces[0];
            if (body == null)
            {
                body = ShapePiece(pins.body, shape.mix);
                shape.pieces[0] = body;
            }
            edges = new Vector3[pins.vertex.Length];
            for (int k = 0; k < edges.Length; k++)
            {
                int a = pins.a[k], b = pins.b[k];
                edges[k] = body.rest[b] + body.normal[b] * pins.gap[k] - body.rest[a] - body.normal[a] * pins.gap[k];
            }
            shape.pinEdges[piece] = edges;
            return edges;
        }

        // Moves vertex i, posed by its weights, onto its edge (f: the bones' rows, as Skin reads them).
        private static Vector3 PinMove(HemPins pins, Vector3[] edges, int k, float[] f)
        {
            Vector3 e = edges[k];
            float t = pins.share[k], x = 0f, y = 0f, z = 0f;
            for (int j = pins.first[k]; j < pins.first[k + 1]; j++)
            {
                int b = 12 * pins.bone[j];
                float w = pins.weight[j] * (pins.second[j] ? 1f - t : -t);
                x += (f[b] * e.x + f[b + 1] * e.y + f[b + 2] * e.z) * w;
                y += (f[b + 4] * e.x + f[b + 5] * e.y + f[b + 6] * e.z) * w;
                z += (f[b + 8] * e.x + f[b + 9] * e.y + f[b + 10] * e.z) * w;
            }
            return new Vector3(x, y, z);
        }

        // Texture coordinate 1 for a mesh of the piece's vertices: IsoRim's tag, and each pinned vertex's edge (never 0; 0 is
        // none, where the shader does nothing more).
        private static void SetPinEdges(Mesh mesh, Piece piece, Vector3[] edges)
        {
            Vector3 tag = IsoRim.Api.MovingMeshTag;
            List<Vector4> tags = new List<Vector4>(piece.rest.Length);
            for (int i = 0; i < piece.rest.Length; i++)
            {
                int k = piece.pins.of[i];
                tags.Add(new Vector4(tag.x, tag.y, tag.z, k < 0 ? 0f : PinPacked(edges[k])));
            }
            mesh.SetUVs(1, tags);
        }

        // Each part a whole number of steps plus 128, 1 to 255, in eight bits: 24 bits in all, which a float holds exactly.
        private static float PinPacked(Vector3 e)
        {
            return PinPart(e.x) + 256f * PinPart(e.y) + 65536f * PinPart(e.z);
        }

        private static float PinPart(float v)
        {
            return Mathf.Clamp(Mathf.RoundToInt(v / PinStep) + 128, 1, 255);
        }
    }
}
