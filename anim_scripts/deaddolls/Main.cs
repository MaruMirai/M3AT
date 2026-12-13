// Ragdoll.cs run outside the game to find corpse poses: the chibi's ragdoll dropped from each death fall (die and its
// variants), pushed every way at several strengths, stepped as WalkFigures.RagdollOf steps a body killed where it stood
// (held to the canned fall at first, the upper body let go of it first, then the legs, sooner for a harder blow), on open
// ground, until it comes to rest. Each rest is written as every bone's turn from rest (model space, the figure stood
// back up from lying as the game lays a lying clip down) and the joints where they lay, for walk.py's DEAD_DOLLS.
//
//   RimWorld.dll <chibi folder> <out.json> [--ways n] [--speeds a,b,...]
//
// The numbers copied from WalkFigures (private there) are noted where they are used. Run by run.sh.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.Loader;
using System.Text;
using UnityEngine;

namespace M3AT
{
    public sealed partial class SkinnedFigure
    {
        internal static SkinnedFigure HarnessDolls(string folder)
        {
            string skinPath = Path.Combine(folder, "skin.txt");
            SkinnedFigure s = new SkinnedFigure { folder = folder, stamp = Stamp(skinPath) };
            Piece body = s.ReadMesh(skinPath, true, new List<string>());
            bool turn = InsideOut(body.rest, body.tris);
            s.turnRound = turn;
            if (turn)
            {
                TurnRound(body.tris);
            }
            s.pieces = new[] { body };
            s.ReadAnim(Path.Combine(folder, "anim.txt"));
            return s;
        }

        // Each die variant's last frame's joints (model units, laid down as the game lays it), once.
        private Dictionary<string, Vector3[]> fallEnds;
        private Dictionary<string, Vector3[]> FallEnds()
        {
            if (fallEnds == null)
            {
                fallEnds = new Dictionary<string, Vector3[]>();
                Posed p = NewPosed();
                p.shape = ShapeOf(null, null, 0f, 0f);
                Matrix4x4 lay = Matrix4x4.Rotate(Quaternion.AngleAxis(-90f, Vector3.right));
                for (int k = 1; k < 40; k++)
                {
                    string fall = k == 1 ? "die" : "die~" + k;
                    if (!clips.ContainsKey(fall))
                    {
                        break;
                    }
                    int frames = FramesOf(fall);
                    Begin(p);
                    Add(p, fall, (frames - 1f) / frames, 1f);
                    Chain(p, lay);
                    fallEnds[fall] = JointsOf(p);
                }
            }
            return fallEnds;
        }

        // The fall ends' joints, a line each: the fall's name, then x y z per joint (to check the pairing).
        internal string HarnessEnds()
        {
            StringBuilder sb = new StringBuilder();
            foreach (KeyValuePair<string, Vector3[]> end in FallEnds())
            {
                sb.Append(end.Key);
                foreach (Vector3 v in end.Value)
                {
                    sb.Append(' ').Append(v.x.ToString(CultureInfo.InvariantCulture)).Append(' ').Append(v.y.ToString(CultureInfo.InvariantCulture)).Append(' ').Append(v.z.ToString(CultureInfo.InvariantCulture));
                }
                sb.Append('\n');
            }
            return sb.ToString();
        }

        // --trace: each tick's bones (model-space turn as w x y z, then the parent-relative turn) and the drawn joints,
        // a line a tick: "tick upper legs | bone qw qx qy qz rw rx ry rz ... | joints x y z ...".
        internal static TextWriter HarnessTrace;
        internal static bool HarnessFlung = Environment.GetEnvironmentVariable("DOLL_FLUNG") == "1";
        internal static bool HarnessBuckle = Environment.GetEnvironmentVariable("DOLL_BUCKLE") != "0";
        private void TraceTick(Posed p, Ragdoll doll, int tick, float upper, float legs)
        {
            StringBuilder sb = new StringBuilder();
            Func<float, string> num = f => f.ToString("0.#####", CultureInfo.InvariantCulture);
            sb.Append(tick).Append(' ').Append(num(upper)).Append(' ').Append(num(legs)).Append(' ').Append(doll.Settled ? 1 : 0).Append(" |");
            foreach (KeyValuePair<string, int> pair in boneIndex.OrderBy(kv => kv.Value))
            {
                int b = pair.Value, parent = boneParent[b];
                Quaternion q = p.whole[b].rotation;
                Quaternion r = parent < 0 ? q : Quaternion.Inverse(p.whole[parent].rotation) * q;
                sb.Append(' ').Append(pair.Key);
                foreach (float f in new[] { q.w, q.x, q.y, q.z, r.w, r.x, r.y, r.z })
                {
                    sb.Append(' ').Append(num(f));
                }
                Vector3 h = p.whole[b].MultiplyPoint3x4(p.shape.boneHead[b]);
                sb.Append(' ').Append(num(h.x)).Append(' ').Append(num(h.y)).Append(' ').Append(num(h.z));
            }
            sb.Append(" |");
            foreach (Vector3 v in doll.drawn)
            {
                sb.Append(' ').Append(num(v.x)).Append(' ').Append(num(v.y)).Append(' ').Append(num(v.z));
            }
            HarnessTrace.WriteLine(sb.ToString());
        }

        // WalkFigures' numbers.
        private const float HarnessFallHurry = 1.5f, HarnessFallOut = 0.8f;
        private const float HarnessUpperLetGo = 0.45f, HarnessLegsLetGo = 0.65f;
        private const float HarnessHitFull = 1.6f * 1.6f;   // PushMost * PushBlast * FlingPower (1)

        // One drop: the fall, pushed along way (figure space, along the ground) at speed (cells per game second). Returns
        // the rest as a JSON object, or null if the export lacks the fall.
        internal string HarnessDrop(string fall, float wayDegrees, float speed)
        {
            if (!clips.ContainsKey(fall) || !CanRagdoll)
            {
                return null;
            }
            Shape shape = ShapeOf(null, null, 0f, 0f);
            Posed p = NewPosed();
            p.shape = shape;
            float seconds = SecondsOf(fall);
            int frames = FramesOf(fall);
            Matrix4x4 lay = Matrix4x4.Rotate(Quaternion.AngleAxis(-90f, Vector3.right));
            Vector3 start = lay.MultiplyPoint3x4(RootOf(fall)) - RootOf("idle");
            float fallen = 0f;
            Matrix4x4 whole = lay;
            // As WalkFigures poses it on the ground: the corpse's lying clip under the fall, the fall by FallOf's weight,
            // its hips coming from over the place it stood to where the loop's lie.
            Action pose = () =>
            {
                float w = fallen < 1f ? 1f - Mathf.SmoothStep(0f, 1f, (fallen - HarnessFallOut) / (1f - HarnessFallOut)) : 0f;
                float stood = 1f - Mathf.SmoothStep(0f, 1f, fallen);
                whole = Matrix4x4.Translate(new Vector3(-start.x, 0f, -start.z) * stood) * lay;
                Begin(p);
                Add(p, "dead", 0f, 1f - w);
                Add(p, fall, fallen * (frames - 1) / frames, w);
                Chain(p, whole);
            };
            pose();
            Vector3 way = Quaternion.AngleAxis(wayDegrees, Vector3.up) * Vector3.forward;
            Ragdoll doll = NewRagdoll(p, 1f, way, speed);
            doll.Dead = true;
            float hit = Mathf.Clamp01(speed / HarnessHitFull);
            float agrees = speed > 0f ? FallAgrees(fall, whole, way) : 1f;
            float held = Mathf.Lerp(1f - 0.8f * hit, 1f, (agrees + 1f) / 2f);
            if (HarnessFlung && speed >= 2f)
            {
                held = 0f;   // (WalkFigures: flung faster than FlingLetGo, let go at once, and its legs give way)
                if (HarnessBuckle)
                {
                    Buckle(p, doll);
                }
            }
            int tick = 0;
            const float Tick = 1f / 60f;
            for (; tick < 60 * 12; tick++)
            {
                if (fallen < 1f && seconds > 0f)
                {
                    fallen = Mathf.Min(1f, fallen + Tick / seconds * HarnessFallHurry);
                }
                pose();
                float upper = 0f, legs = 0f;
                if (fallen < 1f)
                {
                    upper = (1f - Mathf.SmoothStep(0f, 1f, fallen / Mathf.Lerp(HarnessUpperLetGo, HarnessUpperLetGo * 0.4f, hit))) * (1f - 0.7f * hit) * held;
                    legs = (1f - Mathf.SmoothStep(0f, 1f, fallen / Mathf.Lerp(HarnessLegsLetGo, HarnessLegsLetGo * 0.5f, hit))) * held;
                }
                Ragdolled(p, doll, Tick, upper, legs, Matrix4x4.identity, 1f);
                if (HarnessTrace != null)
                {
                    TraceTick(p, doll, tick, upper, legs);
                }
                if (doll.Settled && fallen >= 1f && HarnessTrace == null)
                {
                    break;
                }
            }
            DollShape ds = DollOf(shape);
            Quaternion[] turns = new Quaternion[boneHead.Length];
            Vector3 root;
            doll.Turns(this, ds, turns, out root);
            // The fall it eases from with ragdolls off: whichever die variant's last frame is nearest this rest (the joints
            // from the hips, weighted as the ragdoll weighs them), the rest turned about the vertical to fit it best, as a
            // corpse may lie any way round: a body that rolled over is paired with a fall that ends the same way up.
            Vector3[] rest = doll.JointsNow;
            string into = fall;
            float yaw = 0f, best = float.MaxValue;
            foreach (KeyValuePair<string, Vector3[]> end in FallEnds())
            {
                for (int a = 0; a < 360; a += 5)
                {
                    Quaternion turn = Quaternion.AngleAxis(a, Vector3.up);
                    float cost = 0f;
                    for (int j = 0; j < rest.Length; j++)
                    {
                        Vector3 d = turn * (rest[j] - rest[JointHips]) - (end.Value[j] - end.Value[JointHips]);
                        cost += d.sqrMagnitude * JointMass[j];
                    }
                    if (cost < best)
                    {
                        best = cost;
                        into = end.Key;
                        yaw = a;
                    }
                }
            }
            // lying, as the game lays a lying clip, back to upright, turned by the fit first
            Quaternion up = Quaternion.AngleAxis(90f, Vector3.right) * Quaternion.AngleAxis(yaw, Vector3.up);
            Func<float, string> num = f => f.ToString("0.#####", CultureInfo.InvariantCulture);
            StringBuilder sb = new StringBuilder();
            sb.Append("{\"fall\": \"").Append(fall).Append("\", \"way\": ").Append(num(wayDegrees)).Append(", \"speed\": ").Append(num(speed));
            sb.Append(", \"settled\": ").Append(doll.Settled ? "true" : "false").Append(", \"ticks\": ").Append(tick);
            sb.Append(", \"into\": \"").Append(into).Append("\", \"yaw\": ").Append(yaw).Append(", \"misfit\": ").Append(num(Mathf.Sqrt(best / 30f)));
            sb.Append(", \"joints\": [");
            Vector3[] at = doll.JointsNow;
            for (int j = 0; j < at.Length; j++)
            {
                sb.Append(j > 0 ? ", " : "").Append('[').Append(num(at[j].x)).Append(", ").Append(num(at[j].y)).Append(", ").Append(num(at[j].z)).Append(']');
            }
            sb.Append("], \"turns\": {");
            // (joints as they lay, unturned; turns turned by yaw)
            bool first = true;
            foreach (KeyValuePair<string, int> pair in boneIndex.OrderBy(kv => kv.Value))
            {
                Quaternion q = up * turns[pair.Value];
                sb.Append(first ? "" : ", ").Append('"').Append(pair.Key).Append("\": [").Append(num(q.w)).Append(", ").Append(num(q.x))
                    .Append(", ").Append(num(q.y)).Append(", ").Append(num(q.z)).Append(']');
                first = false;
            }
            sb.Append("}}");
            return sb.ToString();
        }
    }

    internal static class DeadDollsMain
    {
        private static int Main(string[] argv)
        {
            AssemblyLoadContext.Default.Resolving += (context, name) =>
            {
                string[] where =
                {
                    "/home/t/.local/share/Steam/steamapps/workshop/content/294100/3819577715/1.7/Assemblies/",
                    "/home/t/.local/share/Steam/steamapps/workshop/content/294100/2009463077/1.7/Assemblies/",
                };
                foreach (string dir in where)
                {
                    string path = Path.Combine(dir, name.Name + ".dll");
                    if (File.Exists(path))
                    {
                        return context.LoadFromAssemblyPath(path);
                    }
                }
                return null;
            };
            try
            {
                return Run(argv);
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("deaddolls: " + e);
                return 1;
            }
        }

        private static int Run(string[] argv)
        {
            string folder = argv[0], outPath = argv[1];
            int ways = 8;
            float[] speeds = { 0.3f, 0.9f, 1.6f, 2.56f };
            for (int i = 2; i < argv.Length; i++)
            {
                if (argv[i] == "--trace")
                {
                    i += 3;
                }
                else if (argv[i] == "--ways")
                {
                    ways = int.Parse(argv[++i], CultureInfo.InvariantCulture);
                }
                else if (argv[i] == "--speeds")
                {
                    speeds = argv[++i].Split(',').Select(t => float.Parse(t, CultureInfo.InvariantCulture)).ToArray();
                }
            }
            SkinnedFigure s = SkinnedFigure.HarnessDolls(folder);
            int traceAt = Array.IndexOf(argv, "--trace");
            if (traceAt >= 0)
            {
                // --trace <fall> <way degrees> <speed>: one drop, every tick written to out.
                using (StreamWriter w = new StreamWriter(outPath))
                {
                    SkinnedFigure.HarnessTrace = w;
                    s.HarnessDrop(argv[traceAt + 1], float.Parse(argv[traceAt + 2], CultureInfo.InvariantCulture), float.Parse(argv[traceAt + 3], CultureInfo.InvariantCulture));
                }
                Console.WriteLine("TRACED to " + outPath);
                return 0;
            }
            List<string> falls = new List<string> { "die" };
            for (int k = 2; k < 40; k++)
            {
                falls.Add("die~" + k);
            }
            List<string> rests = new List<string>();
            foreach (string fall in falls)
            {
                for (int w = 0; w < ways; w++)
                {
                    foreach (float speed in speeds)
                    {
                        string rest = s.HarnessDrop(fall, 360f * w / ways, speed);
                        if (rest == null)
                        {
                            goto nextFall;
                        }
                        rests.Add(rest);
                    }
                }
                Console.WriteLine("DROPPED " + fall);
            nextFall:;
            }
            File.WriteAllText(outPath, "[\n" + string.Join(",\n", rests) + "\n]\n");
            File.WriteAllText(outPath + ".ends", s.HarnessEnds());
            Console.WriteLine("WROTE " + rests.Count + " rests to " + outPath);
            return 0;
        }
    }
}
