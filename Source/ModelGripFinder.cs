using System;
using System.Collections.Generic;
using UnityEngine;
#if !GRIPFINDER_HARNESS
using IsoRim;
using Verse;
#endif

namespace M3AT
{
    // Where each hand holds a weapon, found on its IsoRim 3D model: the game's copy of anim_scripts/grip_detect/model_detect.py
    // and model_parts.py (the solid parts rebuilt from the faces, the model seen along z over the art square, the rules by
    // kind). **Keep the two in step**: change a rule or a number there and here together. Checked against the Python by
    // anim_scripts/grip_detect/cs_harness/run.sh (every game weapon of a gripsheet, spots compared to the Python's).
    //
    // For a weapon drawn as its model that no spot file lists (another mod's, a new IsoRim model): the game's own weapons
    // have their spots written to Models/weapon_spots_auto.txt by the Python, so this only has to give the same for the rest.
    // Spots are (u, v) on the art, 0..1 across and up, as WeaponAnchors reads them. Worked in doubles, as numpy does, so the
    // pixel picks come out the same.
    internal static class ModelGripFinder
    {
        // model_detect.py's numbers: the hand in figure units (the figure 1.25 tall)
        private const double FIST = 0.035;   // how much of a bar a closed fist covers
        private const double GRASP = 0.065;  // the fattest bar it closes round
        private const double SPAN = 0.063;   // two hands side by side on one bar
        private const double FORE = 0.66;    // a long gun's other hand along it from the rear
        private const double GRIP_DROP = 1.0; // the holding fist below the body on a pistol grip, fists
        private const int N = 128;           // the raster across the art square

        internal sealed class Spots
        {
            public Vector2? main, off, fore;
            public float foreGap;          // fists from the grip's front to the fore part's start (a magazine below MAGAZINE_GAP)
            public Vector2 foreSpan;       // the fore part's start and end across the art (u)
            public string how;
        }

        private struct V2
        {
            public double x, y;
            public V2(double x, double y) { this.x = x; this.y = y; }
        }

        private sealed class Part
        {
            public double[] nx, ny, nz, d;
            public double[] lo = new double[3], hi = new double[3];
        }

        private sealed class Box
        {
            public double x0, x1, y0, y1, t;
        }

        private sealed class View
        {
            public List<Part> parts;
            public double dsx, dsy, pxx, pxy, fist, grasp, span;
            public double[,] lo, hi, thick;
            public bool[,] solid;
            public int[,] top;
            public List<Box> boxes;
            public V2? fore;
            public double foreGap;
            public V2 foreSpan;

            public int[] Ij(double x, double y)
            {
                return new[] { Clip(x / pxx), Clip(y / pxy) };
            }

            private static int Clip(double a)
            {
                return (int)Math.Min(Math.Max(a, 0.0), N - 1);
            }

            public int[] RunAt(int i, int j)
            {
                if (!solid[j, i])
                {
                    return null;
                }
                int a = j, b = j;
                while (a > 0 && solid[a - 1, i])
                {
                    a--;
                }
                while (b < N - 1 && solid[b + 1, i])
                {
                    b++;
                }
                return new[] { a, b };
            }
        }

        // Finds the spots. tris: the model's faces, three corners a face, x and y on the art square (-0.5 .. 0.5, y up), z out
        // of its face in the same units (WeaponFit.SoupOf through the fit's slab, as the gripsheet writes them). drawSize: the
        // art's in cells. scale: figure units per weapon cell as drawn. kind, type: KindOf and TypeOf; stance: tells a spear
        // ('spear' in it). Null for a thrown weapon.
        internal static Spots Detect(Vector3[] tris, Vector2 drawSize, float scale, string kind, string type, string stance, bool thrown)
        {
            if (type == "grenade" || thrown)
            {
                return null;
            }
            View v = MakeView(tris, drawSize.x, drawSize.y, scale);
            V2? m, o;
            string how;
            if (kind == "melee")
            {
                Melee(v, type, stance, out m, out o, out how);
            }
            else if (kind == "bow")
            {
                Bow(v, out m, out o, out how);
            }
            else
            {
                Gun(v, kind, type, out m, out o, out how);
            }
            Spots s = new Spots { how = how };
            if (m.HasValue)
            {
                s.main = Uv(v, m.Value);
            }
            if (o.HasValue)
            {
                s.off = Uv(v, o.Value);
            }
            if (v.fore.HasValue)
            {
                s.fore = Uv(v, v.fore.Value);
                s.foreGap = (float)v.foreGap;
                s.foreSpan = new Vector2((float)(v.foreSpan.x / v.dsx), (float)(v.foreSpan.y / v.dsx));
            }
            return s;
        }

        private static Vector2 Uv(View v, V2 p)
        {
            return new Vector2((float)(p.x / v.dsx), (float)(p.y / v.dsy));
        }

        // ---- model_parts.py ----

        private static List<Part> PartsOf(Vector3[] tris)
        {
            List<Part> parts = new List<Part>();
            if (tris == null || tris.Length < 3)
            {
                return parts;
            }
            int faces = tris.Length / 3;
            double[,] T = new double[faces * 3, 3];
            for (int i = 0; i < faces * 3; i++)
            {
                T[i, 0] = tris[i].x;
                T[i, 1] = tris[i].y;
                T[i, 2] = tris[i].z;
            }
            double[][] frame = PartFrame.Frame(T, faces);
            foreach (List<int> g in Groups(T, faces))
            {
                if (!Planar(T, g))
                {
                    parts.Add(PartOf(T, g, frame));
                }
            }
            return parts;
        }

        private static List<List<int>> Groups(double[,] T, int faces)
        {
            const double eps = 2e-4;
            int[] parent = new int[faces];
            for (int i = 0; i < faces; i++)
            {
                parent[i] = i;
            }
            Func<int, int> root = i =>
            {
                while (parent[i] != i)
                {
                    parent[i] = parent[parent[i]];
                    i = parent[i];
                }
                return i;
            };
            Dictionary<ValueTuple<long, long, long>, int> owner = new Dictionary<ValueTuple<long, long, long>, int>();
            for (int i = 0; i < faces; i++)
            {
                for (int c = 0; c < 3; c++)
                {
                    int r = i * 3 + c;
                    ValueTuple<long, long, long> k = ValueTuple.Create((long)Math.Round(T[r, 0] / eps), (long)Math.Round(T[r, 1] / eps), (long)Math.Round(T[r, 2] / eps));
                    int j;
                    if (!owner.TryGetValue(k, out j))
                    {
                        owner[k] = i;
                    }
                    else
                    {
                        int a = root(i), b = root(j);
                        if (a != b)
                        {
                            parent[a] = b;
                        }
                    }
                }
            }
            // in the order each root is first met, as the Python's dict keeps them
            Dictionary<int, List<int>> byRoot = new Dictionary<int, List<int>>();
            List<List<int>> out_ = new List<List<int>>();
            for (int i = 0; i < faces; i++)
            {
                int r = root(i);
                List<int> g;
                if (!byRoot.TryGetValue(r, out g))
                {
                    byRoot[r] = g = new List<int>();
                    out_.Add(g);
                }
                g.Add(i);
            }
            return out_;
        }

        private static void Cross(double[,] T, int f, out double x, out double y, out double z)
        {
            int a = f * 3;
            double ux = T[a + 1, 0] - T[a, 0], uy = T[a + 1, 1] - T[a, 1], uz = T[a + 1, 2] - T[a, 2];
            double vx = T[a + 2, 0] - T[a, 0], vy = T[a + 2, 1] - T[a, 1], vz = T[a + 2, 2] - T[a, 2];
            x = uy * vz - uz * vy;
            y = uz * vx - ux * vz;
            z = ux * vy - uy * vx;
        }

        private static bool Planar(double[,] T, List<int> g)
        {
            const double eps = 1e-4;
            double x, y, z;
            Cross(T, g[0], out x, out y, out z);
            double len = Math.Sqrt(x * x + y * y + z * z) + 1e-12;
            x /= len;
            y /= len;
            z /= len;
            int o = g[0] * 3;
            double most = 0.0;
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    int r = f * 3 + c;
                    most = Math.Max(most, Math.Abs((T[r, 0] - T[o, 0]) * x + (T[r, 1] - T[o, 1]) * y + (T[r, 2] - T[o, 2]) * z));
                }
            }
            return most < eps;
        }

        private static Part PartOf(double[,] T, List<int> g, double[][] frame)
        {
            Part p = new Part();
            double[] cen = new double[3];
            for (int k = 0; k < 3; k++)
            {
                p.lo[k] = double.MaxValue;
                p.hi[k] = double.MinValue;
            }
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    for (int k = 0; k < 3; k++)
                    {
                        double a = T[f * 3 + c, k];
                        p.lo[k] = Math.Min(p.lo[k], a);
                        p.hi[k] = Math.Max(p.hi[k], a);
                        cen[k] += a;
                    }
                }
            }
            for (int k = 0; k < 3; k++)
            {
                cen[k] /= g.Count * 3;
            }
            List<double[]> planes = new List<double[]>();
            foreach (int f in g)
            {
                double x, y, z;
                Cross(T, f, out x, out y, out z);
                double area = Math.Sqrt(x * x + y * y + z * z);
                if (area <= 1e-10)
                {
                    continue;
                }
                x /= area;
                y /= area;
                z /= area;
                int a = f * 3;
                double d = -(x * T[a, 0] + y * T[a, 1] + z * T[a, 2]);
                if (x * cen[0] + y * cen[1] + z * cen[2] + d > 0)   // outward: the middle is inside
                {
                    x = -x;
                    y = -y;
                    z = -z;
                    d = -d;
                }
                planes.Add(new[] { x, y, z, d });
            }
            // its box square to the model's own axes (PartFrame), which puts back a face IsoRim left off
            List<double[]> pts = new List<double[]>();
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    pts.Add(new[] { T[f * 3 + c, 0], T[f * 3 + c, 1], T[f * 3 + c, 2] });
                }
            }
            planes.AddRange(PartFrame.Box(pts, frame));
            // one plane each (faces of a quad repeat theirs)
            List<double[]> keep = new List<double[]>();
            HashSet<ValueTuple<double, double, double, double>> seen = new HashSet<ValueTuple<double, double, double, double>>();
            foreach (double[] q in planes)
            {
                ValueTuple<double, double, double, double> key = ValueTuple.Create(Math.Round(q[0], 3) + 0.0, Math.Round(q[1], 3) + 0.0,
                    Math.Round(q[2], 3) + 0.0, Math.Round(q[3], 4) + 0.0);
                if (seen.Add(key))
                {
                    keep.Add(q);
                }
            }
            double most = double.MinValue;
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    int r = f * 3 + c;
                    foreach (double[] q in keep)
                    {
                        most = Math.Max(most, q[0] * T[r, 0] + q[1] * T[r, 1] + q[2] * T[r, 2] + q[3]);
                    }
                }
            }
            if (!(most < 1e-3))
            {
                keep = PartFrame.Outline(pts, frame);   // not convex: its outline across the art
            }
            p.nx = new double[keep.Count];
            p.ny = new double[keep.Count];
            p.nz = new double[keep.Count];
            p.d = new double[keep.Count];
            for (int k = 0; k < keep.Count; k++)
            {
                p.nx[k] = keep[k][0];
                p.ny[k] = keep[k][1];
                p.nz[k] = keep[k][2];
                p.d[k] = keep[k][3];
            }
            return p;
        }

        // A ray along z at (x, y) through a part: (z0, z1), z0 > z1 where it misses (Part.z_span).
        private static void ZSpan(Part p, double x, double y, out double z0, out double z1)
        {
            const double big = 1e9;
            double up = big, down = -big;
            bool flat = false;
            for (int k = 0; k < p.d.Length; k++)
            {
                double rhs = -(p.nx[k] * x + p.ny[k] * y + p.d[k]);
                double nz = p.nz[k];
                if (nz > 1e-9)
                {
                    up = Math.Min(up, rhs / nz);
                }
                else if (nz < -1e-9)
                {
                    down = Math.Max(down, rhs / nz);
                }
                else if (rhs < -1e-9)
                {
                    flat = true;
                }
            }
            z0 = flat ? big : down;
            z1 = flat ? -big : up;
        }

        private static View MakeView(Vector3[] tris, double dsx, double dsy, double scale)
        {
            View v = new View { parts = PartsOf(tris), dsx = dsx, dsy = dsy };
            v.lo = new double[N, N];
            v.hi = new double[N, N];
            v.top = new int[N, N];
            v.solid = new bool[N, N];
            v.thick = new double[N, N];
            for (int j = 0; j < N; j++)
            {
                for (int i = 0; i < N; i++)
                {
                    v.lo[j, i] = 1e9;
                    v.hi[j, i] = -1e9;
                    v.top[j, i] = -1;
                }
            }
            for (int k = 0; k < v.parts.Count; k++)
            {
                for (int j = 0; j < N; j++)
                {
                    double y = (j + 0.5) / N - 0.5;
                    for (int i = 0; i < N; i++)
                    {
                        double x = (i + 0.5) / N - 0.5, z0, z1;
                        ZSpan(v.parts[k], x, y, out z0, out z1);
                        if (z0 <= z1)
                        {
                            v.lo[j, i] = Math.Min(v.lo[j, i], z0);
                            if (z1 > v.hi[j, i])
                            {
                                v.top[j, i] = k;
                            }
                            v.hi[j, i] = Math.Max(v.hi[j, i], z1);
                        }
                    }
                }
            }
            for (int j = 0; j < N; j++)
            {
                for (int i = 0; i < N; i++)
                {
                    v.solid[j, i] = v.lo[j, i] <= v.hi[j, i];
                    v.thick[j, i] = v.solid[j, i] ? v.hi[j, i] - v.lo[j, i] : 0.0;
                }
            }
            v.pxx = dsx / N;
            v.pxy = dsy / N;
            v.fist = FIST / scale;
            v.grasp = GRASP / scale;
            v.span = SPAN / scale;
            v.boxes = new List<Box>();
            foreach (Part p in v.parts)
            {
                v.boxes.Add(new Box
                {
                    x0 = (p.lo[0] + 0.5) * dsx, x1 = (p.hi[0] + 0.5) * dsx, y0 = (p.lo[1] + 0.5) * dsy, y1 = (p.hi[1] + 0.5) * dsy,
                    t = p.hi[2] - p.lo[2],
                });
            }
            return v;
        }

        // ---- model_detect.py's rules ----

        private struct Hanging
        {
            public int k;
            public Box b;
            public double under;
        }

        private static void Gun(View v, string kind, string type, out V2? main, out V2? off, out string how)
        {
            main = null;
            off = null;
            List<Box> B = v.boxes;
            if (B.Count == 0)
            {
                how = "no faces";
                return;
            }
            double gx0 = double.MaxValue, gx1 = double.MinValue;
            foreach (Box b in B)
            {
                gx0 = Math.Min(gx0, b.x0);
                gx1 = Math.Max(gx1, b.x1);
            }
            double L = gx1 - gx0, tol = 0.25 * v.fist;
            List<Box> body = B.FindAll(b => b.x1 - b.x0 >= b.y1 - b.y0);
            List<Hanging> hanging = new List<Hanging>();
            for (int k = 0; k < B.Count; k++)
            {
                Box b = B[k];
                double w = b.x1 - b.x0, h = b.y1 - b.y0;
                if (h < 0.8 * w || h < 0.5 * v.fist)
                {
                    continue;
                }
                double under = double.MinValue;
                bool any = false;
                foreach (Box a in body)
                {
                    if (a != b && a.x0 < b.x1 && a.x1 > b.x0 && a.y0 >= b.y1 - tol - 0.5 * h && a.y0 > b.y0 + 0.5 * v.fist && a.x1 - a.x0 > w)
                    {
                        any = true;
                        under = Math.Max(under, a.y0);
                    }
                }
                if (any)
                {
                    hanging.Add(new Hanging { k = k, b = b, under = under });
                }
            }
            // the grip: rearmost hanging part in the gun's rear two thirds that a hand closes round (else any there)
            List<Hanging> rear = hanging.FindAll(hb => (hb.b.x0 + hb.b.x1) * 0.5 < gx0 + 0.7 * L);
            List<Hanging> fits = rear.FindAll(hb => hb.b.x1 - hb.b.x0 <= v.grasp && hb.b.t <= v.grasp * 1.3);
            List<Hanging> pick = new List<Hanging>(fits.Count > 0 ? fits : rear);
            pick = StableSort(pick, hb => hb.b.x0);
            List<string> hows = new List<string>();
            Box g = null;
            V2 m;
            if (pick.Count > 0)
            {
                int k = pick[0].k;
                g = pick[0].b;
                double y = Math.Min(g.y1, pick[0].under) - GRIP_DROP * v.fist;
                y = Math.Max(y, g.y0 + 0.3 * v.fist);
                // the middle of that part's run across at that height (slanted grips)
                int[] a0 = v.Ij(g.x0, y), a1 = v.Ij(g.x1, y);
                int i0 = a0[0], j = a0[1], i1 = a1[0];
                List<int> cols = new List<int>();
                for (int i = i0; i <= i1; i++)
                {
                    if (v.top[j, i] == k)
                    {
                        cols.Add(i);
                    }
                }
                if (cols.Count == 0)
                {
                    for (int i = i0; i <= i1; i++)
                    {
                        if (v.solid[j, i])
                        {
                            cols.Add(i);
                        }
                    }
                }
                double x;
                if (cols.Count > 0)
                {
                    double sum = 0;
                    foreach (int c in cols)
                    {
                        sum += c;
                    }
                    x = (sum / cols.Count + 0.5) * v.pxx;
                }
                else
                {
                    x = (g.x0 + g.x1) * 0.5;
                }
                m = new V2(x, y);
                hows.Add("grip");
            }
            else
            {
                Box back = B[0];
                foreach (Box b in B)
                {
                    if (b.x0 < back.x0)
                    {
                        back = b;
                    }
                }
                m = new V2(back.x0 + 0.8 * v.fist, (back.y0 + back.y1) * 0.5);
                hows.Add("no grip: body rear");
            }
            main = m;
            // the nearest part hanging under the body ahead of the grip that a hand closes round (a magazine or fore grip)
            v.fore = null;
            if (g != null)
            {
                Hanging? best = null;
                foreach (Hanging hb in hanging)
                {
                    Box f2 = hb.b;
                    if (f2 != g && f2.x0 >= g.x1 - tol && (f2.x0 + f2.x1) * 0.5 < gx0 + 0.85 * L && f2.x1 - f2.x0 <= v.grasp * 1.3
                        && f2.t <= v.grasp * 1.5 && f2.y1 - f2.y0 >= 0.8 * v.fist && (!best.HasValue || f2.x0 < best.Value.b.x0))
                    {
                        best = hb;
                    }
                }
                if (best.HasValue)
                {
                    Box f2 = best.Value.b;
                    double y2 = Math.Max(Math.Min(f2.y1, best.Value.under) - GRIP_DROP * v.fist, f2.y0 + 0.3 * v.fist);
                    v.fore = new V2((f2.x0 + f2.x1) * 0.5, y2);
                    v.foreGap = (f2.x0 - g.x1) / v.fist;
                    v.foreSpan = new V2(f2.x0, f2.x1);
                }
            }
            if (type == "handgun" || kind == "heavy")
            {
                if (kind == "heavy" || g == null)
                {
                    how = string.Join(", ", hows);   // the heavy stance holds it by its own handles
                    return;
                }
                off = new V2(m.x, g.y0 + 0.35 * v.fist);
                hows.Add("off cups grip");
                how = string.Join(", ", hows);
                return;
            }
            // the other hand: ahead of the hanging parts (magazine) in the gun's front, past the grip
            double gripx = g != null ? g.x1 : m.x + 0.5 * v.fist;
            double xo;
            if (ReceiverMiddle(v, B, g, tol, gx1, out xo))
            {
                hows.Add("off mid receiver");
            }
            else
            {
                xo = gx0 + FORE * L;
                foreach (Hanging hb in hanging)
                {
                    if (hb.b.x0 >= gripx - tol && hb.b.x0 < gx0 + 0.75 * L && hb.b.x1 - hb.b.x0 > 0.3 * v.fist)
                    {
                        xo = Math.Max(xo, hb.b.x1 + 0.9 * v.fist);
                    }
                }
            }
            xo = Math.Min(xo, gx1 - 0.6 * v.fist);
            if (xo <= m.x + v.fist)
            {
                xo = m.x + 1.5 * v.fist;
            }
            int io = v.Ij(xo, 0)[0];
            int j0 = -1;
            for (int j = 0; j < N; j++)
            {
                if (v.solid[j, io])
                {
                    j0 = j;
                    break;
                }
            }
            if (j0 < 0)
            {
                hows.Add("off: nothing ahead");
                how = string.Join(", ", hows);
                return;
            }
            int[] run = v.RunAt(io, j0);
            int ra = run[0], rb = run[1];
            double hh = (rb - ra + 1) * v.pxy, t = 0.0;
            for (int j = ra; j <= rb; j++)
            {
                t = Math.Max(t, v.thick[j, io]);
            }
            if (hh <= v.grasp && t <= v.grasp * 1.3)
            {
                off = new V2(xo, (ra + rb + 1) * 0.5 * v.pxy);
                hows.Add("off round bar");
            }
            else
            {
                // too fat to close round: the fingers round its lower edge, the palm on its side
                off = new V2(xo, ra * v.pxy + 0.5 * v.fist);
                hows.Add("off under body");
            }
            how = string.Join(", ", hows);
        }

        // A long gun's other hand along it (cells): the middle of the receiver's stretch between whatever hangs under it
        // (trigger guard, magazine) and the barrel (Maru, 2026-12-07: "in the middle of the section between the magazine
        // and the barrel"; the old rule put it at the receiver's front end, beside the barrel). The receiver is the body
        // part over the grip; the barrel what goes on from its front end, thinner (under ReceiverThin of its height).
        // False where there's no such stretch a fist long (a launcher's tube the whole length, a magazine reaching the
        // barrel). model_detect.py's receiver_middle.
        private const double ReceiverThin = 0.75;

        private static bool ReceiverMiddle(View v, List<Box> B, Box g, double tol, double gx1, out double x)
        {
            x = 0.0;
            if (g == null)
            {
                return false;
            }
            double gm = 0.5 * (g.x0 + g.x1);
            Box rec = null;
            foreach (Box b in B)
            {
                if (b != g && b.x0 <= gm && gm <= b.x1 && b.x1 - b.x0 >= b.y1 - b.y0 && b.y0 >= g.y0
                    && (rec == null || b.x1 - b.x0 > rec.x1 - rec.x0))
                {
                    rec = b;
                }
            }
            if (rec == null)
            {
                return false;
            }
            double barrel = rec.x1;
            double alo = double.MaxValue, ahi = double.MinValue;
            bool ahead = false;
            foreach (Box b in B)
            {
                if (b != rec && rec.x1 - tol <= b.x0 && b.x0 <= rec.x1 + v.fist)
                {
                    ahead = true;
                    alo = Math.Min(alo, b.y0);
                    ahi = Math.Max(ahi, b.y1);
                }
            }
            if (gx1 - barrel < v.fist || !ahead || ahi - alo >= ReceiverThin * (rec.y1 - rec.y0))
            {
                return false;
            }
            // from behind everything hanging under the receiver ahead of the grip
            double start = g.x1;
            foreach (Box b in B)
            {
                if (b != g && b != rec && b.x1 > g.x1 && b.x0 < barrel && b.y0 < rec.y0 - tol)
                {
                    start = Math.Max(start, b.x1);
                }
            }
            if (barrel - start < v.fist)
            {
                return false;
            }
            x = 0.5 * (start + barrel);
            return true;
        }

        private static List<T> StableSort<T>(List<T> list, Func<T, double> key)
        {
            List<T> out_ = new List<T>(list.Count);
            List<KeyValuePair<double, int>> order = new List<KeyValuePair<double, int>>();
            for (int i = 0; i < list.Count; i++)
            {
                order.Add(new KeyValuePair<double, int>(key(list[i]), i));
            }
            order.Sort((a, b) => a.Key != b.Key ? a.Key.CompareTo(b.Key) : a.Value.CompareTo(b.Value));
            foreach (KeyValuePair<double, int> o in order)
            {
                out_.Add(list[o.Value]);
            }
            return out_;
        }

        private sealed class Profile
        {
            public V2 c, ax, perp;
            public double s0, step;
            public double[] cross, thick, lo, hi;
        }

        // The solid's long axis (PCA) and, per step along it, the cross run and thickness (axis_profile).
        private static Profile AxisProfile(View v)
        {
            List<int> jj = new List<int>(), ii = new List<int>();
            for (int j = 0; j < N; j++)
            {
                for (int i = 0; i < N; i++)
                {
                    if (v.solid[j, i])
                    {
                        jj.Add(j);
                        ii.Add(i);
                    }
                }
            }
            int count = jj.Count;
            double[] Px = new double[count], Py = new double[count];
            double cx = 0, cy = 0;
            for (int q = 0; q < count; q++)
            {
                Px[q] = (ii[q] + 0.5) * v.pxx;
                Py[q] = (jj[q] + 0.5) * v.pxy;
                cx += Px[q];
                cy += Py[q];
            }
            cx /= count;
            cy /= count;
            double sxx = 0, sxy = 0, syy = 0;
            for (int q = 0; q < count; q++)
            {
                double dx = Px[q] - cx, dy = Py[q] - cy;
                sxx += dx * dx;
                sxy += dx * dy;
                syy += dy * dy;
            }
            // the eigenvector of the largest eigenvalue (numpy's eigh's last), its sign set by its larger part
            double ax, ay;
            if (sxy == 0.0)
            {
                ax = sxx >= syy ? 1.0 : 0.0;
                ay = sxx >= syy ? 0.0 : 1.0;
            }
            else
            {
                double lam = 0.5 * (sxx + syy) + Math.Sqrt(0.25 * (sxx - syy) * (sxx - syy) + sxy * sxy);
                double ux = lam - syy, uy = sxy, wx = sxy, wy = lam - sxx;
                if (ux * ux + uy * uy >= wx * wx + wy * wy)
                {
                    ax = ux;
                    ay = uy;
                }
                else
                {
                    ax = wx;
                    ay = wy;
                }
                double len = Math.Sqrt(ax * ax + ay * ay);
                ax /= len;
                ay /= len;
            }
            double sg = Math.Abs(ax) >= Math.Abs(ay) ? Math.Sign(ax) : Math.Sign(ay);
            ax *= sg;
            ay *= sg;
            Profile pr = new Profile { c = new V2(cx, cy), ax = new V2(ax, ay), perp = new V2(-ay, ax) };
            double[] s = new double[count], qq = new double[count];
            double smin = double.MaxValue;
            for (int q = 0; q < count; q++)
            {
                double dx = Px[q] - cx, dy = Py[q] - cy;
                s[q] = dx * ax + dy * ay;
                qq[q] = dx * -ay + dy * ax;
                smin = Math.Min(smin, s[q]);
            }
            double step = Math.Min(v.pxx, v.pxy);
            int[] kk = new int[count];
            int n = 0;
            for (int q = 0; q < count; q++)
            {
                kk[q] = (int)Math.Floor((s[q] - smin) / step);
                n = Math.Max(n, kk[q] + 1);
            }
            double[] lo = new double[n], hi = new double[n], tk = new double[n];
            for (int k = 0; k < n; k++)
            {
                lo[k] = double.PositiveInfinity;
                hi[k] = double.NegativeInfinity;
            }
            for (int q = 0; q < count; q++)
            {
                int k = kk[q];
                lo[k] = Math.Min(lo[k], qq[q]);
                hi[k] = Math.Max(hi[k], qq[q]);
                tk[k] = Math.Max(tk[k], v.thick[jj[q], ii[q]]);
            }
            double[] cross = new double[n];
            for (int k = 0; k < n; k++)
            {
                cross[k] = !double.IsInfinity(hi[k]) ? hi[k] - lo[k] + step : 0.0;
            }
            pr.s0 = smin;
            pr.step = step;
            pr.cross = cross;
            pr.thick = tk;
            pr.lo = lo;
            pr.hi = hi;
            return pr;
        }

        private static bool AnySolid(View v)
        {
            foreach (bool b in v.solid)
            {
                if (b)
                {
                    return true;
                }
            }
            return false;
        }

        private static double Median(List<double> a)
        {
            List<double> s = new List<double>(a);
            s.Sort();
            int c = s.Count;
            return c % 2 == 1 ? s[c / 2] : 0.5 * (s[c / 2 - 1] + s[c / 2]);
        }

        private static void Melee(View v, string type, string stance, out V2? main, out V2? off, out string how)
        {
            main = null;
            off = null;
            if (!AnySolid(v))
            {
                how = "no faces";
                return;
            }
            Profile pr = AxisProfile(v);
            double[] cross = pr.cross, thick = pr.thick;
            double step = pr.step;
            int n = cross.Length;
            double[] size = new double[n];
            for (int k = 0; k < n; k++)
            {
                size[k] = Math.Max(cross[k], thick[k]);
            }
            // the art is drawn blade or head to the right, so the butt is the end toward -x
            bool buttFirst = pr.ax.x >= 0;
            List<int> filled = new List<int>();
            for (int q = 0; q < n; q++)
            {
                int k = buttFirst ? q : n - 1 - q;
                if (cross[k] > 0)
                {
                    filled.Add(k);
                }
            }
            // the handle: runs a hand closes round, split where the size jumps (a guard, a collar)
            List<List<int>> runs = new List<List<int>>();
            List<int> cur = new List<int>();
            foreach (int k in filled)
            {
                double sz = size[k];
                if (sz > v.grasp * 1.3)
                {
                    if (cur.Count > 0)
                    {
                        runs.Add(cur);
                    }
                    cur = new List<int>();
                    continue;
                }
                if (cur.Count > 0)
                {
                    List<double> sizes = new List<double>();
                    foreach (int q in cur)
                    {
                        sizes.Add(size[q]);
                    }
                    double r = Median(sizes);
                    if (sz > Math.Max(1.6 * r, r + 0.4 * v.fist) || r > Math.Max(1.6 * sz, sz + 0.4 * v.fist))
                    {
                        runs.Add(cur);
                        cur = new List<int>();
                    }
                }
                cur.Add(k);
            }
            if (cur.Count > 0)
            {
                runs.Add(cur);
            }
            List<int> best = null;
            foreach (List<int> r in runs)
            {
                if (r.Count * step >= 0.95 * v.span && filled.IndexOf(r[0]) < 0.6 * filled.Count)
                {
                    best = r;
                    break;
                }
            }
            if (best == null)
            {
                foreach (List<int> r in runs.Count > 0 ? runs : new List<List<int>> { filled })
                {
                    if (best == null || r.Count > best.Count)
                    {
                        best = r;
                    }
                }
            }
            int start = best[0], end = best[best.Count - 1];
            int loK = Math.Min(start, end), hiK = Math.Max(start, end);
            double hlen = (hiK - loK + 1) * step;
            int towards = buttFirst ? 1 : -1;
            Func<double, V2> at = sk =>
            {
                int k = (int)Math.Min(Math.Max(Math.Round(sk), loK), hiK);
                double s = pr.s0 + (k + 0.5) * step;
                double q = !double.IsInfinity(pr.lo[k]) ? (pr.lo[k] + pr.hi[k]) * 0.5 : 0.0;
                return new V2(pr.c.x + pr.ax.x * s + pr.perp.x * q, pr.c.y + pr.ax.y * s + pr.perp.y * q);
            };
            int buttEnd = buttFirst ? loK : hiK;
            double f = v.fist / step, sp = v.span / step;
            double L = n, room = hiK - loK;
            bool two = type == "melee_2h";
            bool spear = (stance ?? "").ToLowerInvariant().Contains("spear");
            how = string.Format(System.Globalization.CultureInfo.InvariantCulture, "handle {0:0.0} hands", hlen / v.span);
            int whole0 = buttFirst ? 0 : n - 1;
            double fromButt = Math.Abs(buttEnd - whole0);
            if (spear)
            {
                // the stance thrusts: the holding hand back, the other forward
                main = at(buttEnd + towards * (0.25 * L - fromButt));
                off = at(buttEnd + towards * (0.44 * L - fromButt));
                how += ", spear";
                return;
            }
            if (two)
            {
                // long hafts are held about 0.3 of their length up; a sword by its guard
                double m = Math.Min(0.30 * L - fromButt, room - 0.5 * sp);
                m = Math.Max(m, Math.Min(sp + 0.3 * f, room));
                main = at(buttEnd + towards * m);
                off = at(buttEnd + towards * Math.Max(m - sp, 0.3 * f));
                return;
            }
            double m1 = Math.Min(0.2 * L - fromButt, room - 0.5 * sp);
            main = at(buttEnd + towards * Math.Max(m1, Math.Min(0.5 * f, room)));
        }

        private static void Bow(View v, out V2? main, out V2? off, out string how)
        {
            main = null;
            off = null;
            how = "bow middle";
            if (!AnySolid(v))
            {
                how = "no faces";
                return;
            }
            Profile pr = AxisProfile(v);
            int n = pr.cross.Length, k = n / 2;
            double s = pr.s0 + (k + 0.5) * pr.step;
            V2 p = new V2(pr.c.x + pr.ax.x * s, pr.c.y + pr.ax.y * s);
            int j = v.Ij(p.x, p.y)[1];
            V2? best = null;
            if (Math.Abs(pr.ax.y) > Math.Abs(pr.ax.x))
            {
                // across the bow there: the riser is the widest run (the string a thin line)
                List<int[]> runs = new List<int[]>();
                int a = -1;
                for (int x = 0; x < N; x++)
                {
                    if (v.solid[j, x] && a < 0)
                    {
                        a = x;
                    }
                    if ((!v.solid[j, x] || x == N - 1) && a >= 0)
                    {
                        runs.Add(new[] { a, !v.solid[j, x] ? x - 1 : x });
                        a = -1;
                    }
                }
                double top = double.MinValue;
                int[] pick = null;
                foreach (int[] r in runs)
                {
                    double t = double.MinValue;
                    for (int x = r[0]; x <= r[1]; x++)
                    {
                        t = Math.Max(t, v.thick[j, x]);
                    }
                    double score = (r[1] - r[0]) * t;
                    if (pick == null || score > top)
                    {
                        pick = r;
                        top = score;
                    }
                }
                if (pick != null)
                {
                    best = new V2((pick[0] + pick[1] + 1) * 0.5 * v.pxx, p.y);
                }
            }
            main = best ?? p;
        }

#if !GRIPFINDER_HARNESS
        private static readonly Dictionary<ValueTuple<WeaponFit.Hold, int>, Spots> found = new Dictionary<ValueTuple<WeaponFit.Hold, int>, Spots>();

        // The held weapon's spots found on its model, once per model fit and drawn scale; null for one drawn as its slab, with
        // no model, or thrown. scale: figure units per weapon cell as drawn (WalkFigures.AutoSpotsOf works it out).
        internal static Spots Of(Thing weapon, WeaponFit.Hold h, ThingModelInfo info, float scale, string kind, string type, string stance, bool thrown)
        {
            ValueTuple<WeaponFit.Hold, int> key = ValueTuple.Create(h, Mathf.RoundToInt(scale * 1000f));
            Spots s;
            if (found.TryGetValue(key, out s))
            {
                return s;
            }
            Graphic g = weapon.Graphic;
            Vector3[] soup = WeaponFit.SoupOf(info.Model);
            if (soup != null && g != null && scale > 0f)
            {
                Vector3[] tris = new Vector3[soup.Length];
                for (int i = 0; i < soup.Length; i++)
                {
                    tris[i] = h.slab.MultiplyPoint3x4(soup[i]);
                }
                try
                {
                    s = Detect(tris, g.drawSize, scale, kind, type, stance, thrown);
                }
                catch (Exception e)
                {
                    Log.Warning("[M3AT] Model grip finder failed on " + weapon.def.defName + ": " + e.Message);
                    s = null;
                }
            }
            found[key] = s;
            return s;
        }
#endif
    }

    // The model's own axes in the art's square, and a part that isn't convex held by its outline: model_parts.py's
    // model_frame and outline_planes, shared by ModelGripFinder and ModelSolids (HandContact.cs). In doubles; a plane is
    // { nx, ny, nz, d } with n.p + d <= 0 inside.
    internal static class PartFrame
    {
        private const double FrameSkew = 0.03;   // |cos| two of the model's axes may be off square in the art (FRAME_SKEW)

        // IsoRim's primitives are square to the model's axes, and the fit turns the model in the art's plane (and scales
        // it to the art), so their faces come in a few repeated ways: across the art, the pair of nearly square ways both
        // faced with the most face area between them (slanted faces, a dart's fins, seldom have a square partner, so boxes
        // decide); z, out of the art's face, the model's own; the art's axes where no such pair is. A missing face is put
        // back square to these (2026-12-07: put back square to the art's axes, the heavy SMG's receiver, turned 6 degrees,
        // got an underside 0.04 of the art below its real one, and the other hand rested on it). Rows: three unit ways.
        internal static double[][] Frame(double[,] T, int faces)
        {
            List<double> mx = new List<double>(), my = new List<double>(), w = new List<double>();
            for (int f = 0; f < faces; f++)
            {
                int a = f * 3;
                double ux = T[a + 1, 0] - T[a, 0], uy = T[a + 1, 1] - T[a, 1], uz = T[a + 1, 2] - T[a, 2];
                double vx = T[a + 2, 0] - T[a, 0], vy = T[a + 2, 1] - T[a, 1], vz = T[a + 2, 2] - T[a, 2];
                double x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx;
                double area = Math.Sqrt(x * x + y * y + z * z);
                if (area <= 1e-10 || Math.Abs(z / area) >= 0.3)
                {
                    continue;
                }
                double l = Math.Sqrt(x * x + y * y);
                mx.Add(x / l);
                my.Add(y / l);
                w.Add(area);
            }
            int n = mx.Count;
            double top = 0.0;
            int pa = -1, pb = -1;
            for (int i = 0; i < n; i++)
            {
                double along = 0.0;
                int best = -1;
                double bestScore = double.MinValue;
                for (int j = 0; j < n; j++)
                {
                    double c = Math.Abs(mx[j] * mx[i] + my[j] * my[i]);
                    if (c > 0.995)
                    {
                        along += w[j];
                    }
                }
                for (int j = 0; j < n; j++)
                {
                    if (!(Math.Abs(mx[j] * mx[i] + my[j] * my[i]) < FrameSkew) || !(w[j] > 0))
                    {
                        continue;
                    }
                    double sc = 0.0;
                    for (int k = 0; k < n; k++)
                    {
                        if (Math.Abs(mx[k] * mx[j] + my[k] * my[j]) > 0.995)
                        {
                            sc += w[k];
                        }
                    }
                    if (sc >= bestScore)   // (ties to the later, as Python's max of (score, index))
                    {
                        bestScore = sc;
                        best = j;
                    }
                }
                if (best >= 0 && along + bestScore > top)
                {
                    top = along + bestScore;
                    pa = i;
                    pb = best;
                }
            }
            if (pa < 0)
            {
                return new[] { new[] { 1.0, 0, 0 }, new[] { 0, 1.0, 0 }, new[] { 0, 0, 1.0 } };
            }
            return new[] { new[] { mx[pa], my[pa], 0.0 }, new[] { mx[pb], my[pb], 0.0 }, new[] { 0, 0, 1.0 } };
        }

        // Its box square to the frame: six planes, +way at the furthest along it, -way at the nearest.
        internal static List<double[]> Box(List<double[]> pts, double[][] F)
        {
            List<double[]> planes = new List<double[]>();
            double[] hi = new double[3], lo = new double[3];
            for (int k = 0; k < 3; k++)
            {
                hi[k] = double.MinValue;
                lo[k] = double.MaxValue;
                foreach (double[] p in pts)
                {
                    double v = F[k][0] * p[0] + F[k][1] * p[1] + F[k][2] * p[2];
                    hi[k] = Math.Max(hi[k], v);
                    lo[k] = Math.Min(lo[k], v);
                }
            }
            for (int k = 0; k < 3; k++)
            {
                planes.Add(new[] { F[k][0], F[k][1], F[k][2], -hi[k] });
            }
            for (int k = 0; k < 3; k++)
            {
                planes.Add(new[] { -F[k][0], -F[k][1], -F[k][2], lo[k] });
            }
            return planes;
        }

        // A part that isn't convex held as the convex outline of its corners across the art, between its nearest and
        // furthest along z (IsoRim's weapons are the art's outline pushed out evenly). Its box was much looser: the nerve
        // spiker's hull with its tail fins, one block, reached 0.2 of the art below the hull under its middle fins.
        internal static List<double[]> Outline(List<double[]> pts, double[][] F)
        {
            List<double[]> q = new List<double[]>();
            HashSet<ValueTuple<double, double>> seen = new HashSet<ValueTuple<double, double>>();
            foreach (double[] p in pts)
            {
                double x = Math.Round(p[0], 7) + 0.0, y = Math.Round(p[1], 7) + 0.0;
                if (seen.Add(ValueTuple.Create(x, y)))
                {
                    q.Add(new[] { x, y });
                }
            }
            q.Sort((a, b) => a[0] != b[0] ? a[0].CompareTo(b[0]) : a[1].CompareTo(b[1]));
            List<double[]> lower = Chain(q);
            q.Reverse();
            List<double[]> upper = Chain(q);
            List<double[]> hull = new List<double[]>();
            hull.AddRange(lower.GetRange(0, Math.Max(0, lower.Count - 1)));
            hull.AddRange(upper.GetRange(0, Math.Max(0, upper.Count - 1)));
            List<double[]> planes = new List<double[]>();
            for (int i = 0; i < hull.Count; i++)
            {
                double[] a = hull[i], b = hull[(i + 1) % hull.Count];
                double ex = b[0] - a[0], ey = b[1] - a[1], L = Math.Sqrt(ex * ex + ey * ey);
                if (L < 1e-9)
                {
                    continue;
                }
                double nx = ey / L, ny = -ex / L;   // outward, the outline going round anticlockwise
                planes.Add(new[] { nx, ny, 0.0, -(nx * a[0] + ny * a[1]) });
            }
            double[] z = F[2];
            double zhi = double.MinValue, zlo = double.MaxValue;
            foreach (double[] p in pts)
            {
                double v = z[0] * p[0] + z[1] * p[1] + z[2] * p[2];
                zhi = Math.Max(zhi, v);
                zlo = Math.Min(zlo, v);
            }
            planes.Add(new[] { z[0], z[1], z[2], -zhi });
            planes.Add(new[] { -z[0], -z[1], -z[2], zlo });
            return planes;
        }

        private static List<double[]> Chain(List<double[]> pts)
        {
            List<double[]> h = new List<double[]>();
            foreach (double[] p in pts)
            {
                while (h.Count >= 2)
                {
                    double[] a = h[h.Count - 2], b = h[h.Count - 1];
                    if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) <= 1e-12)
                    {
                        h.RemoveAt(h.Count - 1);
                    }
                    else
                    {
                        break;
                    }
                }
                h.Add(p);
            }
            return h;
        }
    }

#if !GRIPFINDER_HARNESS
    public static partial class WalkFigures
    {
        // The spots found on the held weapon's model for a figure of this size (ModelGripFinder), as model_detect.py finds
        // them for the gripsheet: the weapon's kind, type and thrown flag, its own name for the spear rule, and the scale the
        // gripsheet writes (ScaleOf over WeaponSizeOf). Null for a slab, no model, or a thrown weapon.
        internal static ModelGripFinder.Spots AutoSpotsOf(Thing weapon, float size)
        {
            ThingModelInfo info;
            WeaponFit.Hold h;
            if (weapon == null || AsSlab(weapon) || !HeldModel(weapon, out info, out h))
            {
                return null;
            }
            ThingDef def = weapon.def;
            float scale = ScaleOf(weapon) / WeaponSizeOf(size);
            return ModelGripFinder.Of(weapon, h, info, scale, KindOf(def), TypeOf(def), WeaponName(def), Thrown(def));
        }
    }
#endif
}
