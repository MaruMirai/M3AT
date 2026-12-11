// RigProgram.cs run outside the game against Blender's own posing of the same rig (reference.py's file), so the game's
// helper bones can be checked without starting the game. Run by run.sh.
//
//   RimWorld.dll <export folder> <reference file>
//
// For each pose: the clip bones' skin matrices go in as the game would give them, every deforming bone's come out, and
// each is compared with Blender's at the bone's rest head (the distance it puts that point from Blender's, plus how far
// its turn differs at a quarter of a cell from it), in cells. Then the time a run takes.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEngine;

namespace M3AT
{
    internal static class RigCheck
    {
        private static float F(string s) => float.Parse(s, CultureInfo.InvariantCulture);

        private static Matrix4x4 M(string[] p, int at)
        {
            Matrix4x4 m = Matrix4x4.identity;
            for (int r = 0; r < 3; r++)
            {
                for (int c = 0; c < 4; c++)
                {
                    m[r, c] = F(p[at + r * 4 + c]);
                }
            }
            return m;
        }

        private static Vector3 Apply(Matrix4x4 m, Vector3 v)
        {
            return new Vector3(m.m00 * v.x + m.m01 * v.y + m.m02 * v.z + m.m03,
                               m.m10 * v.x + m.m11 * v.y + m.m12 * v.z + m.m13,
                               m.m20 * v.x + m.m21 * v.y + m.m22 * v.z + m.m23);
        }

        private static int Main(string[] args)
        {
            string folder = args[0];
            RigProgram.KeepAll = Environment.GetEnvironmentVariable("RIGCHECK_KEEPALL") == "1";
            RigProgram rig = RigProgram.Load(Path.Combine(folder, "rig.txt"));
            List<string> names = new List<string>();
            List<Vector3> heads = new List<Vector3>();
            foreach (string line in File.ReadLines(Path.Combine(folder, "anim.txt")))
            {
                if (line.StartsWith("bone "))
                {
                    string[] p = line.Split(' ');
                    names.Add(p[1]);
                    heads.Add(new Vector3(F(p[2]), F(p[3]), F(p[4])));
                }
                else if (line.StartsWith("clip "))
                {
                    break;
                }
            }
            // RIGCHECK_STYLE=<Style>: the shape of that body style (whole), its own limb lengths and push sizes (skin.txt's
            // style line), as the game runs a styled pawn's rig; RIGCHECK_STYLE_PLAIN=1 leaves the push sizes out.
            string style = Environment.GetEnvironmentVariable("RIGCHECK_STYLE");
            double[] shaped = string.IsNullOrEmpty(style) ? rig.Heads(null) : rig.Heads(new[] { new KeyValuePair<string, float>(style, 1f) });
            bool own = !string.IsNullOrEmpty(style);
            if (own && Environment.GetEnvironmentVariable("RIGCHECK_STYLE_PLAIN") != "1")
            {
                Dictionary<string, float> scales = new Dictionary<string, float>();
                foreach (string line in File.ReadLines(Path.Combine(folder, "skin.txt")))
                {
                    string[] p = line.Split(' ');
                    if (p[0] == "style" && p.Length > 1 && p[1] == style)
                    {
                        for (int i = 2; i + 1 < p.Length; i += 2)
                        {
                            if (p[i].StartsWith("rig."))
                            {
                                scales[p[i].Substring(4)] = F(p[i + 1]);
                            }
                        }
                    }
                }
                Console.WriteLine("style " + style + ": push sizes " + string.Join(", ", scales.Select(kv => kv.Key + " " + kv.Value)));
                rig.StyleScales(shaped, scales);
            }
            Console.WriteLine("rig: " + rig.Bones + " bones, " + rig.DeformCount + " deforming, " + rig.DriverCount + " drivers; left out as nothing drawn needs them: "
                              + rig.SkippedBones + " bones, " + rig.SkippedDrivers + " drivers");
            int deformCount = rig.DeformCount;
            List<(string label, double late, Matrix4x4[] input, Matrix4x4[] want)> poses = new List<(string, double, Matrix4x4[], Matrix4x4[])>();
            List<Dictionary<string, double[]>> alls = new List<Dictionary<string, double[]>>();
            Matrix4x4[] input = null, want = null;
            string label = null;
            double late = 0;
            foreach (string line in File.ReadLines(args[1]))
            {
                string[] p = line.Split(' ');
                if (p[0] == "pose")
                {
                    if (label != null)
                    {
                        poses.Add((label, late, input, want));
                    }
                    label = p[1];
                    late = double.Parse(p[2], CultureInfo.InvariantCulture);
                    input = new Matrix4x4[deformCount];
                    want = new Matrix4x4[deformCount];
                    alls.Add(new Dictionary<string, double[]>());
                }
                else if (p[0] == "all")
                {
                    alls[alls.Count - 1][p[1]] = p.Skip(2).Select(x => double.Parse(x, CultureInfo.InvariantCulture)).ToArray();
                }
                else if (p[0] == "in")
                {
                    input[int.Parse(p[1])] = M(p, 2);
                }
                else if (p[0] == "out")
                {
                    want[int.Parse(p[1])] = M(p, 2);
                }
            }
            if (label != null)
            {
                poses.Add((label, late, input, want));
            }
            double worst = 0, sum = 0, worstLate = 0;
            int count = 0;
            string worstAt = "";
            double[] boneWorst = new double[deformCount];
            Matrix4x4[] skin = new Matrix4x4[deformCount];
            List<string> poseOrder = rig.PoseOrder().ToList();
            Dictionary<string, int> firstOff = new Dictionary<string, int>();
            Dictionary<string, double> boneOff = new Dictionary<string, double>();
            string firstExample = null;
            for (int pi = 0; pi < poses.Count; pi++)
            {
                var pose = poses[pi];
                Array.Copy(pose.input, skin, deformCount);
                rig.Run(shaped, skin, own);
                worstLate = Math.Max(worstLate, pose.late);
                // Every bone against Blender's (Blender units: place, and turn at a unit's reach), in the order worked out.
                foreach (string bn in poseOrder)
                {
                    double[] mine = rig.PoseOf(bn), theirs;
                    if (pi >= alls.Count || !alls[pi].TryGetValue(bn, out theirs))
                    {
                        continue;
                    }
                    double e = 0;
                    for (int k = 0; k < 12; k++)
                    {
                        e = Math.Max(e, Math.Abs(mine[k] - theirs[k]));
                    }
                    double was;
                    boneOff.TryGetValue(bn, out was);
                    boneOff[bn] = Math.Max(was, e);
                    if (e > 1e-3)
                    {
                        int c;
                        firstOff.TryGetValue(bn, out c);
                        firstOff[bn] = c + 1;
                        if (firstExample == null)
                        {
                            firstExample = "first bone off (in order) in " + pose.label + ": " + bn + " by " + e.ToString("0.0000")
                                + "\n    game     " + string.Join(" ", mine.Select(x => x.ToString("0.0000")))
                                + "\n    Blender  " + string.Join(" ", theirs.Select(x => x.ToString("0.0000")));
                        }
                        break;   // only the first a pose
                    }
                }
                for (int b = 0; b < deformCount; b++)
                {
                    Vector3 h = heads[b];
                    double e = (Apply(skin[b], h) - Apply(pose.want[b], h)).magnitude;
                    foreach (Vector3 d in new[] { Vector3.right, Vector3.up, Vector3.forward })
                    {
                        Vector3 r = Apply(skin[b], h + d * 0.25f) - Apply(skin[b], h);
                        Vector3 r2 = Apply(pose.want[b], h + d * 0.25f) - Apply(pose.want[b], h);
                        e = Math.Max(e, (r - r2).magnitude + (Apply(skin[b], h) - Apply(pose.want[b], h)).magnitude);
                    }
                    boneWorst[b] = Math.Max(boneWorst[b], e);
                    sum += e;
                    count++;
                    if (e > worst)
                    {
                        worst = e;
                        worstAt = names[b] + " in " + pose.label;
                    }
                }
            }
            Console.WriteLine("poses: " + poses.Count + "; Blender's own settling after the first update: at most " + worstLate.ToString("0.000000") + " cells");
            Console.WriteLine("game against Blender, cells: mean " + (sum / Math.Max(count, 1)).ToString("0.000000") + ", worst " + worst.ToString("0.000000") + " (" + worstAt + ")");
            foreach (int b in Enumerable.Range(0, deformCount).OrderByDescending(b => boneWorst[b]).Take(8))
            {
                Console.WriteLine("  " + names[b] + ": " + boneWorst[b].ToString("0.000000"));
            }
            Console.WriteLine("bones that are the first off in a pose (count of poses): "
                              + string.Join(", ", firstOff.OrderByDescending(kv => kv.Value).Select(kv => kv.Key + " " + kv.Value)));
            if (firstExample != null)
            {
                Console.WriteLine(firstExample);
            }
            if (rig.LateReads != null)
            {
                Console.WriteLine("drivers reading the bone they drive: " + string.Join(", ", rig.LateReads));
            }
            if (rig.DriverErrors != null)
            {
                Console.WriteLine("drivers that came out not a number: " + string.Join("; ", rig.DriverErrors));
            }
            Stopwatch watch = Stopwatch.StartNew();
            int runs = 0;
            while (watch.ElapsedMilliseconds < 2000)
            {
                foreach (var pose in poses)
                {
                    Array.Copy(pose.input, skin, deformCount);
                    rig.Run(shaped, skin, own);
                    runs++;
                }
            }
            Console.WriteLine("time: " + (watch.Elapsed.TotalMilliseconds * 1000.0 / runs).ToString("0.0") + " microseconds a run");
            return worst < 0.001 ? 0 : 1;
        }
    }
}
