// Source/ModelGripFinder.cs run outside the game on a gripsheet (grip_review.json, ./autotest.sh gripsheet), writing the
// spots as model_detect.py --spots does, so run.sh can compare the two.
//
//   RimWorld.dll <grip_review.json> <weapon_anchors.txt> <out spots.txt>
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using UnityEngine;

namespace M3AT
{
    internal static class Harness
    {
        private static int Main(string[] args)
        {
            CultureInfo ci = CultureInfo.InvariantCulture;
            Dictionary<string, float> scales = new Dictionary<string, float>();
            foreach (string line in File.ReadAllLines(args[1]))
            {
                string[] s = line.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                if (s.Length == 5 && s[2] == "scale" && s[1] == "model")
                {
                    scales[s[0]] = float.Parse(s[3], ci);
                }
            }
            StringBuilder o = new StringBuilder();
            using (JsonDocument doc = JsonDocument.Parse(File.ReadAllText(args[0])))
            {
                foreach (JsonElement e in doc.RootElement.EnumerateArray())
                {
                    string type = Str(e, "type");
                    bool thrown = e.TryGetProperty("thrown", out JsonElement th) && th.ValueKind == JsonValueKind.True;
                    if (Str(e, "variant") != "model" || thrown || type == "grenade")
                    {
                        continue;
                    }
                    string def = Str(e, "def");
                    float scale;
                    if (e.TryGetProperty("scale", out JsonElement se) && se.ValueKind == JsonValueKind.Number && se.GetDouble() != 0)
                    {
                        scale = (float)se.GetDouble();
                    }
                    else if (!scales.TryGetValue(def, out scale))
                    {
                        scale = 0.6f;
                    }
                    List<Vector3> tris = new List<Vector3>();
                    List<double> t = new List<double>();
                    foreach (JsonElement x in e.GetProperty("tris").EnumerateArray())
                    {
                        t.Add(x.GetDouble());
                    }
                    for (int i = 0; i + 2 < t.Count; i += 3)
                    {
                        tris.Add(new Vector3((float)t[i], (float)t[i + 1], (float)t[i + 2]));
                    }
                    JsonElement ds = e.GetProperty("drawSize");
                    Vector2 draw = new Vector2((float)ds[0].GetDouble(), (float)ds[1].GetDouble());
                    ModelGripFinder.Spots sp = ModelGripFinder.Detect(tris.ToArray(), draw, scale, Str(e, "kind"), type, Str(e, "stance"), false);
                    if (sp == null)
                    {
                        continue;
                    }
                    foreach (KeyValuePair<string, Vector2?> kv in new[] { new KeyValuePair<string, Vector2?>("main", sp.main),
                        new KeyValuePair<string, Vector2?>("off", sp.off), new KeyValuePair<string, Vector2?>("fore", sp.fore) })
                    {
                        if (kv.Value.HasValue)
                        {
                            o.Append(def).Append(" model ").Append(kv.Key).Append(' ').Append(kv.Value.Value.x.ToString("0.0000", ci))
                                .Append(' ').Append(kv.Value.Value.y.ToString("0.0000", ci)).Append('\n');
                        }
                    }
                    if (sp.fore.HasValue)
                    {
                        o.Append("# ").Append(def).Append(" foregap ").Append(sp.foreGap.ToString("0.0000", ci)).Append(" span ")
                            .Append(sp.foreSpan.x.ToString("0.0000", ci)).Append(' ').Append(sp.foreSpan.y.ToString("0.0000", ci)).Append('\n');
                    }
                    o.Append("# ").Append(def).Append(" how ").Append(sp.how).Append('\n');
                }
            }
            File.WriteAllText(args[2], o.ToString());
            return 0;
        }

        private static string Str(JsonElement e, string name)
        {
            return e.TryGetProperty(name, out JsonElement v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
        }
    }
}
