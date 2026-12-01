// Outside the game, on its own runtime and shader compiler (run.sh): compiles MarusSmooth.vert.glsl as it is and with
// the skinning variants variants.py writes, and times what helper bones would add to each posed figure.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.Loader;
using System.Runtime.CompilerServices;
using UnityEngine;
using Waylith.Rendering;
using MaterialPropertyBlock = UnityEngine.MaterialPropertyBlock;
using Shader = UnityEngine.Shader;

public static class Program
{
    public static int Main(string[] args)
    {
        Shaders(args[0], args[1]);
        Time();
        return 0;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void Shaders(string folder, string frag)
    {
        string fragment = File.ReadAllText(frag);
        foreach (string file in Directory.GetFiles(folder, "*.vert.glsl").OrderBy(f => f))
        {
            string name = Path.GetFileName(file), source = File.ReadAllText(file);
            try
            {
                byte[] spirv = RuntimeShaderCompiler.Compile(source, name, "main", RuntimeShaderLanguage.Glsl, RuntimeShaderStage.Vertex);
                var problems = ShaderMetadataParser.ValidateStageInterface(source, fragment, name, "MarusSmooth.frag.glsl");
                Console.WriteLine("SHADER {0}: compiled, {1} bytes of SPIR-V, {2}", name, spirv.Length,
                    problems.Count == 0 ? "matches the fragment stage" : string.Join("; ", problems));
                File.WriteAllBytes(file + ".spv", spirv);
            }
            catch (Exception e)
            {
                Console.WriteLine("SHADER {0}: FAILED {1}", name, e.Message.Split('\n').FirstOrDefault(l => l.Contains("error")) ?? e.Message);
            }
        }
    }

    private static Matrix4x4 At(Quaternion q, Vector3 head, Vector3 pos)
    {
        return Matrix4x4.TRS(pos - q * head, q, Vector3.one);
    }

    private static void Report(string what, Action work)
    {
        const int n = 200000;
        for (int warm = 0; warm < 3; warm++) { for (int i = 0; i < n / 4; i++) { work(); } System.Threading.Thread.Sleep(150); }
        double best = double.MaxValue;
        for (int r = 0; r < 7; r++)
        {
            Stopwatch w = Stopwatch.StartNew();
            for (int i = 0; i < n; i++) { work(); }
            best = Math.Min(best, w.Elapsed.TotalMilliseconds * 1000.0 / n);
        }
        Console.WriteLine("TIME {0}: {1:0.000} microseconds", what, best);
    }

    private static Matrix4x4 sink;

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void Time()
    {
        Quaternion a = Quaternion.Euler(10f, 20f, 30f), b = Quaternion.Euler(60f, -20f, 90f);
        Vector3 head = new Vector3(0.1f, 0.8f, 0.02f), pos = new Vector3(0.12f, 0.81f, 0.05f), axis = new Vector3(0.8f, -0.6f, 0f);
        Matrix4x4 whole = Matrix4x4.Rotate(Quaternion.Euler(0f, 35f, 0f));
        Report("a bone as Place makes it (for comparison)", () => { Quaternion q = a * b; sink = whole * At(q, head, pos + a * head); });
        Report("a half-turn helper", () => { Quaternion q = Quaternion.Slerp(a, b, 0.5f); sink = whole * At(q, head, pos + a * head); });
        Report("a twist helper", () =>
        {
            Quaternion rel = Quaternion.Inverse(a) * b;
            float d = rel.x * axis.x + rel.y * axis.y + rel.z * axis.z, len = Mathf.Sqrt(d * d + rel.w * rel.w);
            Quaternion t = len < 1e-6f ? Quaternion.identity : new Quaternion(axis.x * d / len, axis.y * d / len, axis.z * d / len, rel.w / len);
            sink = whole * At(a * t, head, pos + a * head);
        });
        Report("a pushed helper (half turn, ten-term push)", () =>
        {
            Quaternion rel = Quaternion.Inverse(a) * b;
            Vector3 push = Vector3.zero;
            float x = rel.x, y = rel.y, z = rel.z;
            for (int k = 0; k < 3; k++)
            {
                push[k] = 0.1f * x + 0.2f * y + 0.3f * z + 0.1f * x * x + 0.1f * y * y + 0.1f * z * z + 0.1f * x * y + 0.1f * y * z + 0.1f * z * x;
            }
            Quaternion q = Quaternion.Slerp(a, b, 0.5f);
            sink = whole * At(q, head, pos + a * head + q * push);
        });
        Report("one arm's collar bone lift (lift, two-bone solve, seven bones placed again)", () =>
        {
            Vector3 dir = a * axis;
            float lift = Mathf.Min(0.3f * Mathf.Max(Mathf.Asin(Mathf.Clamp(dir.y, -1f, 1f)) * Mathf.Rad2Deg + 20f, 0f), 30f);
            Quaternion up = Quaternion.AngleAxis(lift, Vector3.forward);
            Vector3 s1 = up * (pos - head), w = new Vector3(0.5f, 0.6f, 0.1f), d = w - s1;
            float dist = d.magnitude, ca = Mathf.Clamp((0.04f + dist * dist - 0.03f) / (2f * 0.2f * Mathf.Max(dist, 0.01f)), -1f, 1f);
            Vector3 n = d / Mathf.Max(dist, 1e-5f), pole = Vector3.Cross(n, Vector3.Cross(pos, n)).normalized;
            Vector3 elbow = s1 + n * (0.2f * ca) + pole * (0.2f * Mathf.Sqrt(1f - ca * ca));
            Quaternion q1 = Quaternion.FromToRotation(pos, elbow - s1) * a, q2 = Quaternion.FromToRotation(head, w - elbow) * b;
            for (int k = 0; k < 7; k++)
            {
                sink = whole * At(k < 3 ? q1 : q2, head, pos + q1 * head);
            }
        });
        Vector4[] rows = new Vector4[3 * 33], more = new Vector4[3 * 60];
        MaterialPropertyBlock block = new MaterialPropertyBlock(), block2 = new MaterialPropertyBlock();
        int id = Shader.PropertyToID("_MarusBones");
        Report("SetVectorArray, 33 bones", () => block.SetVectorArray(id, rows));
        Report("SetVectorArray, 60 bones", () => block2.SetVectorArray(id, more));
    }
}
