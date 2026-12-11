using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
using X = System.Linq.Expressions.Expression;

namespace M3AT
{
    // A rig's helper bones worked out from each pose as Blender works them out: the bones, constraints and drivers of
    // the rig the chibi was exported from (rig.txt, anim_scripts/export_rig.py), run after the figure is posed (Place).
    // The v2 body's rig (Models/v2body.blend) has them: the elbow's and knee's crease bones, pushed out by the bend; the
    // shoulder lift and the blade; the arm's roll and rings; the half-turn and push bones. The clips pose only the clip
    // bones (anim.txt's keyed ones); everything else here starts from rest each time. dev_notes/body_v2.md, "In the game".
    //
    // Blender's own rules, which this follows (checked against Blender, anim_scripts/rig_check/):
    // - A bone's pose is its parent's, times its rest offset from the parent, times its own channels (location, then
    //   rotation), then each constraint in order, blended into the result before it by its influence (location lerped,
    //   rotation slerped the short way) in world space. A connected bone keeps its head where its parent put it.
    // - A driver writes a channel or a constraint's influence before the bone it drives is posed, and reads the bones it
    //   names once they are posed (constraints and all). A "transform space" read is the raw channel (what the drivers and
    //   the clips put there, before constraints); "local space" the pose against the parent's, constraints included.
    // - Copy Rotation (replacing all three axes) takes the target's rotation in its space as the owner's in the owner's,
    //   keeping the owner's location; Copy Location takes the target's head (or a share along it); Damped Track turns the
    //   owner the least way that points its axis at the target.
    //
    // Everything here is in Blender's world space and units (rig.txt's), in doubles; Run turns the game's model space
    // (cells, its axes) into it and back. A clip bone's channels are what puts it where the game's own posing put it,
    // as though every bone between it and the clip bone above were at rest (as the clips were baked).
    public sealed class RigProgram
    {
        private const string Tag = "[M3AT] ";

        // A rotation (row-major, orthonormal) and a place.
        private struct Xf
        {
            public double a, b, c, d, e, f, g, h, i;   // a b c / d e f / g h i
            public double x, y, z;

            public static readonly Xf Identity = new Xf { a = 1, e = 1, i = 1 };

            public static Xf operator *(Xf m, Xf n)
            {
                return new Xf
                {
                    a = m.a * n.a + m.b * n.d + m.c * n.g, b = m.a * n.b + m.b * n.e + m.c * n.h, c = m.a * n.c + m.b * n.f + m.c * n.i,
                    d = m.d * n.a + m.e * n.d + m.f * n.g, e = m.d * n.b + m.e * n.e + m.f * n.h, f = m.d * n.c + m.e * n.f + m.f * n.i,
                    g = m.g * n.a + m.h * n.d + m.i * n.g, h = m.g * n.b + m.h * n.e + m.i * n.h, i = m.g * n.c + m.h * n.f + m.i * n.i,
                    x = m.a * n.x + m.b * n.y + m.c * n.z + m.x,
                    y = m.d * n.x + m.e * n.y + m.f * n.z + m.y,
                    z = m.g * n.x + m.h * n.y + m.i * n.z + m.z,
                };
            }

            public Xf Inverse()
            {
                return new Xf
                {
                    a = a, b = d, c = g, d = b, e = e, f = h, g = c, h = f, i = i,
                    x = -(a * x + d * y + g * z), y = -(b * x + e * y + h * z), z = -(c * x + f * y + i * z),
                };
            }

            public Xf Turn()
            {
                Xf r = this;
                r.x = r.y = r.z = 0;
                return r;
            }

            public void Apply(double px, double py, double pz, out double ox, out double oy, out double oz)
            {
                ox = a * px + b * py + c * pz + x;
                oy = d * px + e * py + f * pz + y;
                oz = g * px + h * py + i * pz + z;
            }

            // The canonical quaternion (w >= 0), as Blender's mat3_normalized_to_quat gives.
            public void Quat(out double w, out double qx, out double qy, out double qz)
            {
                double t = a + e + i;
                if (t > 0)
                {
                    double s = Math.Sqrt(t + 1.0) * 2.0;
                    w = 0.25 * s; qx = (h - f) / s; qy = (c - g) / s; qz = (d - b) / s;
                }
                else if (a > e && a > i)
                {
                    double s = Math.Sqrt(1.0 + a - e - i) * 2.0;
                    w = (h - f) / s; qx = 0.25 * s; qy = (b + d) / s; qz = (c + g) / s;
                }
                else if (e > i)
                {
                    double s = Math.Sqrt(1.0 + e - a - i) * 2.0;
                    w = (c - g) / s; qx = (b + d) / s; qy = 0.25 * s; qz = (f + h) / s;
                }
                else
                {
                    double s = Math.Sqrt(1.0 + i - a - e) * 2.0;
                    w = (d - b) / s; qx = (c + g) / s; qy = (f + h) / s; qz = 0.25 * s;
                }
                double n = Math.Sqrt(w * w + qx * qx + qy * qy + qz * qz);
                if (w < 0)
                {
                    n = -n;
                }
                w /= n; qx /= n; qy /= n; qz /= n;
            }

            public static Xf FromQuat(double w, double x, double y, double z)
            {
                double n = Math.Sqrt(w * w + x * x + y * y + z * z);
                if (n < 1e-12)
                {
                    return Identity;
                }
                w /= n; x /= n; y /= n; z /= n;
                return new Xf
                {
                    a = 1 - 2 * (y * y + z * z), b = 2 * (x * y - w * z), c = 2 * (x * z + w * y),
                    d = 2 * (x * y + w * z), e = 1 - 2 * (x * x + z * z), f = 2 * (y * z - w * x),
                    g = 2 * (x * z - w * y), h = 2 * (y * z + w * x), i = 1 - 2 * (x * x + y * y),
                };
            }

            public static Xf AxisAngle(double ax, double ay, double az, double angle)
            {
                double s = Math.Sin(angle / 2);
                return FromQuat(Math.Cos(angle / 2), ax * s, ay * s, az * s);
            }
        }

        private enum Space { World, Local }

        private enum ConKind { CopyRotation, CopyLocation, DampedTrack }

        private sealed class Con
        {
            public ConKind kind;
            public int target;
            public Space own, of;
            public double influence;
            public double headTail;
            public int axis;   // Damped Track: x y z -x -y -z
        }

        private enum VarKind { Prop, Dist, Loc, Rot, Chan }

        private sealed class Var
        {
            public VarKind kind;
            public int bone, other;   // Dist: both
            public int space;         // 0 world, 1 transform (the raw channels), 2 local (against the parent, constraints included)
            public int channel;       // Loc: 0..2; Rot: 0 w, 1 x, 2 y, 3 z
            public int twist = -1;    // Rot: the swing-twist axis (0..2), -1 a plain quaternion
            public int raw;           // Chan: 0 location, 1 euler, 2 quaternion
            public string prop;
            public int slot;          // Prop: its place in propValue
            public string label;      // its name in the expression
        }

        private sealed class Driver
        {
            public int bone;
            public int what;    // 0 location, 1 euler, 2 quaternion, 3 a constraint's influence
            public int index;
            public Node expr;
            public Func<double[], double> run;   // expr compiled (Compile), or null to walk expr
            public Var[] vars;
            public string text;
            public int id;      // its place in drivers (the style scales' index)
        }

        // The body's lengths the exporter baked into the drivers as numbers (the chibi's, in the rig's own units): the upper
        // arm's twice squared and its length (the shoulder lift and the arm ring read the arm's raise from a chord over
        // them), the forearm's and the shin's four times squared (the elbow and knee creases). A body style's limbs are
        // longer, and read against the chibi's numbers its arm raised the shoulder far too much (up to 0.15 cells at the
        // wrist bringing a hand to the mouth). Each becomes a named value in the expression, given at Run: the baked number,
        // or with ownLengths the shape's own (anim_scripts/stylized/build_blend.py rewrites them so for its posable copy).
        private static readonly string[] BakedNumbers = { "18.95931", "3.078904", "26.2628", "141.2387" };
        private static readonly string[] BakedNames = { "bakedArmSq2", "bakedArm", "bakedForeSq4", "bakedShinSq4" };
        private readonly double[] baked = { 18.95931, 3.078904, 26.2628, 141.2387 };
        private readonly double[] lengths = new double[4];

        // A body style's sizes for the pushes the drivers make (anim_scripts/stylized/export_blend.py writes them into the
        // style's line in skin.txt, as build_blend.py scales its posable copy's drivers): the elbow and knee creases by the
        // style's girth there, the arm ring's pushes by the arm's girth at the ring, the trunk's fold pushes by the body's
        // scale. Each a factor on the whole output of every driver on that bone (either side), so a thicker limb is pushed
        // as far as its flesh is deep. Kept by the shape's heads (StyleScales), used by a Run with ownLengths.
        private readonly System.Runtime.CompilerServices.ConditionalWeakTable<double[], double[]> styleScales =
            new System.Runtime.CompilerServices.ConditionalWeakTable<double[], double[]>();
        private double[] scaleNow;   // the scales of this Run, or null

        public void StyleScales(double[] heads, IDictionary<string, float> byBone)
        {
            if (heads == null || byBone == null || byBone.Count == 0)
            {
                return;
            }
            double[] f = new double[drivers.Length];
            for (int k = 0; k < drivers.Length; k++)
            {
                string bone = name[drivers[k].bone];
                if (bone.EndsWith(".L") || bone.EndsWith(".R"))
                {
                    bone = bone.Substring(0, bone.Length - 2);
                }
                float by;
                f[k] = byBone.TryGetValue(bone, out by) ? by : 1.0;
            }
            lock (styleScales)
            {
                styleScales.Remove(heads);
                styleScales.Add(heads, f);
            }
        }
        private int armUpper = -1, armFore = -1, armHand = -1, legShin = -1, legFoot = -1;

        // The rig.
        private string[] name;
        private int[] parent, deform, clipAbove;
        private bool[] clip, connected;
        private int[] eulerOrder;   // -1 quaternion; else the order's axes as three digits (xyz = 012)
        private double[] baseHead;  // x y z a bone
        private double[] length;
        private Xf[] restTurn;
        private int[] proxyOf;      // a bone the clips turn in a clip bone's place: that clip bone; -1 none
        private Con[][] cons;
        private Driver[] drivers;
        private int[] order;        // 2b bone b's channels, 2b + 1 its pose, 2n + k driver k: each after what it reads
        private readonly Dictionary<string, double> props = new Dictionary<string, double>();
        private readonly Dictionary<string, int> propSlot = new Dictionary<string, int>();
        private double[] propValue = new double[0];
        private readonly Dictionary<string, double[]> keys = new Dictionary<string, double[]>();
        private double scale;       // cells a unit
        private int deformCount;
        private int[] deformBone;   // each deforming number's bone

        // Each run's (one figure at a time: drawing is on one thread).
        private double[] chanLoc, chanEuler, chanQuat;
        private double[][] conInfluence;
        private Xf[] pose, rest, pre, basis, offs, clipSkin;
        private double[] restFor;   // the heads rest and offs were made for (one shape's, kept by the shape)
        private bool[] channelled;  // a driver writes its location or rotation
        private int stamp;          // this run's, for what the variables share within it
        private int[] localStamp, quatStamp;
        private Xf[] localXf;
        private double[] quatVal;   // 4 a bone and space
        private double[] vals = new double[16];

        public int Bones => name.Length;
        public int DeformCount => deformCount;
        public int DriverCount => drivers.Length;
        public string[] DriverErrors;   // set when a driver's expression came out not a number in some run (its text), else null

        private static double Num(string s)
        {
            return double.Parse(s, NumberStyles.Float, CultureInfo.InvariantCulture);
        }

        public static RigProgram Load(string path)
        {
            RigProgram r = new RigProgram();
            r.Read(path);
            return r;
        }

        private void Read(string path)
        {
            List<string> names = new List<string>();
            Dictionary<string, int> index = new Dictionary<string, int>();
            List<int> parents = new List<int>(), deforms = new List<int>(), orders = new List<int>();
            List<bool> clips = new List<bool>(), connects = new List<bool>();
            List<double> heads = new List<double>(), lengths = new List<double>();
            List<Xf> turns = new List<Xf>();
            List<KeyValuePair<int, Con>> conList = new List<KeyValuePair<int, Con>>();
            List<Driver> driverList = new List<Driver>();
            List<KeyValuePair<string, string>> proxyPairs = new List<KeyValuePair<string, string>>();
            List<string[]> pendingCons = new List<string[]>();
            Driver driver = null;
            List<Var> driverVars = null;
            List<string[]> pendingVars = new List<string[]>();
            double[] key = null;
            int lineNo = 0;
            foreach (string raw in File.ReadAllLines(path))
            {
                lineNo++;
                string line = raw.Trim();
                if (line.Length == 0 || line[0] == '#')
                {
                    continue;
                }
                string[] p = line.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                switch (p[0])
                {
                    case "scale":
                        scale = Num(p[1]);
                        break;
                    case "prop":
                        props[p[1]] = Num(p[2]);
                        break;
                    case "bone":
                        index[p[1]] = names.Count;
                        names.Add(p[1]);
                        parents.Add(int.Parse(p[2]));
                        deforms.Add(int.Parse(p[3]));
                        clips.Add(p[4] == "1");
                        connects.Add(p[5] == "1");
                        orders.Add(p[6] == "q" ? -1 : EulerOrder(p[6]));
                        heads.Add(Num(p[7])); heads.Add(Num(p[8])); heads.Add(Num(p[9]));
                        lengths.Add(Num(p[10]));
                        turns.Add(new Xf
                        {
                            a = Num(p[11]), b = Num(p[12]), c = Num(p[13]),
                            d = Num(p[14]), e = Num(p[15]), f = Num(p[16]),
                            g = Num(p[17]), h = Num(p[18]), i = Num(p[19]),
                        });
                        break;
                    case "proxy":
                        proxyPairs.Add(new KeyValuePair<string, string>(p[1], p[2]));
                        break;
                    case "con":
                        pendingCons.Add(p);
                        break;
                    case "driver":
                        driver = new Driver { bone = Bone(index, p[1], lineNo), id = driverList.Count };
                        driver.what = p[2] == "loc" ? 0 : p[2] == "euler" ? 1 : p[2] == "quat" ? 2 : p[2] == "influence" ? 3 : -1;
                        if (driver.what < 0)
                        {
                            throw new InvalidDataException(path + ":" + lineNo + ": what a driver drives: " + p[2]);
                        }
                        driver.index = int.Parse(p[3]);
                        driverList.Add(driver);
                        pendingVars.Add(null);
                        break;
                    case "expr":
                        driver.text = line.Substring(4).Trim();
                        break;
                    case "var":
                        pendingVars.Add(p);
                        break;
                    case "key":
                        key = new double[names.Count * 3];
                        keys[p[1]] = key;
                        break;
                    case "kh":
                        int kb = Bone(index, p[1], lineNo);
                        key[kb * 3] = Num(p[2]); key[kb * 3 + 1] = Num(p[3]); key[kb * 3 + 2] = Num(p[4]);
                        break;
                }
            }
            name = names.ToArray();
            parent = parents.ToArray();
            deform = deforms.ToArray();
            clip = clips.ToArray();
            connected = connects.ToArray();
            eulerOrder = orders.ToArray();
            baseHead = heads.ToArray();
            length = lengths.ToArray();
            restTurn = turns.ToArray();
            int n = name.Length;
            // The constraints, now every bone is known.
            List<Con>[] byBone = new List<Con>[n];
            foreach (string[] p in pendingCons)
            {
                int b = Bone(index, p[1], 0);
                Con c = new Con { target = Bone(index, p[3], 0) };
                if (p[2] == "copy_rotation")
                {
                    c.kind = ConKind.CopyRotation;
                    c.own = p[4] == "local" ? Space.Local : Space.World;   // pose and world are one: the rig sits at the origin
                    c.of = p[5] == "local" ? Space.Local : Space.World;
                    c.influence = Num(p[6]);
                }
                else if (p[2] == "copy_location")
                {
                    c.kind = ConKind.CopyLocation;
                    c.influence = Num(p[4]);
                    c.headTail = Num(p[5]);
                }
                else if (p[2] == "damped_track")
                {
                    c.kind = ConKind.DampedTrack;
                    c.influence = Num(p[4]);
                    c.headTail = Num(p[5]);
                    c.axis = int.Parse(p[6]);
                }
                else
                {
                    throw new InvalidDataException(path + ": constraint kind " + p[2]);
                }
                (byBone[b] ?? (byBone[b] = new List<Con>())).Add(c);
            }
            cons = new Con[n][];
            for (int b = 0; b < n; b++)
            {
                cons[b] = byBone[b] != null ? byBone[b].ToArray() : new Con[0];
            }
            // The drivers' variables (each driver's run of var lines after its null marker) and expressions.
            int d = -1;
            foreach (string[] p in pendingVars)
            {
                if (p == null)
                {
                    if (d >= 0)
                    {
                        driverList[d].vars = driverVars.ToArray();
                    }
                    d++;
                    driverVars = new List<Var>();
                    continue;
                }
                Var v = new Var();
                switch (p[2])
                {
                    case "prop":
                        v.kind = VarKind.Prop;
                        v.prop = p[3];
                        if (!props.ContainsKey(v.prop))
                        {
                            throw new InvalidDataException(path + ": a driver reads rig property " + v.prop + ", which has no prop line");
                        }
                        if (!propSlot.TryGetValue(v.prop, out v.slot))
                        {
                            v.slot = propSlot[v.prop] = propSlot.Count;
                            Array.Resize(ref propValue, propSlot.Count);
                            propValue[v.slot] = props[v.prop];
                        }
                        break;
                    case "chan":
                        v.kind = VarKind.Chan;
                        v.bone = Bone(index, p[3], 0);
                        v.raw = p[4] == "loc" ? 0 : p[4] == "euler" ? 1 : 2;
                        v.channel = int.Parse(p[5]);
                        break;
                    case "dist":
                        v.kind = VarKind.Dist;
                        v.bone = Bone(index, p[3], 0);
                        v.other = Bone(index, p[4], 0);
                        break;
                    default:
                        v.space = p[2] == "world" ? 0 : p[2] == "transform" ? 1 : p[2] == "local" ? 2 : -1;
                        if (v.space < 0)
                        {
                            throw new InvalidDataException(path + ": variable space " + p[2]);
                        }
                        v.bone = Bone(index, p[3], 0);
                        string ch = p[4];
                        if (ch.StartsWith("loc_"))
                        {
                            v.kind = VarKind.Loc;
                            v.channel = ch[4] - 'x';
                        }
                        else
                        {
                            v.kind = VarKind.Rot;
                            v.channel = ch[4] == 'w' ? 0 : 1 + (ch[4] - 'x');
                            v.twist = p[5].StartsWith("swing_twist_") ? p[5][12] - 'x' : -1;
                        }
                        break;
                }
                v.label = p[1];
                driverVars.Add(v);
            }
            if (d >= 0)
            {
                driverList[d].vars = driverVars.ToArray();
            }
            drivers = driverList.ToArray();
            foreach (Driver dr in drivers)
            {
                Dictionary<string, int> slots = new Dictionary<string, int>();
                for (int k = 0; k < dr.vars.Length; k++)
                {
                    slots[dr.vars[k].label] = k;
                }
                for (int k = 0; k < BakedNumbers.Length; k++)
                {
                    // (as a number on its own: not inside a longer one)
                    string t = System.Text.RegularExpressions.Regex.Replace(dr.text, @"(?<![\d.])" + System.Text.RegularExpressions.Regex.Escape(BakedNumbers[k]) + @"(?![\d])", BakedNames[k]);
                    if (t != dr.text)
                    {
                        dr.text = t;
                        slots[BakedNames[k]] = dr.vars.Length + k;
                    }
                }
                dr.expr = new Parser(dr.text, slots).Parse();
                dr.run = Compile(dr.expr);
                if (clip[dr.bone] && dr.what != 3)
                {
                    throw new InvalidDataException(path + ": a driver on clip bone " + name[dr.bone] + "'s channels, which the clips set");
                }
            }
            int found;
            armUpper = index.TryGetValue("upper_arm.L", out found) ? found : -1;
            armFore = index.TryGetValue("forearm.L", out found) ? found : -1;
            armHand = index.TryGetValue("hand.L", out found) ? found : -1;
            legShin = index.TryGetValue("shin.L", out found) ? found : -1;
            legFoot = index.TryGetValue("foot.L", out found) ? found : -1;
            proxyOf = new int[n];
            for (int b = 0; b < n; b++)
            {
                proxyOf[b] = -1;
            }
            foreach (KeyValuePair<string, string> pp in proxyPairs)
            {
                proxyOf[Bone(index, pp.Value, 0)] = Bone(index, pp.Key, 0);
            }
            clipAbove = new int[n];
            for (int b = 0; b < n; b++)
            {
                int a = parent[b];
                while (a >= 0 && !clip[a])
                {
                    a = parent[a];
                }
                clipAbove[b] = a;
            }
            deformCount = 0;
            for (int b = 0; b < n; b++)
            {
                deformCount = Math.Max(deformCount, deform[b] + 1);
            }
            deformBone = new int[deformCount];
            for (int b = 0; b < n; b++)
            {
                if (deform[b] >= 0)
                {
                    deformBone[deform[b]] = b;
                }
            }
            Order(path);
            chanLoc = new double[n * 3];
            chanEuler = new double[n * 3];
            chanQuat = new double[n * 4];
            conInfluence = new double[n][];
            for (int b = 0; b < n; b++)
            {
                conInfluence[b] = new double[cons[b].Length];
            }
            channelled = new bool[n];
            foreach (Driver dr in drivers)
            {
                if (dr.what != 3)
                {
                    channelled[dr.bone] = true;
                }
            }
            localStamp = new int[n];
            localXf = new Xf[n];
            quatStamp = new int[n * 3];
            quatVal = new double[n * 3 * 4];
            pose = new Xf[n];
            rest = new Xf[n];
            offs = new Xf[n];
            clipSkin = new Xf[n];
            pre = new Xf[n];
            basis = new Xf[n];
        }

        private static int Bone(Dictionary<string, int> index, string bone, int lineNo)
        {
            int b;
            if (!index.TryGetValue(bone, out b))
            {
                throw new InvalidDataException("rig.txt: no bone " + bone + (lineNo > 0 ? " (line " + lineNo + ")" : ""));
            }
            return b;
        }

        private static int EulerOrder(string s)
        {
            return (s[0] - 'x') * 100 + (s[1] - 'x') * 10 + (s[2] - 'x');
        }

        // Bones and drivers in an order where each comes after everything it reads, as Blender's dependency graph has it:
        // each bone in two steps, its channels (after the drivers that write them) and its pose (after its parent's, its
        // constraints' targets' and the drivers of their influences). A driver reading a bone's raw channel (a single
        // property's path) waits for its channels; one reading its place or turn (a transform, a distance), for its pose.
        // Blender drops a driver's wait on the very bone it drives (it reads what that bone had); so does this, and Load
        // says so, as what it reads then is a run behind.
        private const int Channels = 0, Posed = 1;

        private void Order(string path)
        {
            int n = name.Length, m = drivers.Length;
            List<int>[] needs = new List<int>[2 * n + m];   // node: bone b's channels 2b, its pose 2b + 1, driver k 2n + k
            for (int i = 0; i < needs.Length; i++)
            {
                needs[i] = new List<int>();
            }
            for (int b = 0; b < n; b++)
            {
                needs[2 * b + Posed].Add(2 * b + Channels);
                if (parent[b] >= 0)
                {
                    needs[2 * b + Posed].Add(2 * parent[b] + Posed);
                    if (proxyOf[b] >= 0)
                    {
                        needs[2 * b + Channels].Add(2 * parent[b] + Posed);   // turned against its parent's pose
                    }
                }
                foreach (Con c in cons[b])
                {
                    needs[2 * b + Posed].Add(2 * c.target + Posed);
                }
            }
            List<string> late = new List<string>();
            for (int k = 0; k < m; k++)
            {
                Driver dr = drivers[k];
                needs[2 * dr.bone + (dr.what == 3 ? Posed : Channels)].Add(2 * n + k);
                foreach (Var v in dr.vars)
                {
                    if (v.kind == VarKind.Prop)
                    {
                        continue;
                    }
                    foreach (int t in v.kind == VarKind.Dist ? new[] { v.bone, v.other } : new[] { v.bone })
                    {
                        if (t == dr.bone)
                        {
                            late.Add(name[t] + " (" + v.label + ")");
                            continue;
                        }
                        needs[2 * n + k].Add(2 * t + (v.kind == VarKind.Chan ? Channels : Posed));
                    }
                }
            }
            if (late.Count > 0)
            {
                LateReads = late.ToArray();
            }
            List<int> sorted = new List<int>();
            int[] state = new int[needs.Length];   // 0 not yet, 1 on the way, 2 done
            for (int i = 0; i < needs.Length; i++)
            {
                Visit(i, needs, state, sorted, path, n);
            }
            // Only what some deforming bone's pose needs, through parents, constraints and drivers: a bone or driver nothing
            // drawn depends on (a probe left from building the rig) is never worked out.
            bool[] wanted = new bool[needs.Length];
            Stack<int> todo = new Stack<int>();
            for (int b = 0; b < n; b++)
            {
                if (deform[b] >= 0)
                {
                    todo.Push(2 * b + Posed);
                }
            }
            while (todo.Count > 0)
            {
                int i = todo.Pop();
                if (wanted[i])
                {
                    continue;
                }
                wanted[i] = true;
                foreach (int j in needs[i])
                {
                    todo.Push(j);
                }
            }
            List<int> kept = new List<int>();
            foreach (int i in sorted)
            {
                if (wanted[i] || KeepAll)
                {
                    kept.Add(i);
                }
            }
            SkippedBones = 0;
            for (int b = 0; b < n; b++)
            {
                if (!wanted[2 * b + Posed])
                {
                    SkippedBones++;
                }
            }
            SkippedDrivers = 0;
            for (int k = 0; k < m; k++)
            {
                if (!wanted[2 * n + k])
                {
                    SkippedDrivers++;
                }
            }
            order = kept.ToArray();
            nodesFor = n;
        }

        private int nodesFor;
        public static bool KeepAll;   // work out every bone even so (to measure what the leaving out saves)
        public int SkippedBones, SkippedDrivers;   // left out of each run, as no deforming bone depends on them
        public string[] LateReads;   // drivers reading the bone they drive (a run behind in Blender too), else null

        private void Visit(int i, List<int>[] needs, int[] state, List<int> sorted, string path, int n)
        {
            if (state[i] == 2)
            {
                return;
            }
            if (state[i] == 1)
            {
                throw new InvalidDataException(path + ": the rig's bones and drivers read each other round in a loop, at "
                                               + (i < 2 * n ? "bone " + name[i / 2] + (i % 2 == 0 ? "'s channels" : "'s pose")
                                                  : "the driver on " + name[drivers[i - 2 * n].bone]));
            }
            state[i] = 1;
            foreach (int j in needs[i])
            {
                Visit(j, needs, state, sorted, path, n);
            }
            state[i] = 2;
            sorted.Add(i);
        }

        // Each bone's rest head in the shape mixed of the body keys (amounts by key name), Blender units.
        public double[] Heads(IEnumerable<KeyValuePair<string, float>> mix)
        {
            double[] h = (double[])baseHead.Clone();
            if (mix != null)
            {
                foreach (KeyValuePair<string, float> k in mix)
                {
                    double[] d;
                    if (k.Value != 0f && keys.TryGetValue(k.Key, out d))
                    {
                        for (int i = 0; i < h.Length; i++)
                        {
                            h[i] += d[i] * k.Value;
                        }
                    }
                }
            }
            return h;
        }

        // For checking against Blender (anim_scripts/rigcheck): a bone's pose after the last Run, Blender space, 3x4 by rows,
        // and the bones in the order Run works them out (each bone once, at its pose).
        public double[] PoseOf(string bone)
        {
            int b = Array.IndexOf(name, bone);
            if (b < 0)
            {
                return null;
            }
            Xf m = pose[b];
            return new[] { m.a, m.b, m.c, m.x, m.d, m.e, m.f, m.y, m.g, m.h, m.i, m.z };
        }

        public IEnumerable<string> PoseOrder()
        {
            foreach (int o in order)
            {
                if (o < 2 * nodesFor && (o & 1) == Posed)
                {
                    yield return name[o >> 1];
                }
            }
        }

        public double Prop(string key)
        {
            double v;
            return props.TryGetValue(key, out v) ? v : double.NaN;
        }

        public void SetProp(string key, double value)
        {
            if (props.ContainsKey(key))
            {
                props[key] = value;
                int slot;
                if (propSlot.TryGetValue(key, out slot))
                {
                    propValue[slot] = value;
                }
            }
        }

        // Blender's world from the game's model space (skin.txt's: Blender's (x, y, z) is the game's (-x, z, -y) times scale).
        private Xf FromGame(Matrix4x4 m)
        {
            // R_b = G^T R_g G with G = [[-1,0,0],[0,0,1],[0,-1,0]]; t_b = G^T t_g / scale.
            double s = 1.0 / scale;
            return new Xf
            {
                a = m.m00, b = m.m02, c = -m.m01,
                d = m.m20, e = m.m22, f = -m.m21,
                g = -m.m10, h = -m.m12, i = m.m11,
                x = -m.m03 * s, y = -m.m23 * s, z = m.m13 * s,
            };
        }

        private Matrix4x4 ToGame(Xf r)
        {
            // R_g = G R_b G^T, t_g = G t_b * scale.
            Matrix4x4 m = Matrix4x4.identity;
            m.m00 = (float)r.a; m.m01 = (float)-r.c; m.m02 = (float)r.b;
            m.m10 = (float)-r.g; m.m11 = (float)r.i; m.m12 = (float)-r.h;
            m.m20 = (float)r.d; m.m21 = (float)-r.f; m.m22 = (float)r.e;
            m.m03 = (float)(-r.x * scale); m.m13 = (float)(r.z * scale); m.m23 = (float)(-r.y * scale);
            return m;
        }

        private static double HeadGap(double[] heads, int a, int b)
        {
            double x = heads[b * 3] - heads[a * 3], y = heads[b * 3 + 1] - heads[a * 3 + 1], z = heads[b * 3 + 2] - heads[a * 3 + 2];
            return Math.Sqrt(x * x + y * y + z * z);
        }

        // Works the rig out for one pose. heads: Heads() for the figure's shape. skin: one matrix a deforming bone (skin.txt's
        // numbers), each taking that bone's rest in the game's model space to its pose; the clip bones' are read (as the
        // figure's own posing left them) and every deforming bone's written.
        public void Run(double[] heads, Matrix4x4[] skin, bool ownLengths = false)
        {
            int n = name.Length;
            if (ownLengths && armUpper >= 0 && armFore >= 0 && armHand >= 0 && legShin >= 0 && legFoot >= 0)
            {
                double arm = HeadGap(heads, armUpper, armFore), fore = HeadGap(heads, armFore, armHand), shin = HeadGap(heads, legShin, legFoot);
                lengths[0] = 2 * arm * arm;
                lengths[1] = arm;
                lengths[2] = 4 * fore * fore;
                lengths[3] = 4 * shin * shin;
            }
            else
            {
                Array.Copy(baked, lengths, lengths.Length);
            }
            scaleNow = null;
            if (ownLengths)
            {
                lock (styleScales)
                {
                    styleScales.TryGetValue(heads, out scaleNow);
                }
            }
            if (heads != restFor)
            {
                for (int b = 0; b < n; b++)
                {
                    Xf r = restTurn[b];
                    r.x = heads[b * 3]; r.y = heads[b * 3 + 1]; r.z = heads[b * 3 + 2];
                    rest[b] = r;
                }
                for (int b = 0; b < n; b++)
                {
                    offs[b] = parent[b] >= 0 ? rest[parent[b]].Inverse() * rest[b] : rest[b];
                }
                restFor = heads;
            }
            for (int b = 0; b < n; b++)
            {
                if (clip[b])
                {
                    clipSkin[b] = FromGame(skin[deform[b]]);
                }
                chanLoc[b * 3] = chanLoc[b * 3 + 1] = chanLoc[b * 3 + 2] = 0;
                chanEuler[b * 3] = chanEuler[b * 3 + 1] = chanEuler[b * 3 + 2] = 0;
                chanQuat[b * 4] = 1; chanQuat[b * 4 + 1] = chanQuat[b * 4 + 2] = chanQuat[b * 4 + 3] = 0;
                Con[] cs = cons[b];
                for (int k = 0; k < cs.Length; k++)
                {
                    conInfluence[b][k] = cs[k].influence;
                }
            }
            stamp++;
            int twice = 2 * nodesFor;
            for (int s = 0; s < order.Length; s++)
            {
                int o = order[s];
                if (o >= twice)
                {
                    RunDriver(drivers[o - twice]);
                }
                else if ((o & 1) == Channels)
                {
                    Own(o >> 1, skin);
                }
                else
                {
                    Pose(o >> 1);
                }
            }
            for (int k = 0; k < deformCount; k++)
            {
                int b = deformBone[k];
                skin[k] = ToGame(pose[b] * rest[b].Inverse());
            }
        }

        // The skin matrix (Blender space) of a clip bone as the game posed it.
        private Xf ClipSkin(int b, Matrix4x4[] skin)
        {
            return clipSkin[b];
        }

        // A bone's channels as a matrix (its basis): from the clips for a clip bone, else from what the drivers wrote.
        private void Own(int b, Matrix4x4[] skin)
        {
            Xf own;
            if (!clip[b] && proxyOf[b] < 0 && !channelled[b])
            {
                basis[b] = Xf.Identity;
                return;
            }
            if (clip[b])
            {
                Xf s = ClipSkin(b, skin);
                Xf rel = clipAbove[b] >= 0 ? ClipSkin(clipAbove[b], skin).Inverse() * s : s;
                own = rest[b].Inverse() * rel * rest[b];
            }
            else
            {
                if (eulerOrder[b] < 0)
                {
                    own = Xf.FromQuat(chanQuat[b * 4], chanQuat[b * 4 + 1], chanQuat[b * 4 + 2], chanQuat[b * 4 + 3]);
                }
                else
                {
                    own = Euler(eulerOrder[b], chanEuler[b * 3], chanEuler[b * 3 + 1], chanEuler[b * 3 + 2]);
                }
                if (proxyOf[b] >= 0)
                {
                    // Turned so it points as the clip bone it stands in for would (the turn that bone copies whole).
                    Xf want = (ClipSkin(proxyOf[b], skin) * rest[proxyOf[b]]).Turn();
                    own = Before(b).Turn().Inverse() * want;
                }
                own.x = chanLoc[b * 3]; own.y = chanLoc[b * 3 + 1]; own.z = chanLoc[b * 3 + 2];
            }
            basis[b] = own;
        }

        // Where a bone would be with its channels at rest: its parent's pose times its rest offset from it.
        private Xf Before(int b)
        {
            int up = parent[b];
            return up >= 0 ? pose[up] * offs[b] : offs[b];
        }

        private void Pose(int b)
        {
            Xf before = Before(b);
            pre[b] = before;
            Xf m = before * basis[b];
            Con[] cs = cons[b];
            if (cs.Length > 0)
            {
                double hx = m.x, hy = m.y, hz = m.z;
                for (int k = 0; k < cs.Length; k++)
                {
                    double w = conInfluence[b][k];
                    if (w <= 0)
                    {
                        continue;
                    }
                    Xf done = Solve(b, cs[k], m);
                    m = w >= 1 ? done : Blend(m, done, w);
                }
                if (connected[b])
                {
                    m.x = hx; m.y = hy; m.z = hz;   // a constraint never breaks a chain
                }
            }
            pose[b] = m;
        }

        private Xf Solve(int b, Con c, Xf m)
        {
            Xf t = pose[c.target];
            switch (c.kind)
            {
                case ConKind.CopyRotation:
                {
                    Xf from = c.of == Space.Local ? pre[c.target].Inverse() * t : t;
                    Xf owner = c.own == Space.Local ? pre[b].Inverse() * m : m;
                    Xf r = from.Turn();
                    r.x = owner.x; r.y = owner.y; r.z = owner.z;
                    return c.own == Space.Local ? pre[b] * r : r;
                }
                case ConKind.CopyLocation:
                {
                    Xf r = m;
                    t.Apply(0, c.headTail * length[c.target], 0, out r.x, out r.y, out r.z);
                    return r;
                }
                default:
                {
                    double px, py, pz;
                    t.Apply(0, c.headTail * length[c.target], 0, out px, out py, out pz);
                    return Track(m, px, py, pz, c.axis);
                }
            }
        }

        private static readonly double[][] TrackWays =
        {
            new double[] { 1, 0, 0 }, new double[] { 0, 1, 0 }, new double[] { 0, 0, 1 },
            new double[] { -1, 0, 0 }, new double[] { 0, -1, 0 }, new double[] { 0, 0, -1 },
        };

        // Blender's damptrack_do_transform.
        private static Xf Track(Xf m, double px, double py, double pz, int axis)
        {
            double tx = px - m.x, ty = py - m.y, tz = pz - m.z;
            double tl = Math.Sqrt(tx * tx + ty * ty + tz * tz);
            if (tl == 0)
            {
                return m;
            }
            tx /= tl; ty /= tl; tz /= tl;
            double[] w = TrackWays[axis];
            double ox = m.a * w[0] + m.b * w[1] + m.c * w[2];
            double oy = m.d * w[0] + m.e * w[1] + m.f * w[2];
            double oz = m.g * w[0] + m.h * w[1] + m.i * w[2];
            double ol = Math.Sqrt(ox * ox + oy * oy + oz * oz);
            if (ol == 0)
            {
                return m;
            }
            ox /= ol; oy /= ol; oz /= ol;
            double rx = oy * tz - oz * ty, ry = oz * tx - ox * tz, rz = ox * ty - oy * tx;
            double angle = Math.Acos(Math.Max(-1, Math.Min(1, ox * tx + oy * ty + oz * tz)));
            double norm = Math.Sqrt(rx * rx + ry * ry + rz * rz);
            if (norm < 1.1920929e-7)
            {
                if (Math.Abs(angle) < Math.PI - 0.01)
                {
                    return m;
                }
                angle = Math.PI;
                double[] w2 = TrackWays[(axis + 1) % 6];
                double sx = m.a * w2[0] + m.b * w2[1] + m.c * w2[2];
                double sy = m.d * w2[0] + m.e * w2[1] + m.f * w2[2];
                double sz = m.g * w2[0] + m.h * w2[1] + m.i * w2[2];
                rx = oy * sz - oz * sy; ry = oz * sx - ox * sz; rz = ox * sy - oy * sx;
                norm = Math.Sqrt(rx * rx + ry * ry + rz * rz);
                if (norm == 0)
                {
                    return m;
                }
            }
            else if (norm < 0.1)
            {
                angle = angle > Math.PI / 2 ? Math.PI - Math.Asin(norm) : Math.Asin(norm);
            }
            Xf turn = Xf.AxisAngle(rx / norm, ry / norm, rz / norm, angle);
            Xf r = turn * m.Turn();
            r.x = m.x; r.y = m.y; r.z = m.z;
            return r;
        }

        // Blender's interp_m4_m4m4 for rigid matrices: places lerped, turns slerped the short way.
        private static Xf Blend(Xf from, Xf to, double t)
        {
            double aw, ax, ay, az, bw, bx, by, bz;
            from.Quat(out aw, out ax, out ay, out az);
            to.Quat(out bw, out bx, out by, out bz);
            double cos = aw * bw + ax * bx + ay * by + az * bz;
            if (cos < 0)
            {
                cos = -cos;
                aw = -aw; ax = -ax; ay = -ay; az = -az;
            }
            double s1, s2;
            if (1.0 - cos > 0.0001)
            {
                double om = Math.Acos(cos), so = Math.Sin(om);
                s1 = Math.Sin((1 - t) * om) / so;
                s2 = Math.Sin(t * om) / so;
            }
            else
            {
                s1 = 1 - t;
                s2 = t;
            }
            Xf r = Xf.FromQuat(s1 * aw + s2 * bw, s1 * ax + s2 * bx, s1 * ay + s2 * by, s1 * az + s2 * bz);
            r.x = from.x + (to.x - from.x) * t;
            r.y = from.y + (to.y - from.y) * t;
            r.z = from.z + (to.z - from.z) * t;
            return r;
        }

        // Blender's eulO_to_mat3: the turn about the order's first axis first.
        private static Xf Euler(int ord, double x, double y, double z)
        {
            Xf r = Xf.Identity;
            for (int k = 0; k < 3; k++)
            {
                int ax = ord / (k == 0 ? 100 : k == 1 ? 10 : 1) % 10;
                double angle = ax == 0 ? x : ax == 1 ? y : z;
                if (angle != 0)
                {
                    r = Xf.AxisAngle(ax == 0 ? 1 : 0, ax == 1 ? 1 : 0, ax == 2 ? 1 : 0, angle) * r;
                }
            }
            return r;
        }

        private void RunDriver(Driver dr)
        {
            if (vals.Length < dr.vars.Length + lengths.Length)
            {
                vals = new double[dr.vars.Length + lengths.Length];
            }
            for (int k = 0; k < dr.vars.Length; k++)
            {
                vals[k] = Read(dr.vars[k]);
            }
            for (int k = 0; k < lengths.Length; k++)
            {
                vals[dr.vars.Length + k] = lengths[k];
            }
            double v = dr.run != null ? dr.run(vals) : dr.expr.Eval(vals);
            if (double.IsNaN(v) || double.IsInfinity(v))
            {
                // Blender leaves a driver whose expression fails at the value it had; here, as each run starts from rest, 0.
                Failed(dr);
                v = 0;
            }
            if (scaleNow != null)
            {
                v *= scaleNow[dr.id];   // a body style's push sizes (StyleScales)
            }
            int b = dr.bone;
            switch (dr.what)
            {
                case 0:
                    chanLoc[b * 3 + dr.index] = v;
                    break;
                case 1:
                    chanEuler[b * 3 + dr.index] = v;
                    break;
                case 2:
                    chanQuat[b * 4 + dr.index] = v;
                    break;
                default:
                    if (dr.index < conInfluence[b].Length)
                    {
                        conInfluence[b][dr.index] = Math.Max(0, Math.Min(1, v));
                    }
                    break;
            }
        }

        private void Failed(Driver dr)
        {
            string what = name[dr.bone] + ": " + dr.text;
            if (DriverErrors == null)
            {
                DriverErrors = new[] { what };
            }
            else if (Array.IndexOf(DriverErrors, what) < 0)
            {
                string[] more = new string[DriverErrors.Length + 1];
                DriverErrors.CopyTo(more, 0);
                more[DriverErrors.Length] = what;
                DriverErrors = more;
            }
        }

        private double Read(Var v)
        {
            switch (v.kind)
            {
                case VarKind.Prop:
                    return propValue[v.slot];
                case VarKind.Dist:
                {
                    Xf p = pose[v.bone], q = pose[v.other];
                    double dx = p.x - q.x, dy = p.y - q.y, dz = p.z - q.z;
                    return Math.Sqrt(dx * dx + dy * dy + dz * dz);
                }
                case VarKind.Chan:
                    return Channel(v.bone, v.raw, v.channel);
            }
            // World: the pose. Transform space: the raw channels. Local space: the pose against the parent's, constraints and all.
            int b = v.bone;
            Xf m;
            if (v.space == 0)
            {
                m = pose[b];
            }
            else if (v.space == 1)
            {
                m = basis[b];
            }
            else
            {
                if (localStamp[b] != stamp)
                {
                    localXf[b] = pre[b].Inverse() * pose[b];
                    localStamp[b] = stamp;
                }
                m = localXf[b];
            }
            if (v.kind == VarKind.Loc)
            {
                return v.channel == 0 ? m.x : v.channel == 1 ? m.y : m.z;
            }
            int qk = b * 3 + v.space;
            if (quatStamp[qk] != stamp)
            {
                m.Quat(out quatVal[qk * 4], out quatVal[qk * 4 + 1], out quatVal[qk * 4 + 2], out quatVal[qk * 4 + 3]);
                quatStamp[qk] = stamp;
            }
            double w = quatVal[qk * 4], x = quatVal[qk * 4 + 1], y = quatVal[qk * 4 + 2], z = quatVal[qk * 4 + 3];
            if (v.twist >= 0)
            {
                // Blender's quat_split_swing_and_twist: the twist's angle in the twist axis's slot, the swing's parts in the others.
                double t = v.twist == 0 ? x : v.twist == 1 ? y : z;
                double half = Math.Atan2(t, w);
                if (v.channel == v.twist + 1)
                {
                    return 2 * half;
                }
                double tw = Math.Cos(half), ts = Math.Sin(half);
                // swing = q * twist^-1, twist = (tw, ts along the axis)
                double[] tq = { tw, v.twist == 0 ? -ts : 0, v.twist == 1 ? -ts : 0, v.twist == 2 ? -ts : 0 };
                double sw = w * tq[0] - x * tq[1] - y * tq[2] - z * tq[3];
                double sx = w * tq[1] + x * tq[0] + y * tq[3] - z * tq[2];
                double sy = w * tq[2] - x * tq[3] + y * tq[0] + z * tq[1];
                double sz = w * tq[3] + x * tq[2] - y * tq[1] + z * tq[0];
                return v.channel == 0 ? sw : v.channel == 1 ? sx : v.channel == 2 ? sy : sz;
            }
            return v.channel == 0 ? w : v.channel == 1 ? x : v.channel == 2 ? y : z;
        }

        // A bone's raw channel as Blender keeps it: what drivers wrote, or for a clip bone (or a proxy) what its posing set.
        private double Channel(int b, int raw, int i)
        {
            if (raw == 0)
            {
                return i == 0 ? basis[b].x : i == 1 ? basis[b].y : basis[b].z;
            }
            if (raw == 1)
            {
                if (!clip[b] && proxyOf[b] < 0)
                {
                    return chanEuler[b * 3 + i];
                }
                double ex, ey, ez;
                ToEuler(basis[b], eulerOrder[b], out ex, out ey, out ez);
                return i == 0 ? ex : i == 1 ? ey : ez;
            }
            if (!clip[b] && proxyOf[b] < 0 && eulerOrder[b] < 0)
            {
                return chanQuat[b * 4 + i];
            }
            double w, x, y, z;
            basis[b].Quat(out w, out x, out y, out z);
            return i == 0 ? w : i == 1 ? x : i == 2 ? y : z;
        }

        // An euler turn's angles for a turn (Blender's mat3_normalized_to_eulO: of its two solutions, the one with less turn in all).
        private static void ToEuler(Xf m, int ord, out double x, out double y, out double z)
        {
            int i = ord / 100, j = ord / 10 % 10, k = ord % 10;
            double[,] r = { { m.a, m.b, m.c }, { m.d, m.e, m.f }, { m.g, m.h, m.i } };
            bool parity = !((i == 0 && j == 1) || (i == 1 && j == 2) || (i == 2 && j == 0));   // an odd order (xzy, yxz, zyx)
            double cy = Math.Sqrt(r[i, i] * r[i, i] + r[j, i] * r[j, i]);
            double[] e = new double[3], e2 = new double[3];
            if (cy > 16 * 1.1920929e-7)
            {
                e[i] = Math.Atan2(r[k, j], r[k, k]);
                e[j] = Math.Atan2(-r[k, i], cy);
                e[k] = Math.Atan2(r[j, i], r[i, i]);
                e2[i] = Math.Atan2(-r[k, j], -r[k, k]);
                e2[j] = Math.Atan2(-r[k, i], -cy);
                e2[k] = Math.Atan2(-r[j, i], -r[i, i]);
            }
            else
            {
                e[i] = e2[i] = Math.Atan2(-r[j, k], r[j, j]);
                e[j] = e2[j] = Math.Atan2(-r[k, i], cy);
                e[k] = e2[k] = 0;
            }
            if (Math.Abs(e[0]) + Math.Abs(e[1]) + Math.Abs(e[2]) > Math.Abs(e2[0]) + Math.Abs(e2[1]) + Math.Abs(e2[2]))
            {
                e = e2;   // the smaller of the two, as Blender picks
            }
            double sign = parity ? -1 : 1;
            x = sign * e[0]; y = sign * e[1]; z = sign * e[2];
        }

        // A driver's expression: Blender's "simple expressions" (a part of Python: numbers, the driver's variables, pi,
        // + - * / % ** and //, comparisons, and/or/not, a if c else b, and its functions).
        private abstract class Node
        {
            public abstract double Eval(double[] v);
            public abstract X Build(System.Linq.Expressions.ParameterExpression v);
        }

        // A driver's expression made into code once, as walking its nodes on each run was most of the rig's time; null
        // (walked instead) if this runtime can't.
        private static Func<double[], double> Compile(Node n)
        {
            try
            {
                System.Linq.Expressions.ParameterExpression v = X.Parameter(typeof(double[]), "v");
                return X.Lambda<Func<double[], double>>(n.Build(v), v).Compile();
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static readonly X Zero = X.Constant(0.0), One = X.Constant(1.0);

        private static X Call(string fn, params X[] args)
        {
            Type[] types = new Type[args.Length];
            for (int k = 0; k < types.Length; k++)
            {
                types[k] = typeof(double);
            }
            return X.Call(typeof(Math).GetMethod(fn, types), args);
        }

        private static X Truth(X e)
        {
            return X.NotEqual(e, Zero);
        }

        private static X Bool(X test)
        {
            return X.Condition(test, One, Zero);
        }

        private sealed class NumNode : Node
        {
            public double value;
            public override double Eval(double[] v) => value;
            public override X Build(System.Linq.Expressions.ParameterExpression v) => X.Constant(value);
        }

        private sealed class VarNode : Node
        {
            public int slot;
            public override double Eval(double[] v) => v[slot];
            public override X Build(System.Linq.Expressions.ParameterExpression v) => X.ArrayIndex(v, X.Constant(slot));
        }

        private sealed class OpNode : Node
        {
            public char op;
            public Node l, r;
            public override double Eval(double[] v)
            {
                double a = l.Eval(v);
                switch (op)
                {
                    case 'n': return -a;
                    case '!': return a != 0 ? 0 : 1;
                    case '&': return a != 0 ? r.Eval(v) : a;
                    case '|': return a != 0 ? a : r.Eval(v);
                }
                double b = r.Eval(v);
                switch (op)
                {
                    case '+': return a + b;
                    case '-': return a - b;
                    case '*': return a * b;
                    case '/': return a / b;
                    case '%': return a - b * Math.Floor(a / b);
                    case 'f': return Math.Floor(a / b);
                    case '^': return Math.Pow(a, b);
                    case '<': return a < b ? 1 : 0;
                    case '>': return a > b ? 1 : 0;
                    case 'l': return a <= b ? 1 : 0;
                    case 'g': return a >= b ? 1 : 0;
                    case '=': return a == b ? 1 : 0;
                    case '~': return a != b ? 1 : 0;
                }
                return double.NaN;
            }

            public override X Build(System.Linq.Expressions.ParameterExpression v)
            {
                X a = l.Build(v);
                switch (op)
                {
                    case 'n': return X.Negate(a);
                    case '!': return Bool(X.Equal(a, Zero));
                    case '&':
                    {
                        System.Linq.Expressions.ParameterExpression t = X.Variable(typeof(double));
                        return X.Block(new[] { t }, X.Assign(t, a), X.Condition(Truth(t), r.Build(v), t));
                    }
                    case '|':
                    {
                        System.Linq.Expressions.ParameterExpression t = X.Variable(typeof(double));
                        return X.Block(new[] { t }, X.Assign(t, a), X.Condition(Truth(t), t, r.Build(v)));
                    }
                }
                X b = r.Build(v);
                switch (op)
                {
                    case '+': return X.Add(a, b);
                    case '-': return X.Subtract(a, b);
                    case '*': return X.Multiply(a, b);
                    case '/': return X.Divide(a, b);
                    case '%':
                    {
                        System.Linq.Expressions.ParameterExpression ta = X.Variable(typeof(double)), tb = X.Variable(typeof(double));
                        return X.Block(new[] { ta, tb }, X.Assign(ta, a), X.Assign(tb, b),
                                       X.Subtract(ta, X.Multiply(tb, Call("Floor", X.Divide(ta, tb)))));
                    }
                    case 'f': return Call("Floor", X.Divide(a, b));
                    case '^': return Call("Pow", a, b);
                    case '<': return Bool(X.LessThan(a, b));
                    case '>': return Bool(X.GreaterThan(a, b));
                    case 'l': return Bool(X.LessThanOrEqual(a, b));
                    case 'g': return Bool(X.GreaterThanOrEqual(a, b));
                    case '=': return Bool(X.Equal(a, b));
                    case '~': return Bool(X.NotEqual(a, b));
                }
                throw new InvalidOperationException("operator " + op);
            }
        }

        private sealed class IfNode : Node
        {
            public Node cond, yes, no;
            public override double Eval(double[] v) => cond.Eval(v) != 0 ? yes.Eval(v) : no.Eval(v);
            public override X Build(System.Linq.Expressions.ParameterExpression v) => X.Condition(Truth(cond.Build(v)), yes.Build(v), no.Build(v));
        }

        private sealed class CallNode : Node
        {
            public int fn;   // its number in FunctionNames
            public Node[] args;
            public override double Eval(double[] v)
            {
                double a = args[0].Eval(v);
                switch (fn)
                {
                    case 0:   // min
                        for (int k = 1; k < args.Length; k++)
                        {
                            a = Math.Min(a, args[k].Eval(v));
                        }
                        return a;
                    case 1:   // max
                        for (int k = 1; k < args.Length; k++)
                        {
                            a = Math.Max(a, args[k].Eval(v));
                        }
                        return a;
                    case 2: return Math.Abs(a);
                    case 3: return a < 0 ? double.NaN : Math.Sqrt(a);
                    case 4: return Math.Sin(a);
                    case 5: return Math.Cos(a);
                    case 6: return Math.Tan(a);
                    case 7: return a < -1 || a > 1 ? double.NaN : Math.Asin(a);
                    case 8: return a < -1 || a > 1 ? double.NaN : Math.Acos(a);
                    case 9: return Math.Atan(a);
                    case 10: return Math.Exp(a);
                    case 11: return Math.Floor(a);
                    case 12: return Math.Ceiling(a);
                    case 13: case 14: return Math.Truncate(a);   // trunc, int
                    case 15: return Math.Round(a, MidpointRounding.ToEven);
                    case 16: return a * (Math.PI / 180.0);   // radians
                    case 17: return a * (180.0 / Math.PI);   // degrees
                    case 18: return args.Length > 1 ? Math.Log(a) / Math.Log(args[1].Eval(v)) : Math.Log(a);
                    case 19: return Math.Atan2(a, args[1].Eval(v));
                    case 20: return Math.Pow(a, args[1].Eval(v));
                    case 21: return a % args[1].Eval(v);   // fmod: C's, the sign of a
                    case 22: { double b = args[1].Eval(v); return a + (b - a) * args[2].Eval(v); }   // lerp
                    case 23: return Math.Max(args[1].Eval(v), Math.Min(args[2].Eval(v), a));   // clamp(x, lo, hi)
                    case 24:   // smoothstep(edge0, edge1, x)
                    {
                        double b = args[1].Eval(v);
                        double t = (args[2].Eval(v) - a) / (b - a);
                        t = Math.Max(0, Math.Min(1, t));
                        return t * t * (3 - 2 * t);
                    }
                }
                return double.NaN;
            }

            public override X Build(System.Linq.Expressions.ParameterExpression v)
            {
                // The ones with more than one simple step go through Eval's own code, as a static helper.
                X[] a = new X[args.Length];
                for (int k = 0; k < a.Length; k++)
                {
                    a[k] = args[k].Build(v);
                }
                switch (fn)
                {
                    case 0:
                    case 1:
                    {
                        X m = a[0];
                        for (int k = 1; k < a.Length; k++)
                        {
                            m = Call(fn == 0 ? "Min" : "Max", m, a[k]);
                        }
                        return m;
                    }
                    case 2: return Call("Abs", a[0]);
                    case 4: return Call("Sin", a[0]);
                    case 5: return Call("Cos", a[0]);
                    case 6: return Call("Tan", a[0]);
                    case 9: return Call("Atan", a[0]);
                    case 10: return Call("Exp", a[0]);
                    case 11: return Call("Floor", a[0]);
                    case 12: return Call("Ceiling", a[0]);
                    case 13: case 14: return Call("Truncate", a[0]);
                    case 16: return X.Multiply(a[0], X.Constant(Math.PI / 180.0));
                    case 17: return X.Multiply(a[0], X.Constant(180.0 / Math.PI));
                    case 19: return Call("Atan2", a[0], a[1]);
                    case 20: return Call("Pow", a[0], a[1]);
                }
                Type[] types = new Type[a.Length + 1];
                types[0] = typeof(int);
                for (int k = 1; k < types.Length; k++)
                {
                    types[k] = typeof(double);
                }
                X[] all = new X[a.Length + 1];
                all[0] = X.Constant(fn);
                Array.Copy(a, 0, all, 1, a.Length);
                return X.Call(typeof(CallNode).GetMethod("Apply" + a.Length, System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public), all);
            }

            // The rest, by number, for compiled code (one to three arguments), as Eval works them out.
            public static double Apply1(int fn, double a)
            {
                switch (fn)
                {
                    case 3: return a < 0 ? double.NaN : Math.Sqrt(a);
                    case 7: return a < -1 || a > 1 ? double.NaN : Math.Asin(a);
                    case 8: return a < -1 || a > 1 ? double.NaN : Math.Acos(a);
                    case 15: return Math.Round(a, MidpointRounding.ToEven);
                    case 18: return Math.Log(a);
                }
                return double.NaN;
            }

            public static double Apply2(int fn, double a, double b) => fn == 18 ? Math.Log(a) / Math.Log(b) : fn == 21 ? a % b : double.NaN;
            public static double Apply3(int fn, double a, double b, double c)
            {
                switch (fn)
                {
                    case 22: return a + (b - a) * c;
                    case 23: return Math.Max(b, Math.Min(c, a));
                    case 24:
                    {
                        double t = (c - a) / (b - a);
                        t = Math.Max(0, Math.Min(1, t));
                        return t * t * (3 - 2 * t);
                    }
                }
                return double.NaN;
            }
        }

        private static readonly string[] FunctionNames =
        {
            "min", "max", "abs", "sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "exp", "floor", "ceil", "trunc", "int",
            "round", "radians", "degrees", "log", "atan2", "pow", "fmod", "lerp", "clamp", "smoothstep",
        };

        private static readonly Dictionary<string, int[]> Functions = new Dictionary<string, int[]>
        {
            { "min", new[] { 1, 99 } }, { "max", new[] { 1, 99 } }, { "abs", new[] { 1, 1 } }, { "sqrt", new[] { 1, 1 } },
            { "sin", new[] { 1, 1 } }, { "cos", new[] { 1, 1 } }, { "tan", new[] { 1, 1 } }, { "asin", new[] { 1, 1 } },
            { "acos", new[] { 1, 1 } }, { "atan", new[] { 1, 1 } }, { "exp", new[] { 1, 1 } }, { "floor", new[] { 1, 1 } },
            { "ceil", new[] { 1, 1 } }, { "trunc", new[] { 1, 1 } }, { "int", new[] { 1, 1 } }, { "round", new[] { 1, 1 } },
            { "radians", new[] { 1, 1 } }, { "degrees", new[] { 1, 1 } }, { "log", new[] { 1, 2 } }, { "atan2", new[] { 2, 2 } },
            { "pow", new[] { 2, 2 } }, { "fmod", new[] { 2, 2 } }, { "lerp", new[] { 3, 3 } }, { "clamp", new[] { 3, 3 } },
            { "smoothstep", new[] { 3, 3 } },
        };

        private sealed class Parser
        {
            private readonly string s;
            private readonly Dictionary<string, int> slots;
            private int at;

            public Parser(string text, Dictionary<string, int> slots)
            {
                s = text;
                this.slots = slots;
            }

            public Node Parse()
            {
                Node n = Ternary();
                Space();
                if (at < s.Length)
                {
                    throw Error("unexpected '" + s[at] + "'");
                }
                return n;
            }

            private Exception Error(string what)
            {
                return new InvalidDataException("rig.txt: driver expression \"" + s + "\" at " + at + ": " + what);
            }

            private void Space()
            {
                while (at < s.Length && char.IsWhiteSpace(s[at]))
                {
                    at++;
                }
            }

            private bool Word(string w)
            {
                Space();
                if (string.CompareOrdinal(s, at, w, 0, w.Length) == 0
                    && (at + w.Length == s.Length || !(char.IsLetterOrDigit(s[at + w.Length]) || s[at + w.Length] == '_')))
                {
                    at += w.Length;
                    return true;
                }
                return false;
            }

            private bool Sym(string w)
            {
                Space();
                if (string.CompareOrdinal(s, at, w, 0, w.Length) == 0)
                {
                    at += w.Length;
                    return true;
                }
                return false;
            }

            private Node Ternary()
            {
                Node yes = Or();
                int mark = at;
                if (Word("if"))
                {
                    Node cond = Or();
                    if (!Word("else"))
                    {
                        throw Error("'if' without 'else'");
                    }
                    return new IfNode { cond = cond, yes = yes, no = Ternary() };
                }
                at = mark;
                return yes;
            }

            private Node Or()
            {
                Node l = And();
                while (Word("or"))
                {
                    l = new OpNode { op = '|', l = l, r = And() };
                }
                return l;
            }

            private Node And()
            {
                Node l = Not();
                while (Word("and"))
                {
                    l = new OpNode { op = '&', l = l, r = Not() };
                }
                return l;
            }

            private Node Not()
            {
                if (Word("not"))
                {
                    return new OpNode { op = '!', l = Not() };
                }
                return Compare();
            }

            private Node Compare()
            {
                Node l = Sum();
                Node all = null;
                while (true)
                {
                    char op;
                    if (Sym("<=")) op = 'l';
                    else if (Sym(">=")) op = 'g';
                    else if (Sym("==")) op = '=';
                    else if (Sym("!=")) op = '~';
                    else if (Sym("<")) op = '<';
                    else if (Sym(">")) op = '>';
                    else break;
                    Node r = Sum();
                    Node one = new OpNode { op = op, l = l, r = r };
                    all = all == null ? one : new OpNode { op = '&', l = all, r = one };   // a < b < c chained
                    l = r;
                }
                return all ?? l;
            }

            private Node Sum()
            {
                Node l = Product();
                while (true)
                {
                    if (Sym("+")) l = new OpNode { op = '+', l = l, r = Product() };
                    else if (Sym("-")) l = new OpNode { op = '-', l = l, r = Product() };
                    else return l;
                }
            }

            private Node Product()
            {
                Node l = Unary();
                while (true)
                {
                    Space();
                    if (at + 1 < s.Length && s[at] == '*' && s[at + 1] == '*')
                    {
                        return l;   // power binds tighter; Unary handles it
                    }
                    if (Sym("*")) l = new OpNode { op = '*', l = l, r = Unary() };
                    else if (Sym("//")) l = new OpNode { op = 'f', l = l, r = Unary() };
                    else if (Sym("/")) l = new OpNode { op = '/', l = l, r = Unary() };
                    else if (Sym("%")) l = new OpNode { op = '%', l = l, r = Unary() };
                    else return l;
                }
            }

            private Node Unary()
            {
                if (Sym("-"))
                {
                    return new OpNode { op = 'n', l = Unary() };
                }
                if (Sym("+"))
                {
                    return Unary();
                }
                Node a = Atom();
                if (Sym("**"))
                {
                    return new OpNode { op = '^', l = a, r = Unary() };
                }
                return a;
            }

            private Node Atom()
            {
                Space();
                if (at >= s.Length)
                {
                    throw Error("ends too soon");
                }
                char ch = s[at];
                if (ch == '(')
                {
                    at++;
                    Node n = Ternary();
                    if (!Sym(")"))
                    {
                        throw Error("no ')'");
                    }
                    return n;
                }
                if (char.IsDigit(ch) || ch == '.')
                {
                    int start = at;
                    while (at < s.Length && (char.IsDigit(s[at]) || s[at] == '.'))
                    {
                        at++;
                    }
                    if (at < s.Length && (s[at] == 'e' || s[at] == 'E'))
                    {
                        at++;
                        if (at < s.Length && (s[at] == '+' || s[at] == '-'))
                        {
                            at++;
                        }
                        while (at < s.Length && char.IsDigit(s[at]))
                        {
                            at++;
                        }
                    }
                    return new NumNode { value = Num(s.Substring(start, at - start)) };
                }
                if (char.IsLetter(ch) || ch == '_')
                {
                    int start = at;
                    while (at < s.Length && (char.IsLetterOrDigit(s[at]) || s[at] == '_'))
                    {
                        at++;
                    }
                    string w = s.Substring(start, at - start);
                    int slot;
                    if (slots.TryGetValue(w, out slot))
                    {
                        return new VarNode { slot = slot };
                    }
                    if (Sym("("))
                    {
                        int[] arity;
                        if (!Functions.TryGetValue(w, out arity))
                        {
                            throw Error("no function " + w);
                        }
                        List<Node> args = new List<Node>();
                        if (!Sym(")"))
                        {
                            do
                            {
                                args.Add(Ternary());
                            }
                            while (Sym(","));
                            if (!Sym(")"))
                            {
                                throw Error("no ')' after " + w + "'s arguments");
                            }
                        }
                        if (args.Count < arity[0] || args.Count > arity[1])
                        {
                            throw Error(w + " takes " + arity[0] + (arity[1] != arity[0] ? " or more" : "") + " arguments");
                        }
                        return new CallNode { fn = Array.IndexOf(FunctionNames, w), args = args.ToArray() };
                    }
                    switch (w)
                    {
                        case "pi": return new NumNode { value = Math.PI };
                        case "True": return new NumNode { value = 1 };
                        case "False": return new NumNode { value = 0 };
                    }
                    throw Error("no variable " + w);
                }
                throw Error("unexpected '" + ch + "'");
            }
        }
    }
}
